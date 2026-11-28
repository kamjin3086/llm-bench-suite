import http.client
import threading
import unittest
from http.server import ThreadingHTTPServer

from benchcore.webserver import Handler, is_loopback_endpoint, lan_host_allowed


class WebAccessTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.worker.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, *, host=None, origin=None, source='127.0.0.1'):
        headers = {}
        if host is not None:
            headers['Host'] = f'{host}:{self.server.server_port}'
        if origin is not None:
            headers['Origin'] = origin
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port,
                                          timeout=5, source_address=(source, 0))
        try:
            conn.request(method, path, headers=headers)
            with conn.getresponse() as response:
                response.read()
                return response.status
        finally:
            conn.close()

    def test_private_peers_use_server_ip(self):
        host = '192.168.1.10:18765'
        for peer in ('192.168.1.11', '10.1.2.3', '172.16.1.2'):
            self.assertTrue(lan_host_allowed(peer, '192.168.1.10', 18765, host))
        self.assertFalse(lan_host_allowed('198.51.100.5', '192.168.1.10', 18765, host))
        self.assertFalse(lan_host_allowed('192.168.1.11', '192.168.1.10', 18765, 'other.test:18765'))

    def test_dashboard_and_api_reject_unrecognized_host(self):
        self.assertEqual(self.request('GET', '/'), 200)
        self.assertEqual(self.request('GET', '/', host='other.test'), 403)
        self.assertEqual(self.request('GET', '/api/progress', host='localhost'), 200)
        self.assertEqual(self.request('GET', '/api/progress', source='127.0.0.2'), 200)

    def test_writes_require_matching_origin_if_present(self):
        for path in ('/api/config', '/api/start'):
            with self.subTest(path=path):
                self.assertEqual(self.request('POST', path, host='other.test'), 403)
                self.assertEqual(self.request('POST', path, origin='http://other.test'), 403)
        origin = f'http://127.0.0.1:{self.server.server_port}'
        self.assertEqual(self.request('POST', '/api/config', origin=origin), 400)  # Invalid payload.

    def test_configured_model_endpoint_must_really_be_loopback(self):
        self.assertTrue(is_loopback_endpoint('http://[::1]:8731/v1'))
        self.assertFalse(is_loopback_endpoint('http://localhost:8731@other.test:8731/v1'))
        self.assertFalse(is_loopback_endpoint('http://localhost:invalid/v1'))
