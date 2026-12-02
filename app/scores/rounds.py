from dataclasses import asdict

from app.protocol import NotFoundError, RequestError, label, positive_integer
from app.scores.assignment import init_assignments, issue_assignments, list_assignments
from app.scores.catalog import get_score_version
from app.scores.exercises import ExerciseWindow


def init_rounds(db):
    db.execute('''CREATE TABLE IF NOT EXISTS rounds (
        round_id INTEGER PRIMARY KEY,
        class_id TEXT NOT NULL,
        version INTEGER NOT NULL REFERENCES scores(version)
    )''')
    db.execute('CREATE INDEX IF NOT EXISTS rounds_by_class ON rounds (class_id)')
    init_assignments(db)


def start_round(db, version, class_id, seats):
    label(class_id, 'class_id')
    if not isinstance(seats, list) or len(seats) != 2:
        raise RequestError('A round requires exactly two seats')
    left, right = (label(seat, 'seat') for seat in seats)
    if left == right:
        raise RequestError('The two seats must be distinct')
    with db:
        db.execute('BEGIN IMMEDIATE')
        score = get_score_version(db, version)
        cursor = db.execute('INSERT INTO rounds (class_id, version) VALUES (?, ?)', (
            class_id, version,
        ))
        round_id = cursor.lastrowid
        assignments = issue_assignments(db, round_id, (left, right))
        return {
            'round_id': round_id,
            'class_id': class_id,
            'score': score,
            'assignments': [asdict(assignment) for assignment in assignments],
        }


def get_round(db, round_id):
    positive_integer(round_id, 'round_id')
    row = db.execute('SELECT * FROM rounds WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        raise NotFoundError('Unknown round')
    return {
        'round_id': round_id,
        'class_id': row['class_id'],
        'score': get_score_version(db, row['version']),
        'assignments': [asdict(assignment) for assignment in list_assignments(db, round_id)],
    }


def get_round_exercise(db, round_id, exercise_id):
    label(exercise_id, 'exercise_id')
    round_data = get_round(db, round_id)
    for window in round_data['score']['exercises']:
        if window['exercise_id'] == exercise_id:
            return round_data, ExerciseWindow(**window)
    raise NotFoundError('Unknown exercise in this round')


def class_has_round(db, class_id):
    return db.execute(
        'SELECT 1 FROM rounds WHERE class_id = ? LIMIT 1', (class_id,),
    ).fetchone() is not None
