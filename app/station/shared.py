"""Station-side generation of closed-window material and peer submissions."""

import json
import sqlite3

from app.protocol import (
    ConflictError, NotFoundError, NotReadyError, RequestError, label,
)
from app.scores.exercises import ExerciseWindow
from app.shared.crypto import (
    MATERIAL_PREFIX, SUBMISSION_PREFIX, SealError, key_bytes, seal, unseal,
)
from app.station.clock import is_window_closed
from app.station.reports import collect
from app.station.session import get_session
from app.station.store import station_transaction


def init_shared_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS shared_windows (
        station_id TEXT NOT NULL REFERENCES local_sessions(station_id),
        window_id TEXT NOT NULL,
        exercise_id TEXT NOT NULL,
        material TEXT NOT NULL,
        PRIMARY KEY (station_id, window_id)
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS shared_preparations (
        station_id TEXT NOT NULL REFERENCES local_sessions(station_id),
        peer_window_id TEXT NOT NULL,
        submission TEXT NOT NULL,
        PRIMARY KEY (station_id, peer_window_id)
    )''')


def _protected_window(session, exercise_id):
    label(exercise_id, 'exercise_id')
    score = json.loads(session['score_json'])
    found = next(
        (ExerciseWindow(**row) for row in score['exercises']
         if row['exercise_id'] == exercise_id),
        None,
    )
    if found is None:
        raise NotFoundError('Unknown exercise in this round')
    if session['protected_exercise'] is None or session['protected_exercise'] != exercise_id:
        raise ConflictError('This station round does not protect that exercise')
    return found, score['version']


def _session_key(session):
    try:
        key = key_bytes(session['material_key'])
    except SealError as error:
        raise ConflictError('This station round carries no shared material key') from error
    if not key:
        raise ConflictError('This station round carries no shared material key')
    return key


def _window_id(session, exercise_id):
    return f'{session["station_id"]}:window:{exercise_id}'


def shared_window(db, station_id, exercise_id):
    with station_transaction(db):
        session = get_session(db, station_id)
        found, version = _protected_window(session, exercise_id)
        window_id = _window_id(session, exercise_id)
        previous = db.execute('''SELECT material FROM shared_windows
            WHERE station_id = ? AND window_id = ?''', (station_id, window_id)).fetchone()
        if previous is not None:
            return {'window_id': window_id, 'material': previous['material']}
        if not is_window_closed(session, found.last):
            raise NotReadyError('The local cursor has not passed the last beat of the window')
        origin = {key: session[key] for key in
                  ('round_id', 'seat', 'assignment_id', 'station_id')}
        key = _session_key(session)

    report = collect(db, station_id, found.first, found.last)
    material = seal(key, {
        **origin, 'kind': 'window', 'version': version, 'exercise_id': exercise_id,
        'first': found.first, 'last': found.last, 'window_id': window_id,
        'report_id': report['report_id'], 'strikes': report['strikes'],
    }, MATERIAL_PREFIX)
    with station_transaction(db):
        try:
            db.execute('INSERT INTO shared_windows VALUES (?, ?, ?, ?)', (
                station_id, window_id, exercise_id, material,
            ))
        except sqlite3.IntegrityError:
            second = db.execute('''SELECT material FROM shared_windows
                WHERE station_id = ? AND window_id = ?''', (station_id, window_id)).fetchone()
            return {'window_id': window_id, 'material': second['material']}
    return {'window_id': window_id, 'material': material}


def _read_peer(session, peer_material, exercise_id, window, session_version):
    if not isinstance(peer_material, str):
        raise RequestError('peer_material must be an opaque material string')
    try:
        peer = unseal(_session_key(session), peer_material, MATERIAL_PREFIX)
    except SealError as error:
        raise ConflictError('peer_material is not a valid shared window material') from error
    if peer.get('kind') != 'window':
        raise ConflictError('peer_material is not a closed window material')
    if peer.get('round_id') != session['round_id']:
        raise ConflictError('peer_material belongs to a different round')
    if peer.get('exercise_id') != exercise_id:
        raise ConflictError('peer_material belongs to a different exercise')
    if peer.get('version') != session_version:
        raise ConflictError('peer_material belongs to a different score version')
    if peer.get('seat') == session['seat']:
        raise ConflictError('peer_material must come from the other seat')
    if peer.get('station_id') == session['station_id']:
        raise ConflictError('peer_material must come from the other station')
    if (peer.get('first'), peer.get('last')) != (window.first, window.last):
        raise ConflictError('peer_material does not cover the protected window')
    label(peer.get('window_id'), 'window_id')
    if not isinstance(peer.get('strikes'), list):
        raise RequestError('peer_material strikes are malformed')
    return peer


def prepare_shared(db, station_id, exercise_id, peer_material):
    own = shared_window(db, station_id, exercise_id)
    with station_transaction(db):
        session = get_session(db, station_id)
        found, version = _protected_window(session, exercise_id)
        peer = _read_peer(session, peer_material, exercise_id, found, version)
        peer_window_id = peer['window_id']
        previous = db.execute('''SELECT submission FROM shared_preparations
            WHERE station_id = ? AND peer_window_id = ?''', (
            station_id, peer_window_id,
        )).fetchone()
        if previous is not None:
            return {'submission': previous['submission']}
        key = _session_key(session)
        own_material = unseal(key, own['material'], MATERIAL_PREFIX)
        origin = {key_name: session[key_name] for key_name in
                  ('round_id', 'seat', 'assignment_id', 'station_id')}
        submission = seal(key, {
            **origin, 'kind': 'submission', 'exercise_id': exercise_id,
            'version': version, 'materials': [own_material, peer],
        }, SUBMISSION_PREFIX)
        try:
            db.execute('INSERT INTO shared_preparations VALUES (?, ?, ?)', (
                station_id, peer_window_id, submission,
            ))
        except sqlite3.IntegrityError:
            previous = db.execute('''SELECT submission FROM shared_preparations
                WHERE station_id = ? AND peer_window_id = ?''', (
                station_id, peer_window_id,
            )).fetchone()
            return {'submission': previous['submission']}
    return {'submission': submission}
