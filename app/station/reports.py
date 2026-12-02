import json
from dataclasses import asdict

from app.protocol import NotReadyError
from app.scores.exercises import validate_window
from app.station.clock import is_window_closed
from app.station.session import get_session
from app.station.store import station_transaction
from app.station.strikes import read_window_strikes, report_origin


def get_closed_report(db, station_id, first, last):
    row = db.execute('''SELECT report_json FROM closed_reports
        WHERE station_id = ? AND first = ? AND last = ?''', (station_id, first, last)).fetchone()
    return json.loads(row['report_json']) if row is not None else None


def collect(db, station_id, first, last):
    with station_transaction(db):
        session = get_session(db, station_id)
        validate_window(first, last, session['beats'])
        previous = get_closed_report(db, station_id, first, last)
        if previous is not None:
            return previous
        if not is_window_closed(session, last):
            raise NotReadyError('The local cursor has not passed the last beat of the window')
        strikes = read_window_strikes(db, station_id, first, last)
        report = {
            **report_origin(session), 'kind': 'window',
            'report_id': f'window-{first}-{last}', 'first': first, 'last': last,
            'strikes': [asdict(strike) for strike in strikes],
        }
        db.execute('INSERT INTO closed_reports VALUES (?, ?, ?, ?)', (
            station_id, first, last, json.dumps(report, ensure_ascii=False),
        ))
        return report
