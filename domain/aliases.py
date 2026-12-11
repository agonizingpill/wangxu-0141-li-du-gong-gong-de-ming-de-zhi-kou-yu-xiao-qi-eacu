"""方言地名词证 · 里读 · 公共地名地址口语消歧。"""
import unicodedata
from domain.contract import require_text, require_int, require_bool
from domain import roads as roads_module
from runtime.errors import BusinessError


def derive(conn, spoken, locale, reviewed, evidence, roads):
    key = ''.join(ch for ch in unicodedata.normalize('NFKC', spoken).casefold() if ch.isalnum())
    if not key or locale not in {'local','mandarin','old-map'} or len(evidence) < 5:
        raise BusinessError('Alias needs a searchable form and source', code='domain_rejection')
    return {'key': key, 'review_state': 'approved' if reviewed else 'draft'}


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM aliases_current WHERE ref=?",
        (reference,),
    ).fetchone()


def read_live(conn, reference):
    row = current(conn, reference)
    if row is None or row["withdrawn"]:
        return None
    roads = roads_module.read_live(conn, row["roads_ref"])
    if roads is None or roads["revision"] != row["roads_revision"]:
        return None
    return dict(row)


def apply(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 0, 1000000000, default=0)
    source = require_text(body, "source", limit=80, default=role)
    old = current(conn, reference)
    observed = old["revision"] if old else 0
    if expect != observed:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old and old["withdrawn"]:
        raise BusinessError("Withdrawn references are closed", code="withdrawn")
    spoken = require_text(body, 'spoken')
    locale = require_text(body, 'locale')
    reviewed = require_bool(body, 'reviewed')
    evidence = require_text(body, 'evidence')
    roads = roads_module.read_live(conn, require_text(body, 'roads', limit=80))
    if roads is None:
        raise BusinessError("Unavailable roads reference", code="stale_reference")
    outcome = derive(conn, spoken, locale, reviewed, evidence, roads)
    record = {
        'spoken': spoken,
        'locale': locale,
        'reviewed': reviewed,
        'evidence': evidence,
        'roads_ref': roads["ref"],
        'roads_revision': roads["revision"],
        **outcome,
    }
    save(conn, reference, observed + 1, 0, source, observed or None, record)
    return dict(current(conn, reference))


def save(conn, reference, revision, withdrawn, source, prior, record):
    conn.execute(
        "INSERT INTO aliases_revisions (ref, revision, withdrawn, source, prior, spoken, locale, reviewed, evidence, key, review_state, roads_ref, roads_revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, revision, withdrawn, source, prior, *(record[k] for k in (
            'spoken',
            'locale',
            'reviewed',
            'evidence',
            'key',
            'review_state',
            'roads_ref',
            'roads_revision',
        ))),
    )


def inspect(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    row = current(conn, reference)
    if row is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    active = read_live(conn, reference)
    if active is None and role == "viewer":
        return {"ref": reference, "revision": row["revision"], "status": "unavailable"}
    return {**dict(row), "status": "current" if active is not None else "unavailable"}


def history(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    prior_to = require_int(body, "before_revision", 1, 1000000001, default=1000000001)
    maximum = require_int(body, "limit", 1, 100, default=25)
    rows = conn.execute(
        "SELECT * FROM aliases_revisions WHERE ref=? AND revision<? ORDER BY revision DESC LIMIT ?",
        (reference, prior_to, maximum),
    ).fetchall()
    if not rows and current(conn, reference) is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    return {"ref": reference, "revisions": [dict(row) for row in rows]}


def withdraw(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 1, 1000000000)
    reason = require_text(body, "reason", limit=80)
    old = current(conn, reference)
    if old is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    if old["revision"] != expect:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old["withdrawn"]:
        return {"ref": reference, "revision": expect, "status": "withdrawn"}
    save(conn, reference, expect + 1, 1, reason, expect, old)
    return {"ref": reference, "revision": expect + 1, "status": "withdrawn"}


def available(conn, body, role):
    cursor = require_text(body, "after", limit=80, default="", allow_empty=True)
    maximum = require_int(body, "limit", 1, 100, default=25)
    candidates = conn.execute(
        "SELECT ref FROM aliases_current WHERE ref>? AND withdrawn=0 ORDER BY ref",
        (cursor,),
    )
    entries = []
    for candidate in candidates:
        row = read_live(conn, candidate["ref"])
        if row is not None:
            entries.append(row)
            if len(entries) >= maximum:
                break
    return {"entries": entries, "after": entries[-1]["ref"] if len(entries) == maximum else None}
