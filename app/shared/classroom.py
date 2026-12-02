"""Classroom-side intake and grading for limited-disclosure shared windows."""

import hashlib
import sqlite3

from app.protocol import ConflictError, NotFoundError, RequestError, label, positive_integer
from app.scores.rounds import get_round, get_round_exercise, get_round_material_key
from app.shared.crypto import MATERIAL_PREFIX, SUBMISSION_PREFIX, SealError, key_bytes, unseal


def init_shared(db):
    db.execute('''CREATE TABLE IF NOT EXISTS shared_submissions (
        receipt_id INTEGER PRIMARY KEY AUTOINCREMENT,
        submission_id TEXT NOT NULL UNIQUE,
        round_id INTEGER NOT NULL REFERENCES rounds(round_id),
        exercise_id TEXT NOT NULL,
        version INTEGER NOT NULL,
        token TEXT NOT NULL,
        token_digest TEXT NOT NULL
    )''')


def _exercise_window(round_data, exercise_id):
    for window in round_data['score']['exercises']:
        if window['exercise_id'] == exercise_id:
            return window
    raise NotFoundError('Unknown exercise in this round')


def _material_seat(material, round_data, window, version):
    label_map = {
        'seat': material.get('seat'), 'station_id': material.get('station_id'),
        'assignment_id': material.get('assignment_id'),
    }
    labels = {name: label(value, name) for name, value in label_map.items()}
    if material.get('kind') != 'window':
        raise ConflictError('A shared material must be a closed window report')
    if positive_integer(material.get('round_id'), 'round_id') != round_data['round_id']:
        raise ConflictError('Shared material belongs to a different round')
    if positive_integer(material.get('version'), 'version') != version:
        raise ConflictError('Shared material belongs to a different score version')
    if material.get('exercise_id') != window['exercise_id']:
        raise ConflictError('Shared material belongs to a different exercise')
    if (material.get('first'), material.get('last')) != (window['first'], window['last']):
        raise ConflictError('Shared material does not cover the protected window')
    window_id = label(material.get('window_id'), 'window_id')
    if window_id != f'{labels["station_id"]}:window:{window["exercise_id"]}':
        raise ConflictError('Shared material carries a foreign window identifier')
    assignment = next(
        (item for item in round_data['assignments'] if item['seat'] == labels['seat']), None,
    )
    if assignment is None:
        raise ConflictError('Shared material seat is not assigned in this round')
    if (labels['station_id'], labels['assignment_id']) != (
            assignment['station_id'], assignment['assignment_id']):
        raise ConflictError('Shared material station differs from the formal assignment')
    strikes = material.get('strikes')
    if not isinstance(strikes, list):
        raise RequestError('Shared material strikes must be a list')
    parsed = []
    prior_ordinal = 0
    seen = set()
    for row in strikes:
        if not isinstance(row, dict) or set(row) != {'strike_id', 'beat', 'ordinal'}:
            raise RequestError('Shared material strikes are malformed')
        strike_id = label(row['strike_id'], 'strike_id')
        beat = positive_integer(row['beat'], 'beat')
        ordinal = positive_integer(row['ordinal'], 'ordinal')
        if not window['first'] <= beat <= window['last']:
            raise ConflictError('Shared material strike is outside the protected window')
        if ordinal <= prior_ordinal or strike_id in seen:
            raise ConflictError('Shared material strikes are not in original order')
        prior_ordinal = ordinal
        seen.add(strike_id)
        parsed.append({'strike_id': strike_id, 'beat': beat, 'ordinal': ordinal})
    return {
        'seat': labels['seat'], 'station_id': labels['station_id'],
        'assignment_id': labels['assignment_id'], 'window_id': window_id, 'strikes': parsed,
    }


def open_submission(db, round_id, exercise_id, submission):
    round_data = get_round(db, round_id)
    if round_data.get('protected_exercise') != exercise_id:
        raise ConflictError('This round does not protect the requested exercise')
    try:
        key = key_bytes(get_round_material_key(db, round_id))
    except SealError as error:
        raise ConflictError('The round has no usable material key') from error
    try:
        inner = unseal(key, submission, SUBMISSION_PREFIX)
    except SealError as error:
        raise ConflictError('The submission is not a valid sealed material set') from error
    if inner.get('kind') != 'submission':
        raise ConflictError('The submission payload is not a material set')
    if positive_integer(inner.get('round_id'), 'round_id') != round_id:
        raise ConflictError('The submission belongs to a different round')
    if inner.get('exercise_id') != exercise_id:
        raise ConflictError('The submission belongs to a different exercise')
    version = round_data['score']['version']
    if positive_integer(inner.get('version'), 'version') != version:
        raise ConflictError('The submission belongs to a different score version')
    materials = inner.get('materials')
    if not isinstance(materials, list) or len(materials) != 2:
        raise ConflictError('The submission must carry exactly two closed windows')
    window = _exercise_window(round_data, exercise_id)
    seats = [_material_seat(material, round_data, window, version)
             for material in materials if isinstance(material, dict)]
    if len(seats) != 2:
        raise RequestError('The submission materials are malformed')
    by_seat = {seat['seat']: seat for seat in seats}
    expected_order = [assignment['seat'] for assignment in round_data['assignments']]
    if set(by_seat) != set(expected_order):
        raise ConflictError('The submission must cover both formal seats of this round')
    ordered = [by_seat[seat] for seat in expected_order]
    if len({seat['window_id'] for seat in ordered}) != 2:
        raise ConflictError('The two closed windows must be distinct')
    return {'round_id': round_id, 'exercise_id': exercise_id, 'version': version,
            'seats': ordered}


