import json
from dataclasses import dataclass

from app.protocol import ConflictError


@dataclass(frozen=True)
class ExerciseResult:
    request_id: str
    round_id: int
    exercise_id: str
    signed: dict | None

    def response(self):
        if self.signed is not None:
            return self.signed
        return {
            'status': 'pending', 'request_id': self.request_id,
            'round_id': self.round_id, 'exercise_id': self.exercise_id,
        }


def init_results(db):
    db.execute('''CREATE TABLE IF NOT EXISTS finish_requests (
        request_id TEXT PRIMARY KEY,
        round_id INTEGER NOT NULL REFERENCES rounds(round_id),
        exercise_id TEXT NOT NULL,
        signed_json TEXT
    )''')


def get_result(db, request_id):
    row = db.execute('SELECT * FROM finish_requests WHERE request_id = ?', (request_id,)).fetchone()
    if row is None:
        return None
    signed = json.loads(row['signed_json']) if row['signed_json'] is not None else None
    return ExerciseResult(row['request_id'], row['round_id'], row['exercise_id'], signed)


def verify_request_binding(result, round_id, exercise_id):
    if (result.round_id, result.exercise_id) != (round_id, exercise_id):
        raise ConflictError('Finish request ID is already bound to a different exercise or round')


def store_pending(db, request_id, round_id, exercise_id):
    db.execute('''INSERT INTO finish_requests (request_id, round_id, exercise_id)
        VALUES (?, ?, ?)''', (request_id, round_id, exercise_id))
    return ExerciseResult(request_id, round_id, exercise_id, None)


def store_signed(db, result, decision):
    signed = {
        'status': 'signed', 'request_id': result.request_id,
        'round_id': result.round_id, 'exercise_id': result.exercise_id,
        'receipt': f'finish:{result.request_id}', **decision,
    }
    cursor = db.execute('''UPDATE finish_requests SET signed_json = ?
        WHERE request_id = ? AND signed_json IS NULL''', (
        json.dumps(signed, ensure_ascii=False), result.request_id,
    ))
    if cursor.rowcount != 1:
        raise ConflictError('Finish request is already signed')
    return signed
