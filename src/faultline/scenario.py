"""Declarative scenario load + validate (shelf-ready DX).

Formats: JSON (always), TOML (stdlib), YAML if PyYAML installed.
"""

from __future__ import annotations

import json
import tomllib
from difflib import get_close_matches
from pathlib import Path
from typing import Any, Dict, List, Sequence

from faultline.runner import known_faults, known_targets

SCHEMA = "faultline.scenario.v1"

# Keys the loader/runner actually read (litmus-style unused-key lint).
KNOWN_SCENARIO_KEYS = frozenset(
    {
        "schema",
        "Schema",
        "targets",
        "faults",
        "note",
        "with_network_toxic",
        "include_baseline",
        "command_targets",
        "targets_ext",
        "seed",
        "jobs",
        "hypotheses",
        "allow_compound",
        "single_fault",
        "wires",
        "wire",
    }
)


def load_scenario(path: Path) -> Dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"scenario not found: {path}")
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    suffix = path.suffix.lower()
    data: Dict[str, Any]
    if suffix == ".json":
        data = json.loads(text)
    elif suffix == ".toml":
        data = tomllib.loads(text)
    elif suffix in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "YAML scenarios need PyYAML: pip install pyyaml "
                "(or use .toml / .json — zero extra deps)"
            ) from exc
        loaded = yaml.safe_load(text)
        if not isinstance(loaded, dict):
            raise ValueError("scenario YAML root must be a mapping")
        data = loaded
    else:
        # Try JSON then TOML
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = tomllib.loads(text)
    if not isinstance(data, dict):
        raise ValueError("scenario root must be an object/table")
    return data


def validate_scenario(
    data: Dict[str, Any],
    *,
    strict: bool = True,
) -> Dict[str, Any]:
    """Lint scenario without running. Never PASS."""
    warnings: List[str] = []
    errors: List[str] = []

    schema = data.get("schema") or data.get("Schema")
    if schema and schema != SCHEMA:
        warnings.append(f"unexpected schema {schema!r}; expected {SCHEMA}")

    for key in data.keys():
        if key not in KNOWN_SCENARIO_KEYS:
            hint = get_close_matches(str(key), list(KNOWN_SCENARIO_KEYS), n=1, cutoff=0.5)
            tip = f" (did you mean {hint[0]!r}?)" if hint else ""
            warnings.append(f"unknown key {key!r} — nothing reads it{tip}")

    targets = _as_str_list(data.get("targets"))
    faults = _as_str_list(data.get("faults"))
    if not targets:
        errors.append("targets: required non-empty list")
    if not faults:
        errors.append("faults: required non-empty list (use ['baseline'] for smoke)")

    cmd_specs = data.get("command_targets") or data.get("targets_ext") or []
    cmd_names: List[str] = []
    if cmd_specs:
        if not isinstance(cmd_specs, list):
            errors.append("command_targets must be a list")
        else:
            for i, spec in enumerate(cmd_specs):
                if not isinstance(spec, dict):
                    errors.append(f"command_targets[{i}] must be an object")
                    continue
                n = str(spec.get("name") or "")
                argv = spec.get("argv")
                if not n:
                    errors.append(f"command_targets[{i}].name required")
                if not isinstance(argv, list) or not argv:
                    errors.append(f"command_targets[{i}].argv must be non-empty list")
                if n:
                    cmd_names.append(n)

    known_t = set(known_targets()) | set(cmd_names)
    known_f = set(known_faults())
    for t in targets:
        if t not in known_t:
            errors.append(f"unknown target: {t!r}; known={sorted(known_t)}")
    for f in faults:
        if f not in known_f:
            errors.append(f"unknown fault: {f!r}; known={sorted(known_f)}")

    # Opt-in single-fault gate (matrix suites stay multi-fault by default)
    single_fault = bool(data.get("single_fault", False))
    allow_compound = bool(data.get("allow_compound", not single_fault))
    non_baseline = [f for f in faults if f != "baseline"]
    if single_fault and len(non_baseline) > 1 and not allow_compound:
        errors.append(
            "single_fault=true but multiple non-baseline faults "
            f"{non_baseline!r} — set allow_compound=true only if compound is intentional"
        )

    wires = data.get("wires")
    if wires is not None:
        if not isinstance(wires, list) or not all(isinstance(x, str) for x in wires):
            errors.append("wires must be a list of strings")
        else:
            from faultline.wire_ledger import KNOWN_WIRES

            for w in wires:
                if w not in KNOWN_WIRES:
                    errors.append(f"unknown wire {w!r}; known={sorted(KNOWN_WIRES)}")
    wire = data.get("wire")
    if wire is not None and not isinstance(wire, str):
        errors.append("wire must be a string")
    if isinstance(wire, str) and wires and wire not in wires:
        errors.append(f"wire {wire!r} not in declared wires {wires!r}")

    if "note" in data and not isinstance(data["note"], str):
        errors.append("note must be a string")

    with_net = bool(data.get("with_network_toxic", False))
    include_baseline = data.get("include_baseline")
    if include_baseline is not None and not isinstance(include_baseline, bool):
        errors.append("include_baseline must be bool")

    hypotheses = data.get("hypotheses") or []
    if hypotheses and not isinstance(hypotheses, list):
        errors.append("hypotheses must be a list")
    else:
        from faultline.hypotheses import SUPPORTED

        for i, h in enumerate(hypotheses or []):
            if not isinstance(h, dict):
                errors.append(f"hypotheses[{i}] must be an object")
                continue
            kind = str(h.get("kind") or "")
            if kind and kind not in SUPPORTED:
                errors.append(
                    f"hypotheses[{i}].kind {kind!r} unknown; known={sorted(SUPPORTED)}"
                )

    ok = not errors and (not strict or not warnings)
    if strict and warnings and not errors:
        # strict: warnings become errors for CI
        errors.extend(f"strict: {w}" for w in warnings)
        warnings = []
        ok = False

    return {
        "ok": ok and not errors,
        "ready": False,
        "schema": SCHEMA,
        "targets": targets,
        "faults": faults,
        "with_network_toxic": with_net,
        "include_baseline": True if include_baseline is None else bool(include_baseline),
        "errors": errors,
        "warnings": warnings,
        "note": "validate ok ≠ PASS; run suite separately.",
    }


