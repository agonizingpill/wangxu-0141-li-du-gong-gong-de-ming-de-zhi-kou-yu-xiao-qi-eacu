"""Run the twenty consecutive 试线 场 and script the late correction / receipt outage."""
import json
from pathlib import Path
import time

from domain import aliases, editions, readbacks, roads
from domain import seed as domain_seed
from domain import civic_address
from runtime import storage
from trial import cases, store
from trial.decision import build_report
from trial.snapshot import build_snapshot, evaluate_book

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "data" / "trial.sqlite3"
DEFAULT_REPORT = REPO_ROOT / "reports" / "trial_report.json"


def ensure_domain_book(conn):
    """Install the desk fixture plus the trial roads/aliases/edition/slips (idempotent)."""
    domain_seed.seed(conn)

    for road_body in cases.TRIAL_ROADS:
        if roads.current(conn, road_body["ref"]) is None:
            roads.apply(conn, road_body, "operator")

    for alias_body in cases.TRIAL_ALIASES:
        if aliases.current(conn, alias_body["ref"]) is None:
            aliases.apply(conn, alias_body, "operator")

    if editions.current(conn, cases.TRIAL_EDITION["ref"]) is None:
        civic_address.commit_edition(conn, cases.TRIAL_EDITION, "admin")

    for slip in cases.SLIPS:
        if readbacks.current(conn, slip["ref"]) is None:
            readbacks.apply(conn, {
                "ref": slip["ref"],
                "house_no": slip["house_no"],
                "incoming": slip["incoming"],
                "purpose": "问路",
                "editions": "release-north",
                "roads": slip["road_ref"],
            }, "operator")

    if store.get_meta(conn, "book_version") is None:
        store.set_meta(conn, "book_version", 1)


def prepare_database(db_path):
    """Create/reset the scenario store and install the twenty selected slips.

    The series is a deterministic replay with stable 场号 1..20, so a ``run``
    starts from a clean file (including WAL/SHM).  Durability across process
    restart is proved separately by the ``query``/``recover`` CLIs reopening
    the same file and by the recovery tests on temporary databases.
    """
    db_path = Path(db_path)
    for suffix in ("", "-wal", "-shm"):
        stale = Path(str(db_path) + suffix)
        if stale.exists():
            stale.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with storage.transaction(db_path) as conn:
        ensure_domain_book(conn)
        store.reset_trial_tables(conn)
        store.set_meta(conn, "book_version", 1)
        store.add_event(conn, "case_seeded", {
            "case_count": len(cases.SLIPS),
            "special_order": "slip-t03",
            "note": "班长从门牌解释留单中挑出二十张已核地址单子",
        })
    return db_path


def apply_address_correction(conn):
    """Deliver the late 原单地址更正记录 inside the arrival 场's open snapshot window."""
    corr = cases.ADDRESS_CORRECTION
    roads.apply(conn, corr["new_road"], "admin")
    aliases.apply(conn, corr["alias_relink"], "admin")
    readbacks.apply(conn, corr["slip_revision"], "admin")
    store.set_meta(conn, "book_version", 2)
    event = store.add_event(conn, corr["kind"], {
        "record_ref": corr["record_ref"],
        "order_ref": corr["order_ref"],
        "reason": corr["reason"],
        "old": corr["old"],
        "new": corr["new"],
        "arrival_changhao": cases.CORRECTION_ARRIVAL_CHANGHAO,
        "snapshot_rule": "到达场仍照开场快照(v1)判；下一场起用 v2 更正地址",
    }, changhao=cases.CORRECTION_ARRIVAL_CHANGHAO)
    return {
        "event_id": event["id"],
        "event_seq": event["seq"],
        "arrival_changhao": cases.CORRECTION_ARRIVAL_CHANGHAO,
        "order_ref": corr["order_ref"],
        "old_address": corr["old"]["address"],
        "new_address": corr["new"]["address"],
        "rule": "本场照开试时门牌判，下一场两路都认更正后的地址",
    }


def run_session_on_conn(conn, changhao, *, arrival=None):
    """Open one 场: snapshot at open, optional late event, score both routes, persist."""
    session_ref = f"{cases.SESSION_PREFIX}-{changhao:04d}"
    version = int(store.get_meta(conn, "book_version", "1"))
    snapshot = build_snapshot(conn, version)

    correction = arrival(conn) if arrival is not None else None

    engine_started = time.perf_counter_ns()
    items = evaluate_book(snapshot)
    engine_ms = (time.perf_counter_ns() - engine_started) / 1_000_000

    report = build_report(
        changhao=changhao,
        session_ref=session_ref,
        snapshot=snapshot,
        items=items,
        correction=correction,
        engine_ms=round(engine_ms, 3),
    )
    store.persist_report(conn, report)
    return report


