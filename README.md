# Scout

**A team of AI agents that finds who should buy your product, and shows you why.**

Paste your product. Scout proposes target segments, searches the public web for real companies that fit, scores each one with evidence and a devil's advocate, and writes a one-page brief per prospect. You stay in charge at three checkpoints, and Scout never contacts anyone for you.

Built for the [AI Agents for Founders Challenge, HETIC 2026](https://ai-agents-founders-hetic-26.devpost.com/).

## Status (updated 16 Dec 2026)

**`main` is updated:** the core pipeline and the web app are merged and tested (13 offline tests pass). See [`docs/STATUS.md`](docs/STATUS.md) for what is done, what is pending, and what each person does next.

- [`docs/GRAND_PLAN.md`](docs/GRAND_PLAN.md): architecture, agents, models, demo, timeline
- [`docs/MAHDIYAR_TASKS.md`](docs/MAHDIYAR_TASKS.md): Mahdiyar's code: model router, core agents, pipeline, Streamlit app
- [`docs/DANIEL_TASKS.md`](docs/DANIEL_TASKS.md): Daniel's code: Signals agent, pitch deck + PDF export, industry playbooks + validator, golden test set, grader and CI

## Free by design

Scout's runtime uses only free tiers and open-weight models (Groq, Gemini, OpenRouter free models, or Ollama locally), and free search and reading tools (Tavily free tier or DuckDuckGo, Jina Reader). AI coding assistants (Claude Code, Codex CLI) were used to *build* Scout and are declared in the AI Disclosure; they are not part of the runtime.

## Run locally

You need Python 3.11+. No key is needed for the offline demo.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

In the app, switch on **Offline demo** to click through the whole flow with sample data, or open **Bring your own free key** and paste a free Groq or Gemini key (2 minutes, no card) for a real run. To keep keys between sessions, copy `.env.example` to `.env` and fill it in. Never commit `.env`.

Command line and checks:

```powershell
.venv\Scripts\python -m pytest -q                                   # offline tests
.venv\Scripts\python -m scout.orchestrator --product tests/fixtures/golden/sitesnap.json --auto --offline
.venv\Scripts\python evals/run_evals.py --offline                    # writes evals/report.md
.venv\Scripts\python -m scout.llm --ping                             # checks your free keys
```

## Deploy free (Streamlit Community Cloud)

Point a new app at this repo, main file `app.py`, and add the free keys under **Secrets** (`GROQ_API_KEY = "..."`, etc.). The app reads them from `st.secrets`; visitors can also bring their own key or use the offline demo and saved replays.

## Team

Mahdiyar and Daniel.

## License

MIT
