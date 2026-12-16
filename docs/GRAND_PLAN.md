# Scout: Grand Plan

> A team of AI agents that reads a founder's product, finds the companies most likely to buy it, and hands the founder a short, sourced brief on why each one fits. The founder decides; Scout does the digging.

Hackathon: **AI Agents for Founders Challenge, HETIC 2026** (https://ai-agents-founders-hetic-26.devpost.com/)
Team: Mahdiyar (core pipeline, model router, app) and Daniel (Signals agent, export, playbooks, evals and CI). Both write production code; see section 12.
Written: 16 Dec 2026.

---

## 0. The rules that shape everything (read this first)

These come straight from the Devpost page and rules. Each one changes a design decision.

| Rule | What it means for Scout |
|---|---|
| **Deadline: 18 Dec 2026, 5:00 PM.** The rules page says Paris time; the banner says EST. | We plan for the earlier one: **17:00 Paris (16:00 UTC) on 18 Dec**. Target submission by **13:00 Paris** that day. |
| **Equal Access AI Policy**: at runtime the agent may only use open-weight models or free tiers. No paid credits. | **Claude cannot be Scout's runtime brain** (no free Claude API tier). Claude and Codex are our *build-time* tools, declared in the AI Disclosure. At runtime Scout runs on free tiers (Groq, Gemini, OpenRouter free models) with a local Ollama fallback. See section 4. |
| At least **one human checkpoint** before any decision or external action. | Scout has **three** checkpoints and never sends anything itself. This is 20% of the score plus a separate 150 EUR award. |
| Show **reasoning or sources**. | Every claim about a prospect carries a URL and a quoted snippet. Unsourced claims are flagged in red. |
| No third-party personal data without legal basis (GDPR, French law). | Scout targets **companies and roles, not named people**. No emails, no personal profiles scraped. |
| Judges must be able to **test at no cost**. | Public deployed link + "bring your own free key" + a **Replay mode** that shows a full cached run even if every API is rate-limited. |
| Submit: video (3 min max), public repo, architecture diagram, AI Disclosure, Time-Saved Report, Human Judgment section, Responsible AI section. | Done together after code freeze on Thu 18 Dec (section 10). |

### Judging weights and how we win each one

| Criterion | Weight | Our play |
|---|---|---|
| Business value & time saved | 25% | One sharp task: "from product to a qualified, sourced prospect shortlist with a brief for each". Measured baseline vs Scout timing study (both, after freeze). |
| Human judgment by design | 20% | Three checkpoints, a built-in devil's advocate on every prospect, "assumptions I made" panel, and "questions to validate on the first call". Scout makes the founder think, not just click. |
| Agent design & reliability | 20% | Typed JSON contracts between agents, schema validation with retry, model fallback chain, caching, budget guard, golden-set evals, visible run trace. |
| Frugality & accessibility | 15% | 100% free tiers, a token/call counter per run, page truncation, caching, runs locally on Ollama with zero keys. |
| User experience | 10% | One screen per step, a founder can run it alone in under 10 minutes. |
| Documentation & responsible AI | 10% | Honest limits, bias notes, failure cases, AI disclosure with numbers. |

---

## 1. The problem and the one task we automate

Early founders know their product, but not **who exactly to sell to first**. The manual loop is: guess a segment, Google for companies, open 20 tabs, read about pages and news, decide if each one fits, then write a note on why. That takes **30 to 45 minutes per qualified prospect** (to be measured; see section 9), and most founders do it badly or not at all.

**Scout's task:** turn a product description into a ranked shortlist of 10 to 20 real companies, each with evidence and a one-page "why you fit" brief, in about 10 minutes of founder time.

What Scout does *not* do: send emails, find personal contact details, or decide who to approach. Those stay with the founder.

---

## 2. The user flow (what the founder sees)

```
[1] Describe product  ->  [2] CHECKPOINT A: confirm profile & pick segments
    ->  [3] Scout searches  ->  [4] CHECKPOINT B: review shortlist (approve / reject / why?)
    ->  [5] Briefs written  ->  [6] CHECKPOINT C: edit & export briefs
```

1. **Describe.** The founder pastes a URL, a short description, or both. Optional: target country, company size, "never suggest" list (competitors, existing clients).
2. **Checkpoint A: Profile & segments.** Scout shows what it understood (product profile) and proposes 3 to 5 target segments, each with reasoning, the industry playbook it used, and the *assumptions* it made. The founder edits the profile, picks 1 to 3 segments, or adds their own. Scout also shows 2 or 3 "challenge questions" (for example: *"You said SMBs, but your price is 2k/month. Is that realistic for a 10-person contractor?"*).
3. **Scout searches.** Live progress view: queries run, pages read, candidates found, candidates dropped and why.
4. **Checkpoint B: Shortlist.** A ranked table. Each row: company, segment, fit score (0 to 100) broken down by criterion, top evidence with links, and a **devil's advocate** line ("Why this might NOT be a fit"). The founder approves, rejects (with a reason chip such as *too big*, *wrong country*, *competitor*), or asks "why?". Rejection reasons re-rank the rest of the list in the same session.
5. **Briefs.** For each approved prospect, Scout writes a one-page brief.
6. **Checkpoint C: Edit & export.** The founder edits each brief and exports Markdown or PDF. Scout never contacts anyone.

### The brief (one per approved prospect)
- Who they are (2 lines, sourced)
- Why your product fits them (3 bullets, each tied to evidence)
- Likely pain and trigger ("they just opened 3 new sites", "hiring a QA lead")
- Who usually buys this in a company like theirs (role, not a person)
- Suggested opening angle (one paragraph, founder voice)
- Questions to validate on the first call
- Risks and unknowns
- Sources (numbered links)

---

## 3. Architecture

```mermaid
flowchart LR
    U[Founder] -->|URL / description| A1[Product Analyst]
    A1 --> CPA{{Checkpoint A<br/>profile + segments}}
    PB[(Industry Playbooks<br/>YAML)] --> A2
    CPA --> A2[Segment Strategist<br/>builds queries]
    A2 --> A3[Prospect Scout<br/>search + read pages]
    A3 --> A6[Signals agent<br/>timing triggers]
    A6 --> A4[Fit Judge + Devil's Advocate]
    A4 --> CPB{{Checkpoint B<br/>approve / reject}}
    CPB -->|rejection reasons| A4
    CPB --> A5[Brief Writer]
    A5 --> CPC{{Checkpoint C<br/>edit + export}}
    CPC --> OUT[Briefs, PDF, pitch deck]

    subgraph Tools
      S1[Tavily free / DuckDuckGo]
      S2[Jina Reader]
      C[(SQLite cache)]
    end
    A1 --- S2
    A3 --- S1
    A3 --- S2
    S1 --- C
    S2 --- C

    subgraph Models[Free model router]
      M1[Groq free tier]
      M2[Gemini free tier]
      M3[OpenRouter :free]
      M4[Ollama local]
    end
    A1 & A2 & A3 & A4 & A5 -.-> Models
```

### 3.1 The agents

Each agent is a Python function with a typed input and output (Pydantic models). Agents talk only through these JSON objects, never free text. That makes every step testable, cacheable, and replayable.

| # | Agent | Input | Output | Model tier |
|---|---|---|---|---|
| 1 | **Product Analyst** | URL text (via Jina Reader) + founder text | `ProductProfile`: what it is, problem solved, buyer type, price signal, constraints, proof points, open questions, `assumptions[]` | Fast |
| 2 | **Segment Strategist** | `ProductProfile` + matching playbooks | 3 to 5 `Segment`s: name, why, playbook used, buyer roles, buying signals, red flags, 4 to 6 search queries each, `challenge_questions[]` | Smart |
| 3 | **Prospect Scout** | chosen `Segment`s | `Candidate[]`: company name, website, country, size hint, evidence snippets with URLs | Fast (extraction), long-context model for page reading |
| 4 | **Fit Judge** | `ProductProfile`, `Segment`, `Candidate` | `FitAssessment`: score per rubric item, total, evidence per score, `devils_advocate`, `confidence`, `unsupported_claims[]` | Smart, **different model family from the Scout** (independent check) |
| 3b | **Signals agent** (Daniel) | `Candidate` + segment + playbook signals | extra `Evidence[]` about hiring, new sites, tenders, funding, regulation | Fast |
| 5 | **Brief Writer** | approved `Candidate` + `FitAssessment` + profile | `Brief` (sections above, every bullet linked to a source id) | Smart |

The **orchestrator** is plain Python (no heavy framework). It runs the steps, saves every intermediate object to the run folder, and stops at each checkpoint until the UI sends the founder's decision. We avoid LangChain/CrewAI on purpose: fewer moving parts, easier to debug in 2 days, easy for judges to read.

### 3.2 Fit rubric (Fit Judge)

| Criterion | Weight | Asks |
|---|---|---|
| Need evidence | 30 | Is there public evidence they have the problem? |
| Segment match | 20 | Industry, size, country match the chosen segment? |
| Ability to buy | 20 | Size and signals suggest budget for this price point? |
| Timing trigger | 15 | Recent event (expansion, hiring, regulation, funding)? |
| Reachability | 15 | Is there a plausible buyer role and a public channel? |

Rules: a score above 0 on any criterion **must** cite a snippet; the judge returns `unsupported_claims[]` and the UI marks them. Candidates that look like competitors, the founder's own company, or dead websites are dropped with a visible reason.

### 3.3 Industry Playbooks ("industry common sense")

`playbooks/*.yaml`, one per sector (construction, healthcare clinics, retail, logistics, manufacturing, hospitality, education, professional services, SaaS/tech, public sector, agriculture, finance). Each file says: typical buyer roles, buying signals, budget cycle, regulation and compliance worries, words that sector uses, red flags, and good search query patterns. Example: construction buyers care about site safety, subcontractor coordination, and project margins; they buy per project; signals are new site permits and tender wins.

The Segment Strategist and Fit Judge load the matching playbook into their prompt. This is how a small free model gets expert context it would not have on its own.

**Skill Distill, honestly applied:** the playbooks and the golden eval set are drafted at build time with help from Claude (and Daniel's AI agent), then reviewed by a human. At runtime, only the free open models read them. Claude "teaches" the open model through these files and through a build-time grading loop (section 7), and never runs in production. We declare this in the AI Disclosure.

---

## 4. Models (all free at runtime)

A small **model router** (`scout/llm.py`) speaks the OpenAI-compatible chat API to every provider, so switching is one config line. Each call names a *tier*, not a model:

| Tier | Primary (free) | Fallback 1 | Fallback 2 (offline) |
|---|---|---|---|
| `fast` (extraction, short JSON) | Groq free tier, Llama 3.x 70B class | OpenRouter `:free` model | Ollama `qwen3:8b` |
| `smart` (strategy, judging, writing) | Groq free tier, a different family (e.g. Qwen / gpt-oss) for the Judge | Gemini Flash free tier | Ollama |
| `long` (reading long pages) | Gemini Flash free tier (large context, high token/min) | OpenRouter `:free` long-context model | truncate to 3k tokens + `fast` |

Exact model IDs are set in `config.yaml` on day 1 after checking each provider's current free model list. Known free-tier limits (published Dec 2026, verify): Groq about 30 requests/min and 1,000/day per model; Gemini Flash about 15 requests/min and a few hundred per day; OpenRouter free models about 20/min and 50/day without top-up.

**Router behaviour:** on 429 or 5xx, back off once, then fall to the next provider. On invalid JSON, re-ask once with the validation error, then fall back. Every call logs provider, model, tokens in/out, and latency to the run trace. That log feeds the AI Disclosure's "tokens per run" number.

**Budget guard:** a run has a hard cap (default: 60 LLM calls, 25 page reads, 15 searches). The UI shows the meter. Pages are cleaned and cut to about 3,000 tokens before any model sees them.

**Data note for Responsible AI:** Google's free Gemini tier may use prompts to improve its products. Scout only sends public web text and the founder's own product description, and the README warns founders not to paste confidential data when using the Gemini route. The Ollama route keeps everything local.

---

## 5. Data sources (all free) and the search engine

Updated 16 Dec after the tool review (see section 14). Discovery is **registry first, then web, then verify**:

| Step | Source | Key? | What it gives |
|---|---|---|---|
| 1. Registry pass | **French company register** `recherche-entreprises.api.gouv.fr` (official, free) | none | Real, active companies by industry code (NAF) and headcount band. Closed companies dropped; companies that refuse commercial prospecting are never shown; directors' names never stored. UK register comes in D5. |
| 2. Web pass | Search cascade: Exa, Tavily, Firecrawl, Brave (each only if a free key is set), then DuckDuckGo (no key) | optional | Companies with public evidence. The model only extracts names; quotes stay the real snippets; a cited URL must be one the search returned. |
| 3. Code pass | GitHub organisations, software segments only | none | Tech buyers |
| 4. Resolve | `scout/resolve.py`, deterministic | n/a | One company per registry id / domain / near-identical name; franchisees in different cities kept apart; groups flagged |
| 5. Website | name + city search, domain must match the name, directories ignored | n/a | Official site for registry companies |
| 6. Verify | `scout/verify.py` | n/a | Public address only (no internal IPs), page loads, not parked, names the company; registry companies without a site are kept and flagged |
| 7. Prioritise | deterministic prior (register, website, sources, size, country) | n/a | Judge budget goes to the most plausible 8 per segment |

Reading a page: **Jina Reader** (keyless), fallback our own fetch with every redirect re-checked and a 2 MB cap. Everything cached in SQLite.

No LinkedIn scraping, no personal emails or phones (stripped), no person profile pages as evidence, no paid enrichment APIs.

---

## 6. Tech stack and repo layout

- **Python 3.11+**, `pydantic`, `httpx`, `tenacity`, `ddgs`, `trafilatura`, `openai` (as a generic OpenAI-compatible client), `pyyaml`, `markdown` + `weasyprint` or `md2pdf` for PDF (fallback: HTML print).
- **UI: Streamlit.** Its `data_editor` and forms make the three checkpoints easy to build, and it deploys free on **Streamlit Community Cloud** straight from this public repo. Backup host: Hugging Face Spaces.
- **Storage:** SQLite cache + one folder per run (`runs/<id>/`) holding every JSON step, so any run can be replayed.

```
Scout/
  app.py                  # Streamlit UI (the 6 steps)
  scout/
    config.py  llm.py     # model router, budget guard, trace
    schemas.py            # Pydantic contracts
    tools/search.py  tools/reader.py  tools/cache.py
    agents/analyst.py  strategist.py  scout.py  judge.py  writer.py
    orchestrator.py       # runs steps, pauses at checkpoints
    prompts/*.md          # one prompt file per agent
  scout/agents/signals.py # Signals agent (Daniel)
  scout/export/           # pitch deck HTML + PDF export (Daniel)
  scout/playbook_check.py # playbook validator (Daniel)
  playbooks/*.yaml        # industry common sense (Daniel)
  evals/golden/*.json     # demo products + expected answers (Daniel)
  evals/grade.py          # quality grader (Daniel)
  .github/workflows/ci.yml# CI (Daniel)
  evals/run_evals.py      # scores pipeline vs golden set
  demo/replay/            # cached full runs for Replay mode
  docs/                   # plan and task files
```

---

## 7. Reliability and evaluation

- **Contracts:** every agent output is validated by Pydantic. Invalid output gets one repair retry with the error message, then a fallback model, then a clear error card in the UI (never a silent failure).
- **Hallucination guard:** every candidate website is fetched; if it does not resolve or the company name does not appear on it, the candidate is dropped and shown under "dropped, and why".
- **Dedup:** by domain, and by fuzzy name match.
- **Edge cases we handle on purpose:** vague product input (Analyst asks up to 3 clarifying questions instead of guessing); B2C products (Scout says so and switches to communities, retailers or channel partners); regulated sectors (playbook adds compliance caveat); non-English markets (French queries for France, since the jury is Paris-based); zero results (Strategist widens queries once, then reports honestly); competitors in results (flagged, not shown as prospects); huge enterprises for a tiny product (penalised by "ability to buy" and flagged by the devil's advocate).
- **Golden set evals:** 3 to 5 demo products with expected segments and "must not suggest" examples (Daniel). `evals/run_evals.py` reports: segment overlap, % candidates with valid sources, % unsupported claims, average calls and tokens per run, runtime.
- **Build-time grading loop (Skill Distill):** during development we use Claude (in Claude Code) to grade a sample of Fit Judge outputs against the rubric. Where the open model is weak, we fix the prompt or the playbook, not the model. Results go in the README as before/after numbers.

---

## 8. Demo plan (3-minute video)

Scenario products (synthetic; Daniel encodes them in the golden set):
1. **"SiteSnap"**: drone photo progress reports for mid-size construction contractors in France.
2. **"ShiftPilot"**: staff scheduling for independent dental and physio clinics.
3. A B2C edge case to show Scout says "this is not a B2B product, here are channel partners instead".

Video beats (made together after code freeze):
- 0:00 to 0:20: the founder's pain, with the measured manual time.
- 0:20 to 0:50: paste SiteSnap, Checkpoint A, founder rejects one segment and answers a challenge question.
- 0:50 to 1:40: live search, then Checkpoint B: approve 3, reject 1 as "too big", watch re-rank, click "why?" on one.
- 1:40 to 2:20: briefs, edit one line, export PDF.
- 2:20 to 2:45: run trace: 0 paid calls, N tokens, M minutes, model list.
- 2:45 to 3:00: time saved number, what the human decided, link.

---

## 9. Time-Saved method

One of us times the task doing the task by hand for one demo product: find 5 qualified prospects and write a short note on each. Then the same with Scout, counting only founder time (input, three checkpoints, edits). Report both, per prospect, with the method written down. Expected: about 3 to 4 hours manual vs about 15 minutes with Scout. We report whatever we actually measure.

---

## 10. Timeline (Paris time; UTC is one hour earlier)

| When | Mahdiyar (+ Claude/Codex) | Daniel (+ his AI agent) |
|---|---|---|
| **Tue 16 Dec, morning** | Core: schemas, free model router, cache, search/reader tools, 5 agents, orchestrator, offline mock mode. Stubs for Daniel's interfaces on `main`. | Setup. D3: construction + healthcare playbooks (by 14:00). |
| **Tue 16 Dec, afternoon/evening** | Streamlit app with Checkpoints A, B, C; rejection re-ranking; trace + budget meter. | D1 Signals agent + tests. D3 remaining playbooks + validator. D4 golden set (all by 23:00). |
| **Wed 17 Dec, morning** | Wire D1 Signals into the pipeline; live runs with free keys; prompt tuning with the build-time grading loop. | D2 pitch deck + PDF export + tests (by 12:00). |
| **Wed 17 Dec, afternoon** | Wire D2 export into Checkpoint C; reliability pass; Replay mode; deploy to Streamlit Cloud. | D4 grader + CI green (by 18:00). |
| **Wed 17 Dec, evening** | Merge `daniel`, run evals + grader, fix bugs. | Test the deployed app as a founder; send bug list (by 22:00). |
| **Thu 18 Dec, by 10:00** | **Code freeze.** | **Code freeze.** |
| **Thu 18 Dec, 10:00 to 13:00** | Together: demo video, Devpost page and required write-ups (AI Disclosure, Time-Saved, Human Judgment, Responsible AI), submit by 13:00. | Together (same). |
| 13:00 to 17:00 | Buffer. | Buffer. |

**Cut list if we run late (cut from the bottom first):** PDF export (keep Markdown), rejection re-ranking (keep reject), third demo product, Ollama route, French-language queries. **Never cut:** the three checkpoints, sources on every claim, Replay mode, AI disclosure numbers.

---

## 11. Build tooling (declared in AI Disclosure)

- **Claude Code** (planning, architecture, code review, build-time grading of agent outputs, playbook drafting help).
- **Codex CLI** for executing coding tasks from the prompt queue in `docs/MAHDIYAR_TASKS.md` (runs via the team's existing `codex_cli_runner.py` workflow).
- Optional Claude Code plugins, used only where they help: **ECC** (`/plan`, code review, security scan before the repo is public-facing), **Unslop** (UI polish pass on the Streamlit screens). Agent Reach and similar search skills are build-time research helpers only, never part of Scout's runtime.
- Daniel's own AI coding agent for his modules (Signals agent, export, playbooks, evals, CI), all human-reviewed.

None of these run inside Scout. Scout's runtime is only the free models in section 4.

---

## 12. Branches and ownership (production split)

- `main`: always deployable. Mahdiyar merges.
- `mahdiyar`: core pipeline (model router, tools, Analyst, Strategist, Scout, Judge, Writer, orchestrator) and the Streamlit app. See `docs/MAHDIYAR_TASKS.md`.
- `daniel`: four production modules behind fixed interfaces. See `docs/DANIEL_TASKS.md`.
  - **D1** `scout/agents/signals.py`: Signals agent (timing triggers for the Judge and briefs)
  - **D2** `scout/export/`: 5-slide pitch deck (HTML) and one-page PDF per prospect
  - **D3** `playbooks/*.yaml` + `scout/playbook_check.py`: industry knowledge + validator
  - **D4** `evals/golden/`, `evals/grade.py`, `.github/workflows/ci.yml`: golden set, grader, CI
  - **D5** `scout/sources/registry_uk.py`: UK company register source (Companies House, free key)

Each side only edits its own files. Interfaces are the Pydantic models in `scout/schemas.py` and the function signatures stubbed on `main`. Merge `daniel` into `main` at least twice a day.

### How the two halves connect (hand-offs)

| # | When (Paris) | From | To | What | Why |
|---|---|---|---|---|---|
| H1 | Tue 16 Dec 14:00 | Daniel | Mahdiyar | construction + healthcare playbooks | Strategist and Judge read them for the demo products (until then, `tests/fixtures/`). |
| H2 | Tue 16 Dec 23:00 | Daniel | Mahdiyar | D1 Signals agent, all playbooks, golden set | Mahdiyar wires Signals between Scout and Judge; evals use the golden set. |
| H3 | Wed 17 Dec 12:00 | Daniel | Mahdiyar | D2 export | "Download pitch deck / PDF" in Checkpoint C. |
| H4 | Wed 17 Dec 18:00 | Both | Both | D4 grader + CI from Daniel; deployed link from Mahdiyar | CI guards merges; Daniel tests the live app. |
| H4b | Wed 17 Dec 18:00 | Daniel | Mahdiyar | D5 UK register | Mahdiyar checks it in a GB run. |
| H5 | Wed 17 Dec 22:00 | Daniel | Mahdiyar | bug list from testing the deployed app | Fixed before the 10:00 freeze. |

---

## 13. Risks

| Risk | Mitigation |
|---|---|
| Free-tier rate limits during the demo or judging | Cache, budget guard, multi-provider fallback, Replay mode, BYO free key field. |
| Small models hallucinate companies | Website fetch check, sourced-claims rule, independent judge model, visible "dropped" list. |
| A judge reads "Claude as brain" and flags paid AI | Clear AI Disclosure: Claude is build-time only; runtime is free tiers, with the trace to prove it. |
| Deadline time zone confusion | We use 17:00 Paris and aim for 13:00. |
| Daniel's access to the repo | Daniel is a collaborator and works only on the `daniel` branch. |


---

## 14. Re-evaluation with the founder's tools (16 Dec)

**Tools studied and used**
- **EGM (goldfish reviewers):** fresh-context design review of plan and code, 30 findings (`docs/reviews/goldfish_design_review.md`).
- **Ponytail + ECC (python-reviewer, security-reviewer):** code and security review, 28 findings (`docs/reviews/code_security_review.md`).
- **Skill Distill:** method adopted for playbooks and prompts: a strong model writes the skill, the free runtime model runs it 3 times, fix the first divergence, a human accepts. Runs once free keys are in `.env`.
- **Unslop:** UI de-slop pass before the video.
- **Agent Reach:** studied; adopted its "ordered tool list with fallbacks" pattern for search. Not installed: its login channels copy browser cookies, a security risk we do not need.
- **Claude Code Setup:** automation recommender skill added locally.
- **Connectors:** Firecrawl and Exa used at build time for research; at runtime they are optional free-key sources only (their free credits are one-off, so the keyless path must always work). Crustdata is paid, so not used.

**What changed because of the reviews**
1. Search engine rebuilt as section 5 (registry first, deterministic matching and verification).
2. Per-visitor isolation: keys and the offline switch live in a per-session overlay (`scout/runenv.py`), never `os.environ`; shared demo quota rate-limited.
3. SQLite cache safe across Streamlit threads.
4. Safe page fetching: no internal addresses, redirects re-checked, size cap.
5. Budget: page and search budgets raised, 4 AI calls kept back for briefs; running out gives partial results with reasons, never a crash; one failed brief keeps the others.
6. Re-rank penalties computed from the judge's score each time (no stacking).
7. Prompt injection: web text fenced or sanitised in every prompt; links and images in briefs limited to the evidence URLs; judge temperature 0.
8. Personal data: emails, phones and person profile pages removed from evidence.
9. Path safety: replay names, run ids and download file names restricted.

**Edge cases now covered by tests** (`tests/test_scenarios.py`, `tests/test_resolve_verify.py`, `tests/test_sources.py`): registry + web duplicates, franchisees in different cities, groups and branches, closed companies, opted-out companies, registry-only companies, website lookup that ignores directories, parked domains, listicle pages, injected instructions, model citing URLs it never saw, garbage model output, every search provider failing, page budget running out, founder's own site, never-suggest list, wrong country, same company in two segments, personal profiles, internal URLs, cross-thread cache, visitor isolation, re-rank twice, one failed brief, URL without https, size and country parsing.

**Still open:** UK register (D5), timing signals (D1, Daniel), golden-set evals on live free models once keys are set, Wikidata used only for name lookups (its label search is too slow for discovery).
