# Moneki.ai 实操任务：经营看板 + 问答服务

一家 5 门店连锁餐饮品牌的内部服务：一条线查 POS 销售数据，一条线查公司知识库。
本仓库是在前同事留下的 `starter/` 上修好的版本，第一轮公开评测 **22 / 22（100%）**；
第二轮按反馈补了 0 元明细、文件头 doc_id、历史版本检索三类问题，公开评测仍是 22 / 22。

- 调试过程与根因分析见 [DEBUG_LOG.md](DEBUG_LOG.md)（第二轮问题记在第 10–12 节）
- 学习记录见 [LEARNING.md](LEARNING.md)
- 评测报告在 [reports/](reports/)：`baseline/` 是修复前（7 / 22），`final-round1/` 是第一轮修复后，
  `round2/` 是第二轮改动后的回归

## 目录

| 目录 | 内容 |
|---|---|
| `data/` | POS 导出的 SQLite 库与三张 CSV（**不要改**） |
| `knowledge_base/` | 公司文档，`.md` / `.txt` / `.html`（**不要改**） |
| `starter/` | 服务代码，Python 3.12 + FastAPI |
| `eval/` | 公开题库与评测脚本（**不要改**） |
| `docs/API_CONTRACT.md` | 接口契约 |

## 快速开始

需要 Python 3.12。在仓库根目录：

```bash
cd starter

# 1. 建环境（有 uv 用 uv，没有就用 python 自带的 venv）
make setup
#   没有 make 的机器（例如 Windows）：
#   uv venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
#   Windows 的解释器在 .venv\Scripts\python.exe

# 2. 重建清洗表与检索索引（换数据/知识库后必须执行这一步）
make rebuild
#   等价命令：.venv/bin/python -m kbqa.rebuild

# 3. 起服务
make run
#   等价命令：.venv/bin/python -m uvicorn kbqa.server:app --host 127.0.0.1 --port 8000
```

`make setup` 会自动识别 Linux/macOS 的 `.venv/bin/python` 与 Windows 的
`.venv/Scripts/python.exe`。没有 `make` 时按上面注释里的等价命令执行即可。

服务起在 `http://127.0.0.1:8000`。换一套数据或知识库：

```bash
make rebuild DATA_DIR=/path/to/data KB_DIR=/path/to/knowledge_base
make run DATA_DIR=/path/to/data KB_DIR=/path/to/knowledge_base
```

评测（另开一个终端，在仓库根目录）：

```bash
python3 eval/run_eval.py --base-url http://127.0.0.1:8000 \
    --questions eval/public_questions.jsonl
```

## 接口（本次范围）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | `kb_docs` 是实际进索引的文档数，`valid_sales_rows` 是清洗后明细行数 |
| GET | `/api/metrics/summary` | 净营业额 / 退款金额 / 有效订单数 / 客单价 / 销量 |
| GET | `/api/metrics/daily` | 区间内每一天一条，空日补 0、`aov` 为 `null` |
| POST | `/api/retrieve` | 纯检索，恰好返回 `top_k` 条（索引片段不足时除外） |

系统“今天”固定为 2026-09-01（`kbqa/config.py`，可用 `TODAY` 环境变量覆盖）。

## 重建与产物

`make rebuild` 做两件事，产物都在 `starter/var/`（已 gitignore，不提交）：

1. 按 KB-001 清洗 `data/pos.db` → `var/clean.db`（含清洗台账）
2. 从 `knowledge_base/` 建 BM25 索引 → `var/index.json`

索引缓存键包含**每个知识库文件的相对路径与字节内容**，换了知识库自动失效重建；
`Service` 启动时也会校验缓存键。之前提交进仓库的 `starter/.cache/index.json`
已移除：它让“换了知识库仍命中旧索引”变成必然，而重建只要 0.2 秒。

## 主要改动

| 文件 | 改动 |
|---|---|
| `kbqa/cleaning.py` | 去重键从 `order_id` 改为七个规范化字段（保留合法多行订单）；0 元明细不算销售行/退款行 |
| `kbqa/tools.py` | 净营业额含退款、退款金额如实统计、订单数去重、销量扣退款、客单价按有效订单数 |
| `kbqa/loader.py` | 加载 `.txt` / `.html`；`doc_id` 以文件名编号为准，不采信文件头 |
| `kbqa/index.py` | 每篇文档的全部片段都进索引；缓存键跟随知识库内容 |
| `kbqa/tokenizer.py` | 中文按汉字二元组 + 单字分词，英文/数字按整词 |
| `kbqa/aliases.py` | 中文别名支持“只说一半”（三文鱼 → 三文鱼poke） |
| `kbqa/retriever.py` | 按问句里的时间判断“当时有效”的版本；过滤后不足 `top_k` 时垫满；空 text 兜底 |
| `kbqa/service.py` | `kb_docs` 改为实际索引文档数 |
| `tests/` | 新增清洗、指标、加载/索引、分词/检索、健康检查、版本检索回归测试；修正 conftest 的全局替换 |

## 测试

```bash
cd starter
make test        # 或 .venv/bin/python -m pytest tests -q
```

44 个测试，全部通过。测试不依赖仓库里的真实数据：知识库加载、检索、
清洗与指标、版本生效区间都用临时目录里的合成数据验证，换一套数据照样能跑。

## 假设与决定

- **“今天”**：契约要求固定 2026-09-01，保留 `TODAY` 环境变量只为测试留口子。
- **重复行**：严格按 KB-001 §3.6，七个字段完全一致才去重；同一 `order_id`
  的不同商品行是合法多行订单，全部保留，订单数仍只算 1 单。
- **退款行**：按退款行自己的日期与门店归属，不回溯原单。
- **检索条数**：先按分数取、再补齐；补上的片段 `score` 为 0，问答链路不会拿它作答。
- **索引缓存**：放在 `var/`。不提交生成物，评审换数据后必然重建。
- **知识库里的估算数字**（周报、纪要）只作为背景，不作为答案来源。
