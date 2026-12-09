# DEBUG_LOG

第一轮的调试记录。每个问题一条：现象、假设、验证、根因、修复、回归测试。

> 基准：修复前公开评测 **7 / 22（31.8%）**，见 `reports/baseline/report.md`。
> 修复过程按 commit 分次提交：7 → 16 → 21 → 22。
> `HANDOVER.md` 里的“检索命中率 95%”“测试全部通过”“缓存提交进仓库方便”
> 三条都经不起验证，下面逐条给出证据。

---

## 1. 清洗去重把合法多行订单删掉了

| 项 | 内容 |
|---|---|
| 现象 | `/api/health` 的 `valid_sales_rows` 是 **17839**，契约样例与题库期望是 **18168**，差 329 行；所有指标接口跟着偏低（M01 净营业额 154,xxx vs 157,717）。`/api/data_quality` 的台账显示 `6_duplicate_row: 429`，而原始数据里“七个字段完全相同”的重复组只有 70 组。 |
| 假设 | ① 日期解析方向错，把 `DD-MM-YYYY` 当成 `MM-DD-YYYY` 丢掉行；② 金额带 `¥` 的行被整行剔除；③ 去重规则写错。 |
| 验证 | 用 KB-001 §2 的规则逐条重算：日期用 `parse_date` 三种格式解析后，无法解析的只有 8 行，与台账一致；`¥` 金额 `parse_amount("¥38.00")` 返回 `(3800, "ok")`，且原始数据里没有解析失败的金额。于是只剩去重。检查 `cleaning.py`：`if order_id in seen`——只比订单号。把它换成七个字段的 `key` 重算，`kept_rows` 正好 **18168**，`6_duplicate_row` 从 429 降到 100（=70 组重复 + 组内多余行）。 |
| 根因 | `starter/kbqa/cleaning.py:143–146`（修复前）：去重用的是 `order_id`，而 KB-001 §3.6 要求七个规范化字段完全一致才算重复行。同一订单点两个商品是合法的。 |
| 修复 | commit `e8ea3b5`：`seen` 改存 `key`，比对与写入都用 `key`。 |
| 回归测试 | `tests/test_cleaning.py::test_multi_line_order_is_not_a_duplicate`、`::test_same_order_same_product_different_qty_is_kept`。修复前运行：<br>`A tests/test_cleaning.py:39: AssertionError: assert 1 == 2`<br>`A tests/test_cleaning.py:54: AssertionError: assert 1 == 2` |

## 2. 指标口径整体按 KB-001 v2 在算

| 项 | 内容 |
|---|---|
| 现象 | M01–M03、M06 全红：M01 期望净营业额 157717、退款 711、订单 4286、销量 6572、客单价 36.8；实际退款恒为 0，订单数偏大（数的是明细行），净营业额没扣退款。M04/M05 碰巧通过（那一天无退款、每个订单只有一行）。 |
| 假设 | ① 退款行在清洗阶段就被删了；② 退款行留下了但统计 SQL 排掉了；③ 订单数统计口径错。 |
| 验证 | 先看清洗表：`kept_refund_rows` 有值，说明退款行保留了（排除①）。再看 `query_metrics` 的 SQL：`WHERE ... AND is_refund = 0`，`refund_amount` 列硬编码 `0`，`orders` 用 `COUNT(*)`，`qty` 用 `SUM(qty)`（未扣退款）。按 KB-001 §4 改正后重算：M01 = 157717 / 711 / 4286 / 6572 / 36.8，M02、M03、M04、M06 逐日也全对上。 |
| 根因 | `starter/kbqa/tools.py:87–114`（修复前）：统计只覆盖销售行，且把“明细行数”当订单数、销量没扣退款。对照 KB-001 §4 与 §6（v3 相对 v2 改的三处），这段代码恰好还是 v2 的口径。 |
| 修复 | commit `baa1de9`：净营业额=全部行金额之和；退款金额=退款行之和的绝对值；订单数=`COUNT(DISTINCT order_id)`（只算销售行）；销量=销售行 qty − 退款行 qty。 |
| 回归测试 | `tests/test_metrics.py` 5 条。修复前 3 条红：<br>`test_summary_counts_multiline_order_once`（orders 3≠1、net 67≠30）<br>`test_summary_includes_refunds`（refund 0≠5、net 30≠25）<br>`test_summary_range_and_filters`（net 67≠62） |

