_COLUMNS = (
    ('request_id', 'TEXT NOT NULL REFERENCES archived_cases(request_id)'),
    ('position', 'INTEGER NOT NULL'),
    ('seat', 'TEXT NOT NULL'),
    ('station_id', 'TEXT'),
    ('receipt_id', 'INTEGER'),
    ('report_id', 'TEXT'),
    ('outcome', 'TEXT'),
    ('strike_id', 'TEXT'),
    ('beat', 'INTEGER'),
    ('ordinal', 'INTEGER'),
    ('window_id', 'TEXT'),
)

_LEGACY_FIELDS = ('seat', 'station_id', 'receipt_id', 'report_id', 'outcome',
                  'strike_id', 'beat', 'ordinal')
_SHARED_FIELDS = ('seat', 'window_id', 'strike_id', 'beat', 'ordinal')


def _rebuild_if_stale(db):
    existing = {row['name'] for row in db.execute('PRAGMA table_info(case_provenance)')}
    if not existing or 'window_id' in existing:
        return
    db.execute('ALTER TABLE case_provenance RENAME TO case_provenance_old')
    _create(db)
    db.execute('''INSERT INTO case_provenance
        (request_id, position, seat, station_id, receipt_id, report_id, outcome,
         strike_id, beat, ordinal)
        SELECT request_id, position, seat, station_id, receipt_id, report_id, outcome,
               strike_id, beat, ordinal
        FROM case_provenance_old''')
    db.execute('DROP TABLE case_provenance_old')


def _create(db):
    db.execute('''CREATE TABLE IF NOT EXISTS case_provenance (
        request_id TEXT NOT NULL REFERENCES archived_cases(request_id),
        position INTEGER NOT NULL,
        seat TEXT NOT NULL,
        station_id TEXT,
        receipt_id INTEGER,
        report_id TEXT,
        outcome TEXT,
        strike_id TEXT,
        beat INTEGER,
        ordinal INTEGER,
        window_id TEXT,
        PRIMARY KEY (request_id, position),
        UNIQUE (request_id, seat)
    )''')


def init_provenance(db):
    _rebuild_if_stale(db)
    _create(db)


def write_provenance(db, request_id, seats):
    for position, seat in enumerate(seats):
        shared = 'window_id' in seat
        row = {name: seat.get(name) for name, _ in _COLUMNS}
        row['request_id'] = request_id
        row['position'] = position
        if shared:
            row['station_id'] = None
            row['receipt_id'] = None
            row['report_id'] = None
            row['outcome'] = None
        db.execute('''INSERT INTO case_provenance VALUES
            (:request_id, :position, :seat, :station_id, :receipt_id, :report_id,
             :outcome, :strike_id, :beat, :ordinal, :window_id)''', row)


def read_provenance(db, request_id):
    rows = db.execute('''SELECT seat, station_id, receipt_id, report_id, outcome,
                               strike_id, beat, ordinal, window_id
        FROM case_provenance WHERE request_id = ? ORDER BY position''', (request_id,))
    seats = []
    for row in rows:
        fields = _SHARED_FIELDS if row['window_id'] is not None else _LEGACY_FIELDS
        seats.append({name: row[name] for name in fields})
    return seats
