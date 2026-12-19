<p align="center">
  <img src="media/banner.png" alt="Scout: AI agents that find who should buy your product, and show you why" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/runtime-free%20tiers%20%26%20open%20weights-0EA5A4" alt="Free tiers and open-weight models">
  <img src="https://img.shields.io/badge/tests-101%20offline-4F46E5" alt="101 offline tests">
  <img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="MIT license">
</p>

<p align="center">
  <b>Paste your product. Get a short list of real companies that should buy it, with the evidence, the doubts, and a one-page brief for each.</b><br>
  You approve every step. Scout never contacts anyone for you.
</p>

<p align="center">
  <a href="https://scout-prospects.streamlit.app"><b>Try it live</b></a> ·
  <a href="media/scout_demo.mp4">Watch the 90-second demo</a> ·
  <a href="#quick-start">Run it in 2 minutes</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a> ·
  <a href="docs/PROBLEM.md">The problem in depth</a>
</p>

---

## The problem

Every early-stage founder hits the same wall after building something: **who, exactly, do I sell this to first?**

The honest answer today is a manual loop. Guess a segment. Google for companies. Open twenty tabs. Read about pages, news and job posts. Decide, on gut feel, whether each company fits. Write a note on why. Repeat. Done well, it takes **30 to 45 minutes per qualified prospect**. Done badly, which is most of the time, it produces a list of famous logos that will never answer, and the founder learns nothing about their market.

The tools that exist do not fix this:

| What founders use | Why it falls short |
|---|---|
| Lead databases and enrichment tools | Paid, built for sales teams that already know their ideal customer, and they answer *"who matches these filters?"*, not *"who should I target, and why?"* |
| A general chatbot | Invents companies, cites nothing, and cannot say how sure it is. A confident list of plausible names is worse than no list. |
| Doing it by hand | Slow, inconsistent, and skipped under pressure. The reasoning lives in the founder's head and is lost. |

What is missing is not more data. It is **judgment with receipts**: a process that proposes segments, finds real companies, checks they exist, scores them against evidence, argues against itself, and then hands the decision back to the founder.

The full write-up, with the workflow we replace, the failure modes we designed against, and who this is for, is in [docs/PROBLEM.md](docs/PROBLEM.md).

## What Scout does

Scout is a team of six specialised AI agents with three human checkpoints between them.

```
 Describe ─► Checkpoint A ─► Search & verify ─► Checkpoint B ─► Briefs ─► Checkpoint C
 product     confirm profile   registers, web,    approve, reject   one page   edit, export
             pick segments     site checks        or ask "why?"     each       (MD, PDF, deck)
```

1. **Describe.** Paste a URL, a description, or both. Add a target country, company size and a "never suggest" list (competitors, current clients).
2. **Checkpoint A: is this right?** The *Analyst* shows what it understood, including the assumptions it made, so you can tick the wrong ones. The *Strategist* proposes target segments, each with buying signals, red flags, an industry playbook and *challenge questions* that make you think before you search.
3. **Search and verify.** The *Scout* agent searches official company registers first (France, UK), then the open web, then resolves duplicates and **checks every company against its own website**. Anything it cannot verify is dropped, with the reason shown. The *Signals* agent looks for timing triggers: hiring, new sites, tenders, funding.
4. **Checkpoint B: who is worth your time?** A ranked shortlist. Each score is broken down by criterion, every positive score cites a real snippet, and a built-in *devil's advocate* says why this company might not be a fit. Reject one with a reason and Scout re-ranks the rest.
5. **Checkpoint C: your briefs, your words.** The *Writer* produces a one-page brief per approved company: who they are, why they fit, the likely pain and trigger, the buyer role, an opening angle, questions to validate on the first call, risks, and numbered sources. Edit it, then export Markdown, a one-page PDF, or a source-linked pitch deck.

