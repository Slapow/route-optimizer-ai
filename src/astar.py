"""Own A*/Dijkstra implementation for the unprojected OSMnx road graph."""
import heapq
import math
from itertools import count


def great_circle(a, b):
    """Meters between two [latitude, longitude] points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371009.0 * 2 * math.asin(math.sqrt(min(1.0, max(0.0, h))))


class RoadRouter:
    """Prepare once per graph; do not mutate the graph while using this router.

    The heuristic is straight-line distance times a conservative cost/meter
    bound taken from EVERY edge. Thus h(u) <= cost(u,v) + h(v), even with
    rounded edge lengths. For duration the bound has units seconds/meter.
    A zero-cost nonzero-distance edge makes the bound zero (Dijkstra fallback).
    """
    def __init__(self, graph):
        if not graph.is_directed() or not graph.is_multigraph():
            raise ValueError('Expected a directed MultiDiGraph from get_map.load_graph()')
        if str(graph.graph.get('crs', '')).upper() not in ('EPSG:4326', 'WGS84', 'WGS 84'):
            raise ValueError('Expected an unprojected EPSG:4326 graph')
        self.graph = graph
        self.coords = {}
        for node, data in graph.nodes(data=True):
            lat, lon = float(data['y']), float(data['x'])
            if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError('Invalid graph coordinates')
            self.coords[node] = [lat, lon]
        self.adj = {node: [] for node in graph}
        self.scale = {'distance': math.inf, 'duration': math.inf}
        for u, v, key, data in graph.edges(keys=True, data=True):
            length, duration = float(data['length']), float(data['travel_time'])
            if not all(math.isfinite(x) and x >= 0 for x in (length, duration)):
                raise ValueError('Every edge needs finite nonnegative length and travel_time')
            self.adj[u].append((v, key, length, duration))
            straight = great_circle(self.coords[u], self.coords[v])
            if straight > 0:
                self.scale['distance'] = min(self.scale['distance'], length / straight)
                self.scale['duration'] = min(self.scale['duration'], duration / straight)
        for metric, scale in self.scale.items():
            self.scale[metric] = scale * (1 - 1e-12) if math.isfinite(scale) else 0.0

    def search(self, start, goal, algorithm='astar', metric='duration'):
        if algorithm not in ('astar', 'dijkstra') or metric not in ('distance', 'duration'):
            raise ValueError('Use astar/dijkstra and distance/duration')
        if start not in self.coords or goal not in self.coords:
            raise ValueError('Start or goal node is missing')
        if start == goal:
            return {'distance_m': 0.0, 'duration_s': 0.0, 'nodes_explored': 0,
                    'geometry': [self.coords[start][:], self.coords[start][:]], 'edges': []}
        scale = self.scale[metric] if algorithm == 'astar' else 0.0
        heuristic_cache = {}
        def heuristic(node):
            if not scale:
                return 0.0
            if node not in heuristic_cache:
                heuristic_cache[node] = scale * great_circle(self.coords[node], self.coords[goal])
            return heuristic_cache[node]
        serial = count()
        queue = [(heuristic(start), next(serial), 0.0, start)]
        best, parent = {start: 0.0}, {}
        popped = 0
        while queue:
            _, _, cost, u = heapq.heappop(queue)
            # Count ALL heap pops, including stale entries, per API_CONTRACT.md.
            popped += 1
            if cost != best[u]:
                continue
            if u == goal:
                edges = []
                while u != start:
                    prev, key = parent[u]
                    edges.append((prev, u, key))
                    u = prev
                edges.reverse()
                return self._result(edges, popped)
            for v, key, length, duration in self.adj[u]:
                candidate = cost + (duration if metric == 'duration' else length)
                if candidate < best.get(v, math.inf):
                    best[v] = candidate
                    parent[v] = (u, key)
                    heapq.heappush(queue, (candidate + heuristic(v), next(serial), candidate, v))
        raise ValueError(f'No road path from node {start} to node {goal}')

    def _result(self, edges, popped):
        distance = duration = 0.0
        geometry = []
        for u, v, key in edges:
            data = self.graph[u][v][key]
            distance += float(data['length'])
            duration += float(data['travel_time'])
            line = data.get('geometry')
            points = [[float(y), float(x)] for x, y in line.coords] if line is not None else [self.coords[u][:], self.coords[v][:]]
            # Preserve road curves, but orient each segment in travel direction.
            if great_circle(points[-1], self.coords[u]) < great_circle(points[0], self.coords[u]):
                points.reverse()
            if geometry and geometry[-1] == points[0]:
                geometry.extend(points[1:])
            else:
                geometry.extend(points)
        return {'distance_m': distance, 'duration_s': duration,
                'nodes_explored': popped, 'geometry': geometry, 'edges': edges}
