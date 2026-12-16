import argparse
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any
from scout.agents.analyst import analyze
from scout.agents.judge import assess
from scout.agents.scout import find_candidates
from scout.agents.strategist import propose_segments
from scout.agents.writer import render_markdown, write_brief
from scout.context import RunContext
from scout.schemas import Brief, Candidate, FitAssessment, ProductProfile, RunTrace, Segment

class Run:
    def __init__(self, run_id: str | None = None, ctx: RunContext | None = None):
        self.run_id = run_id or uuid.uuid4().hex
        if not re.fullmatch(r'[A-Za-z0-9_-]+', self.run_id):
            raise ValueError('Invalid run ID')
        self.folder = Path(os.getenv('SCOUT_RUNS_DIR', 'runs')) / self.run_id
        self.folder.mkdir(parents=True, exist_ok=True)
        self.ctx = ctx or RunContext()
        self.status = 'new'
        self.profile: ProductProfile | None = None
        self.segments: list[Segment] = []
        self.candidates: list[Candidate] = []
        self.assessments: list[FitAssessment] = []
        self.briefs: list[Brief] = []
        self.url: str | None = None
        self.constraints: dict[str, Any] = {}
        self.decisions: dict[str, dict[str, Any]] = {}
    def save(self) -> None:
        data = {'profile': self.profile.model_dump(mode='json') if self.profile else None, 'segments': [x.model_dump(mode='json') for x in self.segments], 'candidates': [x.model_dump(mode='json') for x in self.candidates], 'assessments': [x.model_dump(mode='json') for x in self.assessments], 'briefs': [x.model_dump(mode='json') for x in self.briefs], 'trace': self.ctx.trace.model_dump(mode='json'), 'state': {'run_id': self.run_id, 'status': self.status, 'url': self.url, 'constraints': self.constraints, 'decisions': self.decisions}}
        for name, value in data.items():
            (self.folder / f'{name}.json').write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
    @classmethod
    def load(cls, run_id: str) -> 'Run':
        run = cls(run_id)
        def read(name: str) -> Any:
            return json.loads((run.folder / f'{name}.json').read_text(encoding='utf-8'))
        state = read('state')
        run.status, run.url, run.constraints = state['status'], state['url'], state['constraints']
        run.decisions = state.get('decisions', {})
        profile = read('profile')
        run.profile = ProductProfile.model_validate(profile) if profile else None
        for name, model in [('segments', Segment), ('candidates', Candidate), ('assessments', FitAssessment), ('briefs', Brief)]:
            setattr(run, name, [model.model_validate(x) for x in read(name)])
        run.ctx.trace = RunTrace.model_validate(read('trace'))
        run.ctx.guard.trace = run.ctx.trace
        return run
    def start(self, product_text: str, url: str | None = None, constraints: dict[str, Any] | None = None) -> tuple[ProductProfile, list[Segment]]:
        if self.status != 'new':
            raise ValueError('Run already started')
        self.url, self.constraints = url, constraints or {}
        self.profile = analyze(product_text + '\nConstraints: ' + json.dumps(self.constraints), url, self.ctx)
        self.segments = propose_segments(self.profile, self.ctx)
        self.status = 'checkpoint_a'
        self.save()
        return self.profile, self.segments
    def submit_checkpoint_a(self, edited_profile: ProductProfile | dict[str, Any], chosen_segment_ids: list[str], custom_segments: list[Segment | dict[str, Any]] | None = None) -> list[Candidate]:
        if self.status != 'checkpoint_a':
            raise ValueError('Expected checkpoint A')
        self.profile = ProductProfile.model_validate(edited_profile)
        self.segments = [s for s in self.segments if s.id in chosen_segment_ids] + [Segment.model_validate(s) for s in (custom_segments or [])]
        if not self.segments:
            raise ValueError('Choose at least one segment')
        excluded = self.constraints.get('never_suggest', []) + self.constraints.get('must_not_suggest', [])
        self.candidates = find_candidates(self.profile, self.segments, self.ctx, self.url, excluded)
        for c in self.candidates:
            if c.status == 'kept':
                result = assess(self.profile, next(s for s in self.segments if s.id == c.segment_id), c, self.ctx)
                if result.is_competitor:
                    c.status, c.drop_reason = 'dropped', 'Competitor'
                self.assessments.append(result)
        self.status = 'checkpoint_b'
        self.save()
        return self.candidates
    def submit_checkpoint_b(self, decisions: dict[str, dict[str, Any]]) -> list[Brief]:
        if self.status != 'checkpoint_b' or self.profile is None:
            raise ValueError('Expected checkpoint B')
        self.decisions = decisions
        rejected = [(c, decisions[c.id].get('reason')) for c in self.candidates if c.id in decisions and not decisions[c.id].get('approve')]
        for assessment in self.assessments:
            candidate = next(c for c in self.candidates if c.id == assessment.candidate_id)
            for other, reason in rejected:
                if candidate.id == other.id:
                    continue
                similar = (reason in ('too_big', 'too_small') and candidate.size_hint != 'unknown' and candidate.size_hint == other.size_hint) or (reason == 'wrong_country' and candidate.country != 'unknown' and candidate.country == other.country) or (reason == 'not_relevant' and candidate.segment_id == other.segment_id)
                if similar:
                    assessment.total = max(0, assessment.total - 10)
        self.assessments.sort(key=lambda a: a.total, reverse=True)
        by_id = {c.id: c for c in self.candidates}
        self.briefs = [write_brief(self.profile, by_id[a.candidate_id], a, self.ctx) for a in self.assessments if by_id[a.candidate_id].status == 'kept' and decisions.get(a.candidate_id, {}).get('approve')]
        self.status = 'checkpoint_c'
        self.save()
        return self.briefs
    def finalize(self, edited_briefs_markdown: dict[str, str]) -> None:
        if self.status != 'checkpoint_c':
            raise ValueError('Expected checkpoint C')
        folder = self.folder / 'briefs'
        folder.mkdir(exist_ok=True)
        for brief in self.briefs:
            if not re.fullmatch(r'[A-Za-z0-9_-]+', brief.candidate_id):
                raise ValueError('Invalid candidate ID')
            (folder / f'{brief.candidate_id}.md').write_text(edited_briefs_markdown.get(brief.candidate_id, render_markdown(brief)), encoding='utf-8')
        self.status = 'done'
        self.save()

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--product', required=True)
    parser.add_argument('--auto', action='store_true')
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    if args.offline:
        os.environ['SCOUT_OFFLINE'] = '1'
        os.environ['SCOUT_PROVIDER_OVERRIDE'] = 'mock'
    data = json.loads(Path(args.product).read_text(encoding='utf-8'))
    constraints = dict(data.get('constraints') or {})
    constraints['must_not_suggest'] = data.get('must_not_suggest', [])
    constraints['target_country'] = data.get('target_country')
    run = Run()
    profile, segments = run.start(data['product_description'], data.get('product_url'), constraints)
    if not args.auto:
        print(f'Checkpoint A: {run.run_id}')
        return
    run.submit_checkpoint_a(profile, [s.id for s in segments])
    ranked = sorted((a for a in run.assessments if not a.is_competitor), key=lambda a: a.total, reverse=True)
    print('\nRank  Company                          Score')
    for i, a in enumerate(ranked, 1):
        company = next(c.name for c in run.candidates if c.id == a.candidate_id)
        print(f'{i:<5} {company:<32} {a.total:5.1f}')
    run.submit_checkpoint_b({a.candidate_id: {'approve': True} for a in ranked[:5]})
    run.finalize({})
    print(f'Run: {run.folder} | Trace: {run.ctx.trace.totals()}')

if __name__ == '__main__':
    main()
