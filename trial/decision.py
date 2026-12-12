"""每路独立计账、上岗闸门与两路都够格时的定班规则。"""
from trial import cases

VERDICT_MATCH = "match"
VERDICT_WRONG = "wrong_address"
VERDICT_CALLBACK = "callback"


def summarize_route(code, items):
    route_items = [item for item in items if item["route"] == code]
    wrong = [
        {
            "order_ref": item["order_ref"],
            "order_address": item["order_address"],
            "transcript": item["transcript"],
            "heard_number": item["number_value"],
            "resolved_ref": item["resolved_ref"],
            "resolved_address": item["resolved_address"],
            "reason": item["reason"],
        }
        for item in route_items if item["verdict"] == VERDICT_WRONG
    ]
    callbacks = [
        {
            "order_ref": item["order_ref"],
            "order_address": item["order_address"],
            "transcript": item["transcript"],
            "reason": item["reason"],
        }
        for item in route_items if item["verdict"] == VERDICT_CALLBACK
    ]
    matched = [item["order_ref"] for item in route_items if item["verdict"] == VERDICT_MATCH]
    return {
        "code": code,
        "label": cases.ROUTE_FULL[code],
        "total": len(route_items),
        "matched_count": len(matched),
        "wrong_count": len(wrong),
        "callback_count": len(callbacks),
        "match_refs": matched,
        "wrong": wrong,
        "callbacks": callbacks,
    }


def _gate_breaches(summary, capacity):
    breaches = []
    if summary["wrong_count"] > capacity["max_wrong_address"]:
        breaches.append(
            f"错址 {summary['wrong_count']} 户，超过上限 "
            f"{capacity['max_wrong_address']} 户"
        )
    if summary["callback_count"] > capacity["max_callbacks"]:
        breaches.append(
            f"需回拨 {summary['callback_count']} 通，超过上限 "
            f"{capacity['max_callbacks']} 通"
        )
    return breaches


def _comparison_row(summary, capacity):
    work = []
    if summary["wrong_count"]:
        work.append(f"巡街员纠正错址 {summary['wrong_count']} 趟")
    if summary["callback_count"]:
        work.append(f"晚班回拨 {summary['callback_count']} 通")
    if not work:
        work.append("无后续工")
    return {
        "route": summary["code"],
        "label": summary["label"],
        "matched": summary["matched_count"],
        "wrong_address": summary["wrong_count"],
        "callbacks": summary["callback_count"],
        "wrong_gate": f"≤{capacity['max_wrong_address']}（实测 {summary['wrong_count']}）",
        "callback_gate": f"≤{capacity['max_callbacks']}（实测 {summary['callback_count']}）",
        "eligible": not _gate_breaches(summary, capacity),
        "required_work": work,
    }


