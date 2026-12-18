# Running Scout

## Install

Python 3.11 or newer.

```powershell
git clone https://github.com/mahdiyar-A/Scout.git
cd Scout
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

On macOS or Linux, replace `.venv\Scripts\python` with `.venv/bin/python`.

## Three ways to try it

| Mode | Keys | What you get |
|---|---|---|
| **Offline demo** | none | The full flow with built-in sample answers and clearly fictional companies. Toggle *Offline demo* in the sidebar, then *Load example*. |
| **Replay** | none | A saved full run from `demo/replay/`, loaded from the sidebar. Nothing is called. |
| **Live run** | one free model key | Real search, real companies, real briefs. Paste a key under *Bring your own free key*, or put it in `.env`. |

## Free keys

Copy `.env.example` to `.env` (never commit it) and fill any of:

| Variable | Where to get it | Needed for |
|---|---|---|
| `GROQ_API_KEY` | console.groq.com | Fast, smart and judge tiers |
| `GEMINI_API_KEY` | aistudio.google.com | Long-context tier and fallback |
| `OPENROUTER_API_KEY` | openrouter.ai | `:free` model fallback |
| `TAVILY_API_KEY` | tavily.com | Optional search engine |
| `COMPANIES_HOUSE_API_KEY` | developer.company-information.service.gov.uk | UK register |
| `JINA_API_KEY` | jina.ai | Optional, raises reader limits |
| `OLLAMA_BASE_URL` | local Ollama | Fully local models, no key |

One model key is enough. Check them with:

```powershell
.venv\Scripts\python -m scout.llm --ping
```

## Configuration

`config.yaml` defines providers, model tiers with their fallback order, and run budgets:

```yaml
budgets: {max_llm_calls: 80, max_pages: 40, max_searches: 36, page_token_limit: 3000}
```

Change a model by editing one line in its tier.

## Command line

```powershell
# Full pipeline without the UI (auto-approves checkpoints, offline mock models)
.venv\Scripts\python -m scout.orchestrator --product evals/golden/sitesnap.json --auto --offline

# Evals and grading
.venv\Scripts\python evals/run_evals.py --offline
.venv\Scripts\python evals/grade.py runs/<run_id> evals/golden/sitesnap.json

# Validate playbooks and run tests
.venv\Scripts\python -m scout.playbook_check playbooks/
.venv\Scripts\python -m pytest -q

# Save a run as a replay
.venv\Scripts\python scripts/make_replay.py --help
```

## Deploy for free

**Streamlit Community Cloud:** create an app from this repository with main file `app.py`, then add free keys under *Secrets* (`GROQ_API_KEY = "..."`). Visitors can also bring their own key, use the offline demo or load a replay. A shared-quota rate limit protects the hosted keys.

**Hugging Face Spaces** (Streamlit SDK) works the same way.
