# Backend setup and API connection status

This update is based on main snapshot `e652d12e33916515fbfabff518ba3552ecfd16b6`.
It changes only `src/api.py`, `tests/test_api.py`, and this document.
No frontend, map-loading, or optimizer files are replaced.

## What this update fixes

The server now handles connections in separate threads. A browser connection
that has opened but not sent a request no longer holds up all other requests.
An in-progress route calculation also no longer blocks a health check. Idle
socket operations time out after 15 seconds. This is an inactivity timeout,
not a limit on the time a routing algorithm can spend computing.

The server still binds to this computer only, at `127.0.0.1:8000`.
It is intended for the local class demonstration.

## What it does not fix yet

The API still returns `results.osrm: null`. The original frontend's documented
contract requires a complete OSRM RouteResult and rejects null. This update
does not claim the original frontend can display a live route yet.

The missing work is the OSRM adapter: making genuine requests to the team's
OSRM server and converting its results into the existing frontend contract.
Starting OSRM by itself will not connect it automatically; the API currently
contains no OSRM client. Do not insert sample numbers to bypass the contract.

The original frontend also starts in Chicago and defaults to mock mode.
The frontend owner can decide how to update those defaults. No frontend
source changes are required just to switch to live mode: append `?mock=0`.
With that switch, select points in Toledo rather than the Chicago sample stops.
Even with valid Toledo stops, the null OSRM response remains a blocker.

## Install this update safely in your existing clone

1. Stop the running API terminal with Ctrl+C.
2. In GitHub Desktop, switch to main, Fetch origin, and Pull origin if offered.
   If asked about uncommitted work on your previous branch, leave that work on
   the previous branch. Do not discard it. If a conflict or unfamiliar prompt
   appears, resolve it before continuing or ask for help.
3. Create a new branch from updated main named `backend-api-followup`.
4. Copy the three files from this ZIP into their matching project locations.
   If main has newer edits to either Python file than the snapshot above,
   review the differences before replacing it.
5. Run the tests below. Commit only these three files on the new branch.
6. Push the branch and open a pull request into main for review.

Suggested PR title: `Prevent API loading stalls and document backend startup`.

Suggested PR description:

> Uses threaded request handling so idle browser connections and active route
> calculations do not block health checks or static file requests. Adds two
> HTTP regression tests and backend startup documentation. No frontend changes.
> OSRM integration remains pending; the original frontend still requires a
> complete OSRM result for live route display.

## Run locally (Windows PowerShell, from repository root)

If the existing environment and graph are already working, skip setup and go
straight to the test command. On a fresh clone:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/get_map.py
```

The graph command generates `data/graph.graphml`. It is intentionally ignored
by Git and is not distributed in the source ZIP.

Run all tests:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

There are now 27 tests. In the preparation environment, 26 passed and the
OSMnx integration test was skipped because that dependency was unavailable.
With the project's dependencies installed, that test should run too.
The new tests use real localhost HTTP requests and controlled synthetic
routing inputs. The actual Toledo graph was not retested during this update.

Run the real-graph backend/optimizer check:

```powershell
.\.venv\Scripts\python.exe -m src.demo_backend
```

This demo checks A* and Dijkstra costs in the local graph. Its closing message
describes the demo's scope; it does not check whether a separate API process
is running.

Start the server:

```powershell
.\.venv\Scripts\python.exe -m src.api
```

Keep that terminal open. The original README's `python main.py` command does
not start this server because main.py is still empty.

Open `http://localhost:8000/api/health`. Expected:

```json
{"status": "ok", "osrm_connected": false}
```

Open `http://localhost:8000/` to see the unchanged frontend in its default
sample-data mode. `http://localhost:8000/index.html?mock=0` selects live requests,
but full route display will still fail until OSRM results are implemented.

The benchmark endpoint returns 404 until genuine results exist at
`data/benchmarks.json`. The demo benchmark JSON is synthetic and is not a
substitute for measured results.

## Ask the map/OSRM teammate for this information

Suggested message:

> My backend is merged into main. You mentioned OSRM is running locally. Could
> you send the exact address/port, the commands or Docker setup to run it on my
> computer, and which map dataset and routing profile it uses? I need to connect
> the API to it so the frontend gets real OSRM results.

`localhost` always refers to the computer making the request. A server running
only on your teammate's localhost is not automatically reachable from your
computer. Prefer reproducing their local setup, or obtain an address that is
actually reachable from the machine running the Python API. No GitHub changes
make one teammate's local service available to everyone else automatically.

Before benchmarking, agree on the map area, profile, route objective, fixed
start/end behavior, and return-to-start setting. The backend adapter must
preserve [lat, lon] for the frontend and translate OSRM's coordinate order.
OSRM request latency must be measured separately from our own routing runtime.

## Reference

Python documents threaded HTTP handling specifically for browser pre-opened
connections: https://docs.python.org/3.12/library/http.server.html

## OSRM connection (added)

`src/compare.py` is the OSRM client. For every `POST /api/optimize` the API asks
OSRM's `/trip` service (fixed first stop) and returns the answer as
`results.osrm`, with coordinates flipped to `[lat, lon]`. OSRM runs on each
person's own computer, so everyone who runs the API needs their own copy:

1. Prepare the Toledo data once with the `osrm-extract`, `osrm-partition` and
   `osrm-customize` steps (car profile) on `toledo.osm.pbf`, which is clipped to
   the same bounding box as the graph: -83.65, 41.60, -83.45, 41.72.
2. Start it: `osrm-routed --algorithm mld toledo.osrm` (port 5000). Use the
   `OSRM_URL` environment variable if it runs somewhere else.
3. Start the API with `python -m src.api`. The startup text says whether OSRM
   is connected, and `/api/health` reports `osrm_connected`.
4. Open `http://localhost:8000/?mock=0` and pick stops inside Toledo.

If OSRM is not running, `/api/optimize` answers HTTP 502 with a clear message.

Real benchmark data: with OSRM running, `python -m src.run_benchmarks` (options:
`--sizes 5 10 15 --seeds 5`) writes `data/benchmarks.json`, which the API serves
at `/api/benchmarks`. Open `http://localhost:8000/benchmarks.html?mock=0` to see
the charts. OSRM's trip service minimizes travel time, so the benchmark uses the
`duration` metric, one-way trips with a fixed start.
