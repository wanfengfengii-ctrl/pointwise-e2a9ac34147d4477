def init_provenance(db):
    db.execute('''CREATE TABLE IF NOT EXISTS case_provenance (
        request_id TEXT NOT NULL REFERENCES archived_cases(request_id),
        position INTEGER NOT NULL,
        seat TEXT NOT NULL,
        station_id TEXT NOT NULL REFERENCES assignments(station_id),
        receipt_id INTEGER NOT NULL REFERENCES received_reports(receipt_id),
        report_id TEXT NOT NULL,
        outcome TEXT NOT NULL,
        strike_id TEXT,
        beat INTEGER,
        ordinal INTEGER,
        PRIMARY KEY (request_id, position),
        UNIQUE (request_id, seat)
    )''')


def write_provenance(db, request_id, seats):
    for position, seat in enumerate(seats):
        db.execute('''INSERT INTO case_provenance VALUES
            (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', (
            request_id, position, seat['seat'], seat['station_id'], seat['receipt_id'],
            seat['report_id'], seat['outcome'], seat['strike_id'], seat['beat'], seat['ordinal'],
        ))


def read_provenance(db, request_id):
    rows = db.execute('''SELECT seat, station_id, receipt_id, report_id, outcome,
                               strike_id, beat, ordinal
        FROM case_provenance WHERE request_id = ? ORDER BY position''', (request_id,))
    return [dict(row) for row in rows]