def scenario_to_run_kwargs(data: Dict[str, Any]) -> Dict[str, Any]:
    v = validate_scenario(data, strict=False)
    if v["errors"]:
        raise ValueError("; ".join(v["errors"]))
    faults = list(v["faults"])
    include_baseline = bool(v["include_baseline"])
    # If baseline listed in faults, don't double-add via include_baseline
    if "baseline" in faults:
        faults = [f for f in faults if f != "baseline"]
        include_baseline = True
    cmd = data.get("command_targets") or data.get("targets_ext") or []
    if cmd and not isinstance(cmd, list):
        raise ValueError("command_targets must be a list of tables/objects")
    hyps = data.get("hypotheses") or []
    out: Dict[str, Any] = {
        "targets": v["targets"],
        "fault_ids": faults or None,
        "include_baseline": include_baseline,
        "with_network_toxic": v["with_network_toxic"],
        "command_targets": list(cmd) if cmd else None,
        "hypotheses": list(hyps) if hyps else None,
    }
    if data.get("seed") is not None:
        out["seed"] = str(data["seed"])
    if data.get("jobs") is not None:
        out["jobs"] = int(data["jobs"])
    if data.get("wires") is not None:
        out["wires"] = list(data["wires"])
    if data.get("wire") is not None:
        out["wire"] = str(data["wire"])
    return out


def write_default_scenario(path: Path, *, fmt: str = "toml") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        body = {
            "schema": SCHEMA,
            "targets": ["honest_seal"],
            "faults": ["baseline", "timeout", "disk_full", "canary_token"],
            "with_network_toxic": False,
            "include_baseline": True,
            "note": "Edit targets/faults. Never PASS. ready always false.",
        }
        path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    else:
        text = (
            f'schema = "{SCHEMA}"\n'
            "targets = [\"honest_seal\"]\n"
            "faults = [\"baseline\", \"timeout\", \"disk_full\", \"canary_token\"]\n"
            "with_network_toxic = false\n"
            "include_baseline = true\n"
            'note = "Edit targets/faults. Never PASS. ready always false."\n'
        )
        path.write_text(text, encoding="utf-8")
    return path


def _as_str_list(val: Any) -> List[str]:
    if val is None:
        return []
    if isinstance(val, str):
        return [val]
    if isinstance(val, Sequence):
        return [str(x) for x in val]
    return []
