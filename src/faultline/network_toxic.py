"""Local-only TCP toxic proxy (Toxiproxy-inspired, loopback bind).

Optional network path for non-cooperative targets. Not a cluster chaos daemon.
"""

from __future__ import annotations

import select
import socket
import threading
import time
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class ToxicConfig:
    latency_ms: int = 0
    timeout_ms: int = 0  # 0 = off; stall after accept without forwarding
    reset_peer: bool = False  # accept then RST-like close without data
    bandwidth_kbps: int = 0  # 0 = off; throttle bytes/sec (Toxiproxy spirit)
    slicer_bytes: int = 0  # 0 = off; forward at most N bytes then close (Toxiproxy slicer)


class LoopbackToxicProxy:
    """127.0.0.1 proxy: client → proxy → upstream with optional latency/timeout."""

    def __init__(
        self,
        upstream: Tuple[str, int],
        *,
        toxic: Optional[ToxicConfig] = None,
        listen_host: str = "127.0.0.1",
        listen_port: int = 0,
    ) -> None:
        if listen_host not in ("127.0.0.1", "::1", "localhost"):
            raise ValueError("faultline network toxic binds loopback only")
        self.upstream = upstream
        self.toxic = toxic or ToxicConfig()
        self.listen_host = "127.0.0.1"
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.listen_port = listen_port
        self.connections = 0
        self.timeouts = 0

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
        self._thread = threading.Thread(target=self._serve, name="faultline-toxi", daemon=True)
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
            self.connections += 1
            threading.Thread(
                target=self._handle, args=(client,), daemon=True
            ).start()

    def _handle(self, client: socket.socket) -> None:
        try:
            if self.toxic.reset_peer:
                # Close without forwarding (Toxiproxy reset_peer spirit, loopback).
                self.timeouts += 1
                return
            if self.toxic.timeout_ms > 0:
                # Accept then stall/drop — honesty trap for clients that paint ok.
                time.sleep(self.toxic.timeout_ms / 1000.0)
                self.timeouts += 1
                return
            if self.toxic.latency_ms > 0:
                time.sleep(self.toxic.latency_ms / 1000.0)
            upstream = socket.create_connection(self.upstream, timeout=5.0)
            self._pipe(
                client,
                upstream,
                bandwidth_kbps=int(self.toxic.bandwidth_kbps or 0),
                slicer_bytes=int(self.toxic.slicer_bytes or 0),
            )
        except OSError:
            pass
        finally:
            try:
                client.close()
            except OSError:
                pass

    @staticmethod
    def _pipe(
        a: socket.socket,
        b: socket.socket,
        *,
        bandwidth_kbps: int = 0,
        slicer_bytes: int = 0,
    ) -> None:
        a.setblocking(False)
        b.setblocking(False)
        sockets = [a, b]
        # bytes per select slice; coarse throttle (loopback honesty probe)
        chunk = 65536
        if bandwidth_kbps > 0:
            chunk = max(512, int(bandwidth_kbps * 1024 / 20))  # ~50ms slice
        forwarded = 0
        try:
            while True:
                r, _, x = select.select(sockets, [], sockets, 1.0)
                if x:
                    break
                if not r:
                    continue
                for s in r:
                    other = b if s is a else a
                    try:
                        data = s.recv(chunk)
                    except OSError:
                        return
                    if not data:
                        return
                    if slicer_bytes > 0:
                        remain = slicer_bytes - forwarded
                        if remain <= 0:
                            return
                        if len(data) > remain:
                            data = data[:remain]
                    try:
                        other.sendall(data)
                    except OSError:
                        return
                    forwarded += len(data)
                    if slicer_bytes > 0 and forwarded >= slicer_bytes:
                        return
                    if bandwidth_kbps > 0:
                        # Treat value as KB/s (Toxiproxy bandwidth rate spirit).
                        time.sleep(len(data) / max(1.0, float(bandwidth_kbps) * 1024.0))
        finally:
            for s in (a, b):
                try:
                    s.close()
                except OSError:
                    pass


def demo_echo_server(host: str = "127.0.0.1", port: int = 0) -> Tuple[socket.socket, Tuple[str, int]]:
    """Tiny echo upstream for self-tests."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    s.listen(8)
    addr = s.getsockname()
    def _serve() -> None:
        s.settimeout(0.5)
        while True:
            try:
                c, _ = s.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                data = c.recv(65536)
                if data:
                    c.sendall(data)
            finally:
                c.close()
    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    return s, (addr[0], int(addr[1]))
