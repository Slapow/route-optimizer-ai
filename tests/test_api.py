import json
import socket
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from src.api import create_server
from src.compare import OsrmError
from src.distance_matrix import build_matrices as real_matrices
from test_backend import fixture, stops

# Stand-in for a real OSRM answer, so these tests never need an OSRM server.
FAKE_OSRM = {'system': 'osrm', 'algorithm': 'OSRM trip', 'order': ['s0', 's1', 's2'],
             'distance_m': 250.0, 'duration_s': 10.0, 'runtime_ms': 1.5,
             'nodes_explored': None, 'geometry': [[41.65, -83.54], [41.65, -83.538]]}


class APITests(unittest.TestCase):
    def test_http_route_validation_health_and_static(self):
        graph = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'index.html').write_text('frontend test')
            server = create_server(graph, port=0, frontend=tmp, benchmark_file=Path(tmp)/'missing.json')
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with patch('src.api.osrm_available', return_value=False):
                    with urlopen(base+'/api/health') as r:
                        self.assertFalse(json.load(r)['osrm_connected'])
                with patch('src.api.osrm_available', return_value=True):
                    with urlopen(base+'/api/health') as r:
                        self.assertTrue(json.load(r)['osrm_connected'])
                with urlopen(base+'/') as r:
                    self.assertEqual(r.read(), b'frontend test')
                with self.assertRaises(HTTPError) as e:
                    urlopen(base+'/api/benchmarks')
                self.assertEqual(e.exception.code, 404)
                request = {'stops': stops(graph), 'algorithm': 'astar', 'metric': 'duration', 'round_trip': False}
                def matrices(g, s, algorithm, metric):
                    return real_matrices(g, s, algorithm, metric, node_ids=[0, 1, 2])
                with patch('src.api.build_matrices', side_effect=matrices), \
                        patch('src.api.osrm_trip', return_value=FAKE_OSRM) as ask_osrm:
                    with urlopen(Request(base+'/api/optimize', data=json.dumps(request).encode(), headers={'Content-Type':'application/json'})) as r:
                        body = json.load(r)
                        self.assertEqual(body['results']['ours']['duration_s'], 10)
                        self.assertEqual(body['results']['osrm'], FAKE_OSRM)
                        self.assertEqual(r.headers['Access-Control-Allow-Origin'], '*')
                    # OSRM is asked with the same (snapped) stops and the round_trip flag.
                    self.assertEqual([s['id'] for s in ask_osrm.call_args.args[0]], ['s0', 's1', 's2'])
                    self.assertFalse(ask_osrm.call_args.args[1])
                with patch('src.api.build_matrices', side_effect=matrices), \
                        patch('src.api.osrm_trip', side_effect=OsrmError('OSRM is not reachable')):
                    with self.assertRaises(HTTPError) as e:
                        urlopen(Request(base+'/api/optimize', data=json.dumps(request).encode(), headers={'Content-Type':'application/json'}))
                    self.assertEqual(e.exception.code, 502)
                    self.assertIn('OSRM', json.load(e.exception)['error'])
                for body in [b'broken json', b'{}', b'[]', json.dumps(dict(request, round_trip='false')).encode()]:
                    with self.assertRaises(HTTPError) as e:
                        urlopen(Request(base+'/api/optimize', data=body))
                    self.assertEqual(e.exception.code, 400)
                    self.assertIn('error', json.load(e.exception))
                with urlopen(Request(base+'/api/optimize', method='OPTIONS')) as r:
                    self.assertEqual(r.status, 204)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_idle_connection_does_not_block_health(self):
        """Reproduce a browser pre-connecting without sending its request yet."""
        server = create_server(None, port=0)
        entered = threading.Event()
        handler = server.RequestHandlerClass
        original_setup = handler.setup

        def observed_setup(self):
            original_setup(self)
            entered.set()

        handler.setup = observed_setup
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        idle = None
        try:
            idle = socket.create_connection(server.server_address, timeout=3)
            self.assertTrue(entered.wait(3), 'Server did not accept the idle connection')
            # This must finish while the first socket remains open and idle.
            with patch('src.api.osrm_available', return_value=False), \
                    urlopen(f'http://127.0.0.1:{server.server_port}/api/health', timeout=3) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response)['status'], 'ok')
        finally:
            if idle is not None:
                idle.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_route_calculation_does_not_block_health(self):
        """An in-progress route must not prevent a separate health request."""
        graph = fixture()
        server = create_server(graph, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        entered, release = threading.Event(), threading.Event()
        request = {'stops': stops(graph), 'algorithm': 'astar',
                   'metric': 'duration', 'round_trip': False}

        def paused_matrices(g, s, algorithm, metric):
            entered.set()
            if not release.wait(10):
                raise RuntimeError('Test did not release the route calculation')
            return real_matrices(g, s, algorithm, metric, node_ids=[0, 1, 2])

        def post_route():
            payload = json.dumps(request).encode()
            with urlopen(Request(base+'/api/optimize', data=payload,
                                 headers={'Content-Type': 'application/json'}), timeout=10) as response:
                return json.load(response)

        try:
            with patch('src.api.build_matrices', side_effect=paused_matrices), \
                    patch('src.api.osrm_trip', return_value=FAKE_OSRM), \
                    patch('src.api.osrm_available', return_value=False):
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(post_route)
                    try:
                        self.assertTrue(entered.wait(3), 'Route calculation never started')
                        with urlopen(base+'/api/health', timeout=3) as response:
                            self.assertEqual(response.status, 200)
                    finally:
                        release.set()
                    result = future.result(timeout=3)
                    self.assertEqual(result['results']['ours']['duration_s'], 10)
        finally:
            release.set()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
