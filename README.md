# 里读 · 公共地名地址口语消歧

北埠公共事务窗口把热线中的口语街巷和手写门牌翻成统一地址，用于执勤人员给出到达说明。窗口审订员负责复核同名和失效词条。

## 工作台命令

| 操作 | HTTP / CLI 命令 | 主输入 | 结果字段 |
|---|---|---|---|
| 公共地名区划 | `district` | ward, postcode, boundaries | display, hamlet_ok |
| 街巷与门牌区段 | `road-range` | official, first_no, last_no, parity | numbering, door_count |
| 方言地名词证 | `spoken-alias` | spoken, locale, reviewed, evidence | key, review_state |
| 市民词典发布 | `address-edition` | edition, effective, approver | effective_on, approved_terms |
| 门牌解释留单 | `address-slip` | house_no, incoming, purpose | delivery_form, usage |

首次启动需要 Python 3.11.2，无需安装依赖。数据库默认写到 `data/service.sqlite3`。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app commands --role operator
python3 -m app call inspect-address-slip --body '{"ref": "slip-32"}' 
python3 -m unittest
pytest -q
docker compose up -d --build --wait
```

HTTP 的 `POST /session` 接收 `role` 与 `password`，业务指令由 `POST /commands/<命令>` 执行。观测、操作、管理角色的本地开发密码依次为 `viewer-demo`、`operator-demo`、`admin-demo`。

每个业务命令都有 `inspect-`、`history-`、`withdraw-` 和 `list-` 对应入口。首次登记使用 0 版；更新携带 `expected_revision`。查询会逐层核对发布或撤回记录。只有管理角色可撤回记录，历史读取限于操作和管理角色。

运行说明见 [HTTP 命令](docs/http.md)、[持久化](docs/persistence.md)、[业务操作](docs/workflow.md)。采用 MIT 许可证。


## 在线接口

词典发布固定当时批准的地名词条。在线最长词项匹配后解释中文门牌数字，校验门牌区段和奇偶侧，再按行政区划消歧。同名时可追加 ward 参数。

```sh
python3 -m app call interpret-public-address --body '{"utterance": "请问鱼仔巷三十二号", "as_of": "2026-12-10"}'
```

确认数据的在线传播时，查询 `inspect-address` 可读取持久化回执。
