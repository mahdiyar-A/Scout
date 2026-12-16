# Scout status

Last update: 16 Dec 2026, 05:20 Paris time.

## `main` is updated: Daniel, merge it into your branch first

The core pipeline and the Streamlit app are now on `main`. Before you continue, bring them into your branch:

```powershell
git checkout daniel
git pull origin daniel
git merge origin/main
git push origin daniel
```

Then run the setup in `docs/DANIEL_TASKS.md` (venv, `pytest -q`, offline run) to see the data your modules receive.

## Done (on `main`)

| Area | What works | Owner |
|---|---|---|
| Model router | Free providers only (Groq, Gemini, OpenRouter free, Ollama) with fallback, JSON repair, budget guard, full call trace | Mahdiyar |
| Tools | Web search (Tavily or keyless DuckDuckGo) and page reading (Jina Reader), cached; checked live with no keys | Mahdiyar |
| Agents | Analyst, Strategist, Scout (verifies each company site, genuine quotes only), Judge (evidence-backed rubric + devil's advocate), Writer | Mahdiyar |
| Pipeline | Three checkpoints, re-rank on rejection, every step saved to `runs/<id>/`, replay of saved runs | Mahdiyar |
| Web app | `app.py`: Checkpoints A, B, C, "why?" panels, budget meter, AI call trace, offline demo mode, bring-your-own-key | Mahdiyar |
| Evals | `evals/run_evals.py` (report in `evals/report.md`), saved demo run in `demo/replay/` | Mahdiyar |
| Tests | 13 offline tests, including a click-through of the app | Mahdiyar |

## Pending

| Item | Owner | Status |
|---|---|---|
| D1 Signals agent (`scout/agents/signals.py`) | Daniel | Stub on `main`, already called by the pipeline; returns nothing until implemented |
| D2 Pitch deck + PDF export (`scout/export/`) | Daniel | Stub on `main`; download buttons get added when it lands |
| D3 Industry playbooks + validator | Daniel | Not started; code uses `tests/fixtures/playbooks/` until then |
| D4 Golden set, grader, CI | Daniel | Not started; evals use `tests/fixtures/golden/` until then |
| Free API keys (Groq, Gemini) in local `.env` | Mahdiyar | Needed for the first real run and prompt tuning |
| Deploy on Streamlit Community Cloud | Mahdiyar | After keys |
| Devpost page and demo video | Both | Thursday 18 Dec after code freeze |
