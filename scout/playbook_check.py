"""Validate runtime industry playbooks against the shared YAML contract."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml


_KEYS = {
    "sector", "display_name", "match_keywords", "sub_segments", "buyer_roles",
    "buying_signals", "budget_cycle", "typical_price_tolerance",
    "regulation_and_risks", "pains", "red_flags", "vocabulary",
    "search_patterns", "sources_used", "reviewed_by_human",
}


def _strings(value: Any, key: str, errors: list[str], *, allow_empty: bool = False) -> None:
    if not isinstance(value, list):
        errors.append(f"{key} must be a list of strings")
    elif not allow_empty and not value:
        errors.append(f"{key} must not be empty")
    elif any(not isinstance(item, str) or not item.strip() for item in value):
        errors.append(f"{key} must contain only non-empty strings")


def validate(path: str | Path) -> list[str]:
    """Return all schema and review errors for one playbook file."""
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        return [f"{path}: could not read YAML ({type(exc).__name__})"]
    if not isinstance(data, dict):
        return [f"{path}: top level must be a mapping"]

    errors = [f"missing key: {key}" for key in sorted(_KEYS - set(data))]
    for key in sorted(set(data) - _KEYS):
        errors.append(f"unexpected key: {key}")

    for key in ("sector", "display_name", "budget_cycle", "typical_price_tolerance"):
        if key in data and (not isinstance(data[key], str) or not data[key].strip()):
            errors.append(f"{key} must be a non-empty string")
    for key in ("match_keywords", "buying_signals", "regulation_and_risks", "pains",
                "red_flags", "vocabulary", "search_patterns", "sources_used"):
        if key in data:
            _strings(data[key], key, errors)

    for key, fields in (
        ("sub_segments", ("name", "size_hint", "notes")),
        ("buyer_roles", ("title", "cares_about")),
    ):
        if key not in data:
            continue
        values = data[key]
        if not isinstance(values, list) or not values:
            errors.append(f"{key} must be a non-empty list")
            continue
        for index, value in enumerate(values):
            prefix = f"{key}[{index}]"
            if not isinstance(value, dict):
                errors.append(f"{prefix} must be a mapping")
                continue
            for field in fields:
                if field not in value:
                    errors.append(f"{prefix} missing key: {field}")
                    continue
                if field == "cares_about":
                    _strings(value[field], f"{prefix}.{field}", errors)
                elif not isinstance(value[field], str) or not value[field].strip():
                    errors.append(f"{prefix}.{field} must be a non-empty string")
            extra = set(value) - set(fields)
            if extra:
                errors.append(f"{prefix} unexpected keys: {', '.join(sorted(extra))}")
    if "reviewed_by_human" in data and data["reviewed_by_human"] is not True:
        errors.append("reviewed_by_human must be true")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=Path("playbooks"))
    args = parser.parse_args()
    files = [args.path] if args.path.is_file() else sorted(
        p for p in args.path.glob("*.yaml") if not p.name.startswith("_")
    )
    if not files:
        print(f"No playbook YAML files found in {args.path}")
        return 1
    failed = False
    for file in files:
        errors = validate(file)
        if errors:
            failed = True
            print(f"FAIL {file}")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"OK   {file}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
