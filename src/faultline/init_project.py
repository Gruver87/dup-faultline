"""Scaffold a consumer project — litmus-lite init spirit, DUP honesty contract."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from faultline.scenario import write_default_scenario


CONSUMER_GHA = """# Drop into .github/workflows/faultline.yml in YOUR repo.
# Fails the job if Faultline finds SILENT_GREEN (honesty failure).
# ok exit ≠ PASS / soak / audit.
name: faultline-honesty
on:
  pull_request:
  workflow_dispatch:

jobs:
  honesty:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install Faultline
        run: pip install dup-faultline
      - name: Run scenario
        run: |
          faultline validate --strict .faultline/scenario.toml
          set +e
          faultline run --scenario .faultline/scenario.toml --matrix-md faultline-matrix.md --junit faultline-honesty.xml
          code=$?
          set -e
          # 0 = no SILENT_GREEN this run (still not PASS); 3 = honesty rupture
          exit $code
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: faultline-matrix
          path: |
            faultline-matrix.md
            faultline-honesty.xml
"""

MCP_SNIPPET = {
    "mcpServers": {
        "dup-faultline": {
            "command": "uvx",
            "args": ["--from", "dup-faultline", "dup-faultline-mcp"],
        }
    }
}

README_SNIPPET = """# Faultline in this project

```powershell
pip install dup-faultline
faultline validate --strict .faultline/scenario.toml
faultline run --scenario .faultline/scenario.toml --matrix-md .faultline/matrix.md
faultline explain --suite-json .faultline/last-suite.json --lang ru
```

- Exit `3` = at least one `SILENT_GREEN` (honesty rupture).
- Exit `0` = no silent-green **in this run** — still **not** PASS / soak / audit.
- `ready` is always `false`. Prefer: `faultline ci github` for a full workflow.
"""


def init_project(
    root: Path,
    *,
    with_mcp: bool = True,
    with_gha: bool = True,
    fmt: str = "toml",
) -> Dict[str, Any]:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    fl = root / ".faultline"
    fl.mkdir(parents=True, exist_ok=True)
    written: List[str] = []

    scen_name = "scenario.json" if fmt == "json" else "scenario.toml"
    scen = write_default_scenario(fl / scen_name, fmt=fmt)
    written.append(str(scen.relative_to(root)) if root in scen.parents else str(scen))

    readme = fl / "README.md"
    readme.write_text(README_SNIPPET, encoding="utf-8")
    written.append(str(readme.relative_to(root)))

    if with_gha:
        gha_dir = root / ".github" / "workflows"
        gha_dir.mkdir(parents=True, exist_ok=True)
        gha = gha_dir / "faultline.yml"
        if not gha.exists():
            gha.write_text(CONSUMER_GHA, encoding="utf-8")
            written.append(str(gha.relative_to(root)))
        else:
            sample = fl / "github-action-faultline.yml"
            sample.write_text(CONSUMER_GHA, encoding="utf-8")
            written.append(str(sample.relative_to(root)))

    if with_mcp:
        mcp_path = root / ".mcp.json"
        if mcp_path.exists():
            tip = fl / "mcp.snippet.json"
            tip.write_text(json.dumps(MCP_SNIPPET, indent=2) + "\n", encoding="utf-8")
            written.append(str(tip.relative_to(root)))
        else:
            mcp_path.write_text(json.dumps(MCP_SNIPPET, indent=2) + "\n", encoding="utf-8")
            written.append(str(mcp_path.relative_to(root)))

    return {
        "ok": True,
        "ready": False,
        "root": str(root.resolve()),
        "written": written,
        "next": [
            f"faultline validate --strict {fl / scen_name}",
            f"faultline run --scenario {fl / scen_name}",
            "faultline demo",
        ],
        "note": "Scaffold only — not PASS, not soak, not a security audit.",
    }
