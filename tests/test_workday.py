import json
import unittest

from tests.workday import ClassroomDay, HttpFailure


def play_workday(check):
    with ClassroomDay() as day:
        original = day.prepare()
        sample = day.sample
        revision = day.save(sample['revision'])
        check.assertNotEqual(revision['version'], original['score']['version'])
        check.assertEqual(day.open('right')['score']['exercises'][1],
                          {'exercise_id': 'duet', 'first': 4, 'last': 6})
        day.center.stop()
        strikes = {
            action['action_id']: day.hit(action['seat'], action['beat'], action['action_id'])
            for action in sample['strikes']
        }
        progress = {seat: day.act(seat, 'advance', sample['close_at'], 'close-duet')
                    for seat in day.stations}
        proofs = {seat: day.collect(seat) for seat in day.stations}
        day.center.start()
        for action_id in sample['delivery']:
            day.deliver(strikes[action_id])
        for report in progress.values():
            day.deliver(report)

        request_id = sample['request_id']
        pending = day.finish(request_id)
        check.assertEqual(pending['status'], 'pending')
        check.assertNotIn('receipt', pending)
        check.assertEqual(day.book()['cases'], [])
        for seat in ('right', 'left'):
            proof = proofs[seat]
            accepted = day.deliver(proof)
            check.assertEqual(day.deliver(proof), accepted)
            day.stations[seat].stop()
        signed = day.finish(request_id)
        expected_ids = [strikes[action_id]['strike']['strike_id'] for action_id in ('L4', 'R5')]
        actual_ids = [seat['strike_id'] for seat in signed['seats']]
        actual_beats = [seat['beat'] for seat in signed['seats']]
        check.assertEqual(signed['status'], 'signed')
        check.assertEqual(signed['verdict'], 'in_sync')
        check.assertTrue(signed['receipt'])
        check.assertEqual(actual_ids, expected_ids)
        check.assertEqual(actual_beats, [4, 5])
        left_report_ids = [item['report']['report_id'] for item in day.reports('left')['reports']]
        check.assertNotIn(strikes['L1']['report_id'], left_report_ids)
        check.assertNotIn(strikes['L4']['report_id'], left_report_ids)

        day.center.restart()
        looked_up = day.lookup(request_id)
        check.assertEqual(day.finish(request_id), signed)
        with check.assertRaises(HttpFailure) as error:
            day.finish(request_id, 'warmup')
        check.assertEqual(error.exception.status, 409)
        book = day.book()
        check.assertEqual(looked_up, signed)
        check.assertEqual(book['cases'], [signed])
        return {
            'case_id': 'n6',
            'input': {
                'window': [4, 6], 'strikes': sample['strikes'],
                'single_reports_delivered': sample['delivery'], 'cursor': sample['close_at'],
            },
            'expected': {'initial_status': 'pending', 'receipt_before_proofs': False,
                         'final_status': 'signed', 'verdict': 'in_sync',
                         'beats': [4, 5], 'strike_ids': expected_ids},
            'actual': {'initial_status': pending['status'], 'receipt_before_proofs': 'receipt' in pending,
                       'final_status': signed['status'], 'verdict': signed['verdict'],
                       'beats': actual_beats, 'strike_ids': actual_ids},
            'downstream_expected': {'book_requests': [request_id], 'strike_ids': expected_ids,
                                    'same_receipt_after_restart': True},
            'downstream_actual': {
                'book_requests': [case['request_id'] for case in book['cases']],
                'strike_ids': [seat['strike_id'] for seat in looked_up['seats']],
                'same_receipt_after_restart': looked_up['receipt'] == signed['receipt'],
            },
            'code_paths': ['app/station/reports.py', 'app/intake/receive.py', 'app/grading/evidence.py',
                           'app/grading/first_strike.py', 'app/grading/finish.py', 'app/records/lookup.py'],
            'oracle': '手算 [4,6] 左席候选在拍 4、6，右席仅拍 5。按原动作回包核对 L4 和 R5 身份。',
        }


class WorkdayTests(unittest.TestCase):
    def test_full_http_workday(self):
        play_workday(self)


if __name__ == '__main__':
    observed = play_workday(unittest.TestCase())
    print('POINTWISE_SCENARIO ' + json.dumps(observed, ensure_ascii=False))
