# Mahdiyar's Tasks (Scout build)

You own all application code. Workflow: Claude Code plans and reviews each step; **Codex CLI executes** the coding prompts below in order; Claude reviews the diff before each commit. Work on the `mahdiyar` branch, merge to `main` when a milestone runs end to end.

Design reference: `docs/GRAND_PLAN.md` sections 3 to 7.

## How your work connects to Daniel's

Daniel writes four production modules (see `docs/DANIEL_TASKS.md` and plan section 12): **D1** Signals agent, **D2** pitch deck + PDF export, **D3** playbooks + validator, **D4** golden set, grader, CI. You keep their stubs on `main` with the agreed signatures, and you wire them in:
- D1 `find_signals(...)`: call it in the orchestrator for each kept candidate, after Scout and before the Judge; append its Evidence to `candidate.evidence`. Route mock `task == "signals"` to `scout.mock_signals.generate_signals`.
- D2 `render_deck_html(...)`, `brief_to_pdf(...)`: add "Download pitch deck" and "Download PDF" buttons in Checkpoint C.
- D3: the playbook loader already prefers `playbooks/` over `tests/fixtures/playbooks/`.
- D4: keep `pytest` green offline so CI passes; run `evals/grade.py` on eval runs.

Never edit Daniel's files; ask him instead.

## Done 16 Dec: deep search engine
Registry-first discovery (`scout/discovery.py`, `scout/sources/`, `scout/resolve.py`, `scout/verify.py`), per-visitor settings (`scout/runenv.py`), review fixes, 32 scenario tests. Next for you: put free Groq + Gemini keys in `.env`, run `python -m scout.orchestrator --product tests/fixtures/golden/sitesnap.json --auto` live, then tune prompts with the Skill Distill loop (GRAND_PLAN section 14), wire D5 when Daniel lands it, deploy.

## Day-1 setup (you, 20 minutes)

1. Get free API keys (no card): Groq (console.groq.com), Google AI Studio (Gemini), OpenRouter, Tavily, Jina (optional). Put them in a local `.env` (copy `.env.example`). **Never commit `.env`.**
2. Optional: install Ollama and pull `qwen3:8b` for the offline route.
3. Check each provider's current free model list and write the exact model IDs into `config.yaml`.

## Milestones

| # | Milestone | Done when | Target (Paris) |
|---|---|---|---|
| M1 | Scaffold + schemas + model router + cache + tools | `python -m scout.llm --ping` answers from Groq and Gemini; search and reader return cached results | Tue 16 Dec 13:00 |
| M2 | Thin slice CLI | `python -m scout.orchestrator --product evals/golden/sitesnap.json --auto` writes 5 briefs to `runs/<id>/` | Tue 16 Dec 23:00 |
| M3 | Streamlit UI with Checkpoints A, B, C | A founder can go from input to exported Markdown in the browser | Wed 17 Dec 13:00 |
| M4 | Reliability + evals + Replay + deploy | Public Streamlit Cloud link works; `evals/run_evals.py` prints a report | Wed 17 Dec 19:00 |
| M5 | Freeze | Demo recorded, README install steps verified | Thu 18 Dec 10:00 |

## Codex prompt queue

Each block below is one Codex task. They are separated by `---` so the queue can be pasted into `Codex_Auto_Runner/prompts.txt` and run with `codex_cli_runner.py --cd <path to Scout>`. Review and commit after each one.

