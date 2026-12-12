"""CLI and HTTP command table for 里读 · 公共地名地址口语消歧."""
from domain import districts, roads, aliases, editions, readbacks

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'district': (districts.apply, TEAM),
    'inspect-district': (districts.inspect, ALL),
    'history-district': (districts.history, TEAM),
    'withdraw-district': (districts.withdraw, ADMIN),
    'list-district': (districts.available, ALL),
    'road-range': (roads.apply, TEAM),
    'inspect-road-range': (roads.inspect, ALL),
    'history-road-range': (roads.history, TEAM),
    'withdraw-road-range': (roads.withdraw, ADMIN),
    'list-road-range': (roads.available, ALL),
    'spoken-alias': (aliases.apply, TEAM),
    'inspect-spoken-alias': (aliases.inspect, ALL),
    'history-spoken-alias': (aliases.history, TEAM),
    'withdraw-spoken-alias': (aliases.withdraw, ADMIN),
    'list-spoken-alias': (aliases.available, ALL),
    'address-edition': (editions.apply, TEAM),
    'inspect-address-edition': (editions.inspect, ALL),
    'history-address-edition': (editions.history, TEAM),
    'withdraw-address-edition': (editions.withdraw, ADMIN),
    'list-address-edition': (editions.available, ALL),
    'address-slip': (readbacks.apply, TEAM),
    'inspect-address-slip': (readbacks.inspect, ALL),
    'history-address-slip': (readbacks.history, TEAM),
    'withdraw-address-slip': (readbacks.withdraw, ADMIN),
    'list-address-slip': (readbacks.available, ALL),
}

# Reads and policy-sensitive outcomes observe the newest upstream versions.
NO_REPLAY = frozenset({
    'inspect-district',
    'history-district',
    'withdraw-district',
    'list-district',
    'road-range',
    'inspect-road-range',
    'history-road-range',
    'withdraw-road-range',
    'list-road-range',
    'spoken-alias',
    'inspect-spoken-alias',
    'history-spoken-alias',
    'withdraw-spoken-alias',
    'list-spoken-alias',
    'address-edition',
    'inspect-address-edition',
    'history-address-edition',
    'withdraw-address-edition',
    'list-address-edition',
    'address-slip',
    'inspect-address-slip',
    'history-address-slip',
    'withdraw-address-slip',
    'list-address-slip',
})


from domain import civic_address
OPERATIONS['interpret-public-address'] = (civic_address.interpret, ('viewer', 'operator', 'admin'))
NO_REPLAY = NO_REPLAY | {'interpret-public-address'}


OPERATIONS['address-edition'] = (civic_address.commit_edition, ADMIN)


# 夜班热线两路转写试线：开一场（当前门牌册快照 + 两路判词 + 定班）与按场号查回。
from trial import commands as trial_commands  # noqa: E402
OPERATIONS['trial-open'] = (trial_commands.open_trial, TEAM)
OPERATIONS['trial-query'] = (trial_commands.query_report, TEAM)
