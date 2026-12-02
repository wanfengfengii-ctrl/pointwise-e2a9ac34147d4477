from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Strike:
    strike_id: str
    beat: int
    ordinal: int


def record_strike(db, session, beat):
    station_id = session['station_id']
    ordinal = session['next_ordinal']
    strike = Strike(f'{station_id}:{ordinal}', beat, ordinal)
    db.execute('''INSERT INTO local_strikes (station_id, ordinal, strike_id, beat)
                  VALUES (?, ?, ?, ?)''', (station_id, ordinal, strike.strike_id, beat))
    db.execute('UPDATE local_sessions SET next_ordinal = ? WHERE station_id = ?', (
        ordinal + 1, station_id,
    ))
    return strike


def read_window_strikes(db, station_id, first, last):
    rows = db.execute('''SELECT strike_id, beat, ordinal FROM local_strikes
                         WHERE station_id = ? AND beat BETWEEN ? AND ?
                         ORDER BY ordinal''', (station_id, first, last))
    return [Strike(*row) for row in rows]


def report_origin(session):
    return {key: session[key] for key in ('round_id', 'seat', 'assignment_id', 'station_id')}


def strike_report(session, strike):
    return {
        **report_origin(session), 'kind': 'strike',
        'report_id': f'strike-{strike.ordinal}', 'strike': asdict(strike),
    }
