import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from tests.workday import ClassroomDay, HttpFailure


def establish_duet(day):
    day.prepare()
    left = day.hit('left', 4, 'L4')
    right = day.hit('right', 5, 'R5')
    day.close_duet()
    return left, right


class RecordsTests(unittest.TestCase):
    def test_restart_and_retry(self):
        with ClassroomDay() as day:
            left, right = establish_duet(day)
            day.deliver_duet()
            original = day.finish('lesson')
            self.assertEqual(original['status'], 'signed')
            self.assertTrue(original['receipt'])
            self.assertEqual([seat['strike_id'] for seat in original['seats']], [
                left['strike']['strike_id'], right['strike']['strike_id'],
            ])
            day.center.restart()
            self.assertEqual(day.finish('lesson'), original)
            with self.assertRaises(HttpFailure) as changed:
                day.finish('lesson', 'warmup')
            self.assertEqual(changed.exception.status, 409)
            self.assertEqual(day.lookup('lesson'), original)
            self.assertEqual(day.book()['cases'], [original])

    def test_pending_restart(self):
        with ClassroomDay() as day:
            left, right = establish_duet(day)
            day.deliver(day.collect('right'))
            pending = day.finish('wait')
            self.assertEqual(pending['status'], 'pending')
            self.assertNotIn('receipt', pending)
            day.center.restart()
            self.assertEqual(day.lookup('wait'), pending)
            self.assertEqual(day.finish('wait'), pending)
            with self.assertRaises(HttpFailure) as mismatch:
                day.finish('wait', 'warmup')
            self.assertEqual(mismatch.exception.status, 409)
            self.assertEqual(day.book()['cases'], [])
            day.deliver(day.collect('left'))
            signed = day.finish('wait')
            self.assertEqual(signed['status'], 'signed')
            self.assertEqual([seat['strike_id'] for seat in signed['seats']], [
                left['strike']['strike_id'], right['strike']['strike_id'],
            ])
            self.assertEqual(day.lookup('wait'), signed)

    def test_pending_lookup(self):
        with ClassroomDay() as day:
            day.prepare()
            with self.assertRaises(HttpFailure) as unknown_exercise:
                day.finish('unknown', 'absent')
            self.assertEqual(unknown_exercise.exception.status, 404)
            with self.assertRaises(HttpFailure) as unknown:
                day.lookup('unknown')
            self.assertEqual(unknown.exception.status, 404)
            self.assertNotIn('receipt', unknown.exception.body)
            with self.assertRaises(HttpFailure) as unknown_class:
                day.center.post('/lookup', {'class_id': 'absent'})
            self.assertEqual(unknown_class.exception.status, 404)
            pending = day.finish('pending')
            self.assertEqual(day.lookup('pending'), pending)
            self.assertEqual(pending['status'], 'pending')
            self.assertNotIn('receipt', pending)
            self.assertEqual(day.book()['cases'], [])

    def test_concurrent_retry(self):
        with ClassroomDay() as day:
            establish_duet(day)
            day.deliver_duet()
            start = Barrier(4)

            def retry():
                start.wait(timeout=10)
                return day.finish('concurrent')

            with ThreadPoolExecutor(max_workers=4) as workers:
                attempts = [workers.submit(retry) for _ in range(4)]
                results = [attempt.result(timeout=15) for attempt in attempts]
            signed = results[0]
            self.assertEqual(signed['status'], 'signed')
            self.assertTrue(signed['receipt'])
            self.assertEqual(results, [signed] * 4)
            self.assertEqual(day.lookup('concurrent'), signed)
            self.assertEqual(day.book()['cases'], [signed])

    def test_reinitialize(self):
        with ClassroomDay() as day:
            left, _ = establish_duet(day)
            receipts = day.deliver_duet()
            user_score = day.save(day.sample['revision'])
            original = day.finish('z-original')
            pending = day.finish('a-early', 'warmup')
            day.center.restart()
            for station in day.stations.values():
                station.restart()
            self.assertEqual(day.center.post('/score_version', {'version': user_score['version']}),
                             user_score)
            self.assertEqual(day.center.post('/round', {'round_id': day.round_data['round_id']}),
                             day.round_data)
            self.assertEqual(day.open('left')['beat'], 7)
            self.assertEqual(day.act('left', 'strike', 4, 'L4'), left)
            self.assertEqual(day.collect('left'), receipts['left']['report'])
            self.assertEqual(day.deliver(day.collect('left')), receipts['left'])
            self.assertEqual(day.lookup('z-original'), original)
            self.assertEqual(day.finish('a-early', 'warmup'), pending)
            self.assertEqual(pending['status'], 'pending')
            self.assertEqual(day.book()['cases'], [original])
            for seat in day.stations:
                day.deliver(day.collect(seat, 1, 2))
            early = day.finish('a-early', 'warmup')
            self.assertEqual(early['verdict'], 'missing')
            self.assertEqual(day.book()['cases'], [early, original])
