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
from scout.agents.signals import find_signals
from scout.agents.strategist import propose_segments
from scout.agents.writer import render_markdown, write_brief
from scout.context import RunContext
from scout.llm import BudgetExceeded
from scout.schemas import Brief, Candidate, FitAssessment, ProductProfile, RunTrace, Segment

BRIEF_RESERVE = 4  # LLM calls kept back during judging so approved companies always get briefs


class Run:
    def __init__(self, run_id: str | None = None, ctx: RunContext | None = None, runs_dir: str | Path | None = None):
        self.run_id = run_id or uuid.uuid4().hex
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,80}', self.run_id):
            raise ValueError('Invalid run ID')
        self.folder = Path(runs_dir or os.getenv('SCOUT_RUNS_DIR', 'runs')) / self.run_id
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
        self.base_totals: dict[str, float] = {}
    def save(self) -> None:
        data = {'profile': self.profile.model_dump(mode='json') if self.profile else None, 'segments': [x.model_dump(mode='json') for x in self.segments], 'candidates': [x.model_dump(mode='json') for x in self.candidates], 'assessments': [x.model_dump(mode='json') for x in self.assessments], 'briefs': [x.model_dump(mode='json') for x in self.briefs], 'trace': self.ctx.trace.model_dump(mode='json'), 'state': {'run_id': self.run_id, 'status': self.status, 'url': self.url, 'constraints': self.constraints, 'decisions': self.decisions, 'base_totals': self.base_totals}}
        for name, value in data.items():
            (self.folder / f'{name}.json').write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
    @classmethod
    def load(cls, run_id: str, runs_dir: str | Path | None = None) -> 'Run':
        run = cls(run_id, runs_dir=runs_dir)
        def read(name: str) -> Any:
            return json.loads((run.folder / f'{name}.json').read_text(encoding='utf-8'))
        state = read('state')
        run.status, run.url, run.constraints = state['status'], state['url'], state['constraints']
        run.decisions = state.get('decisions', {})
        run.base_totals = state.get('base_totals', {})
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
        self.url, self.constraints = self._clean_url(url), constraints or {}
        self.profile = analyze(product_text + '\nConstraints: ' + json.dumps(self.constraints), self.url, self.ctx)
        self.segments = propose_segments(self.profile, self.ctx, n=4)
        self.status = 'checkpoint_a'
        self.save()
        return self.profile, self.segments
    MATERIAL_FIELDS = ('one_liner', 'problem', 'target_customers', 'buyer_type', 'price_signal', 'geography', 'assumptions', 'constraints')

    def material_changes(self, edited_profile: ProductProfile | dict[str, Any]) -> list[str]:
        """Which strategy-relevant profile fields the founder changed at Checkpoint A."""
        if self.profile is None:
            return []
        edited = ProductProfile.model_validate(edited_profile)
        return [f for f in self.MATERIAL_FIELDS if getattr(edited, f, None) != getattr(self.profile, f, None)]

    def revise_segments(self, edited_profile: ProductProfile | dict[str, Any]) -> list[Segment]:
        """Regenerate segments from the corrected profile, keeping the founder's own custom segments."""
        if self.status != 'checkpoint_a':
            raise ValueError('Expected checkpoint A')
        changed = self.material_changes(edited_profile)
        self.profile = ProductProfile.model_validate(edited_profile)
        if not changed:
            return self.segments
        custom = [s for s in self.segments if s.id.startswith('custom')]
        self.segments = propose_segments(self.profile, self.ctx, n=4) + custom
        self.ctx.log('Segments regenerated after your corrections to: ' + ', '.join(changed))
        self.save()
        return self.segments

    def _fill_evidence_gap(self, candidate: Candidate, segment: Segment) -> None:
        """One bounded follow-up search when a candidate has thin evidence; the gap is reported if it stays open."""
        if len(candidate.evidence) >= 2:
            return
        from scout.tools.search import search
        from scout.verify import is_safe_public_url, sanitize_untrusted
        from scout.discovery import PERSONAL_PAGE
        topic = (segment.buying_signals or [segment.name])[0]
        query = f'"{candidate.name}" {candidate.city or ""} {topic}'.replace('  ', ' ').strip()
        try:
            found = search(query, self.ctx.trace, self.ctx.guard, max_results=6, cache=self.ctx.cache)
        except BudgetExceeded:
            self.ctx.log(f'Evidence gap left open for {candidate.name}: search budget used up')
            return
        except Exception as exc:
            self.ctx.log(f'Follow-up search failed for {candidate.name} ({type(exc).__name__})')
            return
        known = {e.url for e in candidate.evidence}
        name = candidate.name.casefold()
        added = 0
        for item in found:
            url = str(item.get('url') or '')
            snippet, _ = sanitize_untrusted(str(item.get('snippet') or ''))
            title, _ = sanitize_untrusted(str(item.get('title') or ''))
            if not url or url in known or PERSONAL_PAGE.search(url) or not is_safe_public_url(url):
                continue
            on_own_site = bool(candidate.domain) and candidate.domain in url
            if not on_own_site and name not in f'{title} {snippet}'.casefold():
                continue  # only keep results that are verifiably about this company
            from scout.schemas import Evidence
            candidate.evidence.append(Evidence(source_id=f'g{len(candidate.evidence) + 1}', url=url, title=title[:200], snippet=snippet[:400]))
            known.add(url)
            added += 1
            if added >= 2:
                break
        self.ctx.log(f'Follow-up research on {candidate.name}: ' + (f'{added} new source(s)' if added else 'no reliable new source, gap reported'))

    def judge_independence(self) -> dict[str, Any]:
        """Which models actually extracted and judged, and whether the judge really was a different model family."""
        def family(model: str) -> str:
            m = model.lower()
            for key in ('gpt-oss', 'qwen', 'llama', 'gemini', 'deepseek', 'mistral', 'mock'):
                if key in m:
                    return key
            return m.split('/')[0]
        ok = [c for c in self.ctx.trace.calls if c.ok]
        judges = {c.model for c in ok if c.tier == 'judge'}
        others = {c.model for c in ok if c.tier in ('fast', 'long')}
        shared = {family(m) for m in judges} & {family(m) for m in others}
        return {'judge_models': sorted(judges), 'research_models': sorted(others), 'independent': bool(judges) and not shared}

    def submit_checkpoint_a(self, edited_profile: ProductProfile | dict[str, Any], chosen_segment_ids: list[str], custom_segments: list[Segment | dict[str, Any]] | None = None) -> list[Candidate]:
        if self.status != 'checkpoint_a':
            raise ValueError('Expected checkpoint A')
        self.profile = ProductProfile.model_validate(edited_profile)
        self.segments = [s for s in self.segments if s.id in chosen_segment_ids] + [self._custom_segment(s, i) for i, s in enumerate(custom_segments or [], 1)]
        if not self.segments:
            raise ValueError('Choose at least one segment')
        excluded = self.constraints.get('never_suggest', []) + self.constraints.get('must_not_suggest', [])
        # Keep a third of the searches for signals and evidence follow-up: a live run showed discovery using all of them
        self.ctx.guard.reserve['max_searches'] = self.ctx.guard.budgets['max_searches'] // 3
        try:
            self.candidates = find_candidates(self.profile, self.segments, self.ctx, self.url, excluded, self.constraints)
        finally:
            self.ctx.guard.reserve.pop('max_searches', None)
        self.assessments = []
        for c in self.candidates:
            if c.status != 'kept':
                continue
            segment = next(s for s in self.segments if s.id == c.segment_id)
            if self._llm_left() <= BRIEF_RESERVE:
                c.status, c.drop_reason = 'dropped', 'Not scored: free-tier budget kept for writing your briefs'
                self.ctx.log(f'Budget kept for briefs, {c.name} not scored')
                continue
            try:
                extra = find_signals(self.profile, segment, c, self.ctx)
                known = {e.url for e in c.evidence}
                c.evidence += [e for e in extra if e.url not in known]
            except BudgetExceeded:
                pass
            except Exception as exc:  # a signals failure must never break the run
                self.ctx.log(f'Signals skipped for {c.name}: {type(exc).__name__}')
            self._fill_evidence_gap(c, segment)
            try:
                result = assess(self.profile, segment, c, self.ctx)
            except BudgetExceeded:
                c.status, c.drop_reason = 'dropped', 'Not scored: free-tier budget for this run was used up'
                self.ctx.log(f'Budget reached, {c.name} not scored')
                continue
            if result.is_competitor:
                c.status, c.drop_reason = 'dropped', 'Looks like a competitor'
            self.assessments.append(result)
            self.ctx.log(f'Scored {c.name}: {round(result.total)}/100')
        self.assessments.sort(key=lambda a: a.total, reverse=True)
        self.status = 'checkpoint_b'
        self.save()
        return self.candidates
    def submit_checkpoint_b(self, decisions: dict[str, dict[str, Any]]) -> list[Brief]:
        if self.status != 'checkpoint_b' or self.profile is None:
            raise ValueError('Expected checkpoint B')
        self.decisions = decisions
        self.rerank(decisions)
        by_id = {c.id: c for c in self.candidates}
        self.briefs = []
        for a in self.assessments:
            c = by_id[a.candidate_id]
            if c.status != 'kept' or not decisions.get(a.candidate_id, {}).get('approve'):
                continue
            try:
                self.briefs.append(write_brief(self.profile, c, a, self.ctx))
            except BudgetExceeded:
                self.ctx.log(f'Budget reached: no brief for {c.name}')
            except Exception as exc:  # one failed brief must not lose the others
                self.ctx.log(f'Brief for {c.name} failed ({type(exc).__name__}); the others are kept')
        if not self.briefs and any(d.get('approve') for d in decisions.values()):
            raise RuntimeError('No brief could be written. The free models did not answer; try again in a minute.')
        self.status = 'checkpoint_c'
        self.save()
        return self.briefs
    @staticmethod
    def _custom_segment(value: 'Segment | dict[str, Any] | str', i: int) -> Segment:
        if isinstance(value, str):
            return Segment(id=f'custom{i}', name=value, why='Added by the founder.', search_queries=[value, f'{value} company', f'{value} entreprise'])
        return Segment.model_validate(value)

    @staticmethod
    def _clean_url(url: str | None) -> str | None:
        from scout.verify import is_safe_public_url
        url = (url or '').strip()
        if not url:
            return None
        if not re.match(r'https?://', url, re.I):
            url = 'https://' + url
        return url if is_safe_public_url(url) else None

    def _llm_left(self) -> int:
        return self.ctx.settings['budgets']['max_llm_calls'] - len(self.ctx.trace.calls)

    def rerank(self, decisions: dict[str, dict[str, Any]]) -> None:
        """Apply founder rejection reasons: penalise candidates similar to rejected ones, then re-sort."""
        by_id = {c.id: c for c in self.candidates}
        rejected = [(by_id[k], v.get('reason')) for k, v in decisions.items() if k in by_id and not v.get('approve') and v.get('reason')]
        for other, reason in rejected:
            if reason in ('competitor', 'already_customer'):
                other.status, other.drop_reason = 'dropped', f'Rejected by founder: {reason.replace("_", " ")}'
        for assessment in self.assessments:  # always start from the judge's score, so penalties never stack
            self.base_totals.setdefault(assessment.candidate_id, assessment.total)
            assessment.total = self.base_totals[assessment.candidate_id]
        for assessment in self.assessments:
            candidate = by_id[assessment.candidate_id]
            for other, reason in rejected:
                if candidate.id == other.id:
                    assessment.total = 0
                    continue
                similar = (reason in ('too_big', 'too_small') and candidate.size_hint != 'unknown' and candidate.size_hint == other.size_hint) or (reason == 'wrong_country' and candidate.country != 'unknown' and candidate.country == other.country) or (reason == 'not_relevant' and candidate.segment_id == other.segment_id)
                if similar:
                    assessment.total = max(0, assessment.total - 10)
        self.assessments.sort(key=lambda a: a.total, reverse=True)
        self.save()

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
