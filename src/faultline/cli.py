"""CLI for DUP Faultline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Optional

from faultline import __version__
from faultline.faults import list_faults
from faultline.pack import export_matrix_md, seal_suite, verify_pack
from faultline.runner import known_faults, known_targets, run_suite
from faultline.vocab import READY_ALWAYS_FALSE


def _print(obj: Any) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="faultline",
        description=(
            "DUP Faultline — honesty chaos choreographer. "
            "Certify fail-closed vs silent-green. Never PASS."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Show version, targets, faults, ready=false")
    sub.add_parser("faults", help="List honesty fault classes")
    sub.add_parser("targets", help="List built-in targets")

    p_run = sub.add_parser("run", help="Run suite (target × fault matrix)")
    p_run.add_argument("--target", action="append", dest="targets", default=None)
    p_run.add_argument("--fault", action="append", dest="faults", default=None)
    p_run.add_argument("--no-baseline", action="store_true")
    p_run.add_argument("--work", type=Path, default=None)
    p_run.add_argument("--seal", type=Path, default=None, help="Write pack dir")
    p_run.add_argument("--matrix-md", type=Path, default=None)

    p_verify = sub.add_parser("verify", help="Verify a sealed pack directory")
    p_verify.add_argument("pack_dir", type=Path)

    p_matrix = sub.add_parser("matrix", help="Re-run suite and print markdown matrix")
    p_matrix.add_argument("--target", action="append", dest="targets", default=None)

    args = parser.parse_args(argv)

    if args.cmd == "doctor":
        _print(
            {
                "ok": True,
                "product": "dup-faultline",
                "version": __version__,
                "ready": READY_ALWAYS_FALSE,
                "targets": known_targets(),
                "faults": known_faults(),
                "does_not_prove": [
                    "PASS",
                    "security audit",
                    "48h soak",
                    "production-ready",
                ],
                "note": "Honesty certification under injectors — not an audit firm.",
            }
        )
        return 0

    if args.cmd == "faults":
        _print(
            {
                "faults": [
                    {
                        "id": f.id,
                        "title": f.title,
                        "honesty_trap": f.honesty_trap,
                    }
                    for f in list_faults()
                ],
                "ready": READY_ALWAYS_FALSE,
            }
        )
        return 0

    if args.cmd == "targets":
        _print({"targets": known_targets(), "ready": READY_ALWAYS_FALSE})
        return 0

    if args.cmd == "run":
        suite = run_suite(
            targets=args.targets,
            fault_ids=args.faults,
            include_baseline=not args.no_baseline,
            work_root=args.work,
        )
        if args.matrix_md:
            args.matrix_md.write_text(export_matrix_md(suite), encoding="utf-8")
        if args.seal:
            sealed = seal_suite(suite, args.seal)
            suite["seal"] = {
                "out_dir": sealed["out_dir"],
                "suite_sha256": sealed["suite_sha256"],
            }
        _print(suite)
        # Exit 1 if any silent-green (honesty fail), else 0. Still not PASS.
        if int((suite.get("summary") or {}).get("silent_green") or 0) > 0:
            return 1
        return 0

    if args.cmd == "verify":
        _print(verify_pack(args.pack_dir))
        return 0

    if args.cmd == "matrix":
        suite = run_suite(targets=args.targets)
        sys.stdout.write(export_matrix_md(suite))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
