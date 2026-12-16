# Daniel's Tasks: production code (Scout)

Daniel, this is your build brief. You can hand it straight to your own AI coding agent. You own **four production modules** of Scout. Each one sits in its own files, behind a fixed interface, so your code and Mahdiyar's merge cleanly. Read `docs/GRAND_PLAN.md` sections 2, 3 and 6 first (15 minutes).

**Your branch:** `daniel`. **Code freeze:** Thursday 18 Dec, 10:00 Paris time.

---

## The split in one picture

```
Mahdiyar (branch mahdiyar)                 Daniel (branch daniel)
---------------------------                ------------------------------
scout/llm.py        model router           D1 scout/agents/signals.py   Signals agent (timing triggers)
scout/agents/analyst, strategist,          D2 scout/export/             Pitch deck + PDF export
       scout, judge, writer                D3 playbooks/*.yaml          Industry knowledge (product data)
scout/orchestrator.py  pipeline               scout/playbook_check.py   + validator
app.py              Streamlit UI           D4 evals/golden/*.json       Golden test set
evals/run_evals.py  eval runner               evals/grade.py            Quality grader
                                              .github/workflows/ci.yml  CI (tests on every push)
scout/discovery.py  deep search engine     D5 scout/sources/registry_uk.py  UK company register source
scout/sources/*, resolve.py, verify.py
```

Mahdiyar wires your modules into the pipeline and the app. You never edit his files; he never edits yours.

## Rules for you and your AI agent

- Python 3.11+, type hints, small functions, plain code (no LangChain/CrewAI).
- **Only free resources at runtime.** Any AI call goes through Mahdiyar's router: `ctx.router.call_json(tier, system, user, SchemaModel, ctx.trace, task="...")`. Never call a paid API, never add a new provider yourself.
- **Never commit a key or `.env`.** The repo is public.
- **No personal data**: companies and roles only, never names of real people, emails or phone numbers (GDPR rule of the hackathon).
- Every module ships with **offline pytest tests** (`SCOUT_PROVIDER_OVERRIDE=mock`, `SCOUT_OFFLINE=1`), and `python -m pytest -q` must pass before you push.
- Only touch your files listed above (plus new test files named `tests/test_d*.py`).

## Setup (15 minutes)

```powershell
git clone https://github.com/mahdiyar-A/Scout.git
cd Scout
git checkout daniel
git merge origin/main          # get the latest core code
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
$env:SCOUT_PROVIDER_OVERRIDE='mock'; .venv\Scripts\python -m scout.orchestrator --product tests/fixtures/golden/sitesnap.json --auto --offline
```

