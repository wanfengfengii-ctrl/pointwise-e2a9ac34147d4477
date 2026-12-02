from app.intake.payloads import canonical_payload, report_strikes
from app.protocol import ConflictError


class ReportConflict(ConflictError):
    pass


def compare_report_replay(previous, payload):
    if canonical_payload(previous['report']) != canonical_payload(payload.wire()):
        raise ReportConflict('Report ID is already bound to different content')
    return previous


def check_complete_contents(window, own, other):
    if window['kind'] != 'window':
        return
    for strike in other:
        if window['first'] <= strike['beat'] <= window['last'] and strike['strike_id'] not in own:
            raise ReportConflict('A closed window disagrees with a known strike in its range')


def check_report_consistency(payload, previous_receipts):
    report = payload.wire()
    strikes = report_strikes(report)
    by_id = {strike['strike_id']: strike for strike in strikes}
    by_ordinal = {strike['ordinal']: strike for strike in strikes}
    for receipt in previous_receipts:
        old_report = receipt['report']
        old_strikes = report_strikes(old_report)
        for strike in old_strikes:
            same_id = by_id.get(strike['strike_id'], strike)
            same_ordinal = by_ordinal.get(strike['ordinal'], strike)
            if same_id != strike or same_ordinal != strike:
                raise ReportConflict('Reports disagree on the identity or order of a strike')
        check_complete_contents(report, by_id, old_strikes)
        old_ids = {strike['strike_id'] for strike in old_strikes}
        check_complete_contents(old_report, old_ids, strikes)
