from dataclasses import dataclass

from app.protocol import RequestError, fields, label, positive_integer


@dataclass(frozen=True)
class ExerciseWindow:
    exercise_id: str
    first: int
    last: int


def validate_window(first, last, beats):
    positive_integer(first, 'first', beats)
    positive_integer(last, 'last', beats)
    if first > last:
        raise RequestError('first must be at or before last')


def validate_exercises(exercises, beats):
    if not isinstance(exercises, list) or not exercises:
        raise RequestError('exercises must be a nonempty list')
    windows = []
    names = set()
    for row in exercises:
        fields(row, 'exercise_id', 'first', 'last')
        name = label(row['exercise_id'], 'exercise_id')
        validate_window(row['first'], row['last'], beats)
        if name in names:
            raise RequestError('exercise_id must be unique in a score version')
        names.add(name)
        windows.append(ExerciseWindow(name, row['first'], row['last']))
    return windows


def init_exercises(db):
    db.execute('''CREATE TABLE IF NOT EXISTS exercises (
        version INTEGER NOT NULL REFERENCES scores(version),
        position INTEGER NOT NULL,
        exercise_id TEXT NOT NULL,
        first INTEGER NOT NULL,
        last INTEGER NOT NULL,
        PRIMARY KEY (version, exercise_id),
        UNIQUE (version, position)
    )''')


def store_exercises(db, version, windows):
    db.executemany(
        'INSERT INTO exercises VALUES (?, ?, ?, ?, ?)',
        ((version, position, window.exercise_id, window.first, window.last)
         for position, window in enumerate(windows)),
    )


def read_exercises(db, version):
    rows = db.execute(
        'SELECT exercise_id, first, last FROM exercises WHERE version = ? ORDER BY position',
        (version,),
    )
    return [ExerciseWindow(*row) for row in rows]
