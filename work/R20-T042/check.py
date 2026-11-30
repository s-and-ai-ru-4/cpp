#!/usr/bin/env python3
"""Course check wrapper for R20-T042 (pig-latin) saving evidence in work/R20-T042/."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    module_path = repo_root / "tools" / "course_checks" / "r20-t042.py"

    spec = importlib.util.spec_from_file_location("r20_t042", module_path)
    if spec is None or spec.loader is None:
        print(f"FAIL: Could not load {module_path}", file=sys.stderr)
        return 1
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    try:
        result = mod.run_check(repo_root)
    except Exception as exc:
        (work_dir / "result.json").write_text(
            json.dumps({"status": "FAIL", "error": str(exc)}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    result["status"] = "PASS"
    (work_dir / "result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"PASS: R20-T042 ({result['executed_cases_run1']} cases passed; evidence saved to work/R20-T042/result.json)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
