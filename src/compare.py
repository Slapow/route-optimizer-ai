"""OSRM client: ask a local OSRM server for its best stop order and return it
as a RouteResult (the shape documented in docs/API_CONTRACT.md).

OSRM must be running on the same Toledo bounding box as our graph, e.g.
    osrm-routed --algorithm mld /data/toledo.osrm      (default http://localhost:5000)
Set the OSRM_URL environment variable to use a different address.

Conventions: our code uses [lat, lon]; OSRM uses [lon, lat]. All flipping
happens in this file, so callers only ever see [lat, lon].
"""
import math
import os
from time import perf_counter

import requests

OSRM_URL = os.environ.get("OSRM_URL", "http://localhost:5000")
TIMEOUT_S = 30


class OsrmError(Exception):
    """OSRM could not answer: server not running, or it found no route."""


def osrm_available(base_url=None):
    """True if an OSRM server answers at base_url (used by /api/health)."""
    url = (base_url or OSRM_URL).rstrip("/") + "/route/v1/driving/-83.54,41.65;-83.50,41.68"
    try:
        return requests.get(url, params={"overview": "false"}, timeout=3).status_code == 200
    except requests.RequestException:
        return False


def osrm_trip(stops, round_trip=False, base_url=None):
    """Ask OSRM's /trip service for a stop order, starting at stops[0].

    stops: list of {"id", "lat", "lon"} (same list we use for our own route).
    Returns a RouteResult dict with system "osrm". Raises OsrmError on failure.
    OSRM's trip service minimizes travel TIME, so it is a fair reference for
    the "duration" metric only.
    """
    if len(stops) < 2:
        raise ValueError("OSRM needs at least 2 stops")
    ids = [stop["id"] for stop in stops]
    for stop in stops:
        if not (math.isfinite(stop["lat"]) and math.isfinite(stop["lon"])):
            raise ValueError("Stop coordinates must be finite numbers")

    # OSRM wants lon,lat pairs separated by semicolons.
    coords = ";".join("%.7f,%.7f" % (stop["lon"], stop["lat"]) for stop in stops)
    url = (base_url or OSRM_URL).rstrip("/") + "/trip/v1/driving/" + coords
    params = {
        "source": "first",                      # the first stop is the fixed start
        "roundtrip": "true" if round_trip else "false",
        "geometries": "geojson",
        "overview": "full",
        "steps": "false",
    }
    if not round_trip:
        params["destination"] = "any"           # open route: free end point

    started = perf_counter()
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT_S)
    except requests.RequestException as exc:
        raise OsrmError("OSRM is not reachable at %s. Start the OSRM server first (%s)"
                        % (base_url or OSRM_URL, exc.__class__.__name__)) from exc
    runtime_ms = (perf_counter() - started) * 1000

    try:
        body = response.json()
    except ValueError as exc:
        raise OsrmError("OSRM returned something that is not JSON (HTTP %d)" % response.status_code) from exc
    if response.status_code != 200 or body.get("code") != "Ok":
        raise OsrmError("OSRM could not build a trip: %s" % (body.get("message") or body.get("code")))

    trip = body["trips"][0]
    waypoints = body["waypoints"]               # same order as the request
    if len(waypoints) != len(ids):
        raise OsrmError("OSRM returned a different number of stops than we sent")
    # waypoint_index = position of that input stop inside the trip.
    position = {}
    for stop_id, waypoint in zip(ids, waypoints):
        position[stop_id] = waypoint["waypoint_index"]
    order = sorted(ids, key=lambda stop_id: position[stop_id])
    if order[0] != ids[0]:
        raise OsrmError("OSRM did not start the trip at the first stop")

    geometry = [[lat, lon] for lon, lat in trip["geometry"]["coordinates"]]
    return {
        "system": "osrm",
        "algorithm": "OSRM trip",
        "order": order,
        "distance_m": float(trip["distance"]),
        "duration_s": float(trip["duration"]),
        "runtime_ms": runtime_ms,
        "nodes_explored": None,
        "geometry": geometry,
    }
