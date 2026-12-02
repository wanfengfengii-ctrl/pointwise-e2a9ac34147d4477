import unittest

from tests.workday import ClassroomDay, HttpFailure


class IntakeTests(unittest.TestCase):
    def test_wrong_round(self):
        with ClassroomDay() as day:
            first = day.prepare()
            old_report = day.hit('right', 5, 'old-right')
            old_receipt = day.deliver(old_report)
            second = day.start_round(first['score']['version'], ['other-left', 'other-right'])
            with self.assertRaises(HttpFailure) as error:
                day.deliver({**old_report, 'round_id': second['round_id'], 'seat': 'other-right'})
            self.assertEqual(error.exception.status, 409)
            self.assertEqual(day.reports('other-right', second), {'reports': [], 'strikes': []})
            self.assertEqual(day.reports('right', first)['reports'], [old_receipt])

    def test_reused_seat(self):
        with ClassroomDay() as day:
            first = day.prepare()
            old_report = day.hit('right', 5, 'old-five')
            old_receipt = day.deliver(old_report)
            second = day.start_round(first['score']['version'])
            with self.assertRaises(HttpFailure) as wrong_round:
                day.deliver({**old_report, 'round_id': second['round_id']})
            self.assertEqual(wrong_round.exception.status, 409)
            with self.assertRaises(HttpFailure) as wrong_seat:
                day.deliver({**old_report, 'seat': 'left'})
            self.assertEqual(wrong_seat.exception.status, 409)
            self.assertEqual(day.reports('right', second)['reports'], [])
            day.round_data = second
            day.open('right')
            new_report = day.hit('right', 5, 'new-five')
            self.assertEqual(new_report['report_id'], old_report['report_id'])
            new_receipt = day.deliver(new_report)
            self.assertNotEqual(old_receipt['receipt_id'], new_receipt['receipt_id'])
            self.assertNotEqual(old_report['strike']['strike_id'], new_report['strike']['strike_id'])
            self.assertEqual(day.reports('right', first)['reports'], [old_receipt])
            self.assertEqual(day.reports('right', second)['reports'], [new_receipt])

    def test_conflicting_redelivery(self):
        with ClassroomDay() as day:
            day.prepare()
            strike = day.hit('left', 4, 'L4')
            receipt = day.deliver(strike)
            self.assertEqual(day.deliver(strike), receipt)
            changed = {**strike, 'strike': {**strike['strike'], 'beat': 5}}
            with self.assertRaises(HttpFailure) as error:
                day.deliver(changed)
            self.assertEqual(error.exception.status, 409)
            self.assertEqual(day.reports('left'), {'reports': [receipt], 'strikes': [strike['strike']]})

    def test_closed_contents_agree_across_reports(self):
        with ClassroomDay() as day:
            day.prepare()
            strike = day.hit('left', 4, 'L4')
            day.close_duet()
            exact = day.collect('left')
            overlap = day.collect('left', 3, 4)
            first = day.deliver(exact)
            with self.assertRaises(HttpFailure) as error:
                day.deliver({**overlap, 'strikes': []})
            self.assertEqual(error.exception.status, 409)
            second = day.deliver(overlap)
            third = day.deliver(strike)
            self.assertEqual(day.reports('left'), {
                'reports': [first, second, third], 'strikes': [strike['strike']],
            })
