import argparse
import json
import unittest

from tests.workday import ClassroomDay, HttpFailure


PILOT = {"left": (4, 6, 6), "right": (5, 6)}


def record(day, pattern):
    hits = {seat: [day.hit(seat, beat, f"hit-{index}")
                   for index, beat in enumerate(beats)]
            for seat, beats in pattern.items()}
    day.close_duet()
    return hits


def expect_conflict(check, fn, *args):
    with check.assertRaises(HttpFailure) as rejected:
        fn(*args)
    check.assertEqual(rejected.exception.status, 409)


def legacy_reference(check):
    with ClassroomDay() as day:
        day.prepare()
        record(day, PILOT)
        day.deliver(day.collect("right"))
        check.assertEqual(day.finish("pilot")["status"], "pending")
        check.assertEqual(day.book()["cases"], [])
        day.deliver(day.collect("left"))
        signed = day.finish("pilot")
        check.assertEqual((signed["status"], signed["verdict"]), ("signed", "in_sync"))
        signed_pairs = [[row["beat"], row["ordinal"]] for row in signed["seats"]]
        check.assertEqual(signed_pairs, [[4, 1], [5, 1]])
        visible = {seat: [hit["beat"] for hit in day.reports(seat)["strikes"]]
                   for seat in day.stations}
        check.assertEqual(visible, {seat: list(beats) for seat, beats in PILOT.items()})
        check.assertEqual(day.lookup("pilot"), signed)
        return {"case": "ordinary-reference", "signed_pairs": signed_pairs, "visible": visible}


def scalar_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from scalar_strings(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from scalar_strings(item)


def protected_scenario(check, keeper, pattern, selected):
    with ClassroomDay() as day:
        version = day.save()["version"]
        opening = {"version": version, "class_id": day.sample["class_id"],
                   "seats": day.sample["seats"], "protected_exercise": "duet"}
        day.round_data = day.center.post("/start_round", opening)
        other_round = day.center.post("/start_round", opening)["round_id"]
        for seat in day.stations:
            day.open(seat)
        check.assertEqual(day.finish("pilot")["status"], "pending")
        check.assertEqual(day.book()["cases"], [])
        day.center.stop()
        hits = record(day, pattern)
        scopes = {seat: {"station_id": day.assignment(seat)["station_id"],
                         "exercise_id": "duet"} for seat in day.stations}
        windows = {seat: endpoint.post("/shared_window", scopes[seat])
                   for seat, endpoint in day.stations.items()}
        peer = next(seat for seat in day.stations if seat != keeper)
        day.stations[peer].stop()
        station = day.stations[keeper]
        expect_conflict(check, station.post, "/prepare_shared", {
            **scopes[keeper], "peer_material": windows[keeper]["material"],
        })
        prepared = station.post("/prepare_shared", {
            **scopes[keeper], "peer_material": windows[peer]["material"],
        })
        station.stop()
        day.center.start()

        original = hits["left"][0]
        window = {key: value for key, value in original.items() if key != "strike"}
        window.update(kind="window", report_id="window-2-4", first=2, last=4,
                      strikes=[original["strike"]])
        for report in (original, window):
            expect_conflict(check, day.deliver, report)
        check.assertEqual(day.reports("left")["reports"], [])

        delivery = {"submission_id": "proof", "round_id": day.round_data["round_id"],
                    "exercise_id": "duet", "submission": prepared["submission"]}
        expect_conflict(check, day.center.post, "/submit_shared", {
            **delivery, "round_id": other_round,
        })
        check.assertEqual(day.finish("pilot")["status"], "pending")
        accepted = day.center.post("/submit_shared", delivery)
        check.assertEqual(accepted["submission_id"], "proof")
        check.assertTrue(accepted["receipt_id"])
        signed = day.finish("pilot")
        verdict = "no_shared_beat" if selected is None else "in_sync"
        check.assertEqual((signed["status"], signed["verdict"], signed["version"]),
                          ("signed", verdict, version))
        check.assertEqual([row["seat"] for row in signed["seats"]], day.sample["seats"])
        adopted = set()
        for index, row in enumerate(signed["seats"]):
            seat = row["seat"]
            check.assertEqual(row["window_id"], windows[seat]["window_id"])
            fields = ("strike_id", "beat", "ordinal")
            if selected is None:
                check.assertEqual([row[key] for key in fields], [None, None, None])
            else:
                strike = hits[seat][selected[index]]["strike"]
                check.assertEqual([row[key] for key in fields], [strike[key] for key in fields])
                adopted.add(strike["strike_id"])

        day.center.restart()
        check.assertEqual(day.center.post("/submit_shared", delivery), accepted)
        expect_conflict(check, day.center.post, "/submit_shared", {
            **delivery, "exercise_id": "warmup",
        })
        check.assertEqual(day.lookup("pilot"), signed)
        check.assertEqual(day.book()["cases"], [signed])
        check.assertEqual(day.finish("pilot"), signed)
        unwanted = {report["strike"]["strike_id"] for batch in hits.values() for report in batch}
        public_values = list(scalar_strings([delivery, signed, day.book(),
                                             *(day.reports(seat) for seat in day.stations)]))
        check.assertFalse((unwanted - adopted).intersection(public_values))
        return {"case": "protected", "keeper": keeper, "verdict": verdict,
                "beats": [row["beat"] for row in signed["seats"]], "replay": signed["receipt"]}


def main():
    parser = argparse.ArgumentParser(description="Compare ordinary and shared-beat review")
    parser.add_argument("--protected", action="store_true")
    args = parser.parse_args()
    check = unittest.TestCase()
    if args.protected:
        scenarios = [
            ("left", PILOT, (1, 1)),
            ("right", PILOT, (1, 1)),
            ("left", {"left": (4, 6, 6), "right": (5,)}, None),
            ("right", {"left": (4, 5, 5, 6), "right": (5, 6)}, (1, 0)),
        ]
        results = [protected_scenario(check, *scenario) for scenario in scenarios]
    else:
        results = [legacy_reference(check)]
    for result in results:
        print("POINTWISE_SCENARIO " + json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
