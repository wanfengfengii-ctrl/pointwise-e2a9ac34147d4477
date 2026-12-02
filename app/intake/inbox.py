import json

from app.intake.payloads import canonical_payload, report_strikes


def init_inbox(db):
    db.execute('''CREATE TABLE IF NOT EXISTS received_reports (
        receipt_id INTEGER PRIMARY KEY,
        round_id INTEGER NOT NULL REFERENCES rounds(round_id),
        seat TEXT NOT NULL,
        station_id TEXT NOT NULL REFERENCES assignments(station_id),
        report_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        first INTEGER,
        last INTEGER,
        payload_json TEXT NOT NULL,
        UNIQUE (station_id, report_id)
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS reports_by_window
        ON received_reports (round_id, seat, kind, first, last, receipt_id)''')
    db.execute('''CREATE INDEX IF NOT EXISTS reports_by_seat
        ON received_reports (round_id, seat, receipt_id)''')


def unpack_receipt(row):
    return {'receipt_id': row['receipt_id'], 'report': json.loads(row['payload_json'])}


def get_received_report(db, station_id, report_id):
    row = db.execute('''SELECT receipt_id, payload_json FROM received_reports
        WHERE station_id = ? AND report_id = ?''', (station_id, report_id)).fetchone()
    return unpack_receipt(row) if row is not None else None


def store_received_report(db, origin, payload):
    report = payload.wire()
    cursor = db.execute('''INSERT INTO received_reports
        (round_id, seat, station_id, report_id, kind, first, last, payload_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''', (
        origin.round_id, origin.seat, origin.station_id, payload.report_id, payload.kind,
        payload.content.get('first'), payload.content.get('last'), canonical_payload(report),
    ))
    return {'receipt_id': cursor.lastrowid, 'report': report}


def read_window_reports(db, round_id, seat, first, last):
    rows = db.execute('''SELECT receipt_id, payload_json FROM received_reports
        WHERE round_id = ? AND seat = ? AND kind = 'window' AND first = ? AND last = ?
        ORDER BY receipt_id''', (round_id, seat, first, last))
    return [unpack_receipt(row) for row in rows]


def list_seat_reports(db, round_id, seat):
    rows = db.execute('''SELECT receipt_id, payload_json FROM received_reports
        WHERE round_id = ? AND seat = ? ORDER BY receipt_id''', (round_id, seat))
    return [unpack_receipt(row) for row in rows]


def list_seat_strikes(reports):
    by_id = {}
    for receipt in reports:
        for strike in report_strikes(receipt['report']):
            by_id[strike['strike_id']] = strike
    return sorted(by_id.values(), key=lambda strike: strike['ordinal'])
