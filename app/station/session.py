import json

from app.protocol import ConflictError, NotFoundError, RequestError, label, positive_integer
from app.station.clock import advance_beat, check_strike_beat
from app.station.store import station_transaction
from app.station.strikes import record_strike, report_origin, strike_report


def get_session(db, station_id):
    label(station_id, 'station_id')
    row = db.execute('SELECT * FROM local_sessions WHERE station_id = ?', (station_id,)).fetchone()
    if row is None:
        raise NotFoundError('Station assignment has not been opened here')
    return row


def find_local_round(db, round_id):
    return db.execute('SELECT * FROM local_sessions WHERE round_id = ?', (round_id,)).fetchone()


def verify_binding(binding, seat, round_id, assignment_id, station_id):
    actual = tuple(binding[key] for key in ('seat', 'round_id', 'assignment_id', 'station_id'))
    if actual != (seat, round_id, assignment_id, station_id):
        raise ConflictError('Round, seat and station must match the original assignment')


def session_view(session):
    return {
        **report_origin(session),
        'score': json.loads(session['score_json']),
        'beat': session['beat'],
        'next_ordinal': session['next_ordinal'],
        'protected_exercise': session['protected_exercise'],
    }


def open_station(db, seat, resolve_assignment, round_id, assignment_id, station_id):
    positive_integer(round_id, 'round_id')
    label(assignment_id, 'assignment_id')
    label(station_id, 'station_id')
    local = find_local_round(db, round_id)
    if local is not None:
        verify_binding(local, seat, round_id, assignment_id, station_id)
        return session_view(local)

    assignment = resolve_assignment(assignment_id)
    verify_binding(assignment, seat, round_id, assignment_id, station_id)
    with station_transaction(db):
        local = find_local_round(db, round_id)
        if local is None:
            db.execute('''INSERT INTO local_sessions
                (station_id, round_id, seat, assignment_id, score_json, beats,
                 protected_exercise, material_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)''', (
                station_id, round_id, seat, assignment_id,
                json.dumps(assignment['score'], ensure_ascii=False), assignment['beats'],
                assignment['protected_exercise'], assignment['material_key'],
            ))
            local = get_session(db, station_id)
        verify_binding(local, seat, round_id, assignment_id, station_id)
        return session_view(local)


def act(db, station_id, action_id, kind, beat):
    label(action_id, 'action_id')
    positive_integer(beat, 'beat')
    if kind not in ('advance', 'strike'):
        raise RequestError('kind must be advance or strike')

    with station_transaction(db):
        session = get_session(db, station_id)
        previous = db.execute('''SELECT kind, beat, response_json FROM local_actions
            WHERE station_id = ? AND action_id = ?''', (station_id, action_id)).fetchone()
        if previous is not None:
            if (kind, beat) != (previous['kind'], previous['beat']):
                raise ConflictError('Action ID is already bound to a different request')
            return json.loads(previous['response_json'])

        if kind == 'advance':
            new_beat = advance_beat(db, session, beat)
            report = {
                **report_origin(session), 'kind': 'progress',
                'report_id': f'progress-{action_id}', 'beat': new_beat,
            }
        else:
            check_strike_beat(session, beat)
            report = strike_report(session, record_strike(db, session, beat))
        response = {'action_id': action_id, 'report': report}
        db.execute('INSERT INTO local_actions VALUES (?, ?, ?, ?, ?)', (
            station_id, action_id, kind, beat, json.dumps(response, ensure_ascii=False),
        ))
        return response
