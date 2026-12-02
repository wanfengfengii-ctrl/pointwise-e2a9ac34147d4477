import unittest

from tests.workday import ClassroomDay, HttpFailure


class StationTests(unittest.TestCase):
    def test_offline_same_beat(self):
        with ClassroomDay() as day:
            day.prepare()
            day.center.stop()
            first = day.hit('left', 4, 'L4A')
            second = day.act('left', 'strike', 4, 'L4B')
            day.act('left', 'advance', 5, 'past-four')
            window = day.collect('left', 4, 4)
            first_hit, second_hit = first['strike'], second['strike']
            self.assertNotEqual(first_hit['strike_id'], second_hit['strike_id'])
            self.assertEqual([first_hit['ordinal'], second_hit['ordinal']], [1, 2])
            self.assertEqual(window['strikes'], [first_hit, second_hit])

            day.center.start()
            day.deliver(second)
            accepted = day.deliver(window)
            self.assertEqual(day.deliver(window), accepted)
            day.deliver(first)
            view = day.reports('left')
            self.assertEqual(view['strikes'], [first_hit, second_hit])
            self.assertEqual(len(view['reports']), 3)
            self.assertEqual(view['reports'][1]['report']['strikes'], [first_hit, second_hit])

    def test_action_replay_after_restart(self):
        with ClassroomDay() as day:
            day.prepare()
            progress = day.act('left', 'advance', 4, 'go-four')
            hit = day.act('left', 'strike', 4, 'L4')
            day.close_duet()
            proof = day.collect('left')
            day.center.stop()
            day.stations['left'].restart()
            self.assertEqual(day.open('left')['next_ordinal'], 2)
            self.assertEqual(day.open('left')['beat'], 7)
            self.assertEqual(day.act('left', 'advance', 4, 'go-four'), progress)
            self.assertEqual(day.act('left', 'strike', 4, 'L4'), hit)
            with self.assertRaises(HttpFailure) as different:
                day.act('left', 'strike', 7, 'L4')
            self.assertEqual(different.exception.status, 409)
            self.assertEqual(day.collect('left'), proof)
            self.assertEqual(day.act('left', 'strike', 7, 'L7')['strike']['ordinal'], 2)

    def test_no_backdated_strike(self):
        with ClassroomDay() as day:
            day.prepare()
            hit = day.hit('left', 4, 'L4')
            day.close_duet()
            for kind, beat, action in (('strike', 6, 'late'), ('advance', 6, 'back')):
                with self.assertRaises(HttpFailure) as error:
                    day.act('left', kind, beat, action)
                self.assertEqual(error.exception.status, 400)
            proof = day.collect('left')
            self.assertEqual(proof['strikes'], [hit['strike']])
            with self.assertRaises(HttpFailure) as second:
                day.act('left', 'strike', 5, 'late-again')
            self.assertEqual(second.exception.status, 400)
            self.assertEqual(day.collect('left'), proof)
            self.assertEqual(day.open('left')['next_ordinal'], 2)

    def test_close_boundary(self):
        with ClassroomDay() as day:
            day.prepare()
            hit = day.hit('left', 8, 'L8')
            with self.assertRaises(HttpFailure) as open_window:
                day.collect('left', 8, 8)
            self.assertEqual(open_window.exception.status, 409)
            self.assertEqual(open_window.exception.body['error'], 'not_ready')
            with self.assertRaises(HttpFailure) as too_far:
                day.act('left', 'advance', 10, 'past-terminal')
            self.assertEqual(too_far.exception.status, 400)
            day.act('left', 'advance', 9, 'past-last')
            with self.assertRaises(HttpFailure) as sentinel_strike:
                day.act('left', 'strike', 9, 'L9')
            self.assertEqual(sentinel_strike.exception.status, 400)
            self.assertEqual(day.collect('left', 8, 8)['strikes'], [hit['strike']])
            with self.assertRaises(HttpFailure) as invalid_window:
                day.collect('left', 8, 9)
            self.assertEqual(invalid_window.exception.status, 400)
