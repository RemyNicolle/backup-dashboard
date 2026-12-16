#!/usr/bin/env python3
"""Tests for the read-only dashboard backend. Run: python3 -m pytest tests/"""
import json
import os
import sys
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ.setdefault("APP_PORT", "0")

import server  # noqa: E402


def _free_port() -> int:
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class CollectorStub:
    """A stand-in for the tod1 read-only collector HTTP listener."""

    def __init__(self, payload):
        self.payload = payload

        class H(server.BaseHTTPRequestHandler if False else object):
            pass

        from http.server import BaseHTTPRequestHandler

        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps(stub.payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.collector = CollectorStub({
            "observed_at": time.time(),
            "drive": {"device": "/dev/tape/by-id/scsi-ABBA93305B", "serial": "ABBA93305B", "reachable": True},
            "media": {"present": True, "ready": False},
            "operation": {"reported": True, "name": "Media optimization in progress"},
        })
        server.STATUS_URL = f"http://127.0.0.1:{cls.collector.port}/status"
        server.PUBLIC_DIR = Path(__file__).parents[1] / "public"
        cls.port = _free_port()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", cls.port), server.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.collector.stop()

    def _get(self, path):
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return r.status, r.read()

    def test_health_ready_serves_200(self):
        status, body = self._get("/health/ready")
        self.assertEqual(status, 200)
        self.assertIn(b"ok", body)

    def test_index_served(self):
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"LTO drive status", body)

    def test_api_status_reflects_real_observation(self):
        status, body = self._get("/api/status")
        self.assertEqual(status, 200)
        doc = json.loads(body)
        self.assertEqual(doc["schema"], 2)
        self.assertEqual(doc["fetch_source"], "live")
        self.assertFalse(doc["stale"])
        obs = doc["observation"]
        self.assertEqual(obs["drive"]["serial"], "ABBA93305B")
        self.assertTrue(obs["media"]["present"])
        self.assertTrue(obs["operation"]["reported"])

    def test_post_is_refused(self):
        import urllib.error, urllib.request
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/status", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 405)

    def test_stale_when_collector_down(self):
        self.collector.httpd.shutdown()  # collector disappears
        server._last_good = None
        status, body = self._get("/api/status")
        doc = json.loads(body)
        self.assertEqual(doc["fetch_source"], "unavailable")
        self.assertIsNone(doc["observation"])
        self.assertTrue(doc["stale"])
        # restart stub for other tests
        self.collector = CollectorStub({
            "observed_at": time.time(),
            "drive": {"device": "d", "reachable": True},
            "media": {"present": False},
            "operation": {"reported": False},
        })
        server.STATUS_URL = f"http://127.0.0.1:{self.collector.port}/status"


if __name__ == "__main__":
    unittest.main()
