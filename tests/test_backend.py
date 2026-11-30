"""Synthetic tests use only the standard library; optional real OSMnx smoke test."""
import importlib.util
import math
import random
import unittest
from src.astar import RoadRouter
from src.distance_matrix import build_matrices
from src.optimizer import optimize


class Nodes(dict):
    def __call__(self, data=False):
        return self.items() if data else self.keys()


class Graph:
    """Small test double for the subset of MultiDiGraph used by RoadRouter."""
    def __init__(self):
        self.graph = {'crs': 'EPSG:4326'}
        self.nodes = Nodes()
        self.adj = {}
    def add_node(self, n, **data):
        self.nodes[n] = data
        self.adj.setdefault(n, {})
    def add_edge(self, u, v, **data):
        entries = self.adj[u].setdefault(v, {})
        entries[len(entries)] = data
    def edges(self, **kwargs):
        for u, neighbors in self.adj.items():
            for v, edges in neighbors.items():
                for key, data in edges.items():
                    yield u, v, key, data
    def __iter__(self):
        return iter(self.nodes)
    def __contains__(self, n):
        return n in self.nodes
    def __getitem__(self, n):
        return self.adj[n]
    def is_directed(self):
        return True
    def is_multigraph(self):
        return True


class Line:
    coords = [(-83.539, 41.65), (-83.5395, 41.6502), (-83.54, 41.65)]


def fixture():
    g = Graph()
    for i in range(3):
        g.add_node(i, y=41.65, x=-83.54 + i*.001)
    g.add_edge(0, 1, length=100, travel_time=20)
    g.add_edge(0, 1, length=150, travel_time=5, geometry=Line())
    g.add_edge(1, 2, length=100, travel_time=5)
    g.add_edge(0, 2, length=180, travel_time=30)
    g.add_edge(2, 0, length=400, travel_time=40)
    return g


def stops(g):
    return [{'id': f's{n}', 'lat': d['y'], 'lon': d['x']} for n, d in g.nodes(data=True)]


