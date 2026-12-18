# Reliability and evaluation

## Failure handling

| Failure | What Scout does |
|---|---|
| Model returns invalid JSON | Re-asks once with the validation error, then falls back to the next free provider |
| Provider rate limit (429) or server error | Backs off once, then falls back: Groq, Gemini, OpenRouter `:free`, Ollama |
| Every search engine fails | Keeps registry results and reports the failure in the progress log |
| Page or search budget runs out | Returns partial results with reasons; four AI calls are always reserved for briefs |
| Signals agent fails | Logged and skipped; the run continues |
| One brief fails | The other briefs are still delivered |
| A company cannot be verified | Dropped and listed with the reason |
| Any UI step fails | A clear error card with what failed and what to try, never a silent failure |

## Test suite

`python -m pytest -q` runs **101 offline tests** in about 30 seconds, with mock models and no network:

| File | What it covers |
|---|---|
| `test_core.py` | Schemas, router fallback and JSON repair, budget guard, cache, trace |
| `test_agents.py` | Each agent's contract and deterministic post-processing |
| `test_scenarios.py` | 32 real-world scenarios end to end (see [SEARCH_ENGINE.md](SEARCH_ENGINE.md)) |
| `test_resolve_verify.py` | Entity matching and website verification |
| `test_sources.py` | French and UK registers, web cascade, GitHub, Wikidata, with recorded fixtures |
| `test_app_smoke.py` | Clicks through the Streamlit app with Streamlit's testing API |
| `test_d1_signals.py` | Signals agent: playbook signals, budget, evidence rules |
| `test_d2_export.py` | One-page PDF and pitch deck: citations kept, unsafe links removed |
| `test_d3_playbooks.py` | Playbook schema and validator |
| `test_d4_grade.py` | The deterministic grader |
| `test_d5_registry_uk.py` | UK Companies House source |

## Golden set and grader

`evals/golden/*.json` describes demo products with expected segments and companies that must never be suggested:

- **SiteSnap**: drone progress reports for construction (B2B, France)
- **ShiftPilot**: staff scheduling (B2B)
- **B2C edge case**: a consumer product, to check that Scout says so instead of inventing company buyers

`evals/run_evals.py` runs the pipeline on every golden product and writes `evals/report.md` with: segment recall, B2B detection, candidates kept and dropped, percentage of candidates with sources, unsupported claims per prospect, percentage of positive scores that cite evidence, must-not-suggest hits, AI calls, tokens, searches, pages, runtime and providers used.

`evals/grade.py <run_dir> <golden.json>` grades a saved run deterministically:

| Check | Meaning |
|---|---|
| `sources_exist` | Every kept candidate and every brief citation points at real evidence |
| `positive_scores_cited` | Every positive rubric score cites known evidence |
| `must_not_suggest_absent` | No excluded company appears |
| `brief_sections_nonempty` | Every brief has every section |

An optional `--llm` mode adds a model-graded rubric review using a free model.

Current offline results: 100% of candidates sourced, 0 unsupported claims per prospect, 100% of positive scores cited, 0 must-not-suggest hits, grader score 100%.

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request: install, the full offline test suite, and the playbook validator.

## Reviews

The code went through a design review and a code and security review before release. Fixes included per-visitor key isolation, thread-safe caching, safe page fetching, prompt-injection fencing, personal-data stripping, path-safety for run ids and downloads, and non-stacking re-rank penalties.
