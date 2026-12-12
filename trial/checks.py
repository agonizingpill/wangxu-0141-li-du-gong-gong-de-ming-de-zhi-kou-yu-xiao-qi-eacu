"""Contract checks for every clause of the night-trial brief.

Each check is deterministic and reads only the durable trial store (plus pure
policy/numeral functions), so ``python3 -m trial verify`` can re-check a run
after the process and the receipt channel have been restarted.
"""
from domain import civic_address
from trial import cases, store
from trial.decision import decide


class CheckBook:
    def __init__(self):
        self.checks = []

    def add(self, name, passed, detail):
        self.checks.append({"name": name, "passed": bool(passed), "detail": detail})
        return bool(passed)


def _synthetic_summary(code, wrong, callbacks):
    return {
        "code": code, "label": code, "total": 20,
        "matched_count": 20 - wrong - callbacks,
        "wrong_count": wrong, "callback_count": callbacks,
        "match_refs": [], "wrong": [], "callbacks": [],
    }


def policy_checks(book):
    capacity = cases.CAPACITY
    both_over = decide({
        "A": _synthetic_summary("A", wrong=2, callbacks=0),
        "B": _synthetic_summary("B", wrong=0, callbacks=3),
    }, capacity)
    book.add(
        "两路都超限（错址>1 或回拨>2）时留人工接听",
        both_over["mode"] == "manual" and both_over["route"] is None,
        f"mode={both_over['mode']}，reason={both_over['selected_reason'][:48]}…",
    )

    boundary = decide({
        "A": _synthetic_summary("A", wrong=1, callbacks=2),
        "B": _synthetic_summary("B", wrong=0, callbacks=2),
    }, capacity)
    book.add(
        "闸门按『超过才下线』：错址1/回拨2仍够格，且两路够格时定零错址的乙路",
        boundary["mode"] == "route" and boundary["route"] == "B",
        f"chosen={boundary.get('route')}，eligibility={boundary['eligibility']}",
    )

    only_a = decide({
        "A": _synthetic_summary("A", wrong=1, callbacks=0),
        "B": _synthetic_summary("B", wrong=2, callbacks=0),
    }, capacity)
    book.add(
        "仅一路够格时定下该路给晚班",
        only_a["mode"] == "route" and only_a["route"] == "A",
        f"chosen={only_a.get('route')}，B breaches={only_a['eligibility']['B']['breaches']}",
    )

    numeral_ok = (
        civic_address.chinese_number("一万零三十二") == 10032
        and civic_address.chinese_number("一千零八十八") == 1088
        and civic_address.chinese_number("零三十二") == 32
    )
    book.add(
        "中文万级门牌正确归一（一万零三十二=10032，不再截成32）",
        numeral_ok,
        "chinese_number('一万零三十二')=10032",
    )


def _item(report, order_ref, route):
    return next(i for i in report["items"]
                if i["order_ref"] == order_ref and i["route"] == route)


