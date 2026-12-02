from dataclasses import dataclass

from app.protocol import ConflictError, NotFoundError, RequestError
from app.scores.assignment import find_assignment


@dataclass(frozen=True)
class ReportOrigin:
    round_id: int
    seat: str
    station_id: str


def resolve_origin(db, payload):
    try:
        assignment = find_assignment(db, payload.assignment_id)
    except NotFoundError as error:
        raise ConflictError('Report refers to an unknown assignment') from error
    expected = (assignment.round_id, assignment.seat, assignment.station_id)
    if expected != (payload.round_id, payload.seat, payload.station_id):
        raise ConflictError('Report origin differs from the formal assignment')

    if payload.kind == 'window':
        last = payload.content['last']
    elif payload.kind == 'strike':
        last = payload.content['strike']['beat']
    else:
        last = payload.content['beat'] - 1
    if last > assignment.beats:
        raise RequestError('Report exceeds the limits of the assigned score')
    return ReportOrigin(*expected)
