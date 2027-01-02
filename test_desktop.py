import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest.mock import Mock
import desktop


class DesktopTest(unittest.TestCase):
    def test_port(self):
        for value in ('0', '-1', '65536', 'http://example.com'):
            with self.assertRaises(ValueError):
                desktop.port_number(value)

    def test_existing_service(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(content)

        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            for content in (b'other app', desktop.INDEX.read_bytes()):
                thread = Thread(target=server.handle_request, daemon=True)
                thread.start()
                self.assertEqual(desktop.matches(server.server_port), content != b'other app')
                thread.join(2)

    def test_new_window_owns_service(self):
        scheduler = Mock()
        with desktop.service(0, scheduler) as port:
            self.assertTrue(desktop.matches(port))
        scheduler.assert_called_once()
        self.assertFalse(desktop.matches(port))
