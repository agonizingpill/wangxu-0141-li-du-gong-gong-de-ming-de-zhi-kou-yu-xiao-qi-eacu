-- 夜班热线两路转写试线 · 场次成绩、逐单判词、更正事件与定班回执。
-- 一场（changhao）= 拿二十张留单完整跑一遍甲、乙两路并给出当班安排。

CREATE TABLE trial_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE trial_sessions (
    changhao INTEGER PRIMARY KEY CHECK (changhao BETWEEN 1 AND 9999),
    session_ref TEXT NOT NULL UNIQUE,
    opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    book_version INTEGER NOT NULL,
    snapshot_digest TEXT NOT NULL,
    latency_ms REAL,
    engine_ms REAL,
    correction_event_id INTEGER,
    status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'failed')),
    assignment TEXT NOT NULL CHECK (assignment IN ('A', 'B', 'manual')),
    assignment_label TEXT NOT NULL,
    counts_json TEXT NOT NULL,
    decision_json TEXT NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE trial_items (
    id INTEGER PRIMARY KEY,
    changhao INTEGER NOT NULL REFERENCES trial_sessions(changhao) ON DELETE CASCADE,
    order_ref TEXT NOT NULL,
    route TEXT NOT NULL CHECK (route IN ('A', 'B')),
    verdict TEXT NOT NULL CHECK (verdict IN ('match', 'wrong_address', 'callback')),
    transcript TEXT NOT NULL,
    number_value INTEGER,
    number_token TEXT,
    heard_road TEXT,
    resolved_road TEXT,
    resolved_ref TEXT,
    resolved_address TEXT,
    order_address TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    UNIQUE (changhao, order_ref, route)
);
CREATE INDEX trial_items_session_route ON trial_items (changhao, route, verdict);
CREATE INDEX trial_items_order ON trial_items (order_ref);

CREATE TABLE trial_events (
    id INTEGER PRIMARY KEY,
    seq INTEGER NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    changhao INTEGER,
    payload_json TEXT NOT NULL,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE trial_receipts (
    id INTEGER PRIMARY KEY,
    receipt_ref TEXT NOT NULL UNIQUE,
    changhao INTEGER NOT NULL REFERENCES trial_sessions(changhao) ON DELETE CASCADE,
    assignment TEXT NOT NULL,
    payload_digest TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'failed', 'delivered')),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    delivered_at TEXT
);
CREATE INDEX trial_receipts_status ON trial_receipts (status);
