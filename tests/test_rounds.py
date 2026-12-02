import unittest

from tests.workday import ClassroomDay, HttpFailure


class RoundTests(unittest.TestCase):
    def test_shared_score(self):
        with ClassroomDay() as day:
            original = day.prepare()
            revised = day.save(day.sample['revision'])
            left = day.open('left')
            right = day.open('right')
            self.assertNotEqual(left['station_id'], right['station_id'])
            self.assertNotEqual(left['assignment_id'], right['assignment_id'])
            self.assertEqual((left['beat'], right['beat']), (1, 1))
            self.assertEqual(left['score'], original['score'])
            self.assertEqual(right['score'], original['score'])
            self.assertEqual(left['score']['exercises'], [
                {'exercise_id': 'warmup', 'first': 1, 'last': 2},
                {'exercise_id': 'duet', 'first': 4, 'last': 6},
            ])
            self.assertNotEqual(revised['version'], original['score']['version'])
            self.assertEqual(day.start_round(revised['version'])['score'], revised)

    def test_revision_reopen(self):
        with ClassroomDay() as day:
            first = day.save()
            day.round_data = day.start_round(first['version'])
            left = day.open('left')
            day.act('left', 'advance', 4, 'left-ready')
            day.save(day.sample['revision'])
            day.center.restart()
            right = day.open('right')
            self.assertEqual(right['score'], first)
            self.assertEqual(right['score']['exercises'][1]['first'], 4)
            day.center.stop()
            day.stations['left'].restart()
            reopened = day.open('left')
            self.assertEqual(reopened['score'], first)
            self.assertEqual(reopened['station_id'], left['station_id'])
            self.assertEqual(reopened['beat'], 4)

    def test_dispatch_rejection(self):
        with ClassroomDay() as day:
            score = day.save()
            with self.assertRaises(HttpFailure) as unknown:
                day.start_round(score['version'] + 1)
            self.assertEqual(unknown.exception.status, 404)
            with self.assertRaises(HttpFailure) as duplicate:
                day.start_round(score['version'], ['left', 'left'])
            self.assertEqual(duplicate.exception.status, 400)
            with self.assertRaises(HttpFailure) as missing:
                day.center.post('/assignment', {'assignment_id': 'assignment-1-1'})
            self.assertEqual(missing.exception.status, 404)
            day.round_data = day.start_round(score['version'])
            self.assertEqual(day.round_data['round_id'], 1)
            with self.assertRaises(HttpFailure) as wrong_seat:
                day.open('right', day.assignment('left'))
            self.assertEqual(wrong_seat.exception.status, 409)
            wrong_round = {**day.assignment('right'), 'round_id': 2}
            with self.assertRaises(HttpFailure) as mismatch:
                day.open('right', wrong_round)
            self.assertEqual(mismatch.exception.status, 409)
            self.assertEqual(day.open('right')['beat'], 1)
            with self.assertRaises(HttpFailure) as replace:
                day.open('right', day.assignment('left'))
            self.assertEqual(replace.exception.status, 409)
            self.assertEqual(day.open('right')['station_id'], day.assignment('right')['station_id'])

    def test_invalid_window(self):
        with ClassroomDay() as day:
            for first, last in ((6, 9), (6, 4), (0, 1), (True, 2), (1, 2.0)):
                with self.subTest(first=first, last=last):
                    bad = {'name': 'invalid', 'beats': 8, 'exercises': [
                        {'exercise_id': 'bad', 'first': first, 'last': last},
                    ]}
                    with self.assertRaises(HttpFailure) as rejected:
                        day.save(bad)
                    self.assertEqual(rejected.exception.status, 400)
            with self.assertRaises(HttpFailure) as unpublished:
                day.center.post('/score_version', {'version': 1})
            self.assertEqual(unpublished.exception.status, 404)

    def test_atomic_score_batch(self):
        with ClassroomDay() as day:
            original = day.save()
            bad = {'name': original['name'], 'beats': 8, 'exercises': [
                {'exercise_id': 'warmup', 'first': 1, 'last': 2},
                {'exercise_id': 'duet', 'first': 6, 'last': 9},
            ]}
            with self.assertRaises(HttpFailure) as rejected:
                day.save(bad)
            self.assertEqual(rejected.exception.status, 400)
            with self.assertRaises(HttpFailure) as missing:
                day.start_round(original['version'] + 1)
            self.assertEqual(missing.exception.status, 404)
            self.assertEqual(day.start_round(original['version'])['score'], original)
            self.assertEqual(day.save(day.sample['revision'])['version'], original['version'] + 1)
