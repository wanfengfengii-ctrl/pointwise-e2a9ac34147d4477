from dataclasses import dataclass

from app.intake.inbox import read_window_reports


@dataclass(frozen=True)
class SeatEvidence:
    seat: str
    station_id: str
    receipt_id: int
    report_id: str
    strikes: tuple


def read_exercise_evidence(db, round_data, window):
    evidence = []
    for assignment in round_data['assignments']:
        seat = assignment['seat']
        receipts = read_window_reports(db, round_data['round_id'], seat, window.first, window.last)
        if not receipts:
            return None
        receipt = receipts[0]
        report = receipt['report']
        evidence.append(SeatEvidence(
            seat=seat,
            station_id=assignment['station_id'],
            receipt_id=receipt['receipt_id'],
            report_id=report['report_id'],
            strikes=tuple(report['strikes']),
        ))
    return tuple(evidence)
