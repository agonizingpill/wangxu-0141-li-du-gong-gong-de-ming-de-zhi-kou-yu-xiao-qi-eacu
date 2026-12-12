"""Command-table adapters: open one trial 场 or read a frozen 场 report.

These handlers receive the dispatcher's open transaction (same convention as
the other domain commands); the scripted twenty-场 replay with correction and
receipt outage lives in ``trial.runner.run_series`` and the ``python3 -m trial``
CLI.
"""
import json

from domain.contract import require_int
from runtime.errors import BusinessError
from trial.runner import ensure_domain_book, run_session_on_conn


def open_trial(conn, body, role):
    """Open one fresh 试线 场 against the current 留单 book and persist it."""
    ensure_domain_book(conn)
    changhao = conn.execute(
        "SELECT COALESCE(MAX(changhao), 0) + 1 FROM trial_sessions"
    ).fetchone()[0]
    if changhao > 9999:
        raise BusinessError("试线场次号已用尽", 409, code="capacity")
    return run_session_on_conn(conn, changhao)


def query_report(conn, body, role):
    """Retrieve the frozen dual-route verdict lists and assignment for a 场号."""
    changhao = require_int(body, "changhao", 1, 9999)
    row = conn.execute(
        "SELECT report_json FROM trial_sessions WHERE changhao=?", (changhao,)
    ).fetchone()
    if row is None:
        raise BusinessError("查无此场号的试线记录", 404, code="not_found")
    return json.loads(row["report_json"])
