import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA_POLICIES = """
CREATE TABLE IF NOT EXISTS policies (
    policy_no TEXT PRIMARY KEY,
    holder_first_name TEXT NOT NULL,
    city TEXT NOT NULL,
    make_model TEXT NOT NULL,
    reg_no TEXT NOT NULL,
    first_registration_date TEXT NOT NULL,
    idv_inr INTEGER NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    zero_dep_addon INTEGER NOT NULL,
    ncb_percent INTEGER NOT NULL,
    base_od_premium_inr INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS garages (
    garage_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    network INTEGER NOT NULL
);
"""

SCHEMA_CLAIMS = """
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    policy_no TEXT NOT NULL,
    claim_type TEXT NOT NULL,
    incident_date TEXT NOT NULL,
    reported_at TEXT NOT NULL,
    garage_id TEXT,
    description TEXT,
    declarations_json TEXT NOT NULL,
    status TEXT NOT NULL,
    status_updated_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_customer_activity_at TEXT,
    reminders_sent INTEGER NOT NULL DEFAULT 0,
    last_reminder_at TEXT,
    approved_amount_inr INTEGER,
    estimated_payable_inr INTEGER,
    gross_estimate_inr INTEGER,
    depreciation_inr INTEGER,
    zero_dep_applied INTEGER NOT NULL DEFAULT 0,
    decision_rule TEXT,
    decision_reason TEXT,
    flags_json TEXT NOT NULL DEFAULT '[]',
    customer_choice TEXT,
    missing_documents_json TEXT NOT NULL DEFAULT '[]',
    payout_json TEXT,
    policy_snapshot_json TEXT NOT NULL,
    garage_snapshot_json TEXT,
    channel TEXT NOT NULL DEFAULT 'customer',
    engine_version TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_claims_policy ON claims(policy_no);
CREATE INDEX IF NOT EXISTS idx_claims_status ON claims(status);
CREATE INDEX IF NOT EXISTS idx_claims_incident ON claims(incident_date);

CREATE TABLE IF NOT EXISTS claim_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    doc_type TEXT NOT NULL,
    file_name TEXT,
    mime TEXT,
    size INTEGER,
    storage_path TEXT,
    uploaded_at TEXT NOT NULL,
    UNIQUE(claim_id, doc_type)
);

CREATE TABLE IF NOT EXISTS claim_estimates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    item TEXT NOT NULL,
    part_type TEXT NOT NULL,
    amount_inr INTEGER NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    audience TEXT NOT NULL,
    template TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invalid_intakes (
    intake_id TEXT PRIMARY KEY,
    policy_no TEXT NOT NULL,
    reg_no TEXT NOT NULL,
    claim_type TEXT NOT NULL,
    incident_date TEXT NOT NULL,
    reported_at TEXT,
    declarations_json TEXT NOT NULL,
    garage_id TEXT,
    description TEXT,
    reason_code TEXT NOT NULL,
    reason_text TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    ops_state TEXT NOT NULL DEFAULT 'NEW',
    ops_note TEXT
);

CREATE INDEX IF NOT EXISTS idx_intakes_created ON invalid_intakes(created_at);

CREATE TABLE IF NOT EXISTS claim_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    sender TEXT NOT NULL CHECK(sender IN ('customer','ops')),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    read_by_ops_at TEXT,
    read_by_customer_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_messages_claim ON claim_messages(claim_id);

CREATE TABLE IF NOT EXISTS renewal_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    policy_no TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'ZERO_DEP',
    source_claim_id TEXT,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    UNIQUE(policy_no, kind)
);

CREATE INDEX IF NOT EXISTS idx_renewal_status ON renewal_reminders(status);
"""


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def policy_conn():
    conn = connect(config.POLICY_DB)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


@contextmanager
def claims_conn():
    conn = connect(config.CLAIMS_DB)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def init_schema():
    config.VAR_DIR.mkdir(parents=True, exist_ok=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with policy_conn() as conn:
        conn.executescript(SCHEMA_POLICIES)
    with claims_conn() as conn:
        conn.executescript(SCHEMA_CLAIMS)
        _ensure_column(conn, "claims", "last_customer_activity_at", "last_customer_activity_at TEXT")
        _ensure_column(conn, "claims", "flags_json", "flags_json TEXT NOT NULL DEFAULT '[]'")
        _ensure_column(conn, "claims", "customer_choice", "customer_choice TEXT")
