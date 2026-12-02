from app.grading.evidence import read_exercise_evidence
from app.grading.first_strike import decide_exercise
from app.grading.results import get_result, store_pending, store_signed, verify_request_binding
from app.protocol import label, positive_integer
from app.records.cases import archive_signed_case
from app.scores.rounds import get_round_exercise
from app.shared.classroom import shared_decision


def _decide(db, round_data, window):
    if round_data.get('protected_exercise') == window.exercise_id:
        decision = shared_decision(db, round_data, window.exercise_id)
        if decision is None:
            return None
        return decision
    evidence = read_exercise_evidence(db, round_data, window)
    if evidence is None:
        return None
    return decide_exercise(evidence)


def finish(db, request_id, round_id, exercise_id):
    label(request_id, 'request_id')
    positive_integer(round_id, 'round_id')
    label(exercise_id, 'exercise_id')
    with db:
        db.execute('BEGIN IMMEDIATE')
        result = get_result(db, request_id)
        if result is not None:
            verify_request_binding(result, round_id, exercise_id)
            if result.signed is not None:
                return result.response()

        round_data, window = get_round_exercise(db, round_id, exercise_id)
        if result is None:
            result = store_pending(db, request_id, round_id, exercise_id)
        decision = _decide(db, round_data, window)
        if decision is None:
            return result.response()

        signed = store_signed(db, result, decision)
        archive_signed_case(db, round_data['class_id'], signed)
        return signed
