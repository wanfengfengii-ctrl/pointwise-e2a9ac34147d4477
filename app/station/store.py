import sqlite3
from contextlib import closing, contextmanager


def connect_station(database):
    db = sqlite3.connect(database, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def station_transaction(db):
    with db:
        db.execute('BEGIN IMMEDIATE')
        yield db


def _ensure_columns(db, table, columns):
    existing = {row['name'] for row in db.execute(f'PRAGMA table_info({table})')}
    for name, kind in columns.items():
        if name not in existing:
            db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {kind}')


def init_station_store(database):
    with closing(connect_station(database)) as db, station_transaction(db):
        db.execute('''CREATE TABLE IF NOT EXISTS local_sessions (
            station_id TEXT PRIMARY KEY,
            round_id INTEGER NOT NULL UNIQUE,
            seat TEXT NOT NULL,
            assignment_id TEXT NOT NULL UNIQUE,
            score_json TEXT NOT NULL,
            beats INTEGER NOT NULL,
            beat INTEGER NOT NULL DEFAULT 1,
            next_ordinal INTEGER NOT NULL DEFAULT 1
        )''')
        _ensure_columns(db, 'local_sessions', {
            'protected_exercise': 'TEXT',
            'material_key': 'TEXT NOT NULL DEFAULT ""',
        })
        db.execute('''CREATE TABLE IF NOT EXISTS local_actions (
            station_id TEXT NOT NULL REFERENCES local_sessions(station_id),
            action_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            beat INTEGER NOT NULL,
            response_json TEXT NOT NULL,
            PRIMARY KEY (station_id, action_id)
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS local_strikes (
            station_id TEXT NOT NULL REFERENCES local_sessions(station_id),
            ordinal INTEGER NOT NULL,
            strike_id TEXT NOT NULL UNIQUE,
            beat INTEGER NOT NULL,
            PRIMARY KEY (station_id, ordinal)
        )''')
        db.execute('''CREATE INDEX IF NOT EXISTS local_strikes_by_beat
            ON local_strikes (station_id, beat, ordinal)''')
        db.execute('''CREATE TABLE IF NOT EXISTS closed_reports (
            station_id TEXT NOT NULL REFERENCES local_sessions(station_id),
            first INTEGER NOT NULL,
            last INTEGER NOT NULL,
            report_json TEXT NOT NULL,
            PRIMARY KEY (station_id, first, last)
        )''')
