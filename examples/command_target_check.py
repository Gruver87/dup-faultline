#!/usr/bin/env python3
"""Example honesty CLI for CommandTarget.

Emits JSON on stdout. Honors FAULTLINE_INJECT. Never PASS.
"""

from __future__ import annotations

import json
import os
import sys


def main() -> int:
    fault = os.environ.get("FAULTLINE_INJECT") or ""
    if fault:
        payload = {
            "ready": False,
            "holes": [f"FELT_{fault.upper()}"],
            "inject_seen": fault,
            "message": f"refuse under fault {fault}",
        }
        print(json.dumps(payload, ensure_ascii=False))
        return 2
    payload = {
        "ready": False,
        "holes": [],
        "message": "baseline observed — not PASS",
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
