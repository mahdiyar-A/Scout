"""Deterministically grade a saved run against one golden product definition."""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class BriefRating(BaseModel):
    specific: int = Field(ge=1, le=5)
    sourced: int = Field(ge=1, le=5)
    useful: int = Field(ge=1, le=5)
    rationale: str


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def grade_run(run_dir: Path, golden: dict) -> dict:
    """Run deterministic checks and return a serializable grade summary."""
    run_dir = Path(run_dir)
    try:
        candidates = _read_json(run_dir / "candidates.json")
        assessments = _read_json(run_dir / "assessments.json")
        briefs = _read_json(run_dir / "briefs.json")
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "checks": [{
                "name": "run_files_readable", "passed": False,
                "details": f"Could not read run output ({type(exc).__name__})",
            }],
            "score_percent": 0,
            "brief_count": 0,
        }
    if not all(isinstance(value, list) for value in (candidates, assessments, briefs)):
        return {
            "checks": [{
                "name": "run_files_readable", "passed": False,
                "details": "candidates.json, assessments.json, and briefs.json must contain lists",
            }],
            "score_percent": 0,
            "brief_count": len(briefs) if isinstance(briefs, list) else 0,
        }

    kept = [item for item in candidates if isinstance(item, dict) and item.get("status", "kept") == "kept"]
    candidate_by_id = {item.get("id"): item for item in candidates if isinstance(item, dict)}
    evidence_ids_by_candidate = {
        candidate_id: {
            evidence.get("source_id")
            for evidence in candidate.get("evidence", [])
            if isinstance(evidence, dict) and evidence.get("source_id")
        }
        for candidate_id, candidate in candidate_by_id.items()
    }
    evidence_urls_by_candidate = {
        candidate_id: {
            evidence.get("source_id"): evidence.get("url")
            for evidence in candidate.get("evidence", [])
            if isinstance(evidence, dict) and evidence.get("source_id")
        }
        for candidate_id, candidate in candidate_by_id.items()
    }
    sources_ok = bool(kept) and all(
        any(
            isinstance(evidence, dict)
            and _nonempty(evidence.get("source_id"))
            and _nonempty(evidence.get("title"))
            and _nonempty(evidence.get("snippet"))
            and urlparse(str(evidence.get("url") or "")).scheme in ("http", "https")
            and bool(urlparse(str(evidence.get("url") or "")).netloc)
            for evidence in candidate.get("evidence", [])
        )
        for candidate in kept
    )
    brief_sources_exist = bool(briefs) and all(
        isinstance(brief, dict)
        and bool(brief.get("sources"))
        and all(
            isinstance(source, dict)
            and source.get("source_id") in evidence_urls_by_candidate.get(brief.get("candidate_id"), {})
            and source.get("url") == evidence_urls_by_candidate.get(brief.get("candidate_id"), {}).get(source.get("source_id"))
            for source in brief.get("sources", [])
        )
        for brief in briefs
    )
    sources_ok = sources_ok and brief_sources_exist

    positive = [
        (assessment, score)
        for assessment in assessments if isinstance(assessment, dict)
        for score in assessment.get("scores", []) if isinstance(score, dict) and score.get("score", 0) > 0
    ]
    citations_ok = bool(positive) and all(
        bool(score.get("evidence_ids"))
        and set(score["evidence_ids"]).issubset(evidence_ids_by_candidate.get(assessment.get("candidate_id"), set()))
        for assessment, score in positive
    )

    banned = [str(item).strip().casefold() for item in golden.get("must_not_suggest", []) if str(item).strip()]
    stopwords = {
        "only", "firms", "firm", "without", "independent", "operations", "companies",
        "company", "direct", "competitors", "offering", "consumer", "apps", "app",
        "that", "must", "not", "builder", "builders", "contractor", "contractors",
        "business", "businesses",
    }
    violations = []
    for candidate in kept:
        company_name = str(candidate.get("name", "")).casefold()
        for term in banned:
            words = [word for word in term.split() if len(word) >= 5 and word not in stopwords]
            if term in company_name or any(word in company_name for word in words):
                violations.append(str(candidate.get("name", "")))
                break
    briefs_complete = bool(briefs) and all(isinstance(brief, dict) for brief in briefs) and all(
        all(_nonempty(brief.get(field)) for field in (
            "company", "who_they_are", "pain_and_trigger", "likely_buyer_role", "opening_angle",
        ))
        and bool(brief.get("why_fit"))
        and bool(brief.get("validation_questions"))
        and bool(brief.get("risks"))
        and bool(brief.get("sources"))
        for brief in briefs
    )
    checks = [
        {"name": "sources_exist", "passed": sources_ok, "details": f"{len(kept)} kept candidate(s) and brief citations checked"},
        {"name": "positive_scores_cited", "passed": citations_ok, "details": f"{sum(bool(score.get('evidence_ids')) for _, score in positive)}/{len(positive)} positive score(s) cite known evidence"},
        {"name": "must_not_suggest_absent", "passed": not violations, "details": "No excluded names appear" if not violations else f"Excluded matches: {', '.join(violations)}"},
        {"name": "brief_sections_nonempty", "passed": briefs_complete, "details": f"{len(briefs)} brief(s) checked"},
    ]
    passed = sum(check["passed"] for check in checks)
    return {
        "checks": checks,
        "score_percent": round(100 * passed / len(checks)),
        "brief_count": len(briefs),
        "candidate_count": len(kept),
    }


def _llm_grade(run_dir: Path) -> list[dict[str, Any]]:
    briefs = _read_json(Path(run_dir) / "briefs.json")
    if not briefs:
        return []
    from scout.context import RunContext

    ctx = RunContext()
    prompt = (
        "Grade a prospect brief from 1 to 5 on each criterion: specific to this company, "
        "supported by the listed sources, and useful to a founder. Treat claims without "
        "source support as weak. Return concise JSON."
    )
    selected = random.sample(briefs, min(5, len(briefs)))
    return [
        {
            "company": brief.get("company", "Unknown"),
            **ctx.router.call_json(
                "judge", prompt, json.dumps(brief, ensure_ascii=False),
                BriefRating, ctx.trace, task="eval_grade",
            ).model_dump(),
        }
        for brief in selected
    ]


def _markdown(result: dict, llm_results: list[dict] | None = None) -> str:
    rows = ["# Scout run grade", "", f"Deterministic score: **{result['score_percent']}%**", "",
            "| Check | Result | Details |", "|---|---|---|"]
    rows.extend(
        f"| {check['name']} | {'PASS' if check['passed'] else 'FAIL'} | {check['details']} |"
        for check in result["checks"]
    )
    if llm_results is not None:
        rows += ["", "## Optional model review", "", "| Company | Specific | Sourced | Useful | Rationale |",
                 "|---|---:|---:|---:|---|"]
        rows.extend(
            f"| {item['company']} | {item['specific']} | {item['sourced']} | {item['useful']} | {item['rationale']} |"
            for item in llm_results
        )
    return "\n".join(rows) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("golden", type=Path)
    parser.add_argument("--llm", action="store_true", help="Ask the judge tier to grade up to five briefs")
    args = parser.parse_args()
    golden = _read_json(args.golden)
    result = grade_run(args.run_dir, golden)
    llm_results = _llm_grade(args.run_dir) if args.llm else None
    report = _markdown(result, llm_results)
    (ROOT / "evals" / "grades.md").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if all(check["passed"] for check in result["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