---
Read docs/GRAND_PLAN.md. Create the Python project skeleton described in section 6: package `scout/` with empty modules (config.py, llm.py, schemas.py, orchestrator.py, tools/search.py, tools/reader.py, tools/cache.py, agents/analyst.py, agents/strategist.py, agents/scout.py, agents/judge.py, agents/writer.py, prompts/), plus requirements.txt (pydantic>=2, httpx, tenacity, ddgs, trafilatura, openai, pyyaml, python-dotenv, streamlit, markdown), config.yaml with provider and tier settings, and .env loading. Do not create any secrets.
---
Implement scout/schemas.py with Pydantic v2 models: ProductProfile, Segment, Evidence (url, snippet, source_id), Candidate, RubricScore, FitAssessment (scores per criterion from GRAND_PLAN section 3.2, total, devils_advocate, confidence, unsupported_claims), Brief, RunTrace (list of LLM call records: provider, model, tier, tokens_in, tokens_out, latency_ms, ok, error). Add a helper that returns the JSON schema of a model as a string for prompts.
---
Implement scout/llm.py: an OpenAI-compatible model router. config.yaml defines providers (groq, gemini via its OpenAI-compatible endpoint, openrouter, ollama) and tiers (fast, smart, long) each with an ordered fallback list of (provider, model). Function `call_json(tier, system, user, schema_model, trace)` returns a validated Pydantic object: on validation error re-ask once with the error, on 429/5xx back off then try the next provider. Record every call in RunTrace. Add a BudgetGuard (max calls, pages, searches per run) that raises a clear error when exceeded. Add `python -m scout.llm --ping` that pings each configured provider.
---
Implement scout/tools/cache.py (SQLite key-value cache with namespace and TTL), scout/tools/search.py (Tavily if TAVILY_API_KEY set, else ddgs; returns list of {title,url,snippet}; cached by query), scout/tools/reader.py (Jina Reader r.jina.ai with optional JINA_API_KEY, fallback httpx + trafilatura; clean text, truncate to ~3000 tokens; cached by URL; returns None on failure). Both tools count against BudgetGuard.
---
Implement the five agents in scout/agents/ with prompts in scout/prompts/*.md, following GRAND_PLAN section 3.1. Each agent is a function taking typed inputs and returning typed outputs via llm.call_json. Strategist and Judge load matching playbooks from playbooks/*.yaml (match by sector keywords; skip files starting with _). Judge must use a different provider/model family than Scout extraction when possible, must cite evidence for any score above 0, and must fill devils_advocate. Scout agent must verify each candidate website loads and mentions the company name, else drop it with a reason. Dedup candidates by domain.
---
Implement scout/orchestrator.py: a Run object that saves every step's JSON to runs/<run_id>/, can pause at checkpoints A, B, C and resume with founder decisions (edited profile, chosen segments, approve/reject with reason per candidate, edited briefs). Rejection reasons adjust remaining candidates' ranking (e.g. "too big" penalises similar size). Add CLI: `python -m scout.orchestrator --product <golden json> --auto` that auto-approves the top 5 for testing.
---
Build app.py in Streamlit: 6 steps from GRAND_PLAN section 2 with a sidebar progress indicator, budget meter, and run trace expander. Checkpoint A: editable profile, segment cards with reasoning, assumptions and challenge questions, choose 1-3 or add own. Checkpoint B: st.data_editor table with score breakdown, evidence links, devil's advocate, approve/reject + reason chip, "why?" expander. Checkpoint C: editable brief per prospect, export Markdown (and PDF if available). A "Bring your own free key" box in the sidebar. A "Replay demo" button that loads a cached run from demo/replay/ with no API calls. Plain, clean styling.
---
Add evals/run_evals.py: for each evals/golden/*.json (skip _TEMPLATE), run the pipeline in --auto mode and report segment overlap with expected segments, % candidates with valid sources, % unsupported claims, calls and tokens per run, runtime, and whether any must_not_suggest item appeared. Write a Markdown report to evals/report.md.
---
Hardening pass: handle vague input (Analyst returns up to 3 clarifying questions, UI shows them), B2C detection (switch to channel partners), zero results (widen queries once, then explain), competitor detection, dead websites. Make every failure show a friendly error card with what to do next. Add a README "Run locally" and "Deploy on Streamlit Community Cloud" section using st.secrets.
---

## Build-time quality loop (Claude Code)

After M2: run the pipeline on the 3 golden products, then ask Claude Code to grade 10 random FitAssessments against the rubric and list where the open model was wrong. Fix prompts or playbooks, re-run, record before/after in the README. This is our declared "Skill Distill" step.

## Before freeze

- ECC security scan or a manual check that no key is in git history (`git log -p | findstr /i "api_key gsk_ tvly-"`).
- Record the per-run trace numbers for the AI Disclosure (written together after freeze).
- Generate 2 or 3 Replay runs into `demo/replay/`.