def run_checks(db_path, *, expect_recovery=True, run_report=None):
    book = CheckBook()

    sessions = store.list_sessions(db_path)
    book.add(
        "拿二十张单子连试二十场，场号 1..20 齐备且场号唯一",
        len(sessions) == 20 and [s["changhao"] for s in sessions] == list(range(1, 21))
        and len({s["session_ref"] for s in sessions}) == 20,
        f"persisted_sessions={len(sessions)}",
    )

    latencies = [s["latency_ms"] for s in sessions if s["latency_ms"] is not None]
    within = [value for value in latencies if value <= 90]
    latency_detail = "ms=" + ",".join(f"{v:.2f}" for v in latencies)
    book.add(
        "从开试到看到两路成绩和当班安排，至少十九场在 90 毫秒内办完",
        len(latencies) == 20 and len(within) >= 19,
        f"{len(within)}/20 within 90ms；{latency_detail}",
    )

    first = store.get_report(db_path, changhao=1)
    special_a = _item(first, "slip-t03", "A")
    special_b = _item(first, "slip-t03", "B")
    special_ok = all(
        item["verdict"] == "match"
        and item["number_value"] == 10032
        and item["resolved_address"] == "北埠 鲤鱼巷10032号"
        for item in (special_a, special_b)
    )
    book.add(
        "特单 slip-t03：甲『一万零三十二号』、乙『10032号』两路都认到 10032",
        special_ok,
        f"A→{special_a['number_value']} {special_a['resolved_address']}；"
        f"B→{special_b['number_value']} {special_b['resolved_address']}",
    )

    audit_a = first["audit"]["A"]
    book.add(
        "开场甲路：仅 slip-t07 一张错址且指到邻家 slip-t08，无回拨，相符19张",
        audit_a["wrong"] == ["slip-t07"]
        and audit_a["wrong_targets"] == {"slip-t07": "slip-t08"}
        and audit_a["callbacks"] == []
        and first["routes"]["A"]["matched_count"] == 19
        and first["routes"]["A"]["wrong_count"] == 1
        and first["routes"]["A"]["callback_count"] == 0,
        f"A wrong={audit_a['wrong']} targets={audit_a['wrong_targets']} callbacks={audit_a['callbacks']}",
    )

    audit_b = first["audit"]["B"]
    book.add(
        "开场乙路：slip-t11、slip-t14 两张没听到号需回拨，无错址，相符18张",
        audit_b["callbacks"] == ["slip-t11", "slip-t14"]
        and audit_b["wrong"] == []
        and first["routes"]["B"]["matched_count"] == 18
        and first["routes"]["B"]["wrong_count"] == 0
        and first["routes"]["B"]["callback_count"] == 2,
        f"B callbacks={audit_b['callbacks']} wrong={audit_b['wrong']}",
    )

    decision = first["decision"]
    saved_text = " ".join(w.get("text", "") for w in decision.get("saved_work", []))
    book.add(
        "两路都够格（甲错址1≤1/回拨0≤2；乙错址0≤1/回拨2≤2）并定下乙路给晚班",
        decision["mode"] == "route" and decision["route"] == "B"
        and decision["eligibility"]["A"]["eligible"]
        and decision["eligibility"]["B"]["eligible"]
        and len(decision["night_arrangement"]) == 2,
        f"chosen={decision.get('route')}；安排={[a['order_ref'] for a in decision['night_arrangement']]}",
    )
    book.add(
        "定班理由说清选乙省了巡街员纠正错址的一趟工",
        "巡街" in saved_text and "slip-t07" in saved_text,
        saved_text or decision.get("selected_reason", ""),
    )

    # 途中更正的快照隔离与下一场传播。
    reports = {ch: store.get_report(db_path, changhao=ch) for ch in range(1, 21)}
    old_addr = cases.ADDRESS_CORRECTION["old"]["address"]
    new_addr = cases.ADDRESS_CORRECTION["new"]["address"]

    def t17(ch, route):
        return _item(reports[ch], "slip-t17", route)

    early_ok = all(
        reports[ch]["book_version"] == 1
        and t17(ch, "A")["resolved_address"] == old_addr
        and t17(ch, "B")["resolved_address"] == old_addr
        and t17(ch, "A")["verdict"] == "match"
        and t17(ch, "B")["verdict"] == "match"
        for ch in range(1, 11)
    )
    book.add(
        "更正到达前的第1–10场一律照开试时 v1 门牌（清河巷1088）判",
        early_ok, f"场1 t17 A={t17(1,'A')['resolved_address']} B={t17(1,'B')['resolved_address']}",
    )

    arrival_session = reports[cases.CORRECTION_ARRIVAL_CHANGHAO]
    arrival_ok = (
        arrival_session["book_version"] == 1
        and arrival_session.get("correction") is not None
        and t17(11, "A")["resolved_address"] == old_addr
        and t17(11, "B")["resolved_address"] == old_addr
    )
    book.add(
        "更正记录晚到的第11场当场仍照开试时门牌判（快照 v1，未被同场提交污染）",
        arrival_ok,
        f"book_version={arrival_session['book_version']}，"
        f"t17 A={t17(11,'A')['resolved_address']} B={t17(11,'B')['resolved_address']}",
    )

    next_ok = all(
        reports[ch]["book_version"] == 2
        and t17(ch, "A")["resolved_address"] == new_addr
        and t17(ch, "B")["resolved_address"] == new_addr
        and t17(ch, "A")["verdict"] == "match"
        and t17(ch, "B")["verdict"] == "match"
        for ch in range(12, 21)
    )
    book.add(
        "第12场起两路在下一场都认更正后的地址（清禾巷1088）",
        next_ok,
        f"场12 t17 A={t17(12,'A')['resolved_address']} B={t17(12,'B')['resolved_address']}；"
        f"场20 A={t17(20,'A')['resolved_address']}",
    )

    events = store.event_log(db_path)
    corrections = [e for e in events if e["kind"] == "address_correction"]
    book.add(
        "更正记录在事件链留痕并定位到第11场",
        len(corrections) == 1 and corrections[0]["changhao"] == 11
        and corrections[0]["payload"]["new"]["address"] == new_addr,
        f"correction_events={[(e['seq'], e['changhao']) for e in corrections]}",
    )

    # 更正只改 t17 的门牌称谓，不污染任何场次的路线计账与定班。
    stable_ok = True
    unstable = []
    for ch, rep in reports.items():
        audit = rep["audit"]
        if not (
            audit["A"]["wrong"] == ["slip-t07"]
            and audit["A"]["wrong_targets"] == {"slip-t07": "slip-t08"}
            and audit["A"]["callbacks"] == []
            and audit["B"]["wrong"] == []
            and audit["B"]["callbacks"] == ["slip-t11", "slip-t14"]
            and audit["assignment"] == "B"
        ):
            stable_ok = False
            unstable.append(ch)
    book.add(
        "二十场每一场的两路错单/回拨清单与定班（乙路）保持一致，更正不改路线成绩",
        stable_ok, f"偏离场次={unstable or '无'}",
    )

    # 审计：重开连接凭场号查回两路错单/回拨与当晚接听安排。
    audit_ok = True
    audit_detail = []
    for ch in (1, 11, 12, 20):
        reopened = store.get_report(db_path, changhao=ch)
        audit = reopened["audit"]
        audit_ok = audit_ok and audit["assignment"] in ("A", "B", "manual") \
            and set(audit["A"]) == {"wrong", "wrong_targets", "callbacks"} \
            and set(audit["B"]) == {"wrong", "wrong_targets", "callbacks"}
        audit_detail.append(f"场{ch}→{audit['assignment_label']}")
    book.add(
        "定班回执中断再恢复后，班长凭场号可查回两路各错哪张、哪张回拨、交给谁接听",
        audit_ok, "；".join(audit_detail),
    )

    receipts = store.list_receipts(db_path)
    kinds = {e["kind"] for e in events}
    if expect_recovery:
        receipt_ok = (
            len(receipts) == 20
            and all(r["status"] == "delivered" for r in receipts)
            and "receipt_outage" in kinds and "receipt_recovered" in kinds
            and any(r["attempts"] >= 2 for r in receipts)
        )
        status_counts = {}
        for receipt in receipts:
            status_counts[receipt["status"]] = status_counts.get(receipt["status"], 0) + 1
        book.add(
            "定班回执经历中断（第11–20场首次投递失败）后恢复补投，20张全部送达",
            receipt_ok, f"status={status_counts}；outage/recovered 事件均在链",
        )
    else:
        failed = [r["changhao"] for r in receipts if r["status"] == "failed"]
        book.add(
            "（--no-recover 演练）中断窗口内第11–20场回执保持 failed，成绩仍可查",
            failed == list(range(11, 21)) and all(
                store.get_report(db_path, changhao=ch)["audit"]["assignment"] == "B"
                for ch in range(11, 21)
            ),
            f"failed_changhao={failed}",
        )

    policy_checks(book)

    ok = all(item["passed"] for item in book.checks)
    return {"ok": ok, "checks": book.checks}
