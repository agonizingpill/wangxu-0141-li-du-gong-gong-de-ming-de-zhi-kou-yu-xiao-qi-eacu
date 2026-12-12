"""开试瞬间的门牌快照与逐句解析。

一场试线开场时把二十张留单的当前门牌、口语别名索引物化成不可变快照；
途中到达的更正记录即使在同一场内提交，也不影响本场快照 —— 下一场才
重新建快照。解析只在这二十张原单构成的封闭门牌册内判定「问到原单那户 /
指错地址 / 需要回拨」。
"""
from dataclasses import dataclass
import hashlib
import json

from domain import civic_address
from trial import cases


@dataclass(frozen=True)
class Plate:
    order_ref: str
    revision: int
    ward: str
    road: str
    number: int
    address: str


@dataclass(frozen=True)
class BookSnapshot:
    version: int
    plates: tuple
    spoken_to_road: dict
    digest: str


def canonical_key(text):
    return civic_address.canonical(text or "")


def build_snapshot(conn, version):
    """Read the selected twenty slips and the live alias index at open time."""
    refs = [slip["ref"] for slip in cases.SLIPS]
    marks = ",".join("?" for _ in refs)
    rows = conn.execute(
        f"SELECT * FROM readbacks_current WHERE ref IN ({marks})", refs
    ).fetchall()
    plates = []
    for row in rows:
        road = conn.execute(
            "SELECT * FROM roads_current WHERE ref=?", (row["roads_ref"],)
        ).fetchone()
        district = conn.execute(
            "SELECT ward FROM districts_current WHERE ref=?", (road["districts_ref"],)
        ).fetchone()
        plates.append(Plate(
            order_ref=row["ref"],
            revision=row["revision"],
            ward=district["ward"],
            road=road["official"],
            number=row["house_no"],
            address=row["delivery_form"],
        ))
    plates = tuple(sorted(plates, key=lambda p: p.order_ref))

    spoken_to_road = {}
    alias_rows = conn.execute(
        "SELECT * FROM aliases_current WHERE withdrawn=0 ORDER BY ref"
    ).fetchall()
    for alias in alias_rows:
        road = conn.execute(
            "SELECT official FROM roads_current WHERE ref=?", (alias["roads_ref"],)
        ).fetchone()
        if road is None:
            continue
        spoken_to_road.setdefault(canonical_key(alias["spoken"]), road["official"])
    # 官方巷名本身也是可匹配词（多数原话直接报官方名）。
    for plate in plates:
        spoken_to_road.setdefault(canonical_key(plate.road), plate.road)
    spoken_to_road = dict(sorted(spoken_to_road.items()))

    digest_payload = {
        "version": version,
        "plates": [(p.order_ref, p.revision, p.address) for p in plates],
        "alias_map": list(spoken_to_road.items()),
    }
    digest = hashlib.sha256(
        json.dumps(digest_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return BookSnapshot(version=version, plates=plates,
                        spoken_to_road=spoken_to_road, digest=digest)


def resolve_transcript(snapshot, order_ref, transcript, route):
    """Score one route's raw transcript against one original order."""
    own = next(p for p in snapshot.plates if p.order_ref == order_ref)
    number, token = civic_address.extract_door_number(transcript)
    query = canonical_key(transcript)

    item = {
        "order_ref": order_ref,
        "route": route,
        "transcript": transcript,
        "number_value": number,
        "number_token": token,
        "heard_road": None,
        "resolved_road": None,
        "resolved_ref": None,
        "resolved_address": None,
        "order_address": own.address,
        "verdict": None,
        "reason": "",
    }

    road_keys = [key for key in snapshot.spoken_to_road if key and key in query]
    heard_road = snapshot.spoken_to_road[max(road_keys, key=len)] if road_keys else None
    item["heard_road"] = heard_road

    if number is None:
        item["verdict"] = "callback"
        item["reason"] = (
            "原话里没有可解析的门牌号码，需回拨问清"
            if token is None else f"门牌号码无法唯一解析（{token}），需回拨"
        )
        return item

    if heard_road is None:
        item["verdict"] = "callback"
        item["reason"] = "口语街巷名对不上在册街巷，需回拨"
        return item

    item["resolved_road"] = heard_road
    candidates = [p for p in snapshot.plates
                  if p.road == heard_road and p.number == number]
    if not candidates:
        item["verdict"] = "wrong_address"
        item["reason"] = f"听到 {heard_road}{number}号，二十张原单中无此户，按指错地址登记"
        return item

    target = candidates[0]
    item["resolved_ref"] = target.order_ref
    item["resolved_address"] = target.address
    if target.order_ref == order_ref:
        item["verdict"] = "match"
        item["reason"] = "问到原单那户，算相符"
    else:
        item["verdict"] = "wrong_address"
        item["reason"] = (
            f"听成邻家/他单门牌，被指到 {target.order_ref}（{target.address}）"
        )
    return item


def evaluate_book(snapshot):
    """Evaluate all twenty slips for both routes; returns ordered item list."""
    items = []
    for slip in cases.SLIPS:
        for route in ("A", "B"):
            items.append(resolve_transcript(
                snapshot, slip["ref"], slip["transcripts"][route], route
            ))
    return items
