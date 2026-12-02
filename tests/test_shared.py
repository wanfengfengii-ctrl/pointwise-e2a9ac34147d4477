import unittest

from tests.workday import ClassroomDay, HttpFailure


PILOT = {"left": (4, 6, 6), "right": (5, 6)}


def expect_conflict(check, fn, *args):
    with check.assertRaises(HttpFailure) as rejected:
        fn(*args)
    check.assertEqual(rejected.exception.status, 409)


def record(day, pattern):
    hits = {seat: [day.hit(seat, beat, f"hit-{index}")
                   for index, beat in enumerate(beats)]
            for seat, beats in pattern.items()}
    day.close_duet()
    return hits


def start_protected(day, exercise_id="duet", seats=None):
    version = day.save()["version"]
    day.round_data = day.center.post("/start_round", {
        "version": version, "class_id": day.sample["class_id"],
        "seats": day.sample["seats"] if seats is None else seats,
        "protected_exercise": exercise_id,
    })
    for seat in day.stations:
        day.open(seat)
    return version


def scope(day, seat, exercise_id="duet"):
    return {"station_id": day.assignment(seat)["station_id"],
            "exercise_id": exercise_id}


def materials(day, exercise_id="duet"):
    return {seat: endpoint.post("/shared_window", scope(day, seat, exercise_id))
            for seat, endpoint in day.stations.items()}


def submit(day, station, exercise_id, peer_material, submission_id="proof"):
    prepared = station.post("/prepare_shared", {
        **scope(day, "left"), "peer_material": peer_material,
    })
    return day.center.post("/submit_shared", {
        "submission_id": submission_id, "round_id": day.round_data["round_id"],
        "exercise_id": exercise_id, "submission": prepared["submission"],
    })


