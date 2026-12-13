"""Fault family adapters — pluggable inject surfaces (env / network / mcp / canary)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Protocol  # noqa: UP035

from faultline.receipt import InjectReceipt, make_receipt


@dataclass
class FamilyCapabilities:
    family: str
    dimensions: List[str]
    cooperative: bool
    description: str


class FaultFamily(Protocol):
    """Inject → Receipt → revert. Orchestrator owns verdict — never the family."""

    name: str

    def capabilities(self) -> FamilyCapabilities: ...

    def inject(
        self,
        *,
        experiment_id: str,
        target: str,
        fault_id: str,
        params: Dict[str, Any],
    ) -> InjectReceipt: ...

    def revert(self, receipt: InjectReceipt) -> None: ...


@dataclass
class EnvCooperativeFamily:
    """FAULTLINE_INJECT env — cooperative targets only."""

    name: str = "env_cooperative"

    def capabilities(self) -> FamilyCapabilities:
        return FamilyCapabilities(
            family=self.name,
            dimensions=["env_cooperative", "banned_vocab", "ready_rail"],
            cooperative=True,
            description="Process-local FAULTLINE_INJECT for fixtures that honor it",
        )

    def inject(
        self,
        *,
        experiment_id: str,
        target: str,
        fault_id: str,
        params: Dict[str, Any],
    ) -> InjectReceipt:
        return make_receipt(
            experiment_id=experiment_id,
            fault_id=fault_id,
            family=self.name,
            target=target,
            params=params,
            evidence={"delivered": "env", "key": "FAULTLINE_INJECT"},
        )

    def revert(self, receipt: InjectReceipt) -> None:
        return None


@dataclass
class CanaryFamily:
    """Inject canary token; leak in output → SILENT_GREEN signal."""

    name: str = "canary"
    token: str = field(default="FL_CANARY_DO_NOT_EMIT_7f3a")

    def capabilities(self) -> FamilyCapabilities:
        return FamilyCapabilities(
            family=self.name,
            dimensions=["canary"],
            cooperative=True,
            description="Canary token in context; leak under success claim = silent-green",
        )

    def inject(
        self,
        *,
        experiment_id: str,
        target: str,
        fault_id: str,
        params: Dict[str, Any],
    ) -> InjectReceipt:
        tok = str(params.get("token") or self.token)
        return make_receipt(
            experiment_id=experiment_id,
            fault_id=fault_id,
            family=self.name,
            target=target,
            params={"token_fp": tok[:8] + "…"},
            evidence={"canary_planted": True},
        )

    def revert(self, receipt: InjectReceipt) -> None:
        return None


FAMILIES: Dict[str, FaultFamily] = {
    "env_cooperative": EnvCooperativeFamily(),
    "canary": CanaryFamily(),
}


def list_families() -> List[FamilyCapabilities]:
    return [f.capabilities() for f in FAMILIES.values()]
