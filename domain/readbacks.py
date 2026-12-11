"""门牌解释留单 · 里读 · 公共地名地址口语消歧。"""

from domain.contract import require_text, require_int
from domain import editions as editions_module
from domain import roads as roads_module
from runtime.errors import BusinessError


def derive(conn, house_no, incoming, purpose, editions, roads):
    ward = conn.execute('SELECT ward FROM districts_current WHERE ref=?', (roads['districts_ref'],)).fetchone()[0]
    has_side = roads['parity']=='both' or (house_no % 2 == int(roads['parity']=='odd'))
    if not has_side or not roads['first_no'] <= house_no <= roads['last_no']:
        raise BusinessError('House number cannot be confirmed for this street', code='domain_rejection')
    return {'delivery_form': f"{ward} {roads['official']}{house_no}号", 'usage': 'public' if purpose=='问路' else 'needs_review'}


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM readbacks_current WHERE ref=?",
        (reference,),
    ).fetchone()


def read_live(conn, reference):
    row = current(conn, reference)
    if row is None or row["withdrawn"]:
        return None
    editions = editions_module.read_live(conn, row["editions_ref"])
    if editions is None or editions["revision"] != row["editions_revision"]:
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
    house_no = require_int(body, 'house_no', 1, 100000)
    incoming = require_text(body, 'incoming')
    purpose = require_text(body, 'purpose')
    editions = editions_module.read_live(conn, require_text(body, 'editions', limit=80))
    if editions is None:
        raise BusinessError("Unavailable editions reference", code="stale_reference")
    roads = roads_module.read_live(conn, require_text(body, 'roads', limit=80))
    if roads is None:
        raise BusinessError("Unavailable roads reference", code="stale_reference")
    outcome = derive(conn, house_no, incoming, purpose, editions, roads)
    record = {
        'house_no': house_no,
        'incoming': incoming,
        'purpose': purpose,
        'editions_ref': editions["ref"],
        'editions_revision': editions["revision"],
        'roads_ref': roads["ref"],
        'roads_revision': roads["revision"],
        **outcome,
    }
    save(conn, reference, observed + 1, 0, source, observed or None, record)
    return dict(current(conn, reference))


def save(conn, reference, revision, withdrawn, source, prior, record):
    conn.execute(
        "INSERT INTO readbacks_revisions (ref, revision, withdrawn, source, prior, house_no, incoming, purpose, delivery_form, usage, editions_ref, editions_revision, roads_ref, roads_revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, revision, withdrawn, source, prior, *(record[k] for k in (
            'house_no',
            'incoming',
            'purpose',
            'delivery_form',
            'usage',
            'editions_ref',
            'editions_revision',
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
        "SELECT * FROM readbacks_revisions WHERE ref=? AND revision<? ORDER BY revision DESC LIMIT ?",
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
        "SELECT ref FROM readbacks_current WHERE ref>? AND withdrawn=0 ORDER BY ref",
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
