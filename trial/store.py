"""SQLite persistence for trial sessions, per-card verdicts, events and receipts."""
import hashlib
import json
from datetime import datetime, timezone

from runtime import storage
from runtime.errors import BusinessError


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def reset_trial_tables(conn):
    """Clear the scenario tables so a rerun keeps stable 场号 1..20."""
    conn.execute("DELETE FROM trial_items")
    conn.execute("DELETE FROM trial_receipts")
    conn.execute("DELETE FROM trial_events")
    conn.execute("DELETE FROM trial_sessions")
    conn.execute("DELETE FROM trial_meta")


def set_meta(conn, key, value):
    conn.execute(
        "INSERT INTO trial_meta(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )


def get_meta(conn, key, default=None):
    row = conn.execute("SELECT value FROM trial_meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def add_event(conn, kind, payload, changhao=None):
    seq = conn.execute("SELECT COALESCE(MAX(seq),0)+1 FROM trial_events").fetchone()[0]
    cursor = conn.execute(
        "INSERT INTO trial_events(seq,kind,changhao,payload_json) VALUES(?,?,?,?)",
        (seq, kind, changhao, dumps(payload)),
    )
    return {"id": cursor.lastrowid, "seq": seq, "kind": kind, "changhao": changhao,
            "payload": payload}


def persist_report(conn, report, *, create_receipt=True):
    """Insert one frozen 场 report, its 40 item rows and its 定班回执."""
    audit = report["audit"]
    decision = report["decision"]
    counts = {
        code: {
            "matched": report["routes"][code]["matched_count"],
            "wrong": report["routes"][code]["wrong_count"],
            "callbacks": report["routes"][code]["callback_count"],
        }
        for code in ("A", "B")
    }
    correction_event_id = None
    if report.get("correction") and report["correction"].get("event_id"):
        correction_event_id = report["correction"]["event_id"]
    conn.execute(
        "INSERT INTO trial_sessions(changhao,session_ref,book_version,snapshot_digest,"
        "latency_ms,engine_ms,correction_event_id,status,assignment,assignment_label,"
        "counts_json,decision_json,report_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (report["changhao"], report["session_ref"], report["book_version"],
         report["snapshot_digest"], report.get("latency_ms"), report.get("engine_ms"),
         correction_event_id, "completed", audit["assignment"],
         decision["label"], dumps(counts), dumps(decision), dumps(report)),
    )
    for item in report["items"]:
        conn.execute(
            "INSERT INTO trial_items(changhao,order_ref,route,verdict,transcript,"
            "number_value,number_token,heard_road,resolved_road,resolved_ref,"
            "resolved_address,order_address,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (report["changhao"], item["order_ref"], item["route"], item["verdict"],
             item["transcript"], item["number_value"], item["number_token"],
             item["heard_road"], item["resolved_road"], item["resolved_ref"],
             item["resolved_address"], item["order_address"], item["reason"]),
        )
    if create_receipt:
        digest = hashlib.sha256(dumps(audit).encode("utf-8")).hexdigest()
        conn.execute(
            "INSERT INTO trial_receipts(receipt_ref,changhao,assignment,payload_digest,"
            "status) VALUES(?,?,?,?, 'queued')",
            (f"RC-{report['session_ref']}", report["changhao"], audit["assignment"], digest),
        )
    return report["changhao"]


def record_latency(db_path, changhao, latency_ms):
    """Record measured per-场 latency in the column and the frozen report JSON."""
    latency_ms = round(latency_ms, 3)
    with storage.transaction(db_path) as conn:
        row = conn.execute(
            "SELECT report_json FROM trial_sessions WHERE changhao=?", (changhao,)
        ).fetchone()
        if row is None:
            return
        report = json.loads(row["report_json"])
        report["latency_ms"] = latency_ms
        conn.execute(
            "UPDATE trial_sessions SET latency_ms=?, report_json=? WHERE changhao=?",
            (latency_ms, dumps(report), changhao),
        )


def get_report(db_path, changhao=None, session_ref=None):
    if changhao is None and session_ref is None:
        raise BusinessError("场号或场次号至少给一个", 400, code="invalid_field")
    conn = storage.connect(db_path)
    try:
        if changhao is not None:
            row = conn.execute(
                "SELECT report_json FROM trial_sessions WHERE changhao=?", (changhao,)
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT report_json FROM trial_sessions WHERE session_ref=?", (session_ref,)
            ).fetchone()
        if row is None:
            raise BusinessError("查无此场号的试线记录", 404, code="not_found")
        return json.loads(row["report_json"])
    finally:
        conn.close()


def list_sessions(db_path):
    conn = storage.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT changhao,session_ref,book_version,latency_ms,assignment,"
            "assignment_label,correction_event_id FROM trial_sessions ORDER BY changhao"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def list_receipts(db_path, status=None):
    conn = storage.connect(db_path)
    try:
        if status:
            rows = conn.execute(
                "SELECT receipt_ref,changhao,assignment,status,attempts,last_error,"
                "created_at,delivered_at FROM trial_receipts WHERE status=? ORDER BY changhao",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT receipt_ref,changhao,assignment,status,attempts,last_error,"
                "created_at,delivered_at FROM trial_receipts ORDER BY changhao"
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def deliver_one(db_path, changhao, *, channel_up, error="回执通道中断"):
    """Attempt the 定班回执 delivery for one 场 after its report is committed."""
    with storage.transaction(db_path) as conn:
        row = conn.execute(
            "SELECT id,status,attempts FROM trial_receipts WHERE changhao=?", (changhao,)
        ).fetchone()
        if row is None:
            return None
        attempts = row["attempts"] + 1
        if channel_up:
            conn.execute(
                "UPDATE trial_receipts SET status='delivered',attempts=?,last_error=NULL,"
                "delivered_at=? WHERE id=?",
                (attempts, now_iso(), row["id"]),
            )
            return "delivered"
        conn.execute(
            "UPDATE trial_receipts SET status='failed',attempts=?,last_error=? WHERE id=?",
            (attempts, error, row["id"]),
        )
        return "failed"


def flush_receipts(db_path):
    """Recover the receipt channel and flush every queued/failed receipt."""
    with storage.transaction(db_path) as conn:
        rows = conn.execute(
            "SELECT id,attempts FROM trial_receipts WHERE status IN ('queued','failed') ORDER BY changhao"
        ).fetchall()
        for row in rows:
            conn.execute(
                "UPDATE trial_receipts SET status='delivered',attempts=attempts+1,"
                "last_error=NULL,delivered_at=? WHERE id=?",
                (now_iso(), row["id"]),
            )
        if rows:
            add_event(conn, "receipt_recovered", {"flushed": len(rows), "via": "cli-or-runner"})
        return len(rows)


def event_log(db_path):
    conn = storage.connect(db_path)
    try:
        rows = conn.execute("SELECT seq,kind,changhao,payload_json,occurred_at "
                            "FROM trial_events ORDER BY seq").fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["payload"] = json.loads(item.pop("payload_json"))
            result.append(item)
        return result
    finally:
        conn.close()
