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

## 夜班热线两路转写试线

班长在二十张已核地址的门牌解释留单上连试甲、乙两路转写：每路独立判定相符 /
指错地址 / 需回拨，按「错址≤1 户、回拨≤2 通」闸门定班；第 11 场注入晚到的
地址更正（到达场照开场门牌判，下一场起两路认更正地址），并演练定班回执中断后
凭场号查回与恢复补投；二十场性能按 90ms SLO 核验。

```sh
python3 -m trial run        # 二十场连试 + 更正/回执脚本 + 条款核验，产出 reports/trial_report.md
python3 -m trial query --changhao 1
python3 -m trial verify
python3 -m unittest         # 49 个测试（含 tests/test_trial.py）
```

开场结论：甲路 19 相符 / 1 错址（slip-t07 听成邻家 slip-t08）/ 0 回拨；乙路
18 相符 / 0 错址 / 2 回拨（slip-t11、slip-t14）。特单「鱼仔巷一万零三十二号」
（甲）与「鱼仔巷10032号」（乙）两路都认到鲤鱼巷 10032 号。两路均够格，定
**乙路**接晚班——零错址，省下巡街员纠正甲路那趟错址工，两张未听到号正好用满
晚班两通回拨。完整说明见 [docs/trial.md](docs/trial.md)。