The last command runs the whole pipeline with fake offline models, so you can see the data your modules receive. Read `scout/schemas.py`: those Pydantic models are the contract between all modules. (The core code lands on `main` during Tuesday; until then, start with D3 and D4's golden set, which need no code.)

---

## D1: Signals agent (`scout/agents/signals.py`), highest priority

**What:** for each kept candidate, find **timing triggers**: hiring, new sites or offices, tenders won, funding, expansion, new regulation that hits them. This feeds the Judge's `timing_trigger` score (15 of 100 points) and the brief's "Pain and trigger" section. Today nothing fills it, so this is real score quality.

**Interface (fixed; a stub with this signature is on `main`):**
```python
def find_signals(profile: ProductProfile, segment: Segment, candidate: Candidate, ctx: RunContext) -> list[Evidence]:
    """Return 0-3 new Evidence items about timing triggers for this company. Never raise for 'nothing found'."""
```

**How:**
1. Build 1 or 2 queries from the company name + the segment's `buying_signals` and the playbook's `buying_signals` (e.g. `"<name>" recrute`, `"<name>" nouveau chantier 2026`, `"<name>" careers`).
2. Use `scout.tools.search.search(query, ctx.trace, ctx.guard, cache=ctx.cache)`; optionally read the company's `/careers` or `/news` page with `scout.tools.reader.read(url, ctx.trace, ctx.guard, ctx.cache)`.
3. One `fast` tier LLM call to keep only results that are really about this company and really a trigger, returning their indexes; build `Evidence(source_id="s<n>", url, title, snippet)` using the **real** search snippet text (never model-written quotes).
4. Respect the budget: catch `scout.llm.BudgetExceeded` and return what you have.
5. Offline mode: put your canned answer in a new file `scout/mock_signals.py` with `generate_signals(user: str) -> dict`. Mahdiyar routes `task == "signals"` to it.

**New since the deep-pipeline update (16 Dec):**
- Candidates can now come from the official French register with **no website** (`candidate.website == ''`, `candidate.registry_id` set, `candidate.city` set). Build queries from `candidate.name` + `candidate.city` and skip the careers/news page read when there is no website.
- Web text is untrusted: run snippets through `scout.verify.sanitize_untrusted` and drop personal profile URLs (`scout.discovery.PERSONAL_PAGE`). Use `scout.sources._common.clean_text` to strip emails and phone numbers.
- Dated evidence wins timing points: put the date in the snippet when the result shows one. Good free, keyless sources: BOAMP public tenders (`boamp-datadila.opendatasoft.com` API) for public-works buyers.

**Done when:** `tests/test_d1_signals.py` passes offline (finds signals for a synthetic company, ignores results about other companies, returns `[]` cleanly on budget exhaustion), and you have run it live once on 3 real companies with a free key.

**Due:** Tue 16 Dec, 23:00 Paris.

## D2: Pitch deck + PDF export (`scout/export/`)

**What:** the founder's deliverable per prospect: a **5-slide mini pitch** ("Why <company>, why now") plus a clean one-page PDF of the brief. This is the "simple presentation per prospect" in our product idea.

**Interface (stubs on `main`):**
```python
# scout/export/pitch.py
def brief_to_slides(brief: Brief, profile: ProductProfile) -> list[dict]:
    """5 slides: title, their situation (sourced), pain + trigger, how the product helps, next step + questions.
    Each dict: {title, bullets: [str], sources: [source_id]}. Pure function, no AI call."""
def render_deck_html(briefs: list[Brief], profile: ProductProfile) -> str:
    """One self-contained HTML file (inline CSS, no external assets), one section per slide,
    arrow-key navigation, prints nicely to PDF."""
# scout/export/pdf.py
def brief_to_pdf(markdown_text: str) -> bytes:
    """One-page PDF of the (founder-edited) brief markdown. Pure-Python library (e.g. fpdf2),
    so it works on Streamlit Cloud without system packages."""
```
If you add a library, list it in a new file `requirements-daniel.txt` and tell Mahdiyar (he merges it into `requirements.txt`).

**Done when:** `tests/test_d2_export.py` passes (5 slides per brief, every factual bullet keeps its source id, HTML has no external URLs except source links, PDF bytes start with `%PDF`), and a sample deck from the offline run looks good in a browser.

**Due:** Wed 17 Dec, 12:00 Paris.

## D3: Industry playbooks + validator (`playbooks/`, `scout/playbook_check.py`)

**What:** the industry knowledge the Strategist and Judge read at runtime. This is product data, and it decides whether small free models give expert answers or generic ones.

1. One YAML per sector in `playbooks/`, copying `playbooks/_TEMPLATE.yaml` keys exactly: `construction`, `healthcare_clinics` (these two first: the demo uses them), then `retail`, `logistics`, `manufacturing`, `hospitality`, `professional_services`, `saas_tech`, `education`, `public_sector`, `agriculture`, `finance_insurance`. Your AI agent can draft; you check every line. No invented statistics. Include French search patterns.
2. `scout/playbook_check.py`: `validate(path) -> list[str]` (errors: missing keys, wrong types, empty lists, `reviewed_by_human` not true) and a CLI `python -m scout.playbook_check playbooks/` that exits 1 on any error.

**Done when:** at least 8 playbooks pass the validator, and `tests/test_d3_playbooks.py` validates every file in `playbooks/`.

**Due:** construction + healthcare by **Tue 16 Dec 14:00**; the rest by Tue 23:00.

## D4: Golden set, grader and CI (`evals/golden/`, `evals/grade.py`, `.github/workflows/ci.yml`)

**What:** proof that Scout works (reliability is 20% of the score).

1. `evals/golden/sitesnap.json`, `shiftpilot.json`, `b2c_edge.json` following `evals/golden/_TEMPLATE.json` (the three products are in plan section 8).
2. `evals/grade.py`: reads a finished run folder (`runs/<id>/`) and the golden file. Deterministic checks first (sources exist, positive scores cited, must-not-suggest absent, brief sections non-empty), then an optional `--llm` pass where the `judge` tier grades 5 random briefs 1 to 5 for "specific, sourced, useful". Writes `evals/grades.md`. Interface: `grade_run(run_dir: Path, golden: dict) -> dict`.
3. `.github/workflows/ci.yml`: on every push and PR, set up Python, install `requirements.txt`, run `pytest -q` with `SCOUT_PROVIDER_OVERRIDE=mock` and `SCOUT_OFFLINE=1`, then `python -m scout.playbook_check playbooks/`.

**Done when:** CI is green on `daniel`, and `python evals/grade.py runs/<id> evals/golden/sitesnap.json` prints a grade table for an offline run.

**Due:** golden set Tue 23:00; grader + CI Wed 17 Dec 18:00.

---

## D5: UK company register source (`scout/sources/registry_uk.py`)

**What:** the same kind of source as `scout/sources/registry_fr.py`, for the UK, using Companies House (free API key, no card: developer.company-information.service.gov.uk). This makes Scout work beyond France, which judges will try.

**Interface (fixed):** a class `UKRegistrySource` with `name = 'registry:gb'`, `available()` (True only when `COMPANIES_HOUSE_API_KEY` is set, read with `scout.runenv.env`, and not offline) and `search(query: DiscoveryQuery) -> list[CompanyHit]` (see `scout/sources/base.py`). Use SIC codes for `query.industry_codes` (add a `sic_codes_for(text)` helper like `naf_codes_for`), company status for `active`, registered office town for `city`. **Never** store officers or people's names. Add it to `build_sources` in `scout/sources/registry.py` when the country is `GB`, add `COMPANIES_HOUSE_API_KEY` to `.env.example`.

**Done when:** `tests/test_d5_registry_uk.py` passes offline with a recorded fixture in `tests/fixtures/sources/registry_uk.json`, and one live search returns real active companies.

**Due:** Wed 17 Dec, 18:00 Paris (after D1 and D3).

## Hand-offs with Mahdiyar

| When (Paris) | You give | Mahdiyar gives |
|---|---|---|
| Tue 16 Dec 14:00 | construction + healthcare playbooks (D3) | `main` has the working core + stubs for your interfaces |
| Tue 16 Dec 23:00 | D1 Signals agent, golden set, all playbooks | wires `find_signals` into the pipeline between Scout and Judge |
| Wed 17 Dec 12:00 | D2 export | "Download pitch deck" and "Download PDF" in Checkpoint C |
| Wed 17 Dec 18:00 | D4 grader + CI | deployed app link for you to test |
| Wed 17 Dec 22:00 | bug list from testing the deployed app | fixes before freeze |

To hand over: push to `daniel` and tell Mahdiyar. He merges `daniel` into `main`.

## Checklist

- [ ] Setup done, offline pipeline runs on your machine
- [ ] D3: construction + healthcare playbooks (Tue 14:00)
- [ ] D1: Signals agent + tests (Tue 23:00)
- [ ] D3: 8+ playbooks + validator (Tue 23:00)
- [ ] D4: 3 golden files (Tue 23:00)
- [ ] D2: pitch deck + PDF export + tests (Wed 12:00)
- [ ] D5: UK register source + tests (Wed 18:00)
- [ ] D4: grader + CI green (Wed 18:00)
- [ ] Tested deployed app, bug list sent (Wed 22:00)
