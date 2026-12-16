import json
import pytest
from scout.agents.analyst import analyze
from scout.agents.judge import assess
from scout.agents.scout import Candidates, find_candidates
from scout.agents.strategist import propose_segments
from scout.context import RunContext
from scout.llm import Router
from scout.schemas import Candidate, Evidence, FitAssessment, ProductProfile, RunTrace, Segment
from scout.tools.cache import Cache


@pytest.fixture
def ctx(monkeypatch, tmp_path):
    monkeypatch.setenv('SCOUT_PROVIDER_OVERRIDE', 'mock')
    monkeypatch.setenv('SCOUT_OFFLINE', '1')
    monkeypatch.setenv('SCOUT_RUNS_DIR', str(tmp_path))
    return RunContext(cache=Cache(tmp_path / 'cache.sqlite'), log=lambda line: None)


def test_evidence_replaced_directory_dropped_and_single_extraction(ctx, monkeypatch):
    profile = ProductProfile(name='A', one_liner='B', problem='C', buyer_type='b2b')
    segment = Segment(id='s', name='S', why='W', search_queries=['one', 'two'])
    results = [{'url': 'https://company.example/', 'title': 'Real title', 'snippet': 'Real snippet'}, {'url': 'https://linkedin.com/company/a', 'title': 'Directory', 'snippet': 'Listing'}]
    monkeypatch.setattr('scout.agents.scout.search', lambda *args, **kwargs: results)
    monkeypatch.setattr('scout.agents.scout.read', lambda *args, **kwargs: 'Acme company')
    original = ctx.router._request
    def request(provider, model, system, user, task):
        if task != 'scout_extract':
            return original(provider, model, system, user, task)
        candidates = []
        for i, result in enumerate(results):
            candidates.append({'id': str(i), 'name': 'Acme' if i == 0 else 'Directory', 'website': result['url'], 'domain': '', 'segment_id': 's', 'evidence': [{'source_id': f'e{i}', 'url': result['url'], 'title': 'Made up', 'snippet': 'Paraphrased'}]})
        return json.dumps({'candidates': candidates}), None, None
    monkeypatch.setattr(ctx.router, '_request', request)
    candidates = find_candidates(profile, [segment], ctx)
    assert candidates[0].evidence[0].snippet == 'Real snippet'
    assert candidates[0].evidence[0].title == 'Real title'
    assert candidates[1].drop_reason == 'Directory or social site, not a company website'
    assert len([call for call in ctx.trace.calls if call.tier == 'fast']) == 1


def test_think_blocks_are_removed(ctx, monkeypatch):
    monkeypatch.setattr(ctx.router, '_request', lambda *args: ('<think>ignore {"bad":true}</think>\n' + json.dumps({'name': 'A', 'one_liner': 'B', 'problem': 'C', 'buyer_type': 'b2b'}), None, None))
    assert ctx.router.call_json('fast', '', '', ProductProfile, ctx.trace).name == 'A'


def test_prompts_load_from_any_cwd_and_b2c(ctx, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    profile = analyze('A meal kit app for people and consumers', None, ctx)
    assert profile.buyer_type == 'b2c'
    segments = propose_segments(profile, ctx, n=4)
    assert len(segments) == 4
    assert all(any(word in s.why.lower() for word in ('partner', 'retailer', 'community')) for s in segments)
    find_candidates(profile, segments[:1], ctx)


def test_judge_zeroes_unsupported_and_competitor(ctx, monkeypatch):
    profile = ProductProfile(name='A', one_liner='B', problem='C', buyer_type='b2b')
    segment = Segment(id='s', name='S', why='W')
    candidate = Candidate(id='c', name='Acme', website='https://example.com', domain='example.com', segment_id='s', evidence=[Evidence(source_id='e', url='https://example.com', title='A', snippet='A')])
    assessment = FitAssessment.model_validate({'candidate_id': 'c', 'scores': [{'criterion': 'need_evidence', 'score': 20, 'max': 30, 'evidence_ids': ['invented'], 'reasoning': 'Unsupported'}, {'criterion': 'segment_match', 'score': 10, 'max': 20, 'evidence_ids': ['e'], 'reasoning': 'Supported'}], 'total': 30, 'devils_advocate': 'Competes with the product.', 'confidence': 'high', 'is_competitor': True})
    monkeypatch.setattr(ctx.router, 'call_json', lambda *args, **kwargs: assessment)
    result = assess(profile, segment, candidate, ctx)
    assert result.total == 0 and result.scores[0].score == 0
    assert result.unsupported_claims and result.confidence == 'low'
