## What this update fixes

The server now handles connections in separate threads. A browser connection
that has opened but not sent a request no longer holds up all other requests.
An in-progress route calculation also no longer blocks a health check. Idle
socket operations time out after 15 seconds. This is an inactivity timeout,
not a limit on the time a routing algorithm can spend computing.

The server still binds to this computer only, at `127.0.0.1:8000`.
It is intended for the local class demonstration.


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

Keep that terminal open. 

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
