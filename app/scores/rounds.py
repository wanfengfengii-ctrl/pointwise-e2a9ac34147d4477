import secrets

from app.protocol import (
    ConflictError, NotFoundError, RequestError, label, positive_integer,
)
from app.scores.assignment import (
    assignment_view, init_assignments, issue_assignments, list_assignments,
)
from app.scores.catalog import get_score_version
from app.scores.exercises import ExerciseWindow


def _ensure_columns(db, table, columns):
    existing = {row['name'] for row in db.execute(f'PRAGMA table_info({table})')}
    for name, kind in columns.items():
        if name not in existing:
            db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {kind}')


def init_rounds(db):
    db.execute('''CREATE TABLE IF NOT EXISTS rounds (
        round_id INTEGER PRIMARY KEY,
        class_id TEXT NOT NULL,
        version INTEGER NOT NULL REFERENCES scores(version)
    )''')
    _ensure_columns(db, 'rounds', {
        'protected_exercise': 'TEXT',
        'material_key': 'TEXT NOT NULL DEFAULT ""',
    })
    db.execute('CREATE INDEX IF NOT EXISTS rounds_by_class ON rounds (class_id)')
    init_assignments(db)


def _overlaps(first, last, window):
    return first <= window.last and window.first <= last


def validate_protected(score, exercise_id):
    label(exercise_id, 'protected_exercise')
    selected = next(
        (window for window in score['exercises'] if window['exercise_id'] == exercise_id),
        None,
    )
    if selected is None:
        raise NotFoundError('Unknown exercise in this score version')
    for window in score['exercises']:
        if window['exercise_id'] == exercise_id:
            continue
        if _overlaps(selected['first'], selected['last'], ExerciseWindow(**window)):
            raise ConflictError(
                'The protected exercise window overlaps another exercise in this round',
            )
    return selected


def start_round(db, version, class_id, seats, protected_exercise=None):
    label(class_id, 'class_id')
    if not isinstance(seats, list) or len(seats) != 2:
        raise RequestError('A round requires exactly two seats')
    left, right = (label(seat, 'seat') for seat in seats)
    if left == right:
        raise RequestError('The two seats must be distinct')
    if protected_exercise is not None:
        label(protected_exercise, 'protected_exercise')
    with db:
        db.execute('BEGIN IMMEDIATE')
        score = get_score_version(db, version)
        if protected_exercise is not None:
            validate_protected(score, protected_exercise)
        cursor = db.execute('''INSERT INTO rounds
            (class_id, version, protected_exercise, material_key)
            VALUES (?, ?, ?, ?)''', (
            class_id, version, protected_exercise,
            secrets.token_hex(32) if protected_exercise is not None else '',
        ))
        round_id = cursor.lastrowid
        assignments = issue_assignments(db, round_id, (left, right))
        response = {
            'round_id': round_id,
            'class_id': class_id,
            'score': score,
            'assignments': [assignment_view(assignment) for assignment in assignments],
        }
        if protected_exercise is not None:
            response['protected_exercise'] = protected_exercise
        return response


def get_round(db, round_id):
    positive_integer(round_id, 'round_id')
    row = db.execute('SELECT * FROM rounds WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        raise NotFoundError('Unknown round')
    response = {
        'round_id': round_id,
        'class_id': row['class_id'],
        'score': get_score_version(db, row['version']),
        'assignments': [assignment_view(assignment)
                        for assignment in list_assignments(db, round_id)],
    }
    if row['protected_exercise'] is not None:
        response['protected_exercise'] = row['protected_exercise']
    return response


def get_round_material_key(db, round_id):
    positive_integer(round_id, 'round_id')
    row = db.execute('SELECT material_key FROM rounds WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        raise NotFoundError('Unknown round')
    return row['material_key']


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
