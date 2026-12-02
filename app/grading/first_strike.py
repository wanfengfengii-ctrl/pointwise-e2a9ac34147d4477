from app.grading.evidence import SeatEvidence


def choose_first_strike(strikes):
    return min(strikes, key=lambda strike: (strike['beat'], strike['ordinal']), default=None)


def decide_seat(evidence: SeatEvidence):
    strike = choose_first_strike(evidence.strikes)
    origin = {
        'seat': evidence.seat, 'station_id': evidence.station_id,
        'receipt_id': evidence.receipt_id, 'report_id': evidence.report_id,
    }
    if strike is None:
        return {**origin, 'outcome': 'missing', 'strike_id': None, 'beat': None, 'ordinal': None}
    return {**origin, 'outcome': 'hit', **strike}


def decide_exercise(evidence):
    seats = [decide_seat(seat) for seat in evidence]
    verdict = 'in_sync' if all(seat['outcome'] == 'hit' for seat in seats) else 'missing'
    return {'verdict': verdict, 'seats': seats}