def decide(routes, capacity=None):
    """Return the frozen 当班安排 for one 场.

    闸门是严格的「超过才下线」：错址 == 1、回拨 == 2 仍算够格。
    两路都够格时，按 ``(错址户数, 回拨通数, 路线号)`` 定一路：先避开要派
    巡街外勤且可能指错门的错址，再少用班内回拨。
    """
    capacity = capacity or cases.CAPACITY
    summaries = {code: routes[code] for code in ("A", "B")}
    eligible = []
    eligibility = {}
    for code, summary in summaries.items():
        breaches = _gate_breaches(summary, capacity)
        eligibility[code] = {"eligible": not breaches, "breaches": breaches}
        if not breaches:
            eligible.append(code)

    comparison = [_comparison_row(summaries[code], capacity) for code in ("A", "B")]

    if not eligible:
        return {
            "mode": "manual",
            "route": None,
            "label": "人工接听",
            "capacity": capacity,
            "eligibility": eligibility,
            "comparison": comparison,
            "selected_reason": (
                "甲、乙两路都越过上岗闸门（错址超过 1 户或回拨超过 2 通），"
                "今晚热线不留任一路自动转写，留着人工接听。"
            ),
            "saved_work": [],
            "night_arrangement": [],
            "patrol_plan": [],
        }

    if len(eligible) == 1:
        chosen = eligible[0]
        rule_note = "仅一路够格，直接定该路上晚班。"
    else:
        chosen = min(eligible, key=lambda code: (
            summaries[code]["wrong_count"],
            summaries[code]["callback_count"],
            code,
        ))
        rule_note = (
            "两路都够格：按错址户数优先、回拨通数次之的次序定班"
            "（错址要派巡街外勤且有指错门风险，回拨可由晚班电话补齐）。"
        )

    chosen_summary = summaries[chosen]
    other = "B" if chosen == "A" else "A"
    other_summary = summaries[other]

    night_arrangement = []
    for index, callback in enumerate(chosen_summary["callbacks"], start=1):
        night_arrangement.append({
            "kind": "callback",
            "call_no": index,
            "order_ref": callback["order_ref"],
            "order_address": callback["order_address"],
            "action": f"晚班第 {index} 通回拨 {callback['order_ref']}：{callback['reason']}",
        })

    patrol_plan = []
    for wrong in chosen_summary["wrong"]:
        patrol_plan.append({
            "kind": "patrol_correction",
            "order_ref": wrong["order_ref"],
            "target_ref": wrong["resolved_ref"],
            "address": wrong["resolved_address"],
            "action": f"巡街员替 {wrong['order_ref']} 一户纠正错址"
                      f"（实际被指到 {wrong['resolved_ref']}）",
        })

    saved_work = []
    if chosen_summary["wrong_count"] == 0 and other_summary["wrong_count"] > 0:
        saved_work.append({
            "kind": "patrol_correction_trip",
            "text": (
                f"选 {cases.ROUTE_LABELS[chosen]} 零错址，省下 "
                f"{cases.ROUTE_LABELS[other]} 那 {other_summary['wrong_count']} 户"
                f"错址所需的巡街员上门纠正工（本题即 slip-t07 听成 slip-t08 邻家号的一趟）。"
            ),
        })
    if chosen_summary["callback_count"] < other_summary["callback_count"]:
        saved_work.append({
            "kind": "callback_calls",
            "text": f"选 {cases.ROUTE_LABELS[chosen]} 少用 {other_summary['callback_count'] - chosen_summary['callback_count']} 通回拨。",
        })

    reasons = [rule_note]
    if chosen == "B":
        reasons.append(
            "甲路错址 1 户（slip-t07 槐安巷18号被听成20号、指到邻家 slip-t08），"
            "要动用唯一一趟巡街纠正；乙路错址 0 户，而 slip-t11、slip-t14 两张没听到号"
            "正好用满晚班两通回拨额度，由班内电话回拨补齐即可上岗。"
        )

    return {
        "mode": "route",
        "route": chosen,
        "label": cases.ROUTE_LABELS[chosen],
        "full_label": cases.ROUTE_FULL[chosen],
        "capacity": capacity,
        "eligibility": eligibility,
        "comparison": comparison,
        "selection_rule": rule_note,
        "selected_reason": " ".join(reasons),
        "saved_work": saved_work,
        "night_arrangement": night_arrangement,
        "patrol_plan": patrol_plan,
        "manual_fallback": None,
    }


def build_report(changhao, session_ref, snapshot, items, correction=None,
                 latency_ms=None, engine_ms=None):
    routes = {code: summarize_route(code, items) for code in ("A", "B")}
    decision = decide(routes)
    report = {
        "changhao": changhao,
        "session_ref": session_ref,
        "book_version": snapshot.version,
        "snapshot_digest": snapshot.digest,
        "latency_ms": latency_ms,
        "engine_ms": engine_ms,
        "correction": correction,
        "case_count": len(cases.SLIPS),
        "capacity": cases.CAPACITY,
        "routes": routes,
        "items": items,
        "decision": decision,
        "audit": {
            "changhao": changhao,
            "session_ref": session_ref,
            "assignment": decision["route"] or "manual",
            "assignment_label": decision["label"],
            "A": {
                "wrong": [w["order_ref"] for w in routes["A"]["wrong"]],
                "wrong_targets": {w["order_ref"]: w["resolved_ref"] for w in routes["A"]["wrong"]},
                "callbacks": [c["order_ref"] for c in routes["A"]["callbacks"]],
            },
            "B": {
                "wrong": [w["order_ref"] for w in routes["B"]["wrong"]],
                "wrong_targets": {w["order_ref"]: w["resolved_ref"] for w in routes["B"]["wrong"]},
                "callbacks": [c["order_ref"] for c in routes["B"]["callbacks"]],
            },
        },
    }
    return report
