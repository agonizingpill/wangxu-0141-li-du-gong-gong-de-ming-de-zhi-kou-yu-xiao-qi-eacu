# 业务操作路径

北埠公共事务窗口把热线中的口语街巷和手写门牌翻成统一地址，用于执勤人员给出到达说明。窗口审订员负责复核同名和失效词条。

| 接续来源 | 操作 | 可核验结果 |
|---|---|---|
| 上游登记 | `district` | `{"display": "北埠 · 310201", "hamlet_ok": 1}` |
| districts | `road-range` | `{"numbering": "2–62 偶数", "door_count": 31}` |
| roads | `spoken-alias` | `{"key": "鱼仔巷", "review_state": "approved"}` |
| aliases | `address-edition` | `{"effective_on": "2026-12-10", "approved_terms": 1}` |
| editions、roads | `address-slip` | `{"delivery_form": "北埠 鲤鱼巷32号", "usage": "public"}` |

先执行 `python3 -m app demo`。示例会在临时数据库内重放当前结果、传入脏输入、撤回源记录、重新读取下游结果。`fixtures/desk.json` 可作为真实输入格式示例。
