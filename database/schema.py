"""Création des tables SQLite."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    origin_floor INTEGER NOT NULL CHECK (origin_floor BETWEEN 0 AND 9),
    dest_floor INTEGER CHECK (dest_floor IS NULL OR dest_floor BETWEEN 0 AND 9),
    call_type TEXT NOT NULL CHECK (call_type IN ('externe','interne','urgence')),
    created_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('en_attente','traite','annule','suspendu')),
    wait_seconds REAL,
    served_at TEXT,
    weekday INTEGER NOT NULL,
    hour INTEGER NOT NULL,
    presence_verified INTEGER NOT NULL DEFAULT 1,
    source TEXT NOT NULL DEFAULT 'reel',
    direction TEXT
);
CREATE INDEX IF NOT EXISTS idx_calls_created ON calls(created_at);
CREATE INDEX IF NOT EXISTS idx_calls_status ON calls(status);

CREATE TABLE IF NOT EXISTS movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_floor INTEGER NOT NULL,
    to_floor INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    duration_s REAL NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('montee','descente')),
    kind TEXT NOT NULL DEFAULT 'appel',
    source TEXT NOT NULL DEFAULT 'reel'
);

CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    event TEXT NOT NULL,
    details TEXT
);

CREATE TABLE IF NOT EXISTS daily_stats (
    day TEXT PRIMARY KEY,
    total_calls INTEGER NOT NULL DEFAULT 0,
    done_calls INTEGER NOT NULL DEFAULT 0,
    cancelled_calls INTEGER NOT NULL DEFAULT 0,
    avg_wait REAL,
    movements INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS emergency_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    floor INTEGER NOT NULL,
    qr_valid INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    dest_floor INTEGER,
    ended_at TEXT,
    details TEXT
);

CREATE TABLE IF NOT EXISTS presence_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    floor INTEGER NOT NULL,
    ratio REAL NOT NULL,
    detected INTEGER NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ml_training_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    n_samples INTEGER NOT NULL,
    n_days INTEGER NOT NULL,
    accuracy REAL,
    n_classes INTEGER,
    status TEXT NOT NULL,
    message TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def create_tables(conn) -> None:
    conn.executescript(SCHEMA)
    # Migration : anciennes bases créées avant l'ajout du sens (haut/bas) des appels
    cols = [r[1] for r in conn.execute("PRAGMA table_info(calls)")]
    if "direction" not in cols:
        conn.execute("ALTER TABLE calls ADD COLUMN direction TEXT")
    conn.commit()