def submit_shared(db, submission_id, round_id, exercise_id, submission):
    label(submission_id, 'submission_id')
    positive_integer(round_id, 'round_id')
    label(exercise_id, 'exercise_id')
    if not isinstance(submission, str):
        raise RequestError('submission must be an opaque material string')
    with db:
        db.execute('BEGIN IMMEDIATE')
        previous = db.execute(
            'SELECT * FROM shared_submissions WHERE submission_id = ?', (submission_id,),
        ).fetchone()
        if previous is not None:
            if (previous['round_id'], previous['exercise_id'], previous['token']) != (
                    round_id, exercise_id, submission):
                raise ConflictError('Submission ID is already bound to different material')
            return {'submission_id': submission_id, 'receipt_id': previous['receipt_id']}
        opened = open_submission(db, round_id, exercise_id, submission)
        try:
            cursor = db.execute('''INSERT INTO shared_submissions
                (submission_id, round_id, exercise_id, version, token, token_digest)
                VALUES (?, ?, ?, ?, ?, ?)''', (
                submission_id, round_id, exercise_id, opened['version'], submission,
                hashlib.sha256(submission.encode('utf-8')).hexdigest(),
            ))
        except sqlite3.IntegrityError:
            raise ConflictError('Submission ID is already bound to different material') from None
        return {'submission_id': submission_id, 'receipt_id': cursor.lastrowid}


def shared_decision(db, round_data, exercise_id):
    rows = db.execute('''SELECT receipt_id, token FROM shared_submissions
        WHERE round_id = ? AND exercise_id = ? ORDER BY receipt_id''', (
        round_data['round_id'], exercise_id,
    )).fetchall()
    if not rows:
        return None
    key = key_bytes(get_round_material_key(db, round_data['round_id']))
    window = _exercise_window(round_data, exercise_id)
    version = round_data['score']['version']
    last_error = None
    for row in rows:
        try:
            opened = open_submission(db, round_data['round_id'], exercise_id, row['token'])
        except ConflictError as error:
            last_error = error
            continue
        return grade(opened)
    if last_error is not None:
        raise last_error
    return None


def grade(opened):
    seats = opened['seats']
    hits = [{strike['beat'] for strike in seat['strikes']} for seat in seats]
    common = hits[0] & hits[1]
    if not common:
        return {
            'verdict': 'no_shared_beat', 'version': opened['version'],
            'seats': [{
                'seat': seat['seat'], 'window_id': seat['window_id'],
                'strike_id': None, 'beat': None, 'ordinal': None,
            } for seat in seats],
        }
    beat = min(common)
    chosen = [
        min((strike for strike in seat['strikes'] if strike['beat'] == beat),
            key=lambda strike: strike['ordinal'])
        for seat in seats
    ]
    return {
        'verdict': 'in_sync', 'version': opened['version'],
        'seats': [{
            'seat': seat['seat'], 'window_id': seat['window_id'],
            'strike_id': strike['strike_id'], 'beat': strike['beat'],
            'ordinal': strike['ordinal'],
        } for seat, strike in zip(seats, chosen)],
    }


def guard_legacy_report(db, round_id, payload):
    round_data = get_round(db, round_id)
    protected = round_data.get('protected_exercise')
    if protected is None:
        return
    _, window = get_round_exercise(db, round_id, protected)
    if payload.kind == 'strike':
        beat = payload.content['strike']['beat']
        if window.first <= beat <= window.last:
            raise ConflictError(
                'A single strike inside a protected window cannot be received directly',
            )
    elif payload.kind == 'window':
        first = payload.content['first']
        last = payload.content['last']
        if first <= window.last and window.first <= last:
            raise ConflictError(
                'A closed window overlapping a protected window cannot be received directly',
            )
