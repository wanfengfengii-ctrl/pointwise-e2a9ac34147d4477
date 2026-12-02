import json

from app.records.provenance import init_provenance, read_provenance, write_provenance


def init_cases(db):
    db.execute('''CREATE TABLE IF NOT EXISTS archived_cases (
        request_id TEXT PRIMARY KEY REFERENCES finish_requests(request_id),
        class_id TEXT NOT NULL,
        case_json TEXT NOT NULL
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS archived_cases_by_class
        ON archived_cases (class_id, request_id)''')
    init_provenance(db)


def archive_signed_case(db, class_id, signed):
    request_id = signed['request_id']
    case = {key: value for key, value in signed.items() if key != 'seats'}
    db.execute('INSERT INTO archived_cases VALUES (?, ?, ?)', (
        request_id, class_id, json.dumps(case, ensure_ascii=False),
    ))
    write_provenance(db, request_id, signed['seats'])


def read_case(db, row):
    return {**json.loads(row['case_json']), 'seats': read_provenance(db, row['request_id'])}


def get_case(db, request_id):
    row = db.execute('''SELECT request_id, case_json FROM archived_cases
        WHERE request_id = ?''', (request_id,)).fetchone()
    return read_case(db, row) if row is not None else None


def list_class_cases(db, class_id):
    rows = db.execute('''SELECT request_id, case_json FROM archived_cases
        WHERE class_id = ? ORDER BY request_id''', (class_id,))
    return [read_case(db, row) for row in rows]