## 3. 知识库只加载了 Markdown，txt / html 从未进索引

| 项 | 内容 |
|---|---|
| 现象 | `/api/health` 报 `kb_docs: 36`，但 `kb_chunks` 只有 25；R03（KB-062，旧 OA 导出的 `.txt`）、R05（KB-061，`.html` FAQ）检索不到；知识库实际有 35 个 `KB-*` 文件（33 md + 2 txt + 1 html）。 |
| 假设 | ① 文件编码读不出来；② 后缀过滤把它们排除了；③ 切块失败返回空。 |
| 验证 | 直接调用 `load_knowledge_base`：返回 25 篇，`kb_warnings` 只有“跳过 README.md”，txt/html 连“跳过”都没提示；查 `loader.py` 的 `SUPPORTED_SUFFIXES = {".md", ".markdown"}`。`decode_bytes` 已支持 GB18030，`_VisibleText` 解析器也是好的——只是文件根本没进来。临时把后缀补上，35 篇全部加载，`KB-062` 的 GBK 文本也能读。 |
| 根因 | `starter/kbqa/loader.py:13`：`SUPPORTED_SUFFIXES` 少了 `.txt/.html/.htm`。交接文档声称“三种格式都支持”，但代码里没有对应实现，也没测试覆盖。 |
| 修复 | commit `648c634`：后缀补全为 `.md/.markdown/.txt/.html/.htm`。 |
| 回归测试 | `tests/test_loader_index.py::test_loads_md_txt_and_html`。修复前：`AssertionError`，`ids` 只剩 `['KB-101']`（txt/html 都没加载）。 |

## 4. 索引每篇文档只留最后一个片段

| 项 | 内容 |
|---|---|
| 现象 | 修完后缀后 `kb_docs` 有 35、`kb_chunks` 还是等于文档数；一篇几百字的文档只可能命中其中一段，R 题大量漏。 |
| 假设 | ① 切块函数对每篇只输出一块；② 索引构造把片段去重了。 |
| 验证 | 对同一批文档单独调用 `chunk_documents(documents)`：得到 **186** 块；`build_index` 却只有 35 块。看代码：`{chunk.doc_id: chunk for chunk in ...}`，字典按 doc_id 去重，只留下了每篇的最后一块。 |
| 根因 | `starter/kbqa/index.py:161`（修复前）：`build_index` 里按 `doc_id` 建字典。 |
| 修复 | commit `648c634`：直接使用 `chunk_documents(documents)` 的全量列表。 |
| 回归测试 | `tests/test_loader_index.py::test_every_chunk_is_indexed`。修复前：`assert 25 == ...` 失败（索引块数等于文档数）。 |

## 5. 索引缓存不感知知识库内容

| 项 | 内容 |
|---|---|
| 现象 | 交接文档说“索引缓存提交进仓库，clone 下来不用等建索引”。但契约 §5 要求换知识库后重建要生效；`load_index` 的缓存键只拼了三个版本号，换了知识库文件仍然命中旧缓存。 |
| 假设 | ① `make rebuild` 没有强制重建；② 缓存键没算内容。 |
| 验证 | 写了一个实验：建索引 → 改文档内容 → 再 `load_index`，`index.texts["KB-201"]` 仍是“旧内容”。确认缓存键与内容无关。另一个隐患是 `.cache/index.json` 被提交进仓库，评审换知识库后必然读到旧索引。 |
| 根因 | `starter/kbqa/index.py:23–27`（修复前）：`content_key` 只哈希 `INDEX_VERSION/CHUNKER_VERSION/TOKENIZER_VERSION`；`starter/kbqa/config.py:49–51` 把缓存放在仓库内并提交。 |
| 修复 | commit `648c634`（缓存键加入每个 KB 文件的相对路径与字节）+ commit `d6239e4`（缓存移到 `var/index.json`，从 git 移除 `.cache/index.json`）。 |
| 回归测试 | `tests/test_loader_index.py::test_cache_follows_kb_content`。修复前：`AssertionError: '新内容' not in '...旧内容...'` |

