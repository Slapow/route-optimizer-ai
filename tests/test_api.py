import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import HTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from src.api import make_handler
from src.distance_matrix import build_matrices as real_matrices
from test_backend import fixture, stops


class APITests(unittest.TestCase):
    def test_http_route_validation_health_and_static(self):
        graph = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'index.html').write_text('frontend test')
            server = HTTPServer(('127.0.0.1', 0), make_handler(graph, tmp, Path(tmp)/'missing.json'))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with urlopen(base+'/api/health') as r:
                    self.assertFalse(json.load(r)['osrm_connected'])
                with urlopen(base+'/') as r:
                    self.assertEqual(r.read(), b'frontend test')
                with self.assertRaises(HTTPError) as e:
                    urlopen(base+'/api/benchmarks')
                self.assertEqual(e.exception.code, 404)
                request = {'stops': stops(graph), 'algorithm': 'astar', 'metric': 'duration', 'round_trip': False}
                def matrices(g, s, algorithm, metric):
                    return real_matrices(g, s, algorithm, metric, node_ids=[0, 1, 2])
                with patch('src.api.build_matrices', side_effect=matrices):
                    with urlopen(Request(base+'/api/optimize', data=json.dumps(request).encode(), headers={'Content-Type':'application/json'})) as r:
                        body = json.load(r)
                        self.assertEqual(body['results']['ours']['duration_s'], 10)
                        self.assertIsNone(body['results']['osrm'])
                        self.assertEqual(r.headers['Access-Control-Allow-Origin'], '*')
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
