"""Produce REAL benchmark results: our A* + optimizer vs. OSRM on random stops.

Needs the road graph (python src/get_map.py) and the OSRM server running on the
same area. Run from the project root:

    python -m src.run_benchmarks                       # 5, 10 and 15 stops, 5 seeds each
    python -m src.run_benchmarks --sizes 5 10 --seeds 3

It writes data/benchmarks.json, which the API serves at GET /api/benchmarks and
the frontend charts page reads. Every case is a one-way trip with a fixed start
and the "duration" metric, because OSRM's trip service minimizes travel time and
the chart format cannot mix one-way and round-trip cases.
"""
import argparse
import json
import random
from pathlib import Path

from src.benchmark_optimizer import run_benchmarks
from src.compare import OsrmError, osrm_available, osrm_trip
from src.distance_matrix import build_matrices

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "benchmarks.json"
AREA = "Toledo, OH (bbox -83.65,41.60,-83.45,41.72)"


def pick_nodes(graph, count, rng):
    """Random distinct intersections (3+ roads meet), so stops sit on real streets."""
    candidates = [n for n, d in graph.nodes(data=True) if int(d.get("street_count", 0)) >= 3]
    if len(candidates) < count:           # tiny or odd graphs: fall back to any node
        candidates = list(graph.nodes)
    return rng.sample(candidates, count)


def build_cases(graph, sizes, seeds, algorithm="astar"):
    cases = []
    for size in sizes:
        for seed in range(1, seeds + 1):
            rng = random.Random(size * 1000 + seed)       # repeatable cases
            nodes = pick_nodes(graph, size, rng)
            stops = []
            for i, node in enumerate(nodes):
                data = graph.nodes[node]
                stops.append({"id": "s%d" % (i + 1), "lat": float(data["y"]), "lon": float(data["x"])})
            matrices = build_matrices(graph, stops, algorithm, "duration", node_ids=nodes)
            osrm = osrm_trip(matrices["stops"], False)
            cases.append({
                "case_id": "n%02d-s%d" % (size, seed),
                "seed": seed,
                "request": {"stops": matrices["stops"], "algorithm": algorithm,
                            "metric": "duration", "round_trip": False},
                "distance_matrix": matrices["distance_matrix"],
                "duration_matrix": matrices["duration_matrix"],
                "paths": matrices["paths"],
                "osrm_result": osrm,
                "nodes_explored": matrices["nodes_explored"],
                # time to build the matrices and road paths, added to each ordering time
                "upstream_runtime_ms": matrices["runtime_ms"],
            })
            print("  case n%02d-s%d done" % (size, seed), flush=True)
    return cases


def build_benchmark_file(graph, sizes, seeds, algorithm="astar"):
    cases = build_cases(graph, sizes, seeds, algorithm)
    return run_benchmarks({"area": AREA, "metric": "duration", "osrm_profile": "car", "cases": cases})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", type=int, nargs="+", default=[5, 10, 15], help="stops per case")
    parser.add_argument("--seeds", type=int, default=5, help="random cases per size")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="output JSON file")
    args = parser.parse_args()
    if any(not 2 <= n <= 25 for n in args.sizes):
        raise SystemExit("--sizes must be between 2 and 25")
    if not osrm_available():
        raise SystemExit("OSRM is not answering on localhost:5000. Start the OSRM server first.")
    from src.get_map import load_graph
    print("Loading graph ...", flush=True)
    graph = load_graph()
    print("Running %d sizes x %d seeds ..." % (len(args.sizes), args.seeds), flush=True)
    try:
        result = build_benchmark_file(graph, args.sizes, args.seeds)
    except OsrmError as exc:
        raise SystemExit("OSRM problem: %s" % exc)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Saved %d rows to %s" % (len(result["rows"]), out))


if __name__ == "__main__":
    main()