def process_session(db_path, changhao, *, arrival=None):
    """Run one 场 in its own durable transaction and measure open->results latency."""
    started = time.perf_counter_ns()
    with storage.transaction(db_path) as conn:
        report = run_session_on_conn(conn, changhao, arrival=arrival)
    latency_ms = (time.perf_counter_ns() - started) / 1_000_000
    store.record_latency(db_path, changhao, latency_ms)
    report["latency_ms"] = round(latency_ms, 3)
    return report


def _slo_stats(latencies):
    ordered = sorted(latencies)
    within = sum(value <= 90 for value in latencies)
    return {
        "threshold_ms": 90,
        "session_count": len(latencies),
        "within_threshold": within,
        "required_within": 19,
        "passed": within >= 19,
        "min_ms": round(ordered[0], 3),
        "median_ms": round(ordered[len(ordered) // 2], 3),
        "max_ms": round(ordered[-1], 3),
        "latencies_ms": [round(value, 3) for value in latencies],
    }


def run_series(db_path=None, report_path=None, *, auto_recover=True):
    """Replay the twenty cards as twenty consecutive 场 with all scripted events."""
    from trial.checks import run_checks
    from trial.report import render_markdown

    db_path = Path(db_path or DEFAULT_DB)
    report_path = Path(report_path or DEFAULT_REPORT)
    prepare_database(db_path)

    latencies = []
    session_rows = []
    opening_report = None
    channel_up = True

    # One warm connection for the whole series: opening a SQLite connection and
    # applying migrations is service startup, not per-场 work.  Every 场 still
    # commits its own transaction so each frozen report survives independently.
    conn = storage.connect(db_path)
    try:
        for changhao in range(1, len(cases.SLIPS) + 1):
            arrival = apply_address_correction if changhao == cases.CORRECTION_ARRIVAL_CHANGHAO else None
            started = time.perf_counter_ns()
            conn.execute("BEGIN IMMEDIATE")
            try:
                report = run_session_on_conn(conn, changhao, arrival=arrival)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            latency_ms = (time.perf_counter_ns() - started) / 1_000_000
            store.record_latency(db_path, changhao, latency_ms)
            report["latency_ms"] = round(latency_ms, 3)
            latencies.append(report["latency_ms"])
            if changhao == 1:
                opening_report = report

            if changhao == cases.RECEIPT_OUTAGE_AFTER_CHANGHAO:
                store.deliver_one(db_path, changhao, channel_up=True)
                with storage.transaction(db_path) as event_conn:
                    store.add_event(event_conn, "receipt_outage", {
                        "after_changhao": changhao,
                        "reason": "定班回执通道中断（脚本模拟）",
                    })
                channel_up = False
            else:
                store.deliver_one(db_path, changhao, channel_up=channel_up)

            session_rows.append({
                "changhao": changhao,
                "session_ref": report["session_ref"],
                "book_version": report["book_version"],
                "latency_ms": report["latency_ms"],
                "within_90ms": report["latency_ms"] <= 90,
                "assignment": report["audit"]["assignment"],
                "assignment_label": report["audit"]["assignment_label"],
                "A_wrong": report["audit"]["A"]["wrong"],
                "A_callbacks": report["audit"]["A"]["callbacks"],
                "B_wrong": report["audit"]["B"]["wrong"],
                "B_callbacks": report["audit"]["B"]["callbacks"],
                "correction": bool(report.get("correction")),
            })
    finally:
        conn.close()

    recovered = 0
    if auto_recover:
        recovered = store.flush_receipts(db_path)

    receipts = store.list_receipts(db_path)
    receipt_status = {}
    for receipt in receipts:
        receipt_status[receipt["status"]] = receipt_status.get(receipt["status"], 0) + 1

    slo = _slo_stats(latencies)
    run_report = {
        "scenario": "night-hotline-dual-route-trial",
        "night": cases.TRIAL_NIGHT,
        "generated_at": store.now_iso(),
        "database": str(db_path),
        "case_count": len(cases.SLIPS),
        "session_count": len(cases.SLIPS),
        "capacity": cases.CAPACITY,
        "slo": slo,
        "receipt_simulation": {
            "outage_after_changhao": cases.RECEIPT_OUTAGE_AFTER_CHANGHAO,
            "auto_recovered": auto_recover,
            "recovered_receipts": recovered,
            "status_counts": receipt_status,
        },
        "events": store.event_log(db_path),
        "sessions": session_rows,
        "opening_report": opening_report,
    }

    verification = run_checks(db_path, expect_recovery=auto_recover, run_report=run_report)
    run_report["checks"] = verification["checks"]
    run_report["ok"] = verification["ok"] and slo["passed"]

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(run_report, ensure_ascii=False, indent=2, sort_keys=False),
        encoding="utf-8",
    )
    md_path = report_path.with_suffix(".md")
    md_path.write_text(render_markdown(run_report), encoding="utf-8")
    run_report["report_path"] = str(report_path)
    run_report["markdown_path"] = str(md_path)
    return run_report
