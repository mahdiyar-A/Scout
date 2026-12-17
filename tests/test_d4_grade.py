from __future__ import annotations

import json

from evals.grade import grade_run


def test_grade_checks_sources_citations_exclusions_and_brief_sections(tmp_path):
    (tmp_path / "candidates.json").write_text(json.dumps([{
        "id": "c1", "name": "Good Builder", "status": "kept",
        "evidence": [{
            "source_id": "e1", "url": "https://example.org/news",
            "title": "Project update", "snippet": "The company opened a new site.",
        }],
    }]), encoding="utf-8")
    (tmp_path / "assessments.json").write_text(json.dumps([{
        "candidate_id": "c1", "scores": [{"score": 5, "evidence_ids": ["e1"]}],
    }]), encoding="utf-8")
    (tmp_path / "briefs.json").write_text(json.dumps([{
        "company": "Good Builder", "who_they_are": "Builder.",
        "candidate_id": "c1",
        "why_fit": [{"point": "New site", "source_ids": ["e1"]}],
        "pain_and_trigger": "New project.", "likely_buyer_role": "Operations Director",
        "opening_angle": "Ask about reporting.", "validation_questions": ["How?"],
        "risks": ["Budget unknown."],
        "sources": [{"source_id": "e1", "url": "https://example.org/news"}],
    }]), encoding="utf-8")

    result = grade_run(tmp_path, {"must_not_suggest": ["Bad Builder"]})

    assert result["score_percent"] == 100
    assert all(check["passed"] for check in result["checks"])


def test_grade_fails_unsupported_scores_and_banned_candidate(tmp_path):
    (tmp_path / "candidates.json").write_text(json.dumps([{
        "id": "c1", "name": "Bad Builder", "status": "kept",
        "evidence": [{"source_id": "e1", "url": "https://example.org", "title": "x", "snippet": "y"}],
    }]), encoding="utf-8")
    (tmp_path / "assessments.json").write_text(json.dumps([{
        "candidate_id": "c1", "scores": [{"score": 1, "evidence_ids": ["unknown"]}],
    }]), encoding="utf-8")
    (tmp_path / "briefs.json").write_text("[]", encoding="utf-8")

    result = grade_run(tmp_path, {"must_not_suggest": ["Bad Builder"]})

    assert not result["checks"][1]["passed"]
    assert not result["checks"][2]["passed"]
    assert not result["checks"][3]["passed"]
