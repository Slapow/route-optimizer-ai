"""OSRM client and benchmark generator tests. No real OSRM server is needed."""
import json
import unittest
from unittest.mock import MagicMock, patch

import requests

from src.compare import OsrmError, osrm_available, osrm_trip
from src.run_benchmarks import build_benchmark_file
from test_backend import fixture, stops


def fake_response(body, status=200):
    response = MagicMock()
    response.status_code = status
    response.json.return_value = body
    return response


OSRM_BODY = {
    "code": "Ok",
    # Input order s1, s2, s3. OSRM visits s1, then s3, then s2.
    "waypoints": [{"waypoint_index": 0}, {"waypoint_index": 2}, {"waypoint_index": 1}],
    "trips": [{"distance": 5438.9, "duration": 418.3,
               "geometry": {"coordinates": [[-83.54, 41.65], [-83.52, 41.66], [-83.50, 41.68]]}}],
}
STOPS = [{"id": "s1", "lat": 41.65, "lon": -83.54},
         {"id": "s2", "lat": 41.68, "lon": -83.50},
         {"id": "s3", "lat": 41.66, "lon": -83.52}]


class OsrmTripTests(unittest.TestCase):
    def test_order_units_and_lat_lon_flip(self):
        with patch("src.compare.requests.get", return_value=fake_response(OSRM_BODY)) as get:
            result = osrm_trip(STOPS, round_trip=False, base_url="http://osrm.test")
        url = get.call_args.args[0]
        params = get.call_args.kwargs["params"]
        # OSRM wants lon,lat in the URL.
        self.assertTrue(url.startswith("http://osrm.test/trip/v1/driving/-83.5400000,41.6500000;"))
        self.assertEqual((params["source"], params["roundtrip"], params["destination"]),
                         ("first", "false", "any"))
        self.assertEqual(result["system"], "osrm")
        self.assertEqual(result["algorithm"], "OSRM trip")
        self.assertEqual(result["order"], ["s1", "s3", "s2"])
        self.assertEqual((result["distance_m"], result["duration_s"]), (5438.9, 418.3))
        self.assertIsNone(result["nodes_explored"])
        self.assertGreaterEqual(result["runtime_ms"], 0)
        # Geometry comes back as [lat, lon] for the frontend.
        self.assertEqual(result["geometry"][0], [41.65, -83.54])
        self.assertEqual(result["geometry"][-1], [41.68, -83.50])

    def test_round_trip_request(self):
        with patch("src.compare.requests.get", return_value=fake_response(OSRM_BODY)) as get:
            osrm_trip(STOPS, round_trip=True, base_url="http://osrm.test")
        params = get.call_args.kwargs["params"]
        self.assertEqual((params["source"], params["roundtrip"]), ("first", "true"))
        self.assertNotIn("destination", params)

    def test_failures_become_osrm_errors(self):
        with patch("src.compare.requests.get", side_effect=requests.ConnectionError("down")):
            with self.assertRaisesRegex(OsrmError, "not reachable"):
                osrm_trip(STOPS)
        bad = fake_response({"code": "NoSegment", "message": "Could not find a matching segment"}, 400)
        with patch("src.compare.requests.get", return_value=bad):
            with self.assertRaisesRegex(OsrmError, "matching segment"):
                osrm_trip(STOPS)
        not_json = fake_response(None)
        not_json.json.side_effect = ValueError("no json")
        with patch("src.compare.requests.get", return_value=not_json):
            with self.assertRaisesRegex(OsrmError, "not JSON"):
                osrm_trip(STOPS)
        with self.assertRaises(ValueError):
            osrm_trip(STOPS[:1])
        with self.assertRaises(ValueError):
            osrm_trip([dict(STOPS[0], lat=float("nan")), STOPS[1]])

    def test_start_must_stay_first(self):
        body = dict(OSRM_BODY, waypoints=[{"waypoint_index": 1}, {"waypoint_index": 0}, {"waypoint_index": 2}])
        with patch("src.compare.requests.get", return_value=fake_response(body)):
            with self.assertRaisesRegex(OsrmError, "first stop"):
                osrm_trip(STOPS)

    def test_availability_check(self):
        with patch("src.compare.requests.get", return_value=fake_response({}, 200)):
            self.assertTrue(osrm_available("http://osrm.test"))
        with patch("src.compare.requests.get", side_effect=requests.ConnectionError("down")):
            self.assertFalse(osrm_available("http://osrm.test"))


class BenchmarkGeneratorTests(unittest.TestCase):
    def test_builds_the_benchmark_file_format(self):
        graph = fixture()

        def fake_osrm(snapped, round_trip):
            self.assertFalse(round_trip)
            return {"system": "osrm", "algorithm": "OSRM trip", "order": [s["id"] for s in snapped],
                    "distance_m": 300.0, "duration_s": 30.0, "runtime_ms": 2.0,
                    "nodes_explored": None, "geometry": [[s["lat"], s["lon"]] for s in snapped]}

        with patch("src.run_benchmarks.osrm_trip", side_effect=fake_osrm):
            result = build_benchmark_file(graph, sizes=[3], seeds=2)
        self.assertEqual(set(result), {"generated_at", "area", "metric", "osrm_profile", "rows"})
        self.assertEqual(result["metric"], "duration")
        self.assertEqual(len(result["rows"]), 6)             # 2 cases x (NN, 2-opt, OSRM)
        for case_id in ("n03-s1", "n03-s2"):
            rows = [r for r in result["rows"] if r["case_id"] == case_id]
            self.assertEqual(sorted(r["system"] for r in rows), ["osrm", "ours", "ours"])
            self.assertEqual({r["num_stops"] for r in rows}, {3})
        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
