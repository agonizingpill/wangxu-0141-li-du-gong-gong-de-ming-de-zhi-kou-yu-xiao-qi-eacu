"""Install stable fixtures and replay the actual command handlers."""
import json
from pathlib import Path

from domain import districts, roads, aliases, editions, readbacks
from domain import civic_address
from runtime.errors import BusinessError

DATA = Path(__file__).resolve().parents[1] / "fixtures" / "desk.json"
MODULES = {
    'districts': districts,
    'roads': roads,
    'aliases': aliases,
    'editions': editions,
    'readbacks': readbacks,
}


def samples():
    return json.loads(DATA.read_text(encoding="utf-8"))


def seed(conn):
    source = samples()
    for key, module in MODULES.items():
        record = source[key]
        if module.current(conn, record["ref"]) is None:
            if module is editions:
                civic_address.commit_edition(conn, record, "admin")
            else:
                module.apply(conn, record, "operator")
    return {"examples": len(source), "desk": 'slip-32'}


def demo(conn):
    source = samples()
    target = source['readbacks']["ref"]
    online = civic_address.interpret(conn, {'utterance':'鱼仔巷三十二号','as_of':'2026-12-10'}, 'viewer')
    clean = readbacks.inspect(conn, {"ref": target}, "viewer")
    changed = {**source['aliases'], **{'reviewed': False}, "ref": "correction-example"}
    dirty = aliases.apply(conn, changed, "operator")
    reference = source['districts']["ref"]
    stop = districts.withdraw(conn, {"ref": reference, "expected_revision": 1, "reason": "source change"}, "admin")
    now = readbacks.inspect(conn, {"ref": target}, "viewer")
    return {"online": online, "result": clean, "dirty": dirty, "source_revision": stop, "current_view": now}
