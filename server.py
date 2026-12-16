#!/usr/bin/env python3
"""Read-only LTO drive status dashboard backend.

Serves the static UI and one JSON endpoint, /api/status, which reports the
latest observation produced on tod1 by the read-only collector. This
process never touches the drive: it only fetches a JSON document over the
private VPN from the collector's read-only HTTP listener.

No tape-control commands exist anywhere in this application.

Configuration is by environment variables only (no secrets in the repo):
  LTO_STATUS_URL   collector base URL, default http://10.93.244.92:8096
  LTO_STATUS_FETCH_TIMEOUT  seconds, default 3
  LTO_STALE_AFTER   seconds after which an observation is marked stale, default 90
  APP_HOST / APP_PORT  listen address, default 127.0.0.1:8097
  APP_PUBLIC_DIR   static files directory, default <repo>/public
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATUS_URL = os.environ.get("LTO_STATUS_URL", "http://10.93.244.92:8096").rstrip("/") + "/status"
FETCH_TIMEOUT = float(os.environ.get("LTO_STATUS_FETCH_TIMEOUT", "3"))
STALE_AFTER = float(os.environ.get("LTO_STALE_AFTER", "90"))
HOST = os.environ.get("APP_HOST", "127.0.0.1")
PORT = int(os.environ.get("APP_PORT", "8097"))
PUBLIC_DIR = Path(os.environ.get("APP_PUBLIC_DIR", Path(__file__).parent / "public"))

_last_good: dict | None = None
_last_fetch: tuple[float, dict | None] = (0.0, None)  # (monotonic time, payload or None)


def fetch_status() -> dict:
    """Return a status document. On collector failure, fall back to the last
    good observation and mark it stale; never invent drive state."""
    global _last_good, _last_fetch
    now = time.time()
    mono = time.monotonic()
    try:
        req = urllib.request.Request(STATUS_URL, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
            if resp.status != 200:
                raise OSError(f"collector HTTP {resp.status}")
            payload = json.loads(resp.read().decode("utf-8"))
        if not isinstance(payload, dict) or "observed_at" not in payload:
            raise ValueError("collector payload missing observed_at")
        _last_good = payload
        _last_fetch = (mono, payload)
        source = "live"
    except Exception as exc:
        payload = _last_good
        source = "unavailable" if payload is None else "stale-cache"
        _last_fetch = (mono, payload)
    observed_at = (payload or {}).get("observed_at")
    age = (now - observed_at) if isinstance(observed_at, (int, float)) else None
    stale = age is None or age > STALE_AFTER
    return {
        "schema": 2,
        "collected_at": observed_at,
        "age_seconds": age,
        "stale": stale,
        "fetch_source": source,          # live | stale-cache | unavailable
        "fetched_at": now,
        "observation": payload,
        "collector_url": STATUS_URL,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "lto-dashboard/1.0"

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health/ready":
            # Real readiness: the service is up and its static payload exists.
            ok = (PUBLIC_DIR / "index.html").is_file()
            self._send(200 if ok else 503, b"ok\n" if ok else b"not ready\n", "text/plain")
            return
        if self.path == "/api/status":
            body = json.dumps(fetch_status(), indent=2, sort_keys=True).encode()
            self._send(200, body, "application/json")
            return
        if self.path == "/" or self.path == "/index.html":
            self._serve_static("index.html")
            return
        for name in ("app.js", "style.css"):
            if self.path == "/" + name:
                self._serve_static(name)
                return
        self._send(404, b"not found\n", "text/plain")

    def _serve_static(self, name: str) -> None:
        path = PUBLIC_DIR / name
        if not path.is_file() or path.resolve().parent != PUBLIC_DIR.resolve():
            self._send(404, b"not found\n", "text/plain")
            return
        ctype = {"index.html": "text/html", "app.js": "text/javascript", "style.css": "text/css"}[name]
        self._send(200, path.read_bytes(), ctype)

    def do_POST(self) -> None:  # noqa: N802
        # The pilot has exactly one button and it sends no command to any drive.
        self._send(405, b"read-only status service: no actions are accepted\n", "text/plain")

    def log_message(self, fmt, *args):  # quiet
        pass


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"lto-dashboard listening on {HOST}:{PORT}, status source {STATUS_URL}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
