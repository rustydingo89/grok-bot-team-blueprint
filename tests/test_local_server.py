"""Offline end-to-end check of the local (Ollama-compatible) path.

A tiny stand-in server on 127.0.0.1 speaks Ollama's /api/tags and /api/chat,
so the real urllib transport, request body and reply parsing all run without
Ollama installed and without any network access beyond loopback.
"""

import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from offload import cli


class _FakeOllama(BaseHTTPRequestHandler):
    seen: list = []

    def log_message(self, *args):  # keep pytest output quiet
        pass

    def _send(self, payload, status=200):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/api/tags":
            self._send({"models": [{"name": "tiny-test-model"}]})
        else:
            self._send({"error": "not found"}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append(body)
        prompt = body["messages"][-1]["content"]
        # Small local models often answer IDs as JSON numbers; reply that way.
        if "5521" in prompt:
            answer = {"invoice_number": 5521, "amount": 215.75, "due_date": "2026-04-30"}
        else:
            answer = {"invoice_number": None, "amount": None, "due_date": None}
        self._send(
            {
                "message": {"role": "assistant", "content": json.dumps(answer)},
                "prompt_eval_count": 40,
                "eval_count": 12,
            }
        )


@pytest.fixture
def fake_ollama():
    _FakeOllama.seen = []
    server = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_live_local_backend_end_to_end(fake_ollama, tmp_path):
    out, err = io.StringIO(), io.StringIO()
    report = tmp_path / "report.json"
    code = cli.main(
        [
            "--live",
            "--backend",
            "local",
            "--local-url",
            fake_ollama,
            "--local-model",
            "tiny-test-model",
            "--task",
            "extract",
            "--json",
            str(report),
        ],
        out=out,
        err=err,
    )
    assert code == 0, err.getvalue()
    assert "no local model answered" not in err.getvalue()
    assert "local:tiny-test-model" in out.getvalue()
    assert _FakeOllama.seen, "the stand-in server never got a request"
    sent = _FakeOllama.seen[0]
    assert sent["model"] == "tiny-test-model"
    assert sent["stream"] is False
    assert sent["format"] == "json"
    assert report.exists()
    assert "5521.0" not in report.read_text()


def test_check_sees_local_endpoint(fake_ollama, monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    out = io.StringIO()
    cli.main(["--check", "--local-url", fake_ollama], out=out, err=io.StringIO())
    assert f"local model endpoint answering at {fake_ollama}" in out.getvalue()
