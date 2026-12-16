"""Create a replay run for demo/replay/ by running the pipeline end to end.

Usage:
  python scripts/make_replay.py --product tests/fixtures/golden/sitesnap.json --name sitesnap-offline --offline
  python scripts/make_replay.py --product evals/golden/sitesnap.json --name sitesnap-live   (needs free keys)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--product", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--approve", type=int, default=3)
    args = ap.parse_args()
    if args.offline:
        os.environ["SCOUT_PROVIDER_OVERRIDE"] = "mock"
        os.environ["SCOUT_OFFLINE"] = "1"
    from scout.orchestrator import Run

    data = json.loads(Path(args.product).read_text(encoding="utf-8"))
    constraints = dict(data.get("constraints") or {})
    constraints["must_not_suggest"] = data.get("must_not_suggest", [])
    constraints["target_country"] = data.get("target_country")
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}", args.name):
        sys.exit("--name must be letters, digits, - or _")
    out = ROOT / "demo" / "replay"
    target = out / args.name
    if target.exists():
        for f in target.rglob("*"):
            if f.is_file():
                f.unlink()
    run = Run(args.name, runs_dir=out)
    profile, segments = run.start(data["product_description"], data.get("product_url"), constraints)
    run.submit_checkpoint_a(profile, [s.id for s in segments[:3]])
    top = [a for a in run.assessments if not a.is_competitor][: args.approve]
    run.submit_checkpoint_b({a.candidate_id: {"approve": True} for a in top})
    run.finalize({})
    print(f"Replay saved to {target} ({run.ctx.trace.totals()})")


if __name__ == "__main__":
    main()
