"""Build Seth's matrices and driven paths in request stop order."""
import math
from time import perf_counter
from src.astar import RoadRouter, great_circle


def build_matrices(graph, stops, algorithm='astar', metric='duration', *,
                   node_ids=None, max_snap_m=1000.0):
    """Return matrices, paths, snapped stops, heap-pop count and runtime.

    node_ids is optional for tests or already-snapped stops. Normal callers
    omit it and use the existing get_map.nearest_node helper. Reject points
    over max_snap_m from a node; the default 1 km is a configurable policy.
    Both matrices describe the SAME selected path, never two separate routes.
    """
    started = perf_counter()
    if algorithm not in ('astar', 'dijkstra') or metric not in ('duration', 'distance'):
        raise ValueError('Use astar/dijkstra and duration/distance')
    if not 2 <= len(stops) <= 25:
        raise ValueError('Expected 2 to 25 stops')
    ids = [s['id'] for s in stops]
    if any(not isinstance(x, str) or not x for x in ids) or len(set(ids)) != len(ids):
        raise ValueError('Stop IDs must be unique nonempty strings')
    for stop in stops:
        lat, lon = stop['lat'], stop['lon']
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in (lat, lon)):
            raise ValueError('Stop coordinates must be finite numbers')
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('Invalid stop latitude/longitude')
    if not math.isfinite(max_snap_m) or max_snap_m < 0:
        raise ValueError('max_snap_m must be finite and nonnegative')
    router = RoadRouter(graph)
    if node_ids is None:
        from src.get_map import nearest_node
        node_ids = [nearest_node(graph, s['lat'], s['lon']) for s in stops]
    if len(node_ids) != len(stops) or any(n not in graph for n in node_ids):
        raise ValueError('Expected one valid graph node per stop')
    snapped, snap_distances = [], []
    for stop, node in zip(stops, node_ids):
        lat, lon = router.coords[node]
        gap = great_circle([stop['lat'], stop['lon']], [lat, lon])
        if gap > max_snap_m:
            raise ValueError(f"Stop {stop['id']} is {gap:.0f} m from the road graph; choose a point in the Toledo study area")
        snapped.append(dict(stop, lat=lat, lon=lon))
        snap_distances.append(gap)
    size = len(stops)
    distances = [[0.0] * size for _ in stops]
    durations = [[0.0] * size for _ in stops]
    paths = [[None] * size for _ in stops]
    explored = 0
    for i, start in enumerate(node_ids):
        for j, goal in enumerate(node_ids):
            try:
                result = router.search(start, goal, algorithm, metric)
            except ValueError as exc:
                raise ValueError(f"Cannot route {ids[i]} to {ids[j]}: {exc}") from exc
            distances[i][j] = result['distance_m']
            durations[i][j] = result['duration_s']
            paths[i][j] = result['geometry']
            explored += result['nodes_explored']
    return {'stops': snapped, 'distance_matrix': distances, 'duration_matrix': durations,
            'paths': paths, 'nodes_explored': explored, 'snap_distances_m': snap_distances,
            'runtime_ms': (perf_counter() - started) * 1000}
