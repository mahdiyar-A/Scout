"""Score the Scout pipeline against the golden set and write evals/report.md.

Usage:
  python evals/run_evals.py            # live, needs free keys
  python evals/run_evals.py --offline  # mock models, checks the plumbing only
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def golden_files() -> list[Path]:
    files = sorted(p for p in (ROOT / "evals/golden").glob("*.json") if not p.name.startswith("_"))
    return files or sorted((ROOT / "tests/fixtures/golden").glob("*.json"))


def similar(a: str, b: str) -> float:
    a, b = a.casefold(), b.casefold()
    words_a, words_b = set(a.split()), set(b.split())
    overlap = len(words_a & words_b) / max(1, min(len(words_a), len(words_b)))
    return max(SequenceMatcher(None, a, b).ratio(), overlap)


def evaluate(path: Path) -> dict:
    from scout.orchestrator import Run

    data = json.loads(path.read_text(encoding="utf-8"))
    constraints = dict(data.get("constraints") or {})
    constraints["must_not_suggest"] = data.get("must_not_suggest", [])
    constraints["target_country"] = data.get("target_country")
    t0 = time.time()
    run = Run(runs_dir=ROOT / "runs" / "evals")
    row = {"product": data.get("product_name", path.stem), "error": None}
    try:
        profile, segments = run.start(data["product_description"], data.get("product_url"), constraints)
        expected = [s["name"] for s in data.get("expected_segments", [])]
        hits = sum(1 for e in expected if any(similar(e, s.name) >= 0.5 for s in segments))
        row["segment_recall"] = f"{hits}/{len(expected)}" if expected else "n/a"
        row["b2b_correct"] = (profile.buyer_type == "b2b") == bool(data.get("is_b2b", True))
        run.submit_checkpoint_a(profile, [s.id for s in segments[:3]])
        kept = [c for c in run.candidates if c.status == "kept"]
        row["candidates_kept"] = len(kept)
        row["candidates_dropped"] = len(run.candidates) - len(kept)
        row["with_sources_pct"] = round(100 * sum(1 for c in kept if c.evidence) / max(1, len(kept)))
        scores = [s for a in run.assessments for s in a.scores]
        unsupported = sum(len(a.unsupported_claims) for a in run.assessments)
        row["unsupported_claims_per_prospect"] = round(unsupported / max(1, len(run.assessments)), 2)
        row["positive_scores_cited_pct"] = round(100 * sum(1 for s in scores if s.score > 0 and s.evidence_ids) / max(1, sum(1 for s in scores if s.score > 0)))
        banned = [b.casefold() for b in data.get("must_not_suggest", [])]
        row["must_not_suggest_hits"] = sum(1 for c in kept for b in banned if similar(b, c.name) >= 0.8)
        top = [a for a in run.assessments if not a.is_competitor][:3]
        run.submit_checkpoint_b({a.candidate_id: {"approve": True} for a in top})
        row["briefs"] = len(run.briefs)
    except Exception as exc:  # report, never crash the whole eval
        row["error"] = f"{type(exc).__name__}: {exc}"[:200]
    t = run.ctx.trace.totals()
    row.update(llm_calls=t["llm_calls"], tokens=t["tokens_in"] + t["tokens_out"], searches=t["searches"],
               pages=t["pages"], seconds=round(time.time() - t0, 1),
               providers=", ".join(sorted({c.provider for c in run.ctx.trace.calls if c.ok})) or "none",
               failed_calls=sum(1 for c in run.ctx.trace.calls if not c.ok))
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    if args.offline:
        os.environ["SCOUT_PROVIDER_OVERRIDE"] = "mock"
        os.environ["SCOUT_OFFLINE"] = "1"
    rows = [evaluate(p) for p in golden_files()]
    cols = list(dict.fromkeys(k for r in rows for k in r))
    lines = ["# Scout eval report", "", f"Mode: {'offline (mock models)' if args.offline else 'live free tiers'}", "",
             "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(r.get(c, "")) for c in cols) + " |" for r in rows]
    report = "\n".join(lines) + "\n"
    (ROOT / "evals/report.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
