"""SQLite storage. One file, no server. Every source writes into the same normalised tables."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.getenv("FITNESS_DB", Path(__file__).resolve().parent.parent / "data" / "fitness.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id TEXT PRIMARY KEY,            -- "<source>:<source id>"
    source TEXT NOT NULL,           -- coros | strava
    start_time TEXT NOT NULL,       -- ISO8601, UTC
    date TEXT NOT NULL,             -- local YYYY-MM-DD
    sport TEXT NOT NULL,            -- run | ride | swim | walk | strength | other
    name TEXT,
    duration_s REAL,
    distance_m REAL,
    elevation_m REAL,
    avg_hr REAL,
    max_hr REAL,
    calories REAL,
    training_load REAL,             -- source-reported load (COROS) if any
    duplicate_of TEXT,              -- set when the same session exists from a preferred source
    raw TEXT
);
CREATE INDEX IF NOT EXISTS idx_act_date ON activities(date);

CREATE TABLE IF NOT EXISTS workouts (
    id TEXT PRIMARY KEY,
    title TEXT,
    start_time TEXT NOT NULL,
    end_time TEXT,
    date TEXT NOT NULL,
    duration_s REAL,
    raw TEXT
);
CREATE INDEX IF NOT EXISTS idx_wo_date ON workouts(date);

CREATE TABLE IF NOT EXISTS workout_sets (
    workout_id TEXT NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    exercise_index INTEGER,
    exercise_title TEXT,
    template_id TEXT,
    set_index INTEGER,
    set_type TEXT,                  -- normal | warmup | dropset | failure
    weight_kg REAL,
    reps INTEGER,
    rpe REAL,
    distance_m REAL,
    duration_s REAL
);
CREATE INDEX IF NOT EXISTS idx_sets_wo ON workout_sets(workout_id);

CREATE TABLE IF NOT EXISTS exercise_templates (
    id TEXT PRIMARY KEY,
    title TEXT,
    type TEXT,
    primary_muscle TEXT,
    secondary_muscles TEXT          -- JSON list
);

CREATE TABLE IF NOT EXISTS daily_health (
    date TEXT PRIMARY KEY,
    rhr REAL, hrv REAL,
    stress REAL, recovery_pct REAL,
    ati REAL, cti REAL, vo2max REAL,
    raw TEXT
);

CREATE TABLE IF NOT EXISTS nutrition (
    date TEXT PRIMARY KEY,
    calories REAL, protein REAL, carbs REAL, fat REAL, fiber REAL, sugar REAL,
    cal_target REAL, protein_target REAL, expenditure REAL
);
CREATE TABLE IF NOT EXISTS food_entries (  -- individual logged foods, only from exports that include times
    date TEXT NOT NULL, minute INTEGER, name TEXT, calories REAL, protein REAL, carbs REAL, fat REAL
);
CREATE INDEX IF NOT EXISTS idx_food_date ON food_entries(date);
CREATE TABLE IF NOT EXISTS weight (date TEXT PRIMARY KEY, weight_kg REAL, body_fat REAL, trend_kg REAL);
CREATE TABLE IF NOT EXISTS steps (date TEXT PRIMARY KEY, steps INTEGER);

CREATE TABLE IF NOT EXISTS soreness (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    region TEXT NOT NULL,           -- body-map region id, e.g. quadriceps, knee
    side TEXT NOT NULL DEFAULT 'both',  -- left | right | both
    level INTEGER NOT NULL,         -- 0-10
    kind TEXT NOT NULL DEFAULT 'doms',  -- doms | tight | pain | injury
    note TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_sore_date ON soreness(date);

CREATE TABLE IF NOT EXISTS gear (     -- shoes (and bikes) from Strava, with lifetime distance
    id TEXT PRIMARY KEY,            -- Strava gear id, e.g. g12345
    kind TEXT NOT NULL,             -- shoes | bike
    name TEXT, brand TEXT, model TEXT,
    distance_m REAL, is_primary INTEGER, retired INTEGER,
    raw TEXT
);

CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
"""


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


MIGRATIONS = {  # columns added after the first release; ALTER is a no-op if they already exist
    "nutrition": ["cal_target REAL", "protein_target REAL", "expenditure REAL"],
    "weight": ["trend_kg REAL"],
}


def init() -> None:
    with session() as c:
        c.executescript(SCHEMA)
        for table, cols in MIGRATIONS.items():
            have = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            for col in cols:
                if col.split()[0] not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {col}")


def kv_get(c: sqlite3.Connection, key: str, default=None):
    row = c.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def kv_set(c: sqlite3.Connection, key: str, value) -> None:
    c.execute(
        "INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value)),
    )


def upsert(c: sqlite3.Connection, table: str, row: dict) -> None:
    cols = list(row)
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{k} = excluded.{k}" for k in cols)
    pk = "id" if "id" in row else "date"
    c.execute(
        f"INSERT INTO {table}({', '.join(cols)}) VALUES({placeholders}) "
        f"ON CONFLICT({pk}) DO UPDATE SET {updates}",
        [row[k] for k in cols],
    )


def upsert_daily(c: sqlite3.Connection, table: str, date: str, values: dict) -> None:
    """Merge non-null values into a date-keyed row without wiping columns another source filled."""
    values = {k: v for k, v in values.items() if v is not None}
    if not values:
        return
    cols = ["date", *values]
    updates = ", ".join(f"{k} = excluded.{k}" for k in values)
    c.execute(
        f"INSERT INTO {table}({', '.join(cols)}) VALUES({', '.join('?' for _ in cols)}) "
        f"ON CONFLICT(date) DO UPDATE SET {updates}",
        [date, *values.values()],
    )
