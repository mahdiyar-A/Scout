import json
import pytest
from scout.agents.judge import assess
from scout.context import RunContext
from scout.llm import BudgetExceeded, BudgetGuard, Router
from scout.orchestrator import Run
from scout.playbooks import load_playbooks, match_playbooks
from scout.schemas import Candidate, Evidence, FitAssessment, ProductProfile, RunTrace, Segment
from scout.tools.cache import Cache

def test_schema_roundtrip() -> None:
    p = ProductProfile(name='A', one_liner='B', problem='C', buyer_type='b2b')
    assert ProductProfile.model_validate_json(p.model_dump_json()) == p

def test_budget_and_cache(tmp_path) -> None:
    trace = RunTrace(searches=['a'])
    guard = BudgetGuard({'max_llm_calls': 1, 'max_pages': 1, 'max_searches': 1}, trace)
    with pytest.raises(BudgetExceeded):
        guard.check('searches')
    cache = Cache(tmp_path / 'cache.sqlite')
    cache.set('x', 'a', {'v': 2})
    assert cache.get('x', 'a') == {'v': 2}
    cache.set('x', 'a', 1, ttl=-1)
    assert cache.get('x', 'a') is None

def test_playbooks() -> None:
    books = load_playbooks()
    assert match_playbooks('construction contractor', books)[0]['sector'] == 'construction'

def test_router_repair_and_fallback(monkeypatch) -> None:
    settings = {'providers': {'mock': {}, 'ollama': {}}, 'tiers': {'fast': [{'provider': 'mock', 'model': 'a'}, {'provider': 'ollama', 'model': 'b'}]}}
    trace = RunTrace()
    router = Router(settings)
    calls = []
    def request(provider, model, system, user, task):
        calls.append((provider, user))
        if provider == 'mock':
            raise RuntimeError('unavailable')
        if len(calls) == 2:
            return 'bad json', None, None
        return json.dumps({'name':'A','one_liner':'B','problem':'C','buyer_type':'b2b'}), None, None
    monkeypatch.setattr(router, '_request', request)
    assert router.call_json('fast', '', '', ProductProfile, trace).name == 'A'
    assert len(trace.calls) == 3 and 'Repair' in calls[-1][1]

def test_judge_rejects_unsupported(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv('SCOUT_PROVIDER_OVERRIDE', 'mock')
    ctx = RunContext(cache=Cache(tmp_path / 'cache'))
    c = Candidate(id='x', name='Acme', website='https://example.com', domain='example.com', segment_id='s', evidence=[Evidence(source_id='e',url='https://example.com',title='A',snippet='A')])
    p = ProductProfile(name='A',one_liner='B',problem='C',buyer_type='b2b')
    s = Segment(id='s',name='S',why='W')
    result = FitAssessment.model_validate({'candidate_id':'x','scores':[{'criterion':'need_evidence','score':20,'max':30,'evidence_ids':['bad'],'reasoning':'claim'}],'total':20,'devils_advocate':'unknown','confidence':'low','is_competitor':True})
    monkeypatch.setattr(ctx.router, 'call_json', lambda *args, **kwargs: result)
    result = assess(p,s,c,ctx)
    assert result.total == 0 and result.scores[0].score == 0 and result.unsupported_claims

def test_offline_run(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv('SCOUT_PROVIDER_OVERRIDE', 'mock')
    monkeypatch.setenv('SCOUT_RUNS_DIR', str(tmp_path))
    data = json.loads(open('tests/fixtures/golden/sitesnap.json', encoding='utf-8').read())
    run = Run(ctx=RunContext(cache=Cache(tmp_path / 'cache.sqlite'), log=lambda _: None))
    profile, segments = run.start(data['product_description'], None, data['constraints'])
    run = Run.load(run.run_id)
    run.submit_checkpoint_a(profile, [s.id for s in segments])
    assert len([c for c in run.candidates if c.status == 'kept']) == 6
    run.submit_checkpoint_b({a.candidate_id: {'approve': True} for a in run.assessments[:5]})
    run.finalize({})
    assert Run.load(run.run_id).status == 'done'
    assert len(list((run.folder / 'briefs').glob('*.md'))) == 5
