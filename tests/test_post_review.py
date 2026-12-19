from scout.agents.judge import claim_is_supported, evidence_confidence
from scout.schemas import Candidate, Evidence


def test_claim_support_needs_shared_content_words():
    snippets = ['Acme Build is hiring three new architects for its Lyon studio']
    assert claim_is_supported('Hiring architects signals growth', snippets, 'Acme Build')
    assert not claim_is_supported('Acme Build uses Salesforce heavily', snippets, 'Acme Build')


def test_confidence_comes_from_evidence_quality():
    one = Candidate(id='c', name='Acme', segment_id='s', website='https://acme.example/', domain='acme.example',
                    evidence=[Evidence(source_id='e1', url='https://acme.example/', title='t', snippet='s')])
    assert evidence_confidence(one) == 'low'
    three = one.model_copy(update={'evidence': one.evidence + [
        Evidence(source_id='e2', url='https://news.example/a', title='t', snippet='s'),
        Evidence(source_id='e3', url='https://jobs.example/b', title='t', snippet='s')]})
    assert evidence_confidence(three) == 'high'


def test_material_changes_and_segment_revision(monkeypatch, tmp_path):
    monkeypatch.setenv('SCOUT_PROVIDER_OVERRIDE', 'mock')
    monkeypatch.setenv('SCOUT_OFFLINE', '1')
    monkeypatch.setenv('SCOUT_RUNS_DIR', str(tmp_path))
    from scout.orchestrator import Run
    run = Run(runs_dir=tmp_path)
    run.start('SiteSnap: instant website screenshots API for agencies')
    assert run.status == 'checkpoint_a'
    same = run.profile.model_copy()
    assert run.material_changes(same) == []
    edited = run.profile.model_copy(update={'geography': 'Germany only'})
    assert run.material_changes(edited) == ['geography']
    segments = run.revise_segments(edited)
    assert segments and run.profile.geography == 'Germany only'
    ji = run.judge_independence()
    assert set(ji) == {'judge_models', 'research_models', 'independent'}
