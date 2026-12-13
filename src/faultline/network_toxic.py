"""Local-only TCP toxic proxy (Toxiproxy-inspired, loopback bind).

Optional network path for non-cooperative targets. Not a cluster chaos daemon.

Naming honesty (0.2.9): Toxiproxy `slicer` = chunk+delay; `limit_data` = cap bytes
then close. Our 0.2.8 mode `slicer` was limit_data — both names accepted for that path.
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
    bandwidth_kbps: int = 0  # 0 = off; throttle bytes/sec
    limit_data_bytes: int = 0  # Toxiproxy limit_data — forward ≤N then close
    slicer_bytes: int = 0  # alias of limit_data_bytes (0.2.8 back-compat)
    slow_close_ms: int = 0  # delay before socket close
    # Real Toxiproxy slicer (chunk + delay)
    packet_slice_bytes: int = 0  # 0 = off; max chunk size when forwarding
    packet_slice_delay_ms: int = 0
    # Deterministic packet loss: drop every Nth chunk (Toxiproxy spirit, no RNG)
    packet_loss_every: int = 0  # 0 = off; 2 = drop 2nd,4th,...


class LoopbackToxicProxy:
    """127.0.0.1 proxy: client → proxy → upstream with optional toxics."""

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
        upstream: Optional[socket.socket] = None
        try:
            if self.toxic.reset_peer:
                self.timeouts += 1
                return
            if self.toxic.timeout_ms > 0:
                time.sleep(self.toxic.timeout_ms / 1000.0)
                self.timeouts += 1
                return
            if self.toxic.latency_ms > 0:
                time.sleep(self.toxic.latency_ms / 1000.0)
            upstream = socket.create_connection(self.upstream, timeout=5.0)
            limit = int(self.toxic.limit_data_bytes or self.toxic.slicer_bytes or 0)
            self._pipe(
                client,
                upstream,
                bandwidth_kbps=int(self.toxic.bandwidth_kbps or 0),
                limit_data_bytes=limit,
                packet_slice_bytes=int(self.toxic.packet_slice_bytes or 0),
                packet_slice_delay_ms=int(self.toxic.packet_slice_delay_ms or 0),
                packet_loss_every=int(self.toxic.packet_loss_every or 0),
            )
        except OSError:
            pass
        finally:
            if self.toxic.slow_close_ms > 0:
                time.sleep(self.toxic.slow_close_ms / 1000.0)
            for s in (client, upstream):
                if s is None:
                    continue
                try:
                    s.close()
                except OSError:
                    pass

    @staticmethod
    def _pipe(
        a: socket.socket,
        b: socket.socket,
        *,
        bandwidth_kbps: int = 0,
        limit_data_bytes: int = 0,
        packet_slice_bytes: int = 0,
        packet_slice_delay_ms: int = 0,
        packet_loss_every: int = 0,
    ) -> None:
        a.setblocking(False)
        b.setblocking(False)
        sockets = [a, b]
        chunk = 65536
        if bandwidth_kbps > 0:
            chunk = max(512, int(bandwidth_kbps * 1024 / 20))
        if packet_slice_bytes > 0:
            chunk = min(chunk, max(1, packet_slice_bytes))
        forwarded = 0
        chunk_i = 0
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
                    if limit_data_bytes > 0:
                        remain = limit_data_bytes - forwarded
                        if remain <= 0:
                            return
                        if len(data) > remain:
                            data = data[:remain]
                    # Real slicer: emit in packet_slice_bytes chunks with delay
                    offset = 0
                    while offset < len(data):
                        piece = data[offset:]
                        if packet_slice_bytes > 0:
                            piece = data[offset : offset + packet_slice_bytes]
                        chunk_i += 1
                        if packet_loss_every > 0 and (chunk_i % packet_loss_every) == 0:
                            # drop this piece deterministically
                            offset += len(piece)
                            continue
                        try:
                            other.sendall(piece)
                        except OSError:
                            return
                        forwarded += len(piece)
                        offset += len(piece)
                        if packet_slice_delay_ms > 0:
                            time.sleep(packet_slice_delay_ms / 1000.0)
                        if bandwidth_kbps > 0:
                            time.sleep(
                                len(piece) / max(1.0, float(bandwidth_kbps) * 1024.0)
                            )
                        if limit_data_bytes > 0 and forwarded >= limit_data_bytes:
                            return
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
