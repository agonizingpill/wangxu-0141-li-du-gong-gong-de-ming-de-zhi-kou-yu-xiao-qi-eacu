"""Render the run report as a Chinese shift-leader board (Markdown)."""
from trial import cases, store


def _latency_cell(row):
    mark = "✅" if row["within_90ms"] else "❌"
    return f"{row['latency_ms']:.2f} {mark}"


def _score_table(report, route_code):
    route = report["opening_report"]["routes"][route_code]
    lines = [
        f"| {route['label']} | {route['matched_count']}/20 | "
        f"{route['wrong_count']} | {route['callback_count']} |",
        "|---|---|---|---|",
    ]
    return "\n".join(lines), route


def render_markdown(report):
    slo = report["slo"]
    opening = report["opening_report"]
    decision = opening["decision"]
    lines = []
    lines.append("# 夜班热线 · 两路电话转写试线看板")
    lines.append("")
    lines.append(f"- 夜班日期：{report['night']}")
    lines.append(f"- 生成时间：{report['generated_at']}")
    lines.append(f"- 试线场次：{report['session_count']} 场（每场连跑二十张留单）")
    lines.append(f"- 数据库：`{report['database']}`")
    lines.append(f"- 总判定：{'✅ 全部条款核验通过' if report['ok'] else '❌ 存在未过条款，见文末核验'}")
    lines.append("")

    lines.append("## 一、开场试线（第 1 场）两路成绩")
    lines.append("")
    lines.append("| 线路 | 相符（问到原单那户） | 指错地址 | 需要回拨 |")
    lines.append("|---|---|---|---|")
    for code in ("A", "B"):
        route = opening["routes"][code]
        lines.append(
            f"| {'甲路' if code == 'A' else '乙路'} | {route['matched_count']} | "
            f"{route['wrong_count']} | {route['callback_count']} |"
        )
    lines.append("")
    lines.append("**特单 slip-t03（鲤鱼巷10032号）**：甲原话「鱼仔巷一万零三十二号」、"
                 "乙原话「鱼仔巷10032号」，两路均判到 `北埠 鲤鱼巷10032号`，未再被指到 32 号。")
    lines.append("")

    a_wrong = opening["routes"]["A"]["wrong"]
    b_cb = opening["routes"]["B"]["callbacks"]
    lines.append("### 甲路错址（分开记）")
    lines.append("")
    if a_wrong:
        lines.append("| 单子 | 甲听到的原话 | 判到 | 目标原单 |")
        lines.append("|---|---|---|---|")
        for w in a_wrong:
            lines.append(f"| {w['order_ref']}（{w['order_address']}） | {w['transcript']} | "
                         f"{w['resolved_address']} | {w['resolved_ref']}（邻家） |")
    else:
        lines.append("无。")
    lines.append("")
    lines.append("### 乙路需回拨（分开记）")
    lines.append("")
    if b_cb:
        lines.append("| 回拨通次 | 单子 | 原核地址 | 乙的原话 |")
        lines.append("|---|---|---|---|")
        for index, c in enumerate(b_cb, start=1):
            lines.append(f"| 第 {index} 通 | {c['order_ref']} | {c['order_address']} | {c['transcript']} |")
    else:
        lines.append("无。")
    lines.append("")

    lines.append("## 二、上岗闸门与当班安排")
    lines.append("")
    lines.append("闸门：错址 **超过 1 户** 或 回拨 **超过 2 通** 的线路不上班（等于上限仍算够格）。")
    lines.append("")
    lines.append("| 线路 | 相符 | 错址 | 回拨 | 错址闸门 | 回拨闸门 | 资格 | 上岗后要动的工 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for row in decision["comparison"]:
        lines.append(
            f"| {'甲路' if row['route'] == 'A' else '乙路'} | {row['matched']} | "
            f"{row['wrong_address']} | {row['callbacks']} | {row['wrong_gate']} | "
            f"{row['callback_gate']} | {'够格' if row['eligible'] else '超限'} | "
            f"{'；'.join(row['required_work'])} |"
        )
    lines.append("")
    if decision["mode"] == "route":
        lines.append(f"**定班：{decision['label']} 接晚班。**")
        lines.append("")
        lines.append(decision["selected_reason"])
        lines.append("")
        if decision["saved_work"]:
            lines.append("**选它省下的工：**")
            for item in decision["saved_work"]:
                lines.append(f"- {item['text']}")
        lines.append("")
        if decision["night_arrangement"]:
            lines.append("**晚班配套回拨安排（两通额度用满但不超限）：**")
            for item in decision["night_arrangement"]:
                lines.append(f"- {item['action']}")
        if decision["patrol_plan"]:
            lines.append("")
            lines.append("**巡街员纠正安排：**")
            for item in decision["patrol_plan"]:
                lines.append(f"- {item['action']}")
    else:
        lines.append(f"**定班：{decision['label']}。** {decision['selected_reason']}")
    lines.append("")

    lines.append("## 三、二十场性能（90 毫秒 SLO）")
    lines.append("")
    lines.append(f"- 阈值 90ms；达标 **{slo['within_threshold']}/{slo['session_count']}**"
                 f"（要求至少 {slo['required_within']} 场）；"
                 f"min/median/max = {slo['min_ms']}/{slo['median_ms']}/{slo['max_ms']} ms")
    lines.append("")
    lines.append("| 场号 | 场号引用 | 开场版本 | 耗时(ms) | ≤90ms | 当班 | 更正 |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in report["sessions"]:
        lines.append(
            f"| {row['changhao']} | {row['session_ref']} | v{row['book_version']} | "
            f"{_latency_cell(row)} | {'是' if row['within_90ms'] else '否'} | "
            f"{row['assignment_label']} | {'是' if row['correction'] else '—'} |"
        )
    lines.append("")

    lines.append("## 四、途中地址更正的快照时序（slip-t17）")
    lines.append("")
    lines.append("| 场次 | 快照版本 | 甲路判到 | 乙路判到 |")
    lines.append("|---|---|---|---|")
    for ch in (1, 10, 11, 12, 20):
        session = next(s for s in report["sessions"] if s["changhao"] == ch)
        rep = store.get_report(report["database"], changhao=ch)
        a17 = next(i for i in rep["items"] if i["order_ref"] == "slip-t17" and i["route"] == "A")
        b17 = next(i for i in rep["items"] if i["order_ref"] == "slip-t17" and i["route"] == "B")
        lines.append(f"| 第 {ch} 场 | v{session['book_version']} | {a17['resolved_address']} | {b17['resolved_address']} |")
    lines.append("")
    lines.append(
        f"更正记录在第 11 场开场快照之后送达：第 11 场仍判 `{cases.ADDRESS_CORRECTION['old']['address']}`；"
        f"第 12 场起两路都认更正后的 `{cases.ADDRESS_CORRECTION['new']['address']}`。"
    )
    lines.append("")

    lines.append("## 五、定班回执中断与恢复")
    lines.append("")
    rs = report["receipt_simulation"]
    lines.append(f"- 第 {rs['outage_after_changhao']} 场后回执通道中断；"
                 f"第 11–20 场回执首次投递记为 failed；恢复后补投 {rs['recovered_receipts']} 张。")
    lines.append(f"- 最终回执状态：{rs['status_counts']}")
    lines.append("- 每场成绩在回执之前已随场报告落库；中断期间仍可凭场号查回。")
    lines.append("")

    lines.append("## 六、班长查回命令")
    lines.append("")
    lines.append("```sh")
    lines.append("python3 -m trial query --changhao 1      # 开场场：两路错单/回拨/定班")
    lines.append("python3 -m trial query --changhao 11     # 更正到达场：旧门牌快照")
    lines.append("python3 -m trial query --changhao 12     # 下一场：更正后地址")
    lines.append("python3 -m trial receipts                # 定班回执 outbox")
    lines.append("python3 -m trial recover                 # 回执通道恢复后补投")
    lines.append("python3 -m trial verify                  # 重跑全部条款核验")
    lines.append("```")
    lines.append("")

    lines.append("## 七、条款核验")
    lines.append("")
    lines.append("| 条款 | 结果 | 明细 |")
    lines.append("|---|---|---|")
    for check in report["checks"]:
        lines.append(f"| {check['name']} | {'✅ 通过' if check['passed'] else '❌ 失败'} | {check['detail']} |")
    lines.append("")
    return "\n".join(lines)
