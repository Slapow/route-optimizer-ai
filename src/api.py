"""Local-development HTTP API and static frontend. Run python -m src.api."""
import json
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from src.compare import OsrmError, osrm_available, osrm_trip
from src.distance_matrix import build_matrices
from src.optimizer import optimize

ROOT = Path(__file__).resolve().parents[1]


def calculate(graph, request):
    if not isinstance(request, dict):
        raise ValueError('Request must be a JSON object')
    if not isinstance(request.get('stops'), list):
        raise ValueError('stops must be a list')
    if not all(isinstance(s, dict) and all(k in s for k in ('id', 'lat', 'lon')) for s in request['stops']):
        raise ValueError('Each stop needs id, lat and lon')
    if request.get('algorithm') not in ('astar', 'dijkstra'):
        raise ValueError('algorithm must be astar or dijkstra')
    if request.get('metric') not in ('duration', 'distance'):
        raise ValueError('metric must be duration or distance')
    if not isinstance(request.get('round_trip'), bool):
        raise ValueError('round_trip must be a boolean')
    started = perf_counter()
    data = build_matrices(graph, request['stops'], request['algorithm'], request['metric'])
    response = optimize(dict(request, stops=data['stops']), data['distance_matrix'],
                        data['duration_matrix'], data['paths'], None,
                        nodes_explored=data['nodes_explored'], started_at=started)
    # Ask OSRM AFTER our timing is finished, so our runtime_ms never includes
    # the time spent waiting for OSRM. OSRM gets the same snapped stops we used.
    response['results']['osrm'] = osrm_trip(response['stops'], request['round_trip'])
    if request['metric'] == 'distance':
        response['comparison_status'] = ('OSRM minimizes travel time, so it is only a '
                                         'fair reference for the duration metric.')
    return response


def make_handler(graph, frontend=None, benchmark_file=None):
    frontend = Path(frontend or ROOT / 'frontend')
    benchmark_file = Path(benchmark_file or ROOT / 'data' / 'benchmarks.json')
    class Handler(SimpleHTTPRequestHandler):
        # Release idle browser connections instead of keeping a worker forever.
        timeout = 15

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(frontend), **kwargs)

        def end_headers(self):
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            super().end_headers()

        def reply(self, status, body):
            encoded = json.dumps(body, allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_OPTIONS(self):
            self.send_response(204)
            self.end_headers()

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/api/health':
                return self.reply(200, {'status': 'ok', 'osrm_connected': osrm_available()})
            if path == '/api/benchmarks':
                if not benchmark_file.exists():
                    return self.reply(404, {'error': 'No real benchmarks yet. Start OSRM, then run: python -m src.run_benchmarks'})
                try:
                    body = json.loads(benchmark_file.read_text(encoding='utf-8'))
                    if not isinstance(body, dict) or not isinstance(body.get('rows'), list):
                        raise ValueError('Invalid benchmark file')
                    return self.reply(200, body)
                except (ValueError, OSError):
                    return self.reply(500, {'error': 'Cannot read benchmark results'})
            if path.startswith('/api/'):
                return self.reply(404, {'error': 'Unknown API endpoint'})
            return super().do_GET()

        def do_POST(self):
            if urlsplit(self.path).path != '/api/optimize':
                return self.reply(404, {'error': 'Unknown API endpoint'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 65536:
                    return self.reply(413, {'error': 'Request must contain 1 to 65536 bytes'})
                request = json.loads(self.rfile.read(length), parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Invalid JSON number')))
                return self.reply(200, calculate(graph, request))
            except (ValueError, TypeError, KeyError, UnicodeDecodeError) as exc:
                return self.reply(400, {'error': str(exc)})
            except OsrmError as exc:
                return self.reply(502, {'error': str(exc)})
            except Exception:
                import traceback
                traceback.print_exc()
                return self.reply(500, {'error': 'Route calculation failed. Check the server terminal.'})
    return Handler


def create_server(graph, *, port=8000, frontend=None, benchmark_file=None):
    """Share the real server configuration between startup and HTTP tests.

    Browsers can open idle connections ahead of a request. A separate worker
    per connection keeps those sockets and route calculations from blocking
    health checks or static files. The loaded graph is read-only in requests.
    """
    return ThreadingHTTPServer(
        ('127.0.0.1', port), make_handler(graph, frontend, benchmark_file)
    )


def main():
    from src.get_map import load_graph
    graph_path = ROOT / 'data' / 'graph.graphml'
    if not graph_path.exists():
        raise SystemExit('Missing data/graph.graphml. Run python src/get_map.py first.')
    print('Loading Toledo road graph ...', flush=True)
    graph = load_graph(str(graph_path))
    with create_server(graph) as server:
        print('Open http://localhost:8000 — press Ctrl+C to stop.', flush=True)
        print('Health check: http://localhost:8000/api/health', flush=True)
        if osrm_available():
            print('OSRM: connected (localhost:5000).', flush=True)
        else:
            print('OSRM: NOT running on localhost:5000. Route requests will fail until you start it.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
