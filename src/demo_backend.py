"""Local real-graph check. No OSRM claims, calls or fabricated comparison."""
import json
import math
from time import perf_counter
from src.get_map import load_graph
from src.distance_matrix import build_matrices
from src.optimizer import optimize


def main():
    print('Loading data/graph.graphml ...', flush=True)
    graph = load_graph()
    stops = [
        {'id': 's1', 'lat': 41.6528, 'lon': -83.5379},
        {'id': 's2', 'lat': 41.6450, 'lon': -83.5400},
        {'id': 's3', 'lat': 41.6630, 'lon': -83.5550},
    ]
    print(f'Loaded {len(graph):,} nodes and {graph.number_of_edges():,} edges', flush=True)
    for metric in ('duration', 'distance'):
        outputs = {}
        for algorithm in ('dijkstra', 'astar'):
            print(f'Building {algorithm} matrices for {metric} ...', flush=True)
            started = perf_counter()
            data = build_matrices(graph, stops, algorithm, metric)
            request = {'stops': data['stops'], 'algorithm': algorithm,
                       'metric': metric, 'round_trip': False}
            # Seth's function passes osrm_result through. None is ONLY for this
            # backend demonstration, NOT a valid frontend comparison response.
            ours = optimize(request, data['distance_matrix'], data['duration_matrix'],
                            data['paths'], None, nodes_explored=data['nodes_explored'],
                            started_at=started)['results']['ours']
            outputs[algorithm] = data
            print(json.dumps({'metric': metric, 'algorithm': algorithm,
                  'distance_matrix_m': data['distance_matrix'],
                  'duration_matrix_s': data['duration_matrix'],
                  'order': ours['order'], 'distance_m': ours['distance_m'],
                  'duration_s': ours['duration_s'], 'runtime_ms': ours['runtime_ms'],
                  'nodes_explored': ours['nodes_explored'],
                  'geometry_points': len(ours['geometry'])}, indent=2))
        key = 'duration_matrix' if metric == 'duration' else 'distance_matrix'
        for a, b in zip(outputs['astar'][key], outputs['dijkstra'][key]):
            if not all(math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-6) for x, y in zip(a, b)):
                raise AssertionError(f'A* and Dijkstra disagree for {metric}')
        print(f'PASS: A* and Dijkstra minimum {metric} costs agree.', flush=True)
    print('Backend-to-optimizer check complete. OSRM and HTTP API are not connected yet.')


if __name__ == '__main__':
    main()
