import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from routers.search import router
from schemas.simulation import SimulationPlaceInput


class ReviewValidationTest(unittest.TestCase):
    def test_invalid_search_is_rejected_before_tour_api(self):
        app = FastAPI()
        app.include_router(router)
        with TestClient(app) as client:
            for params in [{"keyword": "  "}, {"numOfRows": 0}, {"numOfRows": 101}, {"pageNo": 0}]:
                with self.subTest(params=params):
                    response = client.get("/api/search", params={"keyword": "경복궁", **params})
                    self.assertEqual(response.status_code, 422)

    def test_invalid_visit(self):
        for sequence, stay in [(0, 60), (1, -1), (1, 1441)]:
            with self.subTest(sequence=sequence, stay=stay), self.assertRaises(ValidationError):
                SimulationPlaceInput(sequence=sequence, contentid=10, stay_duration_minutes=stay)

    def test_restaurant_uses_its_own_closed_day_field(self):
        from unittest.mock import patch
        from services import simulation_service as service

        place = {"contentid": 12, "contenttypeid": "39"}
        trip = {"days": [
            {"day_number": 1, "date": "2026-12-28", "places": [place]},
            {"day_number": 2, "date": "2026-12-29", "places": []},
            {"day_number": 3, "date": "2026-12-30", "places": []},
        ]}
        with patch.object(service, "fetch_detail_intro", return_value={"restdatefood": "매주 화요일"}) as detail:
            self.assertEqual(service.find_open_day_number(trip, 12, 1), 3)
            detail.assert_called_once_with(12, "39")


class TransitOutageTest(unittest.TestCase):
    def test_disabled_and_auth_failure_do_not_retry_or_cache_estimates(self):
        from threading import Event
        from unittest.mock import MagicMock, patch
        from services import route_service as route

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        args = (db, 1, 37.58, 126.98, 2, 37.50, 127.03, "public")
        with patch.object(route, "ODSAY_API_KEY", "dummy"), patch.object(
            route, "_odsay_auth_failed", Event()
        ), patch.object(route.requests, "get") as get:
            with patch.object(route, "ODSAY_ENABLED", False):
                self.assertEqual(route.get_route_info_with_cache(*args)["source"], "heuristics")
                get.assert_not_called()
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"error": [{"message": "[ApiKeyAuthFailed]", "code": 500}]}
            with patch.object(route, "ODSAY_ENABLED", True):
                for _ in range(2):
                    result = route.get_route_info_with_cache(*args)
                    self.assertEqual(result["source"], "heuristics")
                    self.assertGreater(result["duration_minutes"], 0)
                get.assert_called_once()
            db.add.assert_not_called()

    def test_car_analysis_does_not_query_transit(self):
        from unittest.mock import MagicMock, patch
        from services import simulation_service as service

        places = [dict(sequence=i, contentid=i, title=str(i), mapx=127.0, mapy=37.5+i/100)
                  for i in (1, 2)]
        with patch.object(service, "fetch_detail_intro", return_value={}), patch.object(
            service, "get_route_info_with_cache", return_value=dict(distance_km=2, duration_minutes=6, source="api")
        ) as route:
            service.calculate_day_timeline(places, "2027-01-06", MagicMock(), "car")
            self.assertEqual([c.kwargs["transport_mode"] for c in route.call_args_list], ["car"])
