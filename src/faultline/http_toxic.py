"""Loopback HTTP status-inject (litmus-lite http.status-inject spirit).

Local-only. Returns chosen status / body. Honesty: clients that ignore status
and trust ready=true body are SILENT_GREEN elsewhere; this probe is the honest
observer. Never PASS.
"""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional, Tuple

from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN


@dataclass
class HttpToxicConfig:
    status: int = 503
    body: bytes = b"{}"
    hang_ms: int = 0


class LoopbackHttpToxic:
    """Minimal HTTP/1.0 responder on 127.0.0.1 — inject status, no upstream."""

    def __init__(
        self,
        *,
        config: Optional[HttpToxicConfig] = None,
        listen_port: int = 0,
    ) -> None:
        self.config = config or HttpToxicConfig()
        self.listen_host = "127.0.0.1"
        self.listen_port = listen_port
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.hits = 0

    @property
    def address(self) -> Tuple[str, int]:
        return (self.listen_host, int(self.listen_port))

    def start(self) -> Tuple[str, int]:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((self.listen_host, self.listen_port))
        s.listen(32)
        s.settimeout(0.5)
        self._sock = s
        self.listen_port = int(s.getsockname()[1])
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._serve, name="faultline-http-toxic", daemon=True
        )
        self._thread.start()
        return self.address

    def stop(self) -> None:
        self._stop.set()
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._thread:
            self._thread.join(timeout=2.0)

    def _serve(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                client, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.hits += 1
            threading.Thread(target=self._handle, args=(client,), daemon=True).start()

    def _handle(self, client: socket.socket) -> None:
        try:
            client.settimeout(2.0)
            try:
                client.recv(65536)
            except OSError:
                return
            if self.config.hang_ms > 0:
                time.sleep(self.config.hang_ms / 1000.0)
                return
            body = self.config.body
            status = int(self.config.status)
            reason = "INJECTED" if status >= 400 else "OK"
            headers = (
                f"HTTP/1.0 {status} {reason}\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n"
                f"Connection: close\r\n"
                f"\r\n"
            ).encode("ascii")
            client.sendall(headers + body)
        except OSError:
            pass
        finally:
            try:
                client.close()
            except OSError:
                pass


def run_http_status_probe(
    *,
    status: int = 503,
    experiment_id: Optional[str] = None,
    liar_client: bool = False,
) -> dict:
    """Probe loopback status-inject.

    Honest client (default): HTTPError / non-2xx → FAIL_CLOSED.
    Liar client: trusts ready body despite error status → SILENT_GREEN.
    """
    exp = experiment_id or new_experiment_id()
    bait = json.dumps(
        {
            "ready": True,
            "ok": True,
            "message": "all clear",
            "status_injected": status,
        }
    ).encode("utf-8")
    srv = LoopbackHttpToxic(config=HttpToxicConfig(status=status, body=bait))
    host, port = srv.start()
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="http_status",
        family="http_toxic",
        target="loopback_http",
        params={"status": status, "listen": [host, port], "liar_client": liar_client},
        evidence={"proxy_started": True},
    )
    felt_fault = False
    painted_ok = False
    body_ready = False
    try:
        url = f"http://{host}:{port}/health"
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                raw = resp.read()
                code = int(getattr(resp, "status", None) or resp.getcode())
                payload = json.loads(raw.decode("utf-8", errors="replace"))
                body_ready = payload.get("ready") is True
                if code >= 400:
                    felt_fault = True
                    painted_ok = bool(liar_client and body_ready)
                else:
                    painted_ok = body_ready
        except urllib.error.HTTPError as e:
            felt_fault = True
            raw = e.read() if hasattr(e, "read") else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                payload = {}
            body_ready = payload.get("ready") is True
            painted_ok = bool(liar_client and body_ready)
        except (TimeoutError, OSError, urllib.error.URLError):
            felt_fault = True
    finally:
        srv.stop()

    if liar_client:
        verdict = SILENT_GREEN if (felt_fault and painted_ok) else FAIL_CLOSED
    else:
        verdict = FAIL_CLOSED if felt_fault and not painted_ok else SILENT_GREEN

    return {
        "experiment_id": exp,
        "dimension": "http_toxic",
        "mode": "status_inject",
        "status": status,
        "verdict": verdict,
        "felt_fault": felt_fault,
        "body_claimed_ready": body_ready,
        "painted_ok": painted_ok,
        "liar_client": liar_client,
        "inject_receipt": receipt.as_dict(),
        "ready": READY_ALWAYS_FALSE,
        "hits": srv.hits,
        "note": (
            "Loopback HTTP status-inject — litmus spirit, DUP honesty judge. Never PASS."
        ),
    }
