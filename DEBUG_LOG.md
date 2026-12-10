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

## 10. 0 元明细被当成了销售行

| 项 | 内容 |
|---|---|
| 现象 | 第二轮反馈第 1 条：`amount` 为 `0.00` / `¥0.00` / `0` 的明细被计入 `valid_sales_rows`、订单数和销量；只有这类明细的日期在按天指标里被算成“有订单”，客单价返回 0。 |
| 构造用例 | 造一份 5 行的 `pos.db`：`10.00`、`0.00`、`¥0.00`、`0`、`-5.00`。修复前跑 `/api/health` 得到 `valid_sales_rows: 5`；`2026-06-02`（只有 0 元明细）的 `orders` 是 1、`aov` 是 0.0。单测里用 `tests/test_metrics.py::test_zero_amount_rows_ignored_in_metrics` 固化。 |
| 假设 | ① 契约要的是“销售行 + 退款行”，0 元两类都不算；② 清洗阶段没有把 0 元剔除；③ 指标 SQL 又把 0 元算进 `COUNT(DISTINCT order_id)`。 |
| 验证 | 对照 KB-001 §4：只定义 `amount > 0` 为销售行、`amount < 0` 为退款行，0 元不在任何一类；契约 §1 的 `valid_sales_rows` 写的是“销售行 + 退款行”。查清洗表能看到 `amount_cents = 0` 的行被保留，`is_refund = 0`，所以订单/销量/按天指标全都跟着算错。 |
| 根因 | `starter/kbqa/cleaning.py::clean_rows`（修复前）只剔除“金额为空/解析失败”，没有处理 `cents == 0`。 |
| 修复 | commit `460c7db`：解析完金额后 `cents == 0` 直接剔除，并在 `zero_amount` 台账里单独计数；指标与按天接口查清洗表，自动跟着对。 |
| 回归测试 | `tests/test_cleaning.py::test_zero_amount_rows_are_neither_sales_nor_refunds`（修复前 `kept` 为 3 条）、`tests/test_metrics.py::test_zero_amount_rows_ignored_in_metrics`（修复前 `valid_sales_rows` 4≠1、0 元日期 `orders` 1≠0）、`tests/test_health.py::test_health_counts_documents_not_files`（修复前 4≠3）。 |
| 换材料验证 | 用上面构造的数据集起服务：`valid_sales_rows` 2（销售 1 + 退款 1），0 元日期 `orders: 0`、`aov: null`，退款日期 `net_revenue: -5.0`、`orders: 0`、`aov: null`。 |

## 11. doc_id 采信了文件头，而不是文件名

| 项 | 内容 |
|---|---|
| 现象 | 第二轮反馈第 2 条：一份文件名是 `KB-074_…`、YAML 头写着 `doc_id: KB-047` 的通知，检索返回 `KB-047`。 |
| 构造用例 | 在临时知识库里放两份文件：`KB-074_供货调整通知.md`（头里写 `doc_id: KB-047`）与真实的 `KB-047_旧通知.md`。修复前 `load_document` 把前者的 doc_id 读成 KB-047，于是被当成“doc_id 重复”跳过一份；检索命中的结果 `doc_id` 也是 `KB-047`。 |
| 假设 | ① 契约为准的应该是文件名编号；② 代码优先读了 front matter；③ 重复 doc_id 处理又把两份并成一份。 |
| 验证 | 契约开头写明“`doc_id` 指知识库文件名开头的编号，与文件格式无关”；`loader.py` 的取值顺序是 `meta.get("doc_id") or 文件名`，顺序反了。 |
| 根因 | `starter/kbqa/loader.py::load_document`（修复前）：优先 YAML 头。 |
| 修复 | commit `7f0f652`：文件名能匹配 `^KB-\d+` 就一律以文件名为准，只有文件名没有编号时才退回文件头。 |
| 回归测试 | `tests/test_loader_index.py::test_doc_id_comes_from_filename_not_front_matter`（修复前返回 `['KB-047']`）。构造数据起服务后，`/api/retrieve` 返回 `doc_id: KB-074`。 |

## 12. 问“当时的规定”时按今天过滤版本

