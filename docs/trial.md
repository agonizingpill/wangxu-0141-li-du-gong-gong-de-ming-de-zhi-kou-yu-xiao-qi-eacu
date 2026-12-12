# 夜班热线两路转写试线

班长从门牌解释留单里挑出二十张已经核过地址的单子，每张录入甲、乙两路听下来的
原话，连试二十场。试线子系统在既有「里读」地址消歧与 SQLite 留单/回执体系上
实现，纯标准库，不引入新依赖。

## 一键演练（推荐）

```sh
python3 -m trial run
```

该命令会：

1. 在 `data/trial.sqlite3` 重建试验库（每次 `run` 确定性重放，场号固定 1..20），
   装入 desk 夹具、鲤鱼巷万号段等路段/别名、第 8 期词典和二十张留单 `slip-t01..t20`；
2. 连跑二十场，每场开场物化一份门牌快照（`book_version` + `snapshot_digest`），
   甲、乙各算各的，逐单判定 `match` / `wrong_address` / `callback`，落库场次报告与
   40 条逐单判词；
3. 第 11 场开场快照之后注入晚到的「原单地址更正记录」（`slip-t17`：
   沅溪巷1088 → 同音巷名订正为源溪巷1088）；
4. 第 10 场后模拟定班回执通道中断，第 11–20 场回执首次投递失败，演练末尾恢复并补投；
5. 测量每场「开试 → 两路成绩 + 当班安排」耗时，执行全部条款核验，写出
   `reports/trial_report.json` 与 `reports/trial_report.md`（班长看板）。

`run` 自带核验，任一硬条款不过则进程退出码为 1；正常输出一行 JSON 摘要（含 SLO 与
回执状态）。

## 题目数据的确定结论（第 1 场开场成绩）

| 线路 | 相符 | 指错地址 | 需要回拨 | 闸门（错址≤1、回拨≤2） |
|---|---|---|---|---|
| 甲路 A | 19 | 1（`slip-t07` 槐安巷18号听成20号，指到邻家 `slip-t08`） | 0 | 够格 |
| 乙路 B | 18 | 0 | 2（`slip-t11` 桐花巷12、`slip-t14` 板桥巷7 没听到号） | 够格（回拨 2 正好用满晚班两通额度） |

特单 `slip-t03`＝`北埠 鲤鱼巷10032号`：甲原话「鱼仔巷一万零三十二号」、
乙原话「鱼仔巷10032号」，两路都归一到 **10032**，不会再因中文数字「万」被正则
截断成「零三十二」而误指 32 号。根因修复在 `domain/civic_address.py`
（`chinese_number` 支持万/亿分组，门牌正则含 `万/亿`，新增 `extract_door_number`），
原有 39 个领域测试保持全绿。

**定班：乙路接晚班。** 两路都够格时按 `(错址户数, 回拨通数)` 定班：乙路零错址，
省下甲路那张错址所需的巡街员上门纠正一趟工；乙路两张未听到号由晚班两通回拨补齐
（报告 `decision.night_arrangement` 给出第 1/2 通对应单子）。若两路都越闸
（错址 >1 或回拨 >2），`decision.mode="manual"`，留着人工接听（有单测覆盖）。

## 更正的快照时序

- 第 1–10 场与第 11 场（更正到达场）使用开场快照 v1，`slip-t17` 判到
  `北埠 沅溪巷1088号`；第 11 场的更正提交发生在快照物化之后，不污染本场。
- 第 12–20 场使用 v2（新路段 `road-yuanxi-corrected`、别名 `a-yuanxi` 改挂、
  留单 `slip-t17` 第 2 修订），两路对该单都判到 `北埠 源溪巷1088号`。
- 更正只改这一户的门牌称谓，二十场的错单/回拨清单与定班始终一致（有校验）。

## 凭场号查回（回执中断/恢复后审计）

每场报告在回执之前已随事务落库，回执 outbox 与场次报告解耦：

```sh
python3 -m trial query --changhao 1      # 开场场：两路各错哪张、哪张回拨、交给谁
python3 -m trial query --changhao 11     # 更正到达场：旧门牌快照
python3 -m trial query --changhao 12     # 下一场：更正后地址
python3 -m trial receipts                # 回执状态（queued/failed/delivered）
python3 -m trial recover                 # 通道恢复：补投所有未送达回执并写事件链
python3 -m trial verify                   # 对持久化库重跑 18 项条款核验
```

中断演练（不自动恢复，便于在新进程里验证恢复）：

```sh
python3 -m trial run --database /tmp/rec.sqlite3 --report /tmp/rec.json --no-recover
python3 -m trial query --database /tmp/rec.sqlite3 --changhao 13   # 中断期间仍可查
python3 -m trial recover --database /tmp/rec.sqlite3               # 跨进程补投 10 张
python3 -m trial receipts --database /tmp/rec.sqlite3 --status failed
```

## 接入既有命令/HTTP 面

同样的能力注册为既有命令表操作（operator/admin）：

```sh
python3 -m app call trial-open  --role operator --body '{}'
python3 -m app call trial-query --role operator --body '{"changhao":1}'
```

HTTP：`POST /session` 取 token 后 `POST /commands/trial-open`、
`POST /commands/trial-query`（与其他命令一样受角色与 `Idempotency-Key` 约束）。
`trial-open` 在服务库上逐场追加，场号自增；脚本化二十场演练请用 `python3 -m trial run`。

## 代码与测试

| 文件 | 职责 |
|---|---|
| `trial/cases.py` | 二十张留单、两路原话、容量闸门、更正与回执脚本数据 |
| `trial/snapshot.py` | 开场门牌快照、中文数字/别名/区段解析、逐单判词 |
| `trial/decision.py` | 每路计账、闸门、两路够格定班与省工说明、人工兜底 |
| `trial/store.py` | 场次/判词/事件/回执的 SQLite 持久化与按场号查回 |
| `trial/runner.py` | 播种、单场执行、二十场连试、更正注入、回执中断脚本、SLO 计时 |
| `trial/checks.py` | 题目全部硬性条款的可执行核验（`trial verify`） |
| `trial/report.py` | `reports/trial_report.md` 班长看板 |
| `trial/__main__.py` | `run/query/receipts/recover/verify` CLI |
| `domain/migrations/060_trial_lines.sql` | 试线表结构 |
| `tests/test_trial.py` | 10 个测试（策略、全链路、SLO、更正、跨进程恢复、命令表/角色） |

运行 `python3 -m unittest` 或 `pytest -q`：全量 49 个测试通过。
