from __future__ import annotations

import json
import socket
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import smoke  # noqa: E402


@contextmanager
def _fake_server(
    handler: Callable[[str, str], tuple[int, bytes, str]],
) -> Iterator[str]:
    """127.0.0.1:0 портында уақытша HTTP сервер көтереді."""

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            base = f"http://127.0.0.1:{self.server.server_port}"
            status, body, content_type = handler(self.path, base)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def _default_ok_handler(path: str, base: str) -> tuple[int, bytes, str]:
    if path == "/":
        return 200, b"<html>QuizAI</html>", "text/html"
    if path == "/api/health":
        return 200, b'{"status":"ok"}', "application/json"
    if path == "/auth/realms/quizai/.well-known/openid-configuration":
        body = json.dumps({"issuer": f"{base}/auth/realms/quizai"}).encode("utf-8")
        return 200, body, "application/json"
    if path == "/.env":
        return 404, b"Not Found", "text/plain"
    return 404, b"Not Found", "text/plain"


def test_all_green() -> None:
    with _fake_server(_default_ok_handler) as base:
        results = smoke.run(base, timeout=5.0)
        assert len(results) == 4
        assert all(r.ok for r in results), results


def test_localhost_issuer_is_caught() -> None:
    def wrong_issuer(path: str, base: str) -> tuple[int, bytes, str]:
        if path == "/auth/realms/quizai/.well-known/openid-configuration":
            body = json.dumps({"issuer": "http://localhost:8080/auth/realms/quizai"}).encode("utf-8")
            return 200, body, "application/json"
        return _default_ok_handler(path, base)

    with _fake_server(wrong_issuer) as base:
        results = {r.name: r for r in smoke.run(base, timeout=5.0)}
        assert results["keycloak issuer"].ok is False
        assert "localhost:8080" in results["keycloak issuer"].detail


def test_api_502_is_caught() -> None:
    def api_down(path: str, base: str) -> tuple[int, bytes, str]:
        if path == "/api/health":
            return 502, b"Bad Gateway", "text/plain"
        return _default_ok_handler(path, base)

    with _fake_server(api_down) as base:
        results = {r.name: r for r in smoke.run(base, timeout=5.0)}
        assert results["api /api/health"].ok is False
        assert results["api /api/health"].status == 502
        assert results["web /"].ok is True


def test_exposed_dotenv_is_caught() -> None:
    def leaky_dotenv(path: str, base: str) -> tuple[int, bytes, str]:
        if path == "/.env":
            return 200, b"POSTGRES_PASSWORD=secret", "text/plain"
        return _default_ok_handler(path, base)

    with _fake_server(leaky_dotenv) as base:
        results = {r.name: r for r in smoke.run(base, timeout=5.0)}
        assert results["/.env жабық"].ok is False
        assert results["/.env жабық"].status == 200


def test_nothing_listening_is_a_failure_not_a_crash() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        unused_port = sock.getsockname()[1]

    results = smoke.run(f"http://127.0.0.1:{unused_port}", timeout=2.0)
    assert len(results) == 4
    assert all(not r.ok for r in results)
    assert all(r.status is None for r in results)
