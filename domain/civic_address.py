"""Resolve public address speech against an explicitly published dictionary."""
from dataclasses import dataclass
from datetime import date
import re
import unicodedata

from domain import aliases, districts, editions, roads
from domain.contract import require_int, require_text
from runtime.errors import BusinessError

# Door numbers may be Arabic digits or Chinese numerals.  The Chinese class
# must include the group units 万/亿: a phrase such as 一万零三十二 is one
# number (10032), never a truncated 零三十二 (32).
NUMBER = re.compile(r'(\d{1,6}|[零〇一二两三四五六七八九十百千万亿]+)号')
DIGITS = {letter: index for index, letter in enumerate('零一二三四五六七八九')} | {'两': 2, '〇': 0}
SMALL_UNITS = {'十': 10, '百': 100, '千': 1000}
GROUP_UNITS = {'万': 10_000, '亿': 100_000_000}
UNITS = {**SMALL_UNITS, **GROUP_UNITS}


@dataclass(frozen=True)
class Place:
    phrase: str
    alias: str
    ward: str
    road: str
    first: int
    last: int
    parity: str
    versions: tuple


def chinese_number(raw):
    """Parse a Chinese door number, e.g. 一万零三十二 -> 10032.

    Returns ``None`` for text that is not a single supported numeral.
    The legacy digit-read form (三二 -> 32, no unit) is preserved.
    """
    chars = raw.strip()
    if chars.isdecimal():
        return int(chars)
    if not chars:
        return None
    if not any(ch in UNITS for ch in chars):
        if all(ch in DIGITS for ch in chars):
            return int(''.join(str(DIGITS[ch]) for ch in chars))
        return None
    total = 0          # value of completed 万/亿 groups
    section = 0        # value inside the current 千/百/十 section
    pending = None     # digit waiting for the following unit
    seen_unit = False
    for char in chars:
        if char in DIGITS:
            pending = DIGITS[char]
        elif char in SMALL_UNITS:
            seen_unit = True
            unit = SMALL_UNITS[char]
            section += (pending if pending is not None else 1) * unit
            pending = None
        elif char in GROUP_UNITS:
            seen_unit = True
            total += (section + (pending or 0)) * GROUP_UNITS[char]
            section = 0
            pending = None
        else:
            return None
    return total + section + (pending or 0) if seen_unit else None


def extract_door_number(text):
    """Return ``(number, raw_token)`` for the unique door number in text.

    A missing number yields ``(None, None)``; more than one number or an
    unparseable token yields ``(None, token)`` so callers can ask for a
    callback instead of guessing.
    """
    query = canonical(text)
    matches = NUMBER.findall(query)
    if len(matches) != 1:
        return None, (matches[0] if matches else None)
    token = matches[0]
    return chinese_number(token), token


def canonical(text):
    return ''.join(ch for ch in unicodedata.normalize('NFKC',text).casefold() if ch.isalnum())


def release(conn, edition):
    names = conn.execute('SELECT * FROM aliases_current WHERE reviewed=1 AND withdrawn=0 ORDER BY ref')
    eligible = []
    for record in names:
        name = aliases.read_live(conn, record['ref'])
        if name is not None:
            eligible.append((edition['ref'], edition['revision'], name['ref'], name['revision']))
    if not eligible:
        raise BusinessError('A published dictionary needs some live terms', code='empty_edition')
    conn.executemany('INSERT INTO address_edition_members VALUES(?,?,?,?)', eligible)
    return len(eligible)


def commit_edition(conn, body, role):
    previous = conn.execute('SELECT max(edition) FROM editions_revisions').fetchone()[0]
    if previous is not None and require_int(body, 'edition', 1, 10000) <= previous:
        raise BusinessError('Edition numbers must increase', code='edition_order')
    record = editions.apply(conn, body, role)
    return {**record, 'term_count': release(conn, record)}


def at_date(conn, today):
    rows = conn.execute('SELECT * FROM editions_revisions WHERE withdrawn=0 AND effective_on<=? ORDER BY edition DESC,ref',
                        (today.isoformat(),))
    for candidate in rows:
        current = editions.current(conn, candidate['ref'])
        if current is not None and not current['withdrawn']:
            return candidate
    return None


def place_members(conn, revision, query):
    for row in conn.execute('SELECT alias, alias_revision FROM address_edition_members WHERE edition=? AND edition_rev=?',
                            (revision['ref'],revision['revision'])):
        item = aliases.read_live(conn, row['alias'])
        if item is None or item['revision'] != row['alias_revision'] or item['key'] not in query:
            continue
        street = roads.read_live(conn, item['roads_ref'])
        district = districts.read_live(conn, street['districts_ref'])
        yield Place(item['key'], item['ref'], district['ward'], street['official'], street['first_no'], street['last_no'],
                    street['parity'], (district['revision'], street['revision'], item['revision']))


def explains(place, number):
    return (place.first <= number <= place.last and
            (place.parity == 'both' or number % 2 == int(place.parity == 'odd')))


def interpret(conn, body, role):
    utterance = require_text(body, 'utterance')
    ward = require_text(body, 'ward', default='', allow_empty=True)
    date_text = require_text(body, 'as_of', default=date.today().isoformat(), limit=10)
    try:
        today = date.fromisoformat(date_text)
    except ValueError:
        return {'status':'clarify','reason':'invalid_reference_day'}
    revision = at_date(conn, today)
    if revision is None:
        return {'status':'unavailable','reason':'no_issued_dictionary'}
    query = canonical(utterance)
    number, _token = extract_door_number(utterance)
    if not number:
        return {'status':'clarify','reason':'missing_or_invalid_house_number', 'edition':revision['edition']}
    options = [p for p in place_members(conn,revision,query) if explains(p,number) and (not ward or canonical(p.ward)==canonical(ward))]
    if not options:
        return {'status':'clarify','reason':'no_term_or_number_match','edition':revision['edition']}
    longest = max(len(p.phrase) for p in options)
    unique = {(p.ward,p.road):p for p in options if len(p.phrase)==longest}
    if len(unique)>1:
        return {'status':'clarify','reason':'homonymous_street','edition':revision['edition'],
                'options':[{'ward':key[0],'road':key[1]} for key in sorted(unique)]}
    selected, = unique.values()
    return {'status':'resolved','edition':revision['edition'],'address':f'{selected.ward} {selected.road}{number}号',
            'alias':selected.alias,'revisions':list(selected.versions)}