<table>
  <tr>
    <td width="50%"><img src="media/screen_checkpoint_a.png" alt="Checkpoint A: profile, assumptions and segments"><br><sub><b>Checkpoint A.</b> The founder corrects the profile and the assumptions before anything is searched.</sub></td>
    <td width="50%"><img src="media/screen_why.png" alt="Why? panel with evidence and devil's advocate"><br><sub><b>Why?</b> Every score cites evidence, and a devil's advocate argues the other side.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="media/screen_checkpoint_b.png" alt="Checkpoint B: ranked shortlist"><br><sub><b>Checkpoint B.</b> A ranked, verified shortlist. The founder approves who is worth a call.</sub></td>
    <td width="50%"><img src="media/screen_checkpoint_c.png" alt="Checkpoint C: editable briefs and exports"><br><sub><b>Checkpoint C.</b> Editable briefs with cited sources, exported as Markdown, PDF or a pitch deck.</sub></td>
  </tr>
</table>

<sub>Screens show the built-in offline demo, which uses clearly labelled fictional companies.</sub>

## Why it can be trusted

- **No invented companies.** Discovery starts from official registers. Every candidate's website must load, must not be parked, and must name the company. Unverifiable candidates are listed under *Dropped, and why*.
- **No invented evidence.** Quotes are the real search snippets, never model paraphrases. A cited URL must be one the search actually returned. A score above zero on any criterion must cite a snippet, or it is flagged as an unsupported claim and removed from the total.
- **An independent judge.** The Fit Judge runs on a different model family from the Scout (Gemini judging `gpt-oss` research; the app tells you on Checkpoint B if a fallback broke that), at temperature 0, against a fixed rubric (need 30, segment match 20, ability to buy 20, timing 15, reachability 15).
- **A built-in skeptic.** Every assessment carries a devil's advocate line, and every brief ends with risks, unknowns and questions to validate.
- **Measured, not estimated.** [evals/live_report.md](evals/live_report.md) has two full live runs on free tiers with time, tokens, rate-limit failures and the fixes they led to.
- **Full trace.** Every AI call is logged with provider, model, tokens and latency, and every run is saved to `runs/<id>/` so it can be replayed step by step.

## Free by design

Scout's runtime uses **only free tiers and open-weight models**: Groq, Gemini, OpenRouter `:free` models, or Ollama on your own machine with zero keys. A small model router falls back across providers on rate limits, and a per-run budget guard caps AI calls, pages read and searches. The app shows the meter live, and the final screen counts paid calls: **0**.

Search is free too: the French company register (`recherche-entreprises.api.gouv.fr`, no key), the UK Companies House API (free key), DuckDuckGo with no key, and optional free-key engines (Exa, Tavily, Firecrawl, Brave) when you have them.

## Architecture at a glance

```mermaid
flowchart LR
    U[Founder] -->|product| A1[Analyst]
    A1 --> CPA{{Checkpoint A}}
    PB[(Industry playbooks)] --> A2
    CPA --> A2[Strategist]
    A2 --> D[Discovery: registers, web, GitHub]
    D --> R[Resolve and verify]
    R --> A3[Scout: evidence extraction]
    A3 --> A6[Signals: timing triggers]
    A6 --> A4[Fit Judge and devil's advocate]
    A4 --> CPB{{Checkpoint B}}
    CPB -->|rejection reasons| A4
    CPB --> A5[Writer]
    A5 --> CPC{{Checkpoint C}}
    CPC --> OUT[Briefs, PDF, pitch deck]
    A1 & A2 & A3 & A4 & A5 & A6 -.-> M[Free model router: Groq, Gemini, OpenRouter, Ollama]
```

Agents talk only through typed Pydantic contracts, never free text. The orchestrator is plain Python with no agent framework, so every step is testable, cacheable and replayable. Details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

You need Python 3.11+. No key is needed for the offline demo.

