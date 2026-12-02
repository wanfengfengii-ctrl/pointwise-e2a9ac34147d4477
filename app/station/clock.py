from app.protocol import RequestError, positive_integer


def advance_beat(db, session, beat):
    positive_integer(beat, 'beat', session['beats'] + 1)
    if beat < session['beat']:
        raise RequestError('The local beat cursor cannot move backwards')
    db.execute('UPDATE local_sessions SET beat = ? WHERE station_id = ?', (
        beat, session['station_id'],
    ))
    return beat


def check_strike_beat(session, beat):
    positive_integer(beat, 'beat', session['beats'])
    if beat != session['beat']:
        raise RequestError('A new strike must be on the current playable beat')


def is_window_closed(session, last):
    return session['beat'] > last
