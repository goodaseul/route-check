"""Reproduce the December review itinerary without calling external providers."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from services import simulation_service as service


class TripConstraintTest(unittest.TestCase):
    def setUp(self):
        def place(cid, kind, seq):
            return dict(contentid=cid, contenttypeid=kind, sequence=seq,
                        title=str(cid), mapx=127.0, mapy=37.5)

        self.trip = {
            "start_date": "2026-12-29", "end_date": "2026-12-30", "transport_mode": "car",
            "days": [
                {"day_number": 1, "date": "2026-12-29",
                 "places": [place(126508, "12", 1), place(2903776, "39", 2)]},
                {"day_number": 2, "date": "2026-12-30", "places": [place(2923488, "38", 1)]},
            ],
        }
        details = {
            126508: {"restdate": "매주 화요일", "usetime": "09:00~17:00"},
            2903776: {"opentimefood": "11:00~22:00"},
            2923488: {"opentime": "09:00~18:00"},
        }
        routes = {(126508, 2903776): (11.24, 41), (2903776, 2923488): (12.12, 41),
                  (2923488, 126508): (1.35, 7), (2903776, 126508): (10, 30)}

        def route(db, origin_id, dest_id, **kwargs):
            distance, minutes = routes[origin_id, dest_id]
            return dict(distance_km=distance, duration_minutes=minutes, estimated_fare=0, source="cache")

        self.details = details
        for mock in (
            patch.object(service, "fetch_detail_intro", side_effect=lambda cid, kind: details[cid]),
            patch.object(service, "get_route_info_with_cache", side_effect=route),
            patch.object(service, "places_cache", {}),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def analyze(self):
        return service.analyze_itinerary(self.trip, None, include_llm=False)

    @staticmethod
    def moves(result):
        return [s["operation"] for s in result["suggestions"]
                if (s.get("operation") or {}).get("type") == "MOVE_PLACE_DAY"]

    def apply(self, day=2, trip=None):
        return service.apply_trip_suggestion({
            "itinerary": trip or self.trip, "action": "MOVE_PLACE_DAY", "contentid": 126508,
            "from_day_number": 1, "to_day_number": day, "suggestion_id": f"move-day-1-{day}-126508",
        }, None)

    def test_rejects_new_source_violation_and_global_bypass(self):
        original = deepcopy(self.trip)
        result = self.analyze()
        self.assertEqual(result["overall_score"], 80)
        self.assertEqual(result["timeline"][0]["schedule"][1]["start_time"], "11:11")
        self.assertEqual(self.moves(result), [])
        self.assertFalse(any((s.get("operation") or {}).get("type") == "OPTIMIZE_TRIP"
                             for s in result["suggestions"]))
        with self.assertRaisesRegex(ValueError, "영업시간"):
            self.apply()
        with self.assertRaisesRegex(ValueError, "영업시간"):
            service.apply_trip_suggestion({"itinerary": self.trip, "action": "OPTIMIZE_TRIP"}, None)
        self.assertEqual(self.trip, original)

    def test_valid_move_preserves_visits_stays_and_overnight_leg(self):
        self.details[2903776]["opentimefood"] = "09:00~22:00"
        original = deepcopy(self.trip)
        moves = self.moves(self.analyze())
        self.assertEqual([(m["contentid"], m["from_day_number"], m["to_day_number"])
                          for m in moves], [(126508, 1, 2)])
        applied = self.apply()
        self.assertEqual(self.trip, original)
        before, after = applied["previous_result"], applied["updated_result"]
        self.assertEqual((before["overall_score"], after["overall_score"]), (80, 95))
        self.assertFalse(any(w["type"] in {"CLOSED_PLACE", "OUT_OF_OPERATING_HOURS"}
                             for w in after["warnings"]))
        for result, transit, distance in [(before, 82, 23.4), (after, 48, 13.5)]:
            visits = [v for day in result["timeline"] for v in day["schedule"]]
            self.assertCountEqual([(v["contentid"], v["stay_duration_minutes"]) for v in visits],
                                  [(126508, 90), (2903776, 60), (2923488, 60)])
            self.assertEqual(result["inter_day_transits"][0]["duration_minutes"], 41)
            self.assertEqual(result["summary"]["total_distance_km"], distance)
            self.assertEqual(result["summary"]["total_transit_time_minutes"], transit)
            self.assertEqual(result["summary"]["total_duration_minutes"], 210 + transit)
        with self.assertRaises(ValueError):
            self.apply(trip=applied["updated_itinerary"])

    def test_skips_late_destination_then_uses_day_three(self):
        self.details[2903776]["opentimefood"] = "09:00~22:00"
        self.trip["days"][1]["places"][0]["visit_start_time"] = "15:00"
        self.trip["end_date"] = "2026-12-31"
        self.trip["days"].append({"day_number": 3, "date": "2026-12-31", "places": []})
        self.assertEqual([m["to_day_number"] for m in self.moves(self.analyze())], [3])
        with self.assertRaisesRegex(ValueError, "영업시간"):
            self.apply(2)
        result = self.apply(3)["updated_result"]
        self.assertEqual(result["timeline"][2]["schedule"][0]["contentid"], 126508)
        self.assertEqual(len(result["inter_day_transits"]), 2)

    def test_stale_destination_and_source_are_rechecked(self):
        self.details[2903776]["opentimefood"] = "09:00~22:00"
        self.assertTrue(self.moves(self.analyze()))
        self.details[126508]["restdate"] = "매주 화요일, 수요일"
        self.assertEqual(self.moves(self.analyze()), [])
        with self.assertRaisesRegex(ValueError, "휴무일"):
            self.apply()
        self.details[126508]["restdate"] = ""
        with self.assertRaisesRegex(ValueError, "변경"):
            self.apply()

    def test_duplicate_destination_is_excluded(self):
        self.details[2903776]["opentimefood"] = "09:00~22:00"
        self.trip["days"][1]["places"] = [deepcopy(self.trip["days"][0]["places"][0])]
        self.assertEqual(self.moves(self.analyze()), [])
        with self.assertRaisesRegex(ValueError, "이미"):
            self.apply()
