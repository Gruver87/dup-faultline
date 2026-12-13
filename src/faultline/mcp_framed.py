"""MCP stdio Content-Length framing (real MCP transport; NDJSON remains default demo).

Binary-safe helpers avoid Windows text-mode newline translation breaking lengths.
"""

from __future__ import annotations

from typing import BinaryIO, Optional, TextIO, Union


def read_framed_message(stream: TextIO) -> Optional[str]:
    """Read one Content-Length framed JSON-RPC body from a text stream, or None on EOF."""
    headers: dict[str, str] = {}
    while True:
        line = stream.readline()
        if line == "":
            return None
        if line in ("\r\n", "\n"):
            break
        if ":" not in line:
            return line.strip() or None
        key, _, val = line.partition(":")
        headers[key.strip().lower()] = val.strip()
    raw_len = headers.get("content-length")
    if raw_len is None:
        return None
    try:
        n = int(raw_len)
    except ValueError:
        return None
    if n < 0:
        return None
    body = stream.read(n)
    if body == "" and n > 0:
        return None
    return body


def write_framed_message(stream: TextIO, body: str) -> None:
    """Write Content-Length framed JSON-RPC body to a text stream."""
    data = body if isinstance(body, str) else str(body)
    if data.endswith("\n"):
        data = data[:-1]
    encoded = data.encode("utf-8")
    stream.write(f"Content-Length: {len(encoded)}\r\n\r\n")
    stream.write(data)
    stream.flush()


def read_framed_bytes(stream: BinaryIO) -> Optional[str]:
    """Binary-safe framed read (preferred for live proxy pipes)."""
    headers: dict[str, str] = {}
    while True:
        line = stream.readline()
        if line == b"":
            return None
        if line in (b"\r\n", b"\n"):
            break
        if b":" not in line:
            return line.decode("utf-8", errors="replace").strip() or None
        key, _, val = line.partition(b":")
        headers[key.decode("ascii", errors="replace").strip().lower()] = (
            val.decode("ascii", errors="replace").strip()
        )
    raw_len = headers.get("content-length")
    if raw_len is None:
        return None
    try:
        n = int(raw_len)
    except ValueError:
        return None
    if n < 0:
        return None
    body = stream.read(n)
    if body == b"" and n > 0:
        return None
    return body.decode("utf-8")


def write_framed_bytes(stream: BinaryIO, body: str) -> None:
    """Binary-safe framed write."""
    data = body[:-1] if body.endswith("\n") else body
    encoded = data.encode("utf-8")
    stream.write(f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii"))
    stream.write(encoded)
    stream.flush()


StreamLike = Union[TextIO, BinaryIO]
