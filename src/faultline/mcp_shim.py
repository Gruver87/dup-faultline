"""MCP stdio JSON-RPC fault shim (ChaosMCP / mcpfault inspired).

Sits between client and upstream MCP server on stdio. Injects drop / delay /
corrupt on matching tool responses. Local process only — not a network service.
Verdict stays in Faultline oracle; shim only emits observations + receipts.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional  # List used by pipe_lines


@dataclass
class McpShimFault:
    """One inject rule for a JSON-RPC message stream."""

    kind: str  # drop | delay | corrupt | none
    delay_ms: int = 0
    match_method: Optional[str] = None  # e.g. tools/call
    applied: int = 0


@dataclass
class McpShimObservation:
    request_id: Any
    method: str
    fault_kind: str
    upstream_forwarded: bool
    response_emitted: bool
    corrupt: bool = False
    note: str = ""


@dataclass
class McpStdioShim:
    """Byte-line JSON-RPC fault engine (deterministic, no RNG theatre)."""

    fault: McpShimFault = field(default_factory=lambda: McpShimFault(kind="none"))
    observations: List[McpShimObservation] = field(default_factory=list)

    def process_line(self, line: str) -> Optional[str]:
        """Return line to emit downstream, or None if dropped."""
        raw = line.strip()
        if not raw:
            return line
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return line
        if not isinstance(msg, dict):
            return line
        # Responses have id + result/error, no method — fault on response path
        # when prior rule says so via applied counter on requests.
        if "method" in msg:
            return self._on_request(msg, raw)
        return self._on_response(msg, raw)

    def _match(self, method: str) -> bool:
        if not self.fault.match_method:
            return True
        return method == self.fault.match_method or method.endswith(
            self.fault.match_method
        )

    def _on_request(self, msg: Dict[str, Any], raw: str) -> Optional[str]:
        method = str(msg.get("method") or "")
        if self.fault.kind == "none" or not self._match(method):
            self.observations.append(
                McpShimObservation(
                    request_id=msg.get("id"),
                    method=method,
                    fault_kind="none",
                    upstream_forwarded=True,
                    response_emitted=True,
                )
            )
            return raw
        # Always forward request; faults act on response (except we mark intent).
        self.observations.append(
            McpShimObservation(
                request_id=msg.get("id"),
                method=method,
                fault_kind=self.fault.kind,
                upstream_forwarded=True,
                response_emitted=True,
                note="fault armed for matching response",
            )
        )
        self.fault.applied += 1
        return raw

    def _on_response(self, msg: Dict[str, Any], raw: str) -> Optional[str]:
        if self.fault.kind == "none" or self.fault.applied <= 0:
            return raw
        kind = self.fault.kind
        rid = msg.get("id")
        if kind == "delay":
            time.sleep(max(0, self.fault.delay_ms) / 1000.0)
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="delay",
                    upstream_forwarded=True,
                    response_emitted=True,
                )
            )
            self.fault.applied -= 1
            return raw
        if kind == "drop":
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="drop",
                    upstream_forwarded=True,
                    response_emitted=False,
                    note="response dropped — client may retry / silent-green",
                )
            )
            self.fault.applied -= 1
            return None
        if kind == "corrupt":
            bad = dict(msg)
            if "result" in bad:
                bad["result"] = {"__faultline_corrupt": True, "was": bad.get("result")}
            else:
                bad["result"] = {"__faultline_corrupt": True}
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="corrupt",
                    upstream_forwarded=True,
                    response_emitted=True,
                    corrupt=True,
                )
            )
            self.fault.applied -= 1
            return json.dumps(bad, ensure_ascii=False)
        return raw

    def process_stream(self, lines: Iterator[str]) -> Iterator[str]:
        for line in lines:
            out = self.process_line(line if line.endswith("\n") else line + "\n")
            if out is not None:
                yield out if out.endswith("\n") else out + "\n"

    def pipe_lines(self, lines: List[str]) -> List[str]:
        """Live transformer over a batch of JSON-RPC lines (ChaosMCP pipe spirit)."""
        return list(self.process_stream(iter(lines)))

    def four_facts_stub(
        self,
        *,
        upstream_executed: bool,
        response_ok: bool,
        client_saw_ok: bool,
        ground_truth_ok: bool,
    ) -> Dict[str, Any]:
        """ChaosMCP-style fact ledger — oracle input, never a PASS badge."""
        return {
            "upstream_executed": upstream_executed,
            "response_ok": response_ok,
            "client_saw_ok": client_saw_ok,
            "ground_truth_ok": ground_truth_ok,
            "note": "Four facts are observations — Faultline never maps them to PASS.",
        }
