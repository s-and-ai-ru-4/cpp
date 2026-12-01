#!/usr/bin/env python3
"""Path and configuration checker for exercises/practice/minesweeper (R20-T038)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REQUIRED_ROLES = ("solution", "test", "example")
OPTIONAL_ROLES = ("editor",)
ALL_ROLES = REQUIRED_ROLES + OPTIONAL_ROLES


class ConfigValidationError(RuntimeError):
    """Raised when .meta/config.json fails structural or path validation."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


def validate_exercise_config(exercise_dir: Path) -> dict[str, list[str]]:
    """Parse .meta/config.json files object and validate every declared path."""
    exercise_root = exercise_dir.resolve()
    config_path = exercise_root / ".meta" / "config.json"
    if not config_path.is_file():
        raise ConfigValidationError("missing_config", f"Missing config.json: {config_path}")

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigValidationError("invalid_json", f"Invalid JSON in {config_path}: {exc}") from exc

    files = config.get("files")
    if not isinstance(files, dict):
        raise ConfigValidationError("missing_files_object", "config.json missing 'files' object")

    resolved_roles: dict[str, list[str]] = {}
    for role in ALL_ROLES:
        if role not in files:
            if role in REQUIRED_ROLES:
                raise ConfigValidationError(f"missing_role_{role}", f"Missing required files.{role} list")
            continue

        entries = files[role]
        if not isinstance(entries, list) or (role in REQUIRED_ROLES and len(entries) == 0):
            raise ConfigValidationError(
                f"invalid_role_{role}",
                f"files.{role} must be a non-empty list of relative paths",
            )

        role_paths: list[str] = []
        for raw_entry in entries:
            if not isinstance(raw_entry, str) or not raw_entry.strip():
                raise ConfigValidationError(
                    f"invalid_path_{role}",
                    f"Empty or non-string path in files.{role}: {raw_entry!r}",
                )

            rel_path = Path(raw_entry)
            if rel_path.is_absolute() or ".." in rel_path.parts:
                raise ConfigValidationError(
                    "outside_exercise",
                    f"Path in files.{role} escapes exercise directory via traversal or absolute path: {raw_entry}",
                )

            candidate = (exercise_root / rel_path).resolve()
            try:
                candidate.relative_to(exercise_root)
            except ValueError as exc:
                raise ConfigValidationError(
                    "outside_exercise",
                    f"Resolved path in files.{role} is outside {exercise_root}: {candidate}",
                ) from exc

            if not candidate.is_file():
                reason = "missing_reference" if role == "example" else f"missing_{role}"
                raise ConfigValidationError(
                    reason,
                    f"Declared {role} file does not exist inside exercise directory: {raw_entry}",
                )

            role_paths.append(rel_path.as_posix())

        resolved_roles[role] = role_paths

    return resolved_roles


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate exercise .meta/config.json file roles and containment."
    )
    parser.add_argument(
        "exercise_dir",
        nargs="?",
        default=str(Path(__file__).resolve().parents[2] / "exercises" / "practice" / "minesweeper"),
        help="Path to the exercise directory (default: exercises/practice/minesweeper)",
    )
    parser.add_argument("--json", action="store_true", help="Emit validation result as JSON")
    args = parser.parse_args(argv)

    exercise_dir = Path(args.exercise_dir)
    try:
        resolved = validate_exercise_config(exercise_dir)
    except ConfigValidationError as exc:
        if args.json:
            print(json.dumps({"ok": False, "reason": exc.reason, "error": str(exc)}))
        else:
            print(f"FAIL [{exc.reason}]: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({"ok": True, "exercise_dir": str(exercise_dir.resolve()), "files": resolved}))
    else:
        summary = ", ".join(f"{role}={len(paths)}" for role, paths in resolved.items())
        print(f"OK: {exercise_dir} metadata valid ({summary})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
