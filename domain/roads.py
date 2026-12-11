"""街巷与门牌区段 · 里读 · 公共地名地址口语消歧。"""

from domain.contract import require_text, require_int
from domain import districts as districts_module
from runtime.errors import BusinessError


def derive(conn, official, first_no, last_no, parity, districts):
    symbols = {'even':'偶数','odd':'奇数','both':'单双'}
    if first_no > last_no or parity not in symbols:
        raise BusinessError('Numbers must be ordered and have a recognised parity', code='domain_rejection')
    side = {'even':0,'odd':1}.get(parity)
    if side is not None and (first_no % 2 != side or last_no % 2 != side):
        raise BusinessError('Endpoint has the wrong side of the street', code='domain_rejection')
    step = 1 if side is None else 2
    return {'numbering': f'{first_no}–{last_no} {symbols[parity]}', 'door_count': (last_no-first_no)//step+1}


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM roads_current WHERE ref=?",
        (reference,),
    ).fetchone()


def read_live(conn, reference):
    row = current(conn, reference)
    if row is None or row["withdrawn"]:
        return None
    districts = districts_module.read_live(conn, row["districts_ref"])
    if districts is None or districts["revision"] != row["districts_revision"]:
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
    official = require_text(body, 'official')
    first_no = require_int(body, 'first_no', 1, 100000)
    last_no = require_int(body, 'last_no', 1, 100000)
    parity = require_text(body, 'parity')
    districts = districts_module.read_live(conn, require_text(body, 'districts', limit=80))
    if districts is None:
        raise BusinessError("Unavailable districts reference", code="stale_reference")
    outcome = derive(conn, official, first_no, last_no, parity, districts)
    record = {
        'official': official,
        'first_no': first_no,
        'last_no': last_no,
        'parity': parity,
        'districts_ref': districts["ref"],
        'districts_revision': districts["revision"],
        **outcome,
    }
    save(conn, reference, observed + 1, 0, source, observed or None, record)
    return dict(current(conn, reference))


def save(conn, reference, revision, withdrawn, source, prior, record):
    conn.execute(
        "INSERT INTO roads_revisions (ref, revision, withdrawn, source, prior, official, first_no, last_no, parity, numbering, door_count, districts_ref, districts_revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, revision, withdrawn, source, prior, *(record[k] for k in (
            'official',
            'first_no',
            'last_no',
            'parity',
            'numbering',
            'door_count',
            'districts_ref',
            'districts_revision',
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
        "SELECT * FROM roads_revisions WHERE ref=? AND revision<? ORDER BY revision DESC LIMIT ?",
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
        "SELECT ref FROM roads_current WHERE ref>? AND withdrawn=0 ORDER BY ref",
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
