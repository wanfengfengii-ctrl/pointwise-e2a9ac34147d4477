from dataclasses import asdict

from app.protocol import MAX_INTEGER, NotFoundError, label, positive_integer
from app.scores.exercises import (
    init_exercises, read_exercises, store_exercises, validate_exercises,
)


def init_catalog(db):
    db.execute('''CREATE TABLE IF NOT EXISTS scores (
        version INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        beats INTEGER NOT NULL
    )''')
    init_exercises(db)


def save_score(db, name, beats, exercises):
    label(name, 'name')
    positive_integer(beats, 'beats', MAX_INTEGER - 1)
    windows = validate_exercises(exercises, beats)
    with db:
        db.execute('BEGIN IMMEDIATE')
        cursor = db.execute('INSERT INTO scores (name, beats) VALUES (?, ?)', (name, beats))
        version = cursor.lastrowid
        store_exercises(db, version, windows)
        return get_score_version(db, version)


def get_score_version(db, version):
    positive_integer(version, 'version')
    row = db.execute('SELECT * FROM scores WHERE version = ?', (version,)).fetchone()
    if row is None:
        raise NotFoundError('Unknown score version')
    return {
        **dict(row),
        'exercises': [asdict(window) for window in read_exercises(db, version)],
    }
