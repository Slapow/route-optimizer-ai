# Backend setup and API connection status

> **Current status:** OSRM is now connected. For the full step-by-step setup
> (Docker commands, graph, API, frontend) jump to the last section,
> "OSRM connection". The sections above are the earlier API update notes.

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
person's own computer, so everyone who runs the API needs their own copy.

### Full setup, in order (Windows)

**A. One-time installs.** Install Docker Desktop. It needs WSL2: if Docker says
WSL is not installed, open PowerShell as administrator, run `wsl --install`,
and restart the computer. Open Docker Desktop and wait until it says it is
running. Use Git Bash for the commands below.

**B. Put the map file in a folder.** Get `toledo.osm.pbf` from Chandana (it is
too big for git; it is the Toledo area clipped to -83.65, 41.60, -83.45, 41.72,
the same box as our graph). Save it in `~/osrm-data/`:

```bash
mkdir -p ~/osrm-data
# copy toledo.osm.pbf into that folder, then:
cd ~/osrm-data
ls            # you should see toledo.osm.pbf
```

**C. Prepare the map for OSRM (one time only).** Run these three commands from
inside `~/osrm-data`, in this order. `MSYS_NO_PATHCONV=1` stops Git Bash from
mangling the paths, and `$(pwd -W)` gives Docker the Windows path of the folder.
The first run downloads the OSRM image, so it takes a few minutes.

```bash
MSYS_NO_PATHCONV=1 docker run -t -v "$(pwd -W):/data" ghcr.io/project-osrm/osrm-backend osrm-extract -p /opt/car.lua /data/toledo.osm.pbf
MSYS_NO_PATHCONV=1 docker run -t -v "$(pwd -W):/data" ghcr.io/project-osrm/osrm-backend osrm-partition /data/toledo.osrm
MSYS_NO_PATHCONV=1 docker run -t -v "$(pwd -W):/data" ghcr.io/project-osrm/osrm-backend osrm-customize /data/toledo.osrm
```

**D. Start the OSRM server** (every time; leave this window open):

```bash
cd ~/osrm-data
MSYS_NO_PATHCONV=1 docker run -t -i -p 5000:5000 -v "$(pwd -W):/data" ghcr.io/project-osrm/osrm-backend osrm-routed --algorithm mld /data/toledo.osrm
```

Check it in a browser:
`http://localhost:5000/route/v1/driving/-83.54,41.65;-83.50,41.68` should
return JSON starting with `"code":"Ok"`. If Docker says port 5000 is already
allocated, an OSRM container is already running; that is fine.

**E. Build the road graph (one time),** from the repository root, in a new
Git Bash window with the venv active:

```bash
python -m venv venv
source venv/Scripts/activate
pip install -r requirements.txt
python src/get_map.py
```

**F. Start the API** (leave it open) and check it:

```bash
python -m src.api
```

The startup text should say `OSRM: connected`. Then open
`http://localhost:8000/api/health`; it should show
`{"status": "ok", "osrm_connected": true}`.

**G. Open the live frontend:** `http://localhost:8000/?mock=0`, and pick stops
inside Toledo. Benchmark charts: `http://localhost:8000/benchmarks.html?mock=0`.

Use the `OSRM_URL` environment variable if OSRM runs somewhere other than
`http://localhost:5000`.

If OSRM is not running, `/api/optimize` answers HTTP 502 with a clear message.

Real benchmark data: with OSRM running, `python -m src.run_benchmarks` (options:
`--sizes 5 10 15 --seeds 5`) writes `data/benchmarks.json`, which the API serves
at `/api/benchmarks`. Open `http://localhost:8000/benchmarks.html?mock=0` to see
the charts. OSRM's trip service minimizes travel time, so the benchmark uses the
`duration` metric, one-way trips with a fixed start.
