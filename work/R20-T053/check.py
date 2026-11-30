#!/usr/bin/env python3
"""Coursework check runner for R20-T053 (exercises/practice/kindergarten-garden)."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    module_path = repo_root / "tools" / "course_checks" / "r20-t053.py"

    spec = importlib.util.spec_from_file_location("r20_t053", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    res = module.run_check(repo_root, evidence_dir=work_dir)
    orig = res["actual"]["original"]
    mut = res["actual"]["mutant"]
    print(
        f"PASS: original={orig['cases_passed']} cases passed ({orig['assertions_passed']} assertions); "
        f"mutant rejected ({mut['cases_failed']} failed); "
        f"evidence written to {work_dir.relative_to(repo_root)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
