import http.client
import json
import socket
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from scripts.isolated_quality import local_endpoint, model_relay, validate_artifacts


class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__('localhost', timeout=3)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


@contextmanager
def upstream():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            calls.append((self.path, self.headers['Authorization'], self.headers['X-Container'], None))
            self.send_response(302)
            self.send_header('Location', '/not-allowed')
            self.end_headers()

        def do_POST(self):
            calls.append((self.path, self.headers['Authorization'], self.headers['X-Container'],
                          self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()
            self.wfile.write(b'9\r\ndata: 1\n\n\r\n0\r\n\r\n')

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port, calls
        finally:
            server.shutdown()
            thread.join()


class IsolatedQualityTest(unittest.TestCase):
    def test_only_loopback_config_is_supported(self):
        self.assertEqual(local_endpoint('http://[::1]:8731/v1').hostname, '::1')
        for url in ('http://example.org/v1', 'file:///tmp/socket', 'http://key@localhost/v1',
                    'http://localhost/v1?other=1'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                local_endpoint(url)

    def test_relay_allowlist_auth_and_streaming(self):
        with upstream() as (port, calls), tempfile.TemporaryDirectory(dir='/tmp') as temp:
            config = {'model': {'base_url': f'http://127.0.0.1:{port}/upstream', 'api_key': 'host-key'},
                      'generation': {'timeout_seconds': 3}, 'agent': {'timeout_seconds': 3}}
            with model_relay(Path(temp), config):
                conn = UnixHTTPConnection(Path(temp) / 'api.sock')
                try:
                    conn.request('GET', '/v1/models?unsupported=1')
                    response = conn.getresponse()
                    self.assertEqual(response.status, 404)
                    response.read()
                    self.assertEqual(calls, [])
                    conn.request('GET', '/v1/models')
                    response = conn.getresponse()
                    self.assertEqual(response.status, 502)
                    self.assertIsNone(response.getheader('Location'))
                    response.read()
                    conn.request('POST', '/v1/chat/completions', b'{}',
                                 {'Authorization': 'Bearer pretend', 'X-Container': 'not-forwarded'})
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader('Content-Type'), 'text/event-stream')
                    self.assertEqual(response.read(), b'data: 1\n\n')
                finally:
                    conn.close()
            self.assertEqual(calls, [('/upstream/models', 'Bearer host-key', None, None),
                                     ('/upstream/chat/completions', 'Bearer host-key', None, b'{}')])

    def test_server_sampling_strips_overrides_but_preserves_seed_and_stream(self):
        with upstream() as (port, calls), tempfile.TemporaryDirectory(dir='/tmp') as temp:
            config = {'model': {'base_url': f'http://127.0.0.1:{port}/v1'},
                      'generation': {'timeout_seconds': 3, 'sampling_policy': 'server-defaults'},
                      'agent': {'timeout_seconds': 3}}
            with model_relay(Path(temp), config):
                conn = UnixHTTPConnection(Path(temp) / 'api.sock')
                try:
                    payload = {'temperature': 0, 'top_p': 0.33, 'top_k': 1, 'min_p': 0.5,
                               'seed': 42, 'stream': True}
                    conn.request('POST', '/v1/chat/completions', json.dumps(payload))
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    response.read()
                finally:
                    conn.close()
            self.assertEqual(json.loads(calls[0][3]), {'seed': 42, 'stream': True})

    def test_artifacts_reject_links(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            plain = directory / 'plain'
            plain.write_text('test')
            validate_artifacts(directory)
            link = directory / 'link'
            link.symlink_to(plain)
            with self.assertRaises(ValueError):
                validate_artifacts(directory)
            link.unlink()
            link.hardlink_to(plain)
            with self.assertRaises(ValueError):
                validate_artifacts(directory)