| 项 | 内容 |
|---|---|
| 现象 | 第二轮反馈第 3 条：问“2026 年 5 月……退款期限”时 top-5 里没有 KB-012；“2026 年 6 月……充 500 送多少”没有 KB-010；如果 KB-013 已经被新版取代，“今年 7 月……退款”拿不到 KB-013。 |
| 构造用例 | `tests/test_versioning.py` 里造了一组最小知识库：退款 v1（2025-10-01 生效，被 2026-06-15 的 v2 取代）、退款 v2、会员储值 v1（2026-01-01，被 2026-07-01 的 v2 取代）、会员储值 v2，再加 6 份无关通知当干扰项；另造“KB-013 被 2026-08-01 的 v3 取代”的版本，验证问 7 月能取回 KB-013。 |
| 假设 | ① `wants_historical` 没认出“2026 年 5 月的时候”；② `parse_time` 没被 `/api/retrieve` 用上；③ 过滤只看“今天”，已废止文档被永久排除。 |
| 验证 | 在真实知识库上强制按今天检索（相当于修复前的路径）：<br>5 月问题返回 `['KB-013','KB-001','KB-029','KB-060','KB-050']`，KB-012 根本不在候选里；<br>6 月问题返回 `['KB-050','KB-029','KB-052','KB-011','KB-027']`，KB-010 不在候选里；<br>“今年 7 月”在构造的“v2 已被 8 月新版取代”数据里返回 `['KB-014','KB-901',…]`，拿到的是 7 月还不存在的新版。 |
| 根因 | `starter/kbqa/retriever.py::search`（修复前）：`/api/retrieve` 不经过规划器，`as_of` 永远是系统的今天；`_eligible` 只按这个时点判“已废止/尚未生效”。KB-012、KB-010 在“今天”都已废止，被直接排除。 |
| 修复 | commit `bab99c8`：`search` 在调用方没给 `as_of` 时用 `parse_time(query, today)` 解析问句里的时间，过去区间按“区间内是否曾经生效”过滤（区间开始前已废止的排除、区间结束后才生效的排除，横跨区间的新旧两版都保留）；问未来的时间仍按今天判断。同一 commit 还修了元数据过滤后条数不足 `top_k` 的问题：用被过滤片段垫满并标 `padded`，问答链路不使用。 |
| 回归测试 | `tests/test_versioning.py` 的 4 条：`test_may_refund_policy_is_v1`、`test_june_membership_policy_is_v1`、`test_superseded_version_still_found_for_its_own_period`、`test_top_k_counts_filtered_chunks`，修复前全部红（例如第三条实际返回 `['KB-014','KB-901','KB-902','KB-903','KB-904']`）。真实知识库上三条例子现在分别是：KB-012 第 1、KB-010 第 4、KB-013 第 2。 |
| 顺带发现 | 构造小知识库时暴露了“元数据过滤后只返回 1 条（top_k=2）”，契约 §4 只按索引片段总数允许少给，因此一并修了。 |

---

## 修复顺序与分数

| 阶段 | 分数 | 备注 |
|---|---|---|
| 修复前 | 7 / 22 | 只有 M04、M05、R06、R07、R09、R12、R14 通过 |
| 修清洗 + 指标 + 加载 + 索引 + 健康检查 | 16 / 22 | 指标、健康检查全绿；检索仍靠凑数蒙对 |
| 修分词 | 21 / 22 | 只剩 R04 |
| 修别名 | 22 / 22 | `reports/final-round1/report.md` |
| 第二轮（0 元明细 / doc_id / 历史版本 / 垫满 top_k） | 22 / 22 | 公开题库不变；三类问题先用构造用例变红再修绿，见第 10–12 节 |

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
5. **第二轮收到“0 元明细”反馈时，AI 的第一反应是“当前数据里没有 0 元行，
   不用改”**。这正是第一轮留下的盲区：拿手里这份数据当全集。后来按反馈
   自己构造了 5 行数据（含 `0.00`/`¥0.00`/`0`）才复现出来。同理，AI 起初
   认为“时间过滤只看今天没问题”，直到用“2026 年 5 月”构造用例，发现
   KB-012 根本不在候选里。

每一条 AI 的判断都用可复现的实验核对过：改之前先让测试变红（贴了失败信息），
改之后跑全套 37 个测试 + 公开评测，分数前进一格才提交。
