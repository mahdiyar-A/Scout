"""Summarise one live run folder: measured calls, tokens, latency, models, outcomes.

Usage: python -m evals.live_summary runs/<run_id> [wall_seconds]
Numbers come only from the run's own trace; nothing is estimated except where the provider
did not report tokens (the router then counts characters / 4, as noted in the trace).
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def summarise(folder: Path, wall_seconds: float | None = None) -> str:
    trace = json.loads((folder / 'trace.json').read_text(encoding='utf-8'))
    calls = trace.get('calls', [])
    ok = [c for c in calls if c.get('ok')]
    failed = [c for c in calls if not c.get('ok')]
    by_model: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for c in calls:
        by_model[(c['tier'], c['provider'], c['model'])].append(c)
    lines = ['| Tier | Provider | Model | Calls | OK | Tokens in | Tokens out | Median latency |', '|---|---|---|---|---|---|---|---|']
    for (tier, provider, model), group in sorted(by_model.items()):
        lat = sorted(c['latency_ms'] for c in group)
        lines.append(f'| {tier} | {provider} | {model} | {len(group)} | {sum(1 for c in group if c.get("ok"))} | '
                     f'{sum(c["tokens_in"] for c in group):,} | {sum(c["tokens_out"] for c in group):,} | {lat[len(lat) // 2] / 1000:.1f}s |')
    errors = Counter((c.get('error') or '')[:90] for c in failed)
    candidates = json.loads((folder / 'candidates.json').read_text(encoding='utf-8')) if (folder / 'candidates.json').exists() else []
    assessments = json.loads((folder / 'assessments.json').read_text(encoding='utf-8')) if (folder / 'assessments.json').exists() else []
    briefs = json.loads((folder / 'briefs.json').read_text(encoding='utf-8')) if (folder / 'briefs.json').exists() else []
    kept = [c for c in candidates if c.get('status') == 'kept']
    conf = Counter(a.get('confidence') for a in assessments)
    zeroed = sum(len(a.get('unsupported_claims') or []) for a in assessments)
    evid = [len(c.get('evidence') or []) for c in kept]
    out = [f'### Run `{folder.name}`', '']
    if wall_seconds:
        out.append(f'- Wall time: **{wall_seconds:.0f} s**')
    out += [
        f'- AI calls: **{len(calls)}** ({len(ok)} answered, {len(failed)} failed and fell back)',
        f'- Tokens: **{sum(c["tokens_in"] for c in ok):,} in / {sum(c["tokens_out"] for c in ok):,} out** (answered calls)',
        f'- Web searches: {len(trace.get("searches", []))}, pages read: {len(trace.get("pages", []))}',
        f'- Candidates kept: {len(kept)} of {len(candidates)}; evidence per kept candidate: '
        + (f'min {min(evid)}, median {sorted(evid)[len(evid) // 2]}, max {max(evid)}' if evid else 'n/a'),
        f'- Scored: {len(assessments)}; confidence: ' + ', '.join(f'{k} {v}' for k, v in conf.most_common()),
        f'- Rubric points removed by the evidence checks: {zeroed}',
        f'- Briefs written: {len(briefs)}',
        '', *lines, '',
    ]
    if errors:
        out += ['Failures seen (the router moved to the next model each time):', '']
        out += [f'- {n}x `{e}`' for e, n in errors.most_common(6)]
        out.append('')
    return '\n'.join(out)


if __name__ == '__main__':
    print(summarise(Path(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else None))
