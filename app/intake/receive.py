from app.intake.conflicts import check_report_consistency, compare_report_replay
from app.intake.inbox import get_received_report, list_seat_reports, store_received_report
from app.intake.origin import resolve_origin
from app.intake.payloads import parse_report


def receive(db, report):
    payload = parse_report(report)
    with db:
        db.execute('BEGIN IMMEDIATE')
        origin = resolve_origin(db, payload)
        previous = get_received_report(db, origin.station_id, payload.report_id)
        if previous is not None:
            return compare_report_replay(previous, payload)
        if payload.kind != 'progress':
            check_report_consistency(payload, list_seat_reports(db, origin.round_id, origin.seat))
        return store_received_report(db, origin, payload)