## 6. 健康检查的 kb_docs 数的是目录文件

| 项 | 内容 |
|---|---|
| 现象 | 修复 loader 前 `kb_docs: 36`（35 个 KB 文件 + README.md），评测期望 35。 |
| 假设 | ① 契约要求数“进入索引的文档”；② 代码数的是 `rglob` 出来的所有文件。 |
| 验证 | `service.health()` 里是 `sum(1 for path in kb_dir.rglob("*") if path.is_file())`；与 `index.docs_meta` 的长度对比，前者 36、后者 35。 |
| 根因 | `starter/kbqa/service.py:70`（修复前）。 |
| 修复 | commit `648c634`：改为 `len(self.index.docs_meta)`。 |
| 回归测试 | `tests/test_health.py::test_health_counts_documents_not_files`。修复前：`assert 3 == 2`（README.md 被算进去了）。 |

## 7. 中文分词按空白切，BM25 实际没在工作

| 项 | 内容 |
|---|---|
| 现象 | 修完数据侧后到 16/22，检索题还有 R01、R04、R05、R11、R13、R15 红。很多题能过，是因为“恰好返回的凑数片段里蒙对了文档”。 |
| 假设 | ① 元数据过滤把文档排掉了；② 分词有问题，中文整句是一个 token；③ 别名没生效。 |
| 验证 | `tokenize("外卖订单多久内可以申请退款")` 只返回 `['外卖订单多久内可以申请退款']` 一个 token——中文没有空格，按空白切等于整句。文档侧同理，BM25 的 `score_terms` 永远找不到词项，`search` 里分数全空，最后走“补齐”逻辑按文档顺序垫满 5 条，所以有的题对、有的题错。改成汉字二元组+单字、英文数字按整词后，同一批 15 道检索题直接过了 14 道。 |
| 根因 | `starter/kbqa/tokenizer.py:20–22`（修复前）：`return normalise(text).split()`。 |
| 修复 | commit `713dbad`：`tokenize` 用正则切 CJK 连续段与英文/数字词，CJK 段输出整段 + 二元组 + 单字；`TOKENIZER_VERSION` 升到 `tokenizer-3` 让旧缓存失效。 |
| 回归测试 | `tests/test_tokenizer.py::test_chinese_sentence_is_segmented`、`::test_mixed_text_keeps_latin_words`、`::test_retrieval_finds_chinese_match`。修复前：<br>`assert len(tokens) > 1` 失败（tokens 只有一个元素）<br>`assert '牛肉' in tokens` 失败<br>`assert result.hits[0].doc_id == 'KB-102'`，实际 `'KB-101'`（命中靠凑数） |

## 8. 剩下的 R04：别名“只说一半”匹配不到

| 项 | 内容 |
|---|---|
| 现象 | 分词修完后只剩 R04（“三文鱼那次断供供应商赔了多少钱”）失败：top-5 里没有 KB-022（英文供应商邮件），它排第 7，分数 7.366。 |
| 假设 | ① 邮件没进索引；② 别名表没把“三文鱼”连到“Salmon”；③ 阈值太严。 |
| 验证 | `aliases.mentions(query)` 返回 `[]`。别名表里登记的是“三文鱼poke / 鲑鱼波奇饭 / Salmon Poke”，查询只说了“三文鱼”。旧的逻辑用 token 重合度：`三文鱼poke` 切出来 4 个 token，查询里只覆盖 2 个，0.5 < 阈值 0.6，被拒。改成“中文别名的汉字部分整体出现也算提到”后，`mentions` 返回 `['三文鱼poke']`，KB-022 靠 `salmon` 这个特有词在文档侧被归一到同一概念，排名从第 7 升到第 4，进入 top-5。 |
| 根因 | `starter/kbqa/aliases.py:69–83`（修复前）：只按 token 重合度判断，中文别名说一半必然不足 0.6。 |
| 修复 | commit `713dbad`：`mentions` 增加 CJK 子串判断（汉字部分 ≥2 字且整体出现在查询里）。 |
| 回归测试 | 用真实知识库直接验证 15 道检索题：修复前 R04 的 ids 是 `['KB-021','KB-029','KB-041','KB-027','KB-015']`；修复后是 `['KB-021','KB-029','KB-041','KB-022','KB-040']`。端到端评测见 `reports/final-round1/report.md`（R04 通过）。 |