class SharedWindowTests(unittest.TestCase):
    def test_overlap_rejected(self):
        with ClassroomDay() as day:
            score = day.save()
            for exercise, first, last in (("duet", 3, 4), ("duet", 6, 8), ("duet", 2, 7)):
                with self.subTest(first=first, last=last):
                    bad = {"name": "overlap", "beats": 8, "exercises": [
                        {"exercise_id": "warmup", "first": 1, "last": 2},
                        {"exercise_id": "other", "first": 3, "last": 4},
                        {"exercise_id": "duet", "first": 2, "last": 7},
                    ]}
                    version = day.save(bad)["version"]
                    with self.assertRaises(HttpFailure) as rejected:
                        day.center.post("/start_round", {
                            "version": version, "class_id": "c",
                            "seats": ["left", "right"], "protected_exercise": "duet",
                        })
                    self.assertEqual(rejected.exception.status, 409)
            with self.assertRaises(HttpFailure) as absent:
                day.center.post("/start_round", {
                    "version": score["version"], "class_id": "c",
                    "seats": ["left", "right"], "protected_exercise": "absent",
                })
            self.assertEqual(absent.exception.status, 404)

    def test_window_not_closed(self):
        with ClassroomDay() as day:
            start_protected(day)
            for seat in day.stations:
                day.hit(seat, 6 if seat == "right" else 4, f"{seat}-early")
            expect_conflict(
                self, day.stations["left"].post, "/shared_window",
                scope(day, "left"),
            )
            day.act("left", "advance", 7, "past")
            first = day.stations["left"].post("/shared_window", scope(day, "left"))
            self.assertEqual(first, day.stations["left"].post("/shared_window", scope(day, "left")))
            expect_conflict(self, day.stations["left"].post, "/shared_window", {
                "station_id": day.assignment("left")["station_id"], "exercise_id": "warmup",
            })

    def test_prepare_requires_peer_material(self):
        with ClassroomDay() as day:
            start_protected(day)
            record(day, PILOT)
            windows = materials(day)
            expect_conflict(self, day.stations["left"].post, "/prepare_shared", {
                **scope(day, "left"), "peer_material": windows["left"]["material"],
            })
            prepared = day.stations["left"].post("/prepare_shared", {
                **scope(day, "left"), "peer_material": windows["right"]["material"],
            })
            self.assertTrue(prepared["submission"])
            self.assertEqual(day.stations["left"].post("/prepare_shared", {
                **scope(day, "left"), "peer_material": windows["right"]["material"],
            }), prepared)

    def test_shared_beat_signs(self):
        with ClassroomDay() as day:
            version = start_protected(day)
            hits = record(day, PILOT)
            windows = materials(day)
            prepared = day.stations["left"].post("/prepare_shared", {
                **scope(day, "left"), "peer_material": windows["right"]["material"],
            })
            day.finish("pilot")
            accepted = day.center.post("/submit_shared", {
                "submission_id": "proof", "round_id": day.round_data["round_id"],
                "exercise_id": "duet", "submission": prepared["submission"],
            })
            signed = day.finish("pilot")
            self.assertEqual((signed["status"], signed["verdict"]), ("signed", "in_sync"))
            self.assertEqual(signed["version"], version)
            self.assertEqual([row["seat"] for row in signed["seats"]], day.sample["seats"])
            for index, row in enumerate(signed["seats"]):
                seat = row["seat"]
                self.assertEqual(row["window_id"], windows[seat]["window_id"])
                strike = hits[seat][1]["strike"]
                self.assertEqual((row["strike_id"], row["beat"], row["ordinal"]),
                                 (strike["strike_id"], 6, 2))
            day.center.restart()
            self.assertEqual(day.center.post("/submit_shared", {
                "submission_id": "proof", "round_id": day.round_data["round_id"],
                "exercise_id": "duet", "submission": prepared["submission"],
            }), accepted)
            self.assertEqual(day.lookup("pilot"), signed)
            self.assertEqual(day.book()["cases"], [signed])

    def test_no_shared_beat(self):
        with ClassroomDay() as day:
            start_protected(day)
            record(day, {"left": (4, 6, 6), "right": (5,)})
            windows = materials(day)
            prepared = day.stations["right"].post("/prepare_shared", {
                **scope(day, "right"), "peer_material": windows["left"]["material"],
            })
            day.center.post("/submit_shared", {
                "submission_id": "empty", "round_id": day.round_data["round_id"],
                "exercise_id": "duet", "submission": prepared["submission"],
            })
            signed = day.finish("pilot")
            self.assertEqual((signed["status"], signed["verdict"]), ("signed", "no_shared_beat"))
            for row in signed["seats"]:
                self.assertEqual((row["strike_id"], row["beat"], row["ordinal"]),
                                 (None, None, None))
            self.assertEqual(len({row["window_id"] for row in signed["seats"]}), 2)
            self.assertEqual(day.lookup("pilot"), signed)

    def test_earliest_common_beat(self):
        with ClassroomDay() as day:
            start_protected(day)
            hits = record(day, {"left": (4, 5, 5, 6), "right": (5, 6)})
            windows = materials(day)
            prepared = day.stations["left"].post("/prepare_shared", {
                **scope(day, "left"), "peer_material": windows["right"]["material"],
            })
            day.center.post("/submit_shared", {
                "submission_id": "five", "round_id": day.round_data["round_id"],
                "exercise_id": "duet", "submission": prepared["submission"],
            })
            signed = day.finish("pilot")
            self.assertEqual([row["beat"] for row in signed["seats"]], [5, 5])
            self.assertEqual([row["ordinal"] for row in signed["seats"]], [2, 1])
            self.assertEqual(
                [row["strike_id"] for row in signed["seats"]],
                [hits["left"][1]["strike"]["strike_id"],
                 hits["right"][0]["strike"]["strike_id"]],
            )

    def test_submission_conflicts_and_pending(self):
        with ClassroomDay() as day:
            start_protected(day)
            record(day, PILOT)
            windows = materials(day)
            prepared = day.stations["left"].post("/prepare_shared", {
                **scope(day, "left"), "peer_material": windows["right"]["material"],
            })
            other_round = day.center.post("/start_round", {
                "version": day.save()["version"], "class_id": "other",
                "seats": ["a", "b"],
            })["round_id"]
            delivery = {
                "submission_id": "proof", "round_id": day.round_data["round_id"],
                "exercise_id": "duet", "submission": prepared["submission"],
            }
            expect_conflict(self, day.center.post, "/submit_shared", {
                **delivery, "round_id": other_round,
            })
            expect_conflict(self, day.center.post, "/submit_shared", {
                **delivery, "exercise_id": "warmup",
            })
            accepted = day.center.post("/submit_shared", delivery)
            self.assertTrue(accepted["receipt_id"])
            expect_conflict(self, day.center.post, "/submit_shared", {
                **delivery, "submission": prepared["submission"] + "x",
            })
            self.assertEqual(day.finish("pilot")["status"], "signed")
            signed = day.finish("pilot")
            self.assertEqual(day.finish("pilot"), signed)
            with self.assertRaises(HttpFailure) as changed:
                day.center.post("/finish", {
                    "request_id": "pilot", "round_id": day.round_data["round_id"],
                    "exercise_id": "warmup",
                })
            self.assertEqual(changed.exception.status, 409)

    def test_legacy_receive_guard(self):
        with ClassroomDay() as day:
            start_protected(day)
            strike = day.hit("left", 4, "L4")
            day.hit("right", 5, "R5")
            day.close_duet()
            window = {
                key: value for key, value in strike.items() if key != "strike"
            }
            window.update(kind="window", report_id="window-1-4", first=1, last=4,
                          strikes=[strike["strike"]])
            for report in (strike, window):
                expect_conflict(self, day.deliver, report)
            self.assertEqual(day.reports("left")["reports"], [])
            self.assertEqual(day.finish("pilot")["status"], "pending")
            self.assertEqual(day.book()["cases"], [])

    def test_ordinary_round_unchanged(self):
        with ClassroomDay() as day:
            day.prepare()
            self.assertNotIn("protected_exercise", day.round_data)
            day.hit("left", 4, "L4")
            day.hit("right", 5, "R5")
            day.close_duet()
            day.deliver_duet()
            signed = day.finish("ordinary")
            self.assertEqual((signed["status"], signed["verdict"]), ("signed", "in_sync"))
            self.assertEqual([row["beat"] for row in signed["seats"]], [4, 5])

    def test_disclosure_limits(self):
        with ClassroomDay() as day:
            start_protected(day)
            hits = record(day, PILOT)
            windows = materials(day)
            prepared = day.stations["left"].post("/prepare_shared", {
                **scope(day, "left"), "peer_material": windows["right"]["material"],
            })
            day.center.post("/submit_shared", {
                "submission_id": "proof", "round_id": day.round_data["round_id"],
                "exercise_id": "duet", "submission": prepared["submission"],
            })
            signed = day.finish("pilot")
            adopted = {row["strike_id"] for row in signed["seats"]}
            all_ids = {report["strike"]["strike_id"]
                       for batch in hits.values() for report in batch}
            visible = set()

            def walk(value):
                if isinstance(value, str):
                    visible.add(value)
                elif isinstance(value, list):
                    for item in value:
                        walk(item)
                elif isinstance(value, dict):
                    for key, item in value.items():
                        visible.add(key)
                        walk(item)

            for payload in (prepared, signed, day.lookup("pilot"), day.book(),
                            windows, *(day.reports(seat) for seat in day.stations)):
                walk(payload)
            self.assertFalse((all_ids - adopted) & visible)
            self.assertFalse(any("hit-" in value for value in visible))


if __name__ == '__main__':
    unittest.main()
