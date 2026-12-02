import unittest

from tests.workday import ClassroomDay


class GradingTests(unittest.TestCase):
    def assert_pending(self, result):
        self.assertEqual(result['status'], 'pending')
        self.assertNotIn('receipt', result)
        self.assertNotIn('seats', result)

    def test_late_early_strike(self):
        with ClassroomDay() as day:
            day.prepare()
            left_four = day.hit('left', 4, 'L4')
            left_six = day.hit('left', 6, 'L6')
            right_five = day.hit('right', 5, 'R5')
            progress = day.close_duet()
            for report in (left_six, right_five, progress['left'], progress['right']):
                day.deliver(report)
            self.assert_pending(day.finish('late'))
            self.assertEqual(day.book()['cases'], [])
            right_receipt = day.deliver(day.collect('right'))
            self.assert_pending(day.finish('late'))
            left_receipt = day.deliver(day.collect('left'))
            for station in day.stations.values():
                station.stop()
            signed = day.finish('late')
            self.assertEqual(signed['status'], 'signed')
            self.assertEqual(signed['verdict'], 'in_sync')
            self.assertTrue(signed['receipt'])
            self.assertEqual([seat['beat'] for seat in signed['seats']], [4, 5])
            self.assertEqual([seat['strike_id'] for seat in signed['seats']], [
                left_four['strike']['strike_id'], right_five['strike']['strike_id'],
            ])
            self.assertEqual([seat['receipt_id'] for seat in signed['seats']], [
                left_receipt['receipt_id'], right_receipt['receipt_id'],
            ])
            day.deliver(left_four)
            self.assertEqual(day.finish('late'), signed)
            self.assertEqual(day.lookup('late'), signed)

    def test_unrelated_gap(self):
        with ClassroomDay() as day:
            day.prepare()
            held = day.hit('left', 1, 'L1')
            left = day.hit('left', 4, 'L4')
            right = day.hit('right', 5, 'R5')
            day.close_duet()
            day.deliver_duet()
            signed = day.finish('later-exercise')
            self.assertEqual(signed['status'], 'signed')
            self.assertEqual([seat['strike_id'] for seat in signed['seats']], [
                left['strike']['strike_id'], right['strike']['strike_id'],
            ])
            reports = day.reports('left')['reports']
            self.assertNotIn(held['report_id'], [item['report']['report_id'] for item in reports])
            self.assert_pending(day.finish('earlier-exercise', 'warmup'))

    def test_known_old_gap(self):
        with ClassroomDay() as day:
            day.prepare()
            held = day.hit('left', 1, 'L1')
            early_seen = day.hit('left', 2, 'L2')
            day.deliver(early_seen)
            self.assertEqual(held['strike']['ordinal'], 1)
            self.assertEqual([item['ordinal'] for item in day.reports('left')['strikes']], [2])
            left = day.hit('left', 4, 'L4')
            right = day.hit('right', 5, 'R5')
            day.close_duet()
            day.deliver_duet()
            signed = day.finish('known-gap')
            self.assertEqual(signed['status'], 'signed')
            self.assertEqual([item['ordinal'] for item in day.reports('left')['strikes']], [2, 3])
            self.assertEqual([seat['strike_id'] for seat in signed['seats']], [
                left['strike']['strike_id'], right['strike']['strike_id'],
            ])
            self.assertEqual(day.book()['cases'], [signed])

    def test_same_beat_first(self):
        with ClassroomDay() as day:
            day.prepare()
            first = day.hit('left', 4, 'L4A')
            second = day.act('left', 'strike', 4, 'L4B')
            last = day.hit('right', 6, 'R6')
            day.close_duet()
            seen_second = day.deliver(second)
            seen_first = day.deliver(first)
            self.assertLess(seen_second['receipt_id'], seen_first['receipt_id'])
            receipts = day.deliver_duet()
            self.assertEqual(receipts['left']['report']['strikes'], [first['strike'], second['strike']])
            signed = day.finish('same-beat')
            self.assertEqual([seat['beat'] for seat in signed['seats']], [4, 6])
            self.assertEqual([seat['strike_id'] for seat in signed['seats']], [
                first['strike']['strike_id'], last['strike']['strike_id'],
            ])
            self.assertEqual(signed['seats'][0]['ordinal'], 1)
            self.assertEqual(day.lookup('same-beat'), signed)
            self.assertEqual(day.book()['cases'], [signed])

    def test_certified_empty(self):
        with ClassroomDay() as day:
            day.prepare()
            right = day.hit('right', 6, 'R6')
            progress = day.close_duet()
            day.deliver(progress['left'])
            day.deliver(day.collect('left', 1, 2))
            day.deliver(day.collect('right'))
            missing_evidence = day.finish('empty-left')
            self.assert_pending(missing_evidence)
            self.assertEqual(day.lookup('empty-left'), missing_evidence)
            self.assertEqual(day.book()['cases'], [])
            left = day.collect('left')
            self.assertEqual(left['strikes'], [])
            left_receipt = day.deliver(left)
            signed = day.finish('empty-left')
            self.assertEqual(signed['status'], 'signed')
            self.assertEqual(signed['verdict'], 'missing')
            self.assertEqual(signed['seats'][0], {
                'seat': 'left', 'station_id': left['station_id'], 'outcome': 'missing',
                'strike_id': None, 'beat': None, 'ordinal': None,
                'report_id': left['report_id'], 'receipt_id': left_receipt['receipt_id'],
            })
            self.assertEqual(signed['seats'][1]['strike_id'], right['strike']['strike_id'])
            self.assertEqual(signed['seats'][1]['beat'], 6)
            self.assertEqual(day.lookup('empty-left'), signed)
