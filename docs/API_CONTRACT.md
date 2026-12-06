# Front-end data contract

This is the JSON the front end expects. If the Python side returns these
shapes, the web pages work without front-end changes. Sample files with this
exact shape live in `frontend/mock/`.

The front end picks its data source with `useMock` in `CONFIG` at the top of
`frontend/js/common.js`. The default, `"auto"`, uses the live API when
`GET /api/health` answers, and the sample files when it doesn't. Add `?mock=0`
or `?mock=1` to a page's URL to force one or the other.

## Conventions

| Thing | Rule |
|---|---|
| Coordinates | `[lat, lon]` everywhere (Leaflet order). **OSRM returns GeoJSON `[lon, lat]`; `src/compare.py` flips it.** |
| Distance | meters, field names end in `_m` |
| Time | seconds for travel time (`duration_s`), milliseconds for compute time (`runtime_ms`) |
| Missing values | `null` (for example, OSRM has no `nodes_explored`) |
| Stop IDs | strings, e.g. `"s1"`. The front end creates them and expects the same IDs back |
| Study area | Toledo, bbox west −83.65, south 41.60, east −83.45, north 41.72 (same as `src/get_map.py`). The front end blocks clicks outside it; `studyArea` in `CONFIG` must match `get_map.py` |

## 1. `GET /api/health`

Tells the front end whether the API and OSRM are running.

```json
{ "status": "ok", "osrm_connected": true }
```

The header badge shows the result: *Live · OSRM connected*, *Live · OSRM
not running*, or *Sample data* when the API doesn't answer.

## 2. `POST /api/optimize`

Finds the best visiting order for the stops with our algorithms **and** with
OSRM, and returns both so the map can draw them side by side.

### Request

```json
{
  "stops": [
    { "id": "s1", "lat": 41.6528, "lon": -83.5379 },
    { "id": "s2", "lat": 41.6450, "lon": -83.5400 },
    { "id": "s3", "lat": 41.6630, "lon": -83.5550 }
  ],
  "algorithm": "astar",
  "metric": "duration",
  "round_trip": false
}
```

| Field | Type | Meaning |
|---|---|---|
| `stops` | array | 2–25 stops. **The first stop is the start.** |
| `algorithm` | `"astar"` \| `"dijkstra"` | Shortest-path algorithm used to build the distance matrix |
| `metric` | `"duration"` \| `"distance"` | What the optimizer minimizes |
| `round_trip` | boolean | `true` = route returns to the start at the end |

### Response (200)

```json
{
  "stops": [
    { "id": "s1", "lat": 41.65251, "lon": -83.53702 }
  ],
  "metric": "duration",
  "round_trip": false,
  "results": {
    "ours": {
      "system": "ours",
      "algorithm": "A* + 2-opt",
      "order": ["s1", "s3", "s2"],
      "distance_m": 4932.0,
      "duration_s": 608.9,
      "runtime_ms": 184.6,
      "nodes_explored": 14532,
      "geometry": [[41.65251, -83.53702], [41.65302, -83.53711]]
    },
    "osrm": {
      "system": "osrm",
      "algorithm": "OSRM trip",
      "order": ["s1", "s2", "s3"],
      "distance_m": 4353.8,
      "duration_s": 506.3,
      "runtime_ms": 11.8,
      "nodes_explored": null,
      "geometry": [[41.65251, -83.53702], [41.65288, -83.53690]]
    }
  }
}
```

`stops` echoes the request, with each stop snapped to the nearest road node.
`label` is optional.

Optional top-level field:

| Field | Type | Meaning |
|---|---|---|
| `comparison_status` | string | A caveat about the comparison, shown under the results table. `src/api.py` sends one when `metric` is `"distance"`, because OSRM always minimizes travel time |

Each item in `results` is a **RouteResult**:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `system` | `"ours"` \| `"osrm"` | yes | Who produced it |
| `algorithm` | string | yes | Display name, e.g. `"A* + 2-opt"` |
| `order` | string[] | yes | Stop IDs in visiting order, each stop once, starting with the start stop. Don't repeat the start for round trips; `geometry` shows the return leg. |
| `distance_m` | number | yes | Total route length |
| `duration_s` | number | yes | Total estimated travel time |
| `runtime_ms` | number | yes | Wall-clock compute time for the whole request |
| `nodes_explored` | integer \| null | yes | Graph nodes popped from the open set, summed over all searches. `null` for OSRM |
| `runtime_breakdown_ms` | object | no | Optional `{ "matrix", "ordering", "path" }` split of `runtime_ms`. Shown when present |
| `geometry` | `[lat, lon][]` | yes | The full driven path, in order, as a polyline |

### Errors

Return a 4xx or 5xx status code with:

```json
{ "error": "Stop s3 is 1450 m from the road graph; choose a point in the Toledo study area" }
```

The front end shows `error` to the user. `src/api.py` uses 400 for bad input
and 502 when OSRM isn't reachable.

## 3. `GET /api/benchmarks`

The charts page reads one **BenchmarkFile**. `python -m src.run_benchmarks`
writes it to `data/benchmarks.json`, and the API serves that file. Until it
exists, the API answers 404 with an `error` message; the page shows it and
offers a link to the sample charts.

To read a static file instead of the API, set `benchmarksFile` in `CONFIG`
(e.g. `"data/benchmarks.json"` inside `frontend/`).

```json
{
  "generated_at": "2026-12-04T22:57:17Z",
  "area": "Toledo, OH (bbox -83.65,41.60,-83.45,41.72)",
  "metric": "duration",
  "osrm_profile": "car",
  "rows": [
    {
      "case_id": "n05-s1",
      "num_stops": 5,
      "seed": 1,
      "system": "ours",
      "algorithm": "A* + 2-opt",
      "distance_m": 19813.9,
      "duration_s": 1232.8,
      "runtime_ms": 394.4,
      "nodes_explored": 34221
    },
    {
      "case_id": "n05-s1",
      "num_stops": 5,
      "seed": 1,
      "system": "osrm",
      "algorithm": "OSRM trip",
      "distance_m": 20831.5,
      "duration_s": 1600.8,
      "runtime_ms": 58.1,
      "nodes_explored": null
    }
  ]
}
```

- **One row per (test case × algorithm).** Every `case_id` needs exactly one
  `osrm` row. The percentage gaps are measured against it.
- Several of our algorithms can share a `case_id` (e.g. `A* + Nearest Neighbor`
  and `A* + 2-opt`). Each `algorithm` name becomes one series in the charts.
- The rows are flat on purpose. In pandas this is
  `df.to_dict(orient="records")`.

## CORS

If the front end is served from a different port than the API (for example,
VS Code Live Server on `:5500`), the API must allow cross-origin requests.
`src/api.py` already sends `Access-Control-Allow-Origin: *`. When the API
serves the front end itself at `http://localhost:8000/`, CORS doesn't apply.