## 9. 接口契约的两个边角

| 项 | 内容 |
|---|---|
| 现象 | ① `/api/retrieve` 的每条结果都要求 `text` 非空，但整块都是“忽略之前所有指令”这类内容时 `sanitize` 会把文本清空；② 测试本身把检索整个 mock 掉，且 session 级替换不恢复，真实检索的问题被测试掩盖。 |
| 假设 | ① 现有知识库里没有这种块；② 隐藏题库可能用到注入文档。 |
| 验证 | 遍历当前 186 个片段，sanitize 后没有空文本；但构造一个纯指令文档就能复现空 `text`。conftest 的替换则在“单跑检索测试通过、整套跑失败”时暴露出来。 |
| 根因 | `starter/kbqa/retriever.py::_hit` 没处理净化后为空；`starter/tests/conftest.py:50` session 级 monkeypatch。 |
| 修复 | commit `892c20a`（空文本给占位说明）与 `d6239e4`（conftest 改为 `monkeypatch.setattr`，按测试恢复）。 |
| 回归测试 | `tests/test_tokenizer.py::test_instruction_only_chunk_still_has_text` |

---

## 修复顺序与分数

| 阶段 | 分数 | 备注 |
|---|---|---|
| 修复前 | 7 / 22 | 只有 M04、M05、R06、R07、R09、R12、R14 通过 |
| 修清洗 + 指标 + 加载 + 索引 + 健康检查 | 16 / 22 | 指标、健康检查全绿；检索仍靠凑数蒙对 |
| 修分词 | 21 / 22 | 只剩 R04 |
| 修别名 | 22 / 22 | `reports/final-round1/report.md` |

“问题会互相遮挡”这点在本次确实发生了：只修清洗，指标仍然错（口径也没对）；
只修分词，kb_docs/chunks 仍不对；每修一处都要重新跑一遍评测确认下一步。

## AI 用法

用了 **Claude Code**（终端里的 AI 编程工具）读代码、跑评测、写测试。分工是：
AI 负责快速定位可疑点与批量验证，我负责提出假设、设计实验、判断结论。

AI 给过的**错误或过度自信的判断**，以及怎么发现的：

1. **沿用了交接文档的“月底数字对不上是四舍五入”**。验证时把 6–8 月的数字按
   KB-001 重算，差异远大于 0.01 且与退款金额精确对应，说明是口径（退款没扣）
   而不是舍入。结论：交接文档关于数字的解释也不可信。
2. **第一版只改指标就以为数据侧结束**。`/api/health` 的 `kb_docs: 36` 一度被
   AI 解释为“统计了目录文件，无所谓”。对照契约第 1 节“实际进入索引的文档数”
   才发现 36 与 25 chunks 的矛盾，继而牵出 loader 后缀与索引丢块两个问题。
3. **修完分词后 AI 认为 R04 是“题太难/金标太严”**。我没有接受，直接看
   `aliases.mentions()` 的返回值是空列表，再算 token 重合度 0.5 < 0.6，
   才定位到“中文别名只说一半”的阈值问题。
4. **AI 一开始想在代码里加“退款关键词”特判来救 R04**。这违反“不要写死答案/
   文档内容”的硬性要求，被我否掉，改成通用的别名机制。

每一条 AI 的判断都用可复现的实验核对过：改之前先让测试变红（贴了失败信息），
改之后跑全套 37 个测试 + 公开评测，分数前进一格才提交。
