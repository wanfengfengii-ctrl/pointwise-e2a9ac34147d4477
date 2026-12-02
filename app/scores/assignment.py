from dataclasses import asdict, dataclass

from app.protocol import NotFoundError, label


@dataclass(frozen=True)
class StationAssignment:
    assignment_id: str
    round_id: int
    seat: str
    station_id: str
    version: int
    beats: int
    protected_exercise: str | None


_ASSIGNMENT_VIEW = '''
    SELECT a.assignment_id, a.round_id, a.seat, a.station_id, r.version, s.beats,
           r.protected_exercise
    FROM assignments AS a
    JOIN rounds AS r ON r.round_id = a.round_id
    JOIN scores AS s ON s.version = r.version
'''


def init_assignments(db):
    db.execute('''CREATE TABLE IF NOT EXISTS assignments (
        assignment_id TEXT PRIMARY KEY,
        round_id INTEGER NOT NULL REFERENCES rounds(round_id),
        seat TEXT NOT NULL,
        station_id TEXT NOT NULL UNIQUE,
        position INTEGER NOT NULL,
        UNIQUE (round_id, seat),
        UNIQUE (round_id, position)
    )''')


def assignment_view(assignment):
    return asdict(assignment)


def issue_assignments(db, round_id, seats):
    for position, seat in enumerate(seats, start=1):
        db.execute('INSERT INTO assignments VALUES (?, ?, ?, ?, ?)', (
            f'assignment-{round_id}-{position}', round_id, seat,
            f'station-{round_id}-{position}', position,
        ))
    return list_assignments(db, round_id)


def find_assignment(db, assignment_id):
    label(assignment_id, 'assignment_id')
    row = db.execute(
        _ASSIGNMENT_VIEW + ' WHERE a.assignment_id = ?', (assignment_id,),
    ).fetchone()
    if row is None:
        raise NotFoundError('Unknown station assignment')
    return StationAssignment(**dict(row))


def list_assignments(db, round_id):
    rows = db.execute(
        _ASSIGNMENT_VIEW + ' WHERE a.round_id = ? ORDER BY a.position', (round_id,),
    )
    return [StationAssignment(**dict(row)) for row in rows]
