from __future__ import annotations

from pathlib import Path

import yaml

from scout.playbook_check import validate


ROOT = Path(__file__).resolve().parents[1]


def test_every_runtime_playbook_passes_validation():
    files = sorted(path for path in (ROOT / "playbooks").glob("*.yaml") if not path.name.startswith("_"))
    assert len(files) >= 8
    assert all(not validate(path) for path in files)


def test_validator_reports_missing_keys_wrong_types_and_human_review(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump({
        "sector": "bad",
        "match_keywords": "not a list",
        "reviewed_by_human": False,
    }), encoding="utf-8")

    errors = validate(path)

    assert any("missing key" in error for error in errors)
    assert any("match_keywords must be a list" in error for error in errors)
    assert "reviewed_by_human must be true" in errors
