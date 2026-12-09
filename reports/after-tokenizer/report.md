# 评测报告

- 服务地址：`http://127.0.0.1:8000`
- 题库：`C:\Users\30540\Desktop\1\moneki-takehome\eval\public_questions.jsonl`
- 生成时间：2026-12-09 17:36:38
- 知识库：载入 35 份文档（用于 quote 逐字校验）

## 总分

**21.00 / 22.00（95.5%）**，21 题全绿 / 共 22 题。

每题耗时：中位数 0.01 秒，最大 0.03 秒，合计 0.3 秒。

## 分类别

| 类别 | 得分 | 满分 | 比例 | 全绿题数 |
|---|---|---|---|---|
| 指标接口（`metrics`） | 6.00 | 6.00 | 100.0% | 6 / 6 |
| 检索质量（`retrieval`） | 14.00 | 15.00 | 93.3% | 14 / 15 |
| 健康检查（`health`） | 1.00 | 1.00 | 100.0% | 1 / 1 |

## `/api/health` 快照

```json
{
  "status": "ok",
  "llm_mode": "mock",
  "kb_docs": 35,
  "kb_chunks": 186,
  "valid_sales_rows": 18168,
  "today": "2026-09-01",
  "data_period": {
    "start": "2026-05-01",
    "end": "2026-08-31"
  },
  "cleaning_report": {
    "raw_rows": 18506,
    "removed": {
      "1_unparseable_date": 8,
      "2_empty_amount": 150,
      "3_qty_le_zero": 30,
      "4_store_not_in_stores": 10,
      "5_product_not_in_products": 40,
      "6_duplicate_row": 100,
      "note_unparseable_amount": 0
    },
    "kept_rows": 18168,
    "kept_sales_rows": 18086,
    "kept_refund_rows": 82
  },
  "index_key": "27f01a0e6e4c",
  "kb_warnings": [
    "跳过没有 KB 编号的文件：README.md"
  ]
}
```

## 没通过的题（1 道）

### R04（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：三文鱼那次断供供应商赔了多少钱
  - 回答：["KB-021", "KB-029", "KB-041", "KB-027", "KB-015"]
  - ❌ `gold_all`：top-5 里缺少 KB-022
    - 期望：["KB-022"]
    - 实际：["KB-021", "KB-029", "KB-041", "KB-027", "KB-015"]

## 全部题目

| 题号 | 类别 | 得分 | 满分 | 耗时（秒） |
|---|---|---|---|---|
| M01 | metrics | 1.00 | 1.00 | 0.03 |
| M02 | metrics | 1.00 | 1.00 | 0.00 |
| M03 | metrics | 1.00 | 1.00 | 0.01 |
| M04 | metrics | 1.00 | 1.00 | 0.02 |
| M05 | metrics | 1.00 | 1.00 | 0.02 |
| M06 | metrics | 1.00 | 1.00 | 0.01 |
| R01 | retrieval | 1.00 | 1.00 | 0.00 |
| R02 | retrieval | 1.00 | 1.00 | 0.02 |
| R03 | retrieval | 1.00 | 1.00 | 0.02 |
| R04 | retrieval | 0.00 | 1.00 | 0.01 |
| R05 | retrieval | 1.00 | 1.00 | 0.02 |
| R06 | retrieval | 1.00 | 1.00 | 0.01 |
| R07 | retrieval | 1.00 | 1.00 | 0.02 |
| R08 | retrieval | 1.00 | 1.00 | 0.02 |
| R09 | retrieval | 1.00 | 1.00 | 0.01 |
| R10 | retrieval | 1.00 | 1.00 | 0.02 |
| R11 | retrieval | 1.00 | 1.00 | 0.02 |
| R12 | retrieval | 1.00 | 1.00 | 0.00 |
| R13 | retrieval | 1.00 | 1.00 | 0.00 |
| R14 | retrieval | 1.00 | 1.00 | 0.01 |
| R15 | retrieval | 1.00 | 1.00 | 0.02 |
| N01 | health | 1.00 | 1.00 | 0.01 |
