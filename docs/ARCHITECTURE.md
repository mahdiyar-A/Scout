# Architecture

Scout is a small, explicit multi-agent system. There is no agent framework: the orchestrator is plain Python, agents are plain functions, and every hand-off is a typed Pydantic object. That keeps every step testable offline, cacheable, and replayable.

## System overview

```mermaid
flowchart TB
    subgraph UI[Streamlit app: app.py]
      S0[Describe] --> SA[Checkpoint A] --> SS[Searching] --> SB[Checkpoint B] --> SC[Checkpoint C]
    end
    subgraph Core[scout/]
      O[orchestrator.Run]
      AN[agents/analyst] --> ST[agents/strategist]
      ST --> DI[discovery.py]
      DI --> RS[resolve.py] --> VF[verify.py]
      VF --> SC2[agents/scout]
      SC2 --> SG[agents/signals]
      SG --> JD[agents/judge]
      JD --> WR[agents/writer]
      WR --> EX[export/pdf, export/pitch]
    end
    subgraph Shared
      R[llm.Router: free providers + fallback]
      T[tools: search, reader, cache]
      P[(playbooks/*.yaml)]
      RE[runenv: per-visitor settings]
    end
    UI <--> O
    O --> AN
    AN & ST & SC2 & SG & JD & WR -.-> R
    DI & SC2 & SG -.-> T
    ST & JD & SG -.-> P
```

## The run lifecycle

`scout.orchestrator.Run` owns one run. It moves through explicit states and stops at each checkpoint:

| State | Method that leaves it | What happens |
|---|---|---|
| `new` | `start(product_text, url, constraints)` | Analyst builds a `ProductProfile`; Strategist proposes `Segment`s using matching playbooks |
| `checkpoint_a` | `submit_checkpoint_a(edited_profile, chosen_segment_ids, custom_segments)` | Discovery, resolution, verification, evidence extraction, signals, judging |
| `checkpoint_b` | `rerank(decisions)` (optional, repeatable) then `submit_checkpoint_b(decisions)` | Re-rank on rejection reasons; Writer drafts one `Brief` per approved company |
| `checkpoint_c` | `finalize(edited_texts)` | Saves the founder's edited briefs |
| `done` | | Run complete and replayable |

After every step the run writes JSON files to `runs/<run_id>/` (`profile.json`, `segments.json`, `candidates.json`, `assessments.json`, `briefs.json`, `trace.json`, `state.json`, and `briefs/*.md`). `Run.load()` rebuilds a run from that folder, which powers **Replay mode** in the app (`demo/replay/` ships one full run).

## Data contracts

All contracts live in `scout/schemas.py`:

| Model | Produced by | Key fields |
|---|---|---|
| `ProductProfile` | Analyst | name, one-liner, problem, target customers, buyer type (b2b, b2c, unclear), price signal, geography, constraints, `assumptions[]`, open questions |
| `Segment` | Strategist | name, why, playbook, buyer roles, buying signals, red flags, search queries, `challenge_questions[]` |
| `Candidate` | Discovery and Scout | name, website, domain, country, size hint, registry id, `evidence[]`, `verification[]`, status (kept or dropped) and `drop_reason` |
| `Evidence` | Scout and Signals | `source_id`, url, title, verbatim snippet, kind |
| `FitAssessment` | Judge | per-criterion `scores[]` each with `evidence_ids`, total, confidence, `devils_advocate`, `unsupported_claims[]` |
| `Brief` | Writer | sections (who, why fit, pain and trigger, buyer role, opening angle, validation questions, risks) and numbered `sources[]` |
| `Trace` | Router | one entry per AI call, search and page read: provider, model, tokens, latency, ok or error |

Agents never pass free text to each other. If a model's output does not validate, the router asks once more with the validation error, then falls back to another provider.

## The free model router (`scout/llm.py`)

- One OpenAI-compatible client for every provider: **Groq, Gemini, OpenRouter (`:free` models), Ollama**, plus a deterministic `mock` provider for offline runs and tests.
- Agents ask for a **tier**, not a model: `fast` (extraction), `smart` (strategy and writing), `long` (long pages), `judge` (independent scoring, a different model family). Tiers and fallbacks live in `config.yaml`, so switching models is a config change.
- On 429 or 5xx it backs off once, then falls to the next provider. On invalid JSON it repairs once, then falls back.
- **Budget guard.** Each run has hard caps (default 80 AI calls, 40 pages, 36 searches, 3,000 tokens per page). Four AI calls are reserved for briefs. Running out produces partial results with reasons, never a crash.
- **Trace.** Every call is logged and shown in the app's *Run trace* panel and on the final screen.

## Tools

| Module | Job |
|---|---|
| `tools/search.py` | Search cascade across optional free-key engines (Exa, Tavily, Firecrawl, Brave) with keyless DuckDuckGo always available |
| `tools/reader.py` | Reads pages through Jina Reader (keyless) with a fallback direct fetch. Blocks private and internal addresses, re-checks every redirect, caps size at 2 MB, cleans and truncates text |
| `tools/cache.py` | SQLite cache, safe across Streamlit threads, for searches and pages |

## Per-visitor isolation

The deployed app is shared, so keys and the offline switch are never written to `os.environ`. `scout/runenv.py` keeps a per-session overlay: one visitor's key is never used for another visitor's run. The shared demo quota is rate-limited.

## Exports

- `export/pdf.py`: renders an edited brief to a one-page A4 PDF with no system dependencies (fpdf2). It shrinks type to fit and refuses rather than silently overflowing.
- `export/pitch.py`: renders all approved briefs into a self-contained, keyboard-navigable HTML deck. Every factual bullet keeps its source ids, links are limited to verified public evidence URLs, and the deck prints one slide per page.

## Why no agent framework

Fewer moving parts, easier debugging, and a codebase a reviewer can read top to bottom. Each agent is around a hundred lines: build the prompt, call the router with a schema, post-process deterministically.
