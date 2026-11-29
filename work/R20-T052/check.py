#!/usr/bin/env python3
"""Coursework check runner for R20-T052 (exercises/practice/acronym)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    module_path = repo_root / "tools" / "course_checks" / "r20-t052.py"

    spec = importlib.util.spec_from_file_location("r20_t052", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.run_check(repo_root, evidence_dir=work_dir)
    copy1 = result["actual"]["copy1"]
    print(
        f"PASS: {copy1['cases_passed']} test cases "
        f"({copy1['assertions_passed']} assertions) passed in both fresh copies; "
        f"evidence written to {work_dir.relative_to(repo_root)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