```powershell
git clone https://github.com/mahdiyar-A/Scout.git
cd Scout
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

In the sidebar, switch on **Offline demo** and press **Load example** to click through the whole flow with built-in sample data. For a real run, open **Bring your own free key** and paste a free Groq or Gemini key (two minutes to get, no card). On macOS or Linux use `.venv/bin/python`.

```powershell
.venv\Scripts\python -m pytest -q                                   # 101 offline tests
.venv\Scripts\python -m scout.orchestrator --product evals/golden/sitesnap.json --auto --offline
.venv\Scripts\python evals/run_evals.py --offline                    # writes evals/report.md
.venv\Scripts\python evals/grade.py runs/<run_id> evals/golden/sitesnap.json   # deterministic grade
.venv\Scripts\python -m scout.playbook_check playbooks/              # validates industry playbooks
.venv\Scripts\python -m scout.llm --ping                             # checks your free keys
```

More options, configuration and free deployment are in [docs/RUNNING.md](docs/RUNNING.md).

## Documentation

| Document | What is inside |
|---|---|
| [docs/PROBLEM.md](docs/PROBLEM.md) | The problem in depth: the manual workflow, why existing tools miss, who Scout is for, what it deliberately does not do |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, data contracts, orchestrator, model router, budget guard, run storage and replay |
| [docs/AGENTS.md](docs/AGENTS.md) | Each agent's job, inputs and outputs, the fit rubric, industry playbooks, prompt design |
| [docs/SEARCH_ENGINE.md](docs/SEARCH_ENGINE.md) | Registry-first discovery, the web cascade, entity resolution and website verification |
| [docs/HUMAN_JUDGMENT.md](docs/HUMAN_JUDGMENT.md) | The three checkpoints and how Scout makes the founder think rather than click |
| [docs/RELIABILITY_AND_EVALS.md](docs/RELIABILITY_AND_EVALS.md) | Failure handling, the test suite, the golden set, the grader and CI |
| [docs/RESPONSIBLE_AI.md](docs/RESPONSIBLE_AI.md) | Privacy and GDPR stance, prompt-injection defences, known limits and biases, AI disclosure |
| [docs/RUNNING.md](docs/RUNNING.md) | Install, configuration, free keys, command line, deployment |

## Project layout

```
app.py                     Streamlit app: the six steps and three checkpoints
config.yaml                Model tiers, provider fallbacks, run budgets
scout/
  orchestrator.py          Runs the pipeline, pauses at checkpoints, saves and replays runs
  llm.py                   Free model router: fallback, JSON repair, budget guard, trace
  schemas.py               Pydantic contracts between agents
  agents/                  analyst, strategist, scout, signals, judge, writer
  prompts/                 One prompt file per agent
  discovery.py             Registry-first company discovery
  sources/                 French and UK registers, web cascade, GitHub orgs, Wikidata
  resolve.py  verify.py    Entity matching and website verification
  tools/                   Search, safe page reader, thread-safe SQLite cache
  export/                  One-page PDF and source-linked pitch deck
  playbooks.py             Loads and matches industry playbooks
  playbook_check.py        Playbook validator
playbooks/                 12 industry playbooks (YAML)
evals/                     Golden set, eval runner, deterministic grader, reports
demo/replay/               A saved full run for replay mode
tests/                     101 offline tests, including 32 real-world scenarios
```

## Contributors

<table>
  <tr>
    <td align="center"><a href="https://github.com/mahdiyar-A"><img src="https://github.com/mahdiyar-A.png" width="80" alt=""><br><b>Mahdiyar</b></a><br><sub>Product, architecture, model router, core agents,<br>search engine, orchestrator, web app, evals</sub></td>
    <td align="center"><a href="https://github.com/daniel-akm"><img src="https://github.com/daniel-akm.png" width="80" alt=""><br><b>Daniel</b></a><br><sub>Signals agent, PDF and pitch deck export, playbooks<br>and validator, golden set, grader, CI, UK register</sub></td>
  </tr>
</table>

## License

MIT. See [LICENSE](LICENSE).