class BackendTests(unittest.TestCase):
    def test_parallel_edges_and_same_path_totals(self):
        r = RoadRouter(fixture())
        for algorithm in ('astar', 'dijkstra'):
            fastest = r.search(0, 2, algorithm, 'duration')
            self.assertEqual((fastest['duration_s'], fastest['distance_m']), (10, 250))
            self.assertEqual(fastest['edges'][0], (0, 1, 1))
            shortest = r.search(0, 2, algorithm, 'distance')
            self.assertEqual((shortest['distance_m'], shortest['duration_s']), (180, 30))

    def test_curved_geometry_and_orientation(self):
        result = RoadRouter(fixture()).search(0, 1)
        self.assertEqual(result['geometry'], [[41.65, -83.54], [41.6502, -83.5395], [41.65, -83.539]])

    def test_directed_and_unreachable(self):
        g = fixture()
        r = RoadRouter(g)
        self.assertEqual(r.search(2, 0)['duration_s'], 40)
        self.assertEqual(r.search(0, 2)['duration_s'], 10)
        g.add_node(99, y=41.66, x=-83.55)
        with self.assertRaisesRegex(ValueError, 'No road path'):
            RoadRouter(g).search(0, 99)

    def test_optimizer_roundtrip_integration(self):
        g = fixture()
        data = build_matrices(g, stops(g), node_ids=[0, 1, 2])
        self.assertEqual(data['duration_matrix'][0][2], 10)
        self.assertEqual(data['distance_matrix'][0][2], 250)
        self.assertNotEqual(data['duration_matrix'][2][0], data['duration_matrix'][0][2])
        for round_trip, expected in ((False, 10), (True, 50)):
            request = dict(stops=data['stops'], metric='duration', algorithm='astar', round_trip=round_trip)
            ours = optimize(request, data['distance_matrix'], data['duration_matrix'],
                            data['paths'], None, nodes_explored=data['nodes_explored'])['results']['ours']
            self.assertEqual(ours['duration_s'], expected)
            self.assertEqual(ours['order'], ['s0', 's1', 's2'])
            self.assertGreater(ours['nodes_explored'], 0)
            if round_trip:
                self.assertEqual(ours['geometry'][0], ours['geometry'][-1])

    def test_coincident_stops(self):
        g = fixture()
        s = [stops(g)[0], dict(stops(g)[0], id='duplicate_location')]
        data = build_matrices(g, s, node_ids=[0, 0])
        self.assertEqual(data['nodes_explored'], 0)
        self.assertEqual(data['duration_matrix'], [[0, 0], [0, 0]])
        self.assertEqual(len(data['paths'][0][1]), 2)

    def test_invalid_coordinates_and_snap_limit(self):
        g = fixture()
        for bad in (float('nan'), 91, True):
            s = stops(g)
            s[0]['lat'] = bad
            with self.assertRaises(ValueError):
                build_matrices(g, s, node_ids=[0, 1, 2])
        s = stops(g)
        s[0].update(lat=41.88, lon=-87.63)
        with self.assertRaisesRegex(ValueError, 'Toledo'):
            build_matrices(g, s, node_ids=[0, 1, 2])

    def test_invalid_matrix_inputs(self):
        g = fixture()
        for options in ({'algorithm': 'other'}, {'metric': 'other'}, {'node_ids': [0]}, {'max_snap_m': -1}):
            with self.assertRaises(ValueError):
                build_matrices(g, stops(g), **dict({'node_ids': [0, 1, 2]}, **options))
        s = stops(g)
        s[1]['id'] = s[0]['id']
        with self.assertRaises(ValueError):
            build_matrices(g, s, node_ids=[0, 1, 2])

    def test_bad_edge_and_projection(self):
        for bad in (-1, float('nan'), float('inf')):
            g = fixture()
            g[0][1][0]['travel_time'] = bad
            with self.assertRaises(ValueError):
                RoadRouter(g)
        g = fixture()
        g.graph['crs'] = 'EPSG:3857'
        with self.assertRaises(ValueError):
            RoadRouter(g)

    def test_zero_cost_cycle(self):
        g = fixture()
        g.add_edge(0, 1, length=0, travel_time=0)
        g.add_edge(1, 0, length=0, travel_time=0)
        r = RoadRouter(g)
        self.assertEqual(r.scale['duration'], 0)
        self.assertEqual(r.search(0, 2)['duration_s'], 5)

    def test_pop_count_includes_stale_entries(self):
        g = Graph()
        for i in range(4):
            g.add_node(i, y=41.65, x=-83.54+i*.001)
        for u, v, cost in [(0, 1, 10), (0, 2, 1), (2, 1, 1), (1, 3, 100)]:
            g.add_edge(u, v, length=cost, travel_time=cost)
        self.assertEqual(RoadRouter(g).search(0, 3, 'dijkstra')['nodes_explored'], 5)

    def test_random_graphs_against_floyd_warshall(self):
        rng = random.Random(27)
        for trial in range(8):
            g = Graph()
            for i in range(9):
                g.add_node(i, y=41.65+rng.random()*.01, x=-83.54+rng.random()*.01)
            for i in range(9):
                g.add_edge(i, (i+1)%9, length=rng.uniform(1, 300), travel_time=rng.uniform(.1, 50))
            for _ in range(25):
                g.add_edge(rng.randrange(9), rng.randrange(9), length=rng.uniform(1, 300), travel_time=rng.uniform(.1, 50))
            r = RoadRouter(g)
            for metric, weight, field in [('distance', 'length', 'distance_m'), ('duration', 'travel_time', 'duration_s')]:
                costs = [[0.0 if i == j else math.inf for j in range(9)] for i in range(9)]
                for u, v, key, data in g.edges():
                    costs[u][v] = min(costs[u][v], data[weight])
                for k in range(9):
                    for i in range(9):
                        for j in range(9):
                            costs[i][j] = min(costs[i][j], costs[i][k]+costs[k][j])
                for start in g:
                    for goal in g:
                        for algorithm in ('astar', 'dijkstra'):
                            self.assertTrue(math.isclose(r.search(start, goal, algorithm, metric)[field], costs[start][goal], rel_tol=1e-10, abs_tol=1e-9))

    @unittest.skipUnless(importlib.util.find_spec('osmnx'), 'OSMnx not installed here')
    def test_osmnx_nearest_node_and_networkx_graph(self):
        import networkx as nx
        g = nx.MultiDiGraph(crs='EPSG:4326')
        for n, data in fixture().nodes(data=True):
            g.add_node(n, **data)
        for u, v, key, data in fixture().edges():
            g.add_edge(u, v, key=key, **{k: v for k, v in data.items() if k != 'geometry'})
        data = build_matrices(g, stops(g))
        self.assertEqual(data['snap_distances_m'], [0, 0, 0])
        self.assertEqual(data['duration_matrix'][0][2], 10)


if __name__ == '__main__':
    unittest.main()
