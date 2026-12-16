# Goldfish design review: Scout GRAND_PLAN vs code

Reviewer: Goldfish (fresh eyes, no prior context). Personas applied: Design Critic, Zoom-Out, Implementation Readiness.
Scope: `docs/GRAND_PLAN.md`, `app.py`, `scout/**`, `config.yaml`, `tests/`, `demo/replay/`, `evals/`.
Snapshot: branch `mahdiyar`, 16 Dec 2026. Offline test suite: 48 passed. Working tree also holds **uncommitted, unwired** files (`scout/resolve.py`, `scout/verify.py`, `scout/sources/*`, extra fields in `scout/schemas.py`); they are reviewed in finding 30 only. Everything else describes what the pipeline does today.

Severity: **blocker** = likely to fail live in front of judges or break a hard rule; **major** = costs real points or makes a plan claim false; **minor** = polish, or a risk with low odds.

---

## A. Things that break the live demo

### 1. Live search crashes in the Streamlit app: SQLite connection used across threads (blocker)
- **What is wrong:** `Cache` opens one `sqlite3` connection with the default `check_same_thread=True`. The `Run` (and its `RunContext.cache`) is created during the "Analyse my product" click and stored in `st.session_state`. Each new user interaction gets a **new ScriptRunner thread** (Streamlit `app_session.py` `_create_scriptrunner` → `ScriptRunner.start()` → `threading.Thread`). The next call to `cache.get` from "Search for prospects" therefore raises `sqlite3.ProgrammingError`. I reproduced the error with the repo's `Cache` class from a second thread.
- **Why the tests miss it:** offline/mock mode returns before the cache is touched (`search.py:10-12`, `reader.py:11-13`), and the CLI is single-threaded.
- **Evidence:** `scout/tools/cache.py:11`, `scout/context.py:13`, `scout/tools/search.py:13-16`, `app.py:170-175` then `app.py:255`.
- **Fix:** `sqlite3.connect(path, check_same_thread=False)` plus a `threading.Lock` around execute/commit, or open a short-lived connection per call. Add a test that calls `cache.get` from a `threading.Thread`. Do one real (keyed) click-through on the deployed URL before freeze.

### 2. Process-global `os.environ` used for per-user settings in a shared deployment (blocker)
- **What is wrong:** the Offline toggle and the bring-your-own-key fields write to `os.environ` (`app.py:37-47`). On Streamlit Community Cloud every judge shares one Python process. Consequences: (a) judge A's pasted Groq/Tavily key stays in the process and is then used by everyone else's runs, draining A's quota and exposing it to strangers; (b) judge A turning on "Offline demo" sets `SCOUT_PROVIDER_OVERRIDE=mock`, so judge B's live run starts returning mock search results and mock pages mid-run, because `search()`/`read()` check the env on every call (`search.py:10`, `reader.py:11`); (c) judge B turning offline off can break A's offline run the same way.
- **Evidence:** `app.py:37-47`, `scout/config.py:14`, `scout/tools/search.py:10`, `scout/tools/reader.py:11,20`, `scout/llm.py:42,53`.
- **Fix:** keep keys and the offline flag in `st.session_state` only, and pass them in explicitly: give `RunContext` fields `offline: bool` and `keys: dict[str,str]`; `Router._request`, `search()` and `read()` read from `ctx`, not from `os.environ`. Fall back to `st.secrets` keys only when the session has none.

### 3. Budget exhaustion or a single provider failure kills the whole search step (blocker)
- **What is wrong:** `find_candidates` only catches `BudgetExceeded` around `search()`. It does not catch it around `read()` (pages) or around the extraction LLM call. The page budget is 25 (`config.yaml`), while one run can need 1 (founder URL) + up to 8 kept candidates × 3 segments × 1-2 reads (`scout.py:74,78`). When the 26th read happens, `BudgetExceeded` propagates out of `submit_checkpoint_a` and the founder sees an error instead of the candidates already verified. The same applies to `RuntimeError('All providers failed…')` from the extraction call (`scout.py:52`), from `assess()` (`orchestrator.py:86` catches only `BudgetExceeded`) and from `write_brief()` (`orchestrator.py:105`: one failed brief loses all briefs).
- **Evidence:** `scout/agents/scout.py:40-43` (only guarded call), `:52`, `:74`, `:78`; `scout/orchestrator.py:85-90`, `:105`; `config.yaml` budgets.
- **Fix:** wrap `read()` and the extraction call; on `BudgetExceeded`, stop discovery and return what you have, marking remaining candidates "not verified: page budget used up". In the judge loop, catch `Exception` per candidate and mark that one "not scored: model unavailable". In the writer, write each brief in its own try and show an error card for the one that failed. Hold back a fixed share of the LLM budget for briefs (for example 8 calls) so judging can't use it all up.

### 4. LLM call budget is too small for the designed flow, and the Signals agent will make it worse (major)
- **What is wrong:** each attempt counts as a call, repair retries included (`llm.py:57-58,102`). A typical run uses 1 analyst + 1 strategist + 3 extractions + up to 24 judge calls + 3-5 briefs, plus about 20-30% repair retries, which already lands at 40-50 of the 60 calls. D1 Signals (LLM-based per `DANIEL_TASKS.md:62`) adds 1 or more calls per candidate, which pushes the run past 60. Because judging happens before briefs, the writer is what fails (see 3).
- **Evidence:** `config.yaml` `max_llm_calls: 60`; `scout/llm.py:57`; `scout/orchestrator.py:73-94`.
- **Fix:** cap judged candidates to the top 12 by a cheap pre-score (evidence count, registry match). Keep separate budgets per stage. Make Signals deterministic (queries plus regex/keyword match, no LLM), or have it share the judge call. Show "calls reserved for briefs" in the meter.

### 5. Search has no fallback chain, no region, and fails hard on DuckDuckGo rate limits (major)
- **What is wrong:** search is Tavily *or* DDG, never Tavily *then* DDG. A Tavily 429/432 raises through `raise_for_status()` (`search.py:20`). `ddgs` rate-limit exceptions are not caught, and DDG blocks data-centre IPs such as Streamlit Cloud often. Neither call passes a region or country, so French queries get US-weighted results. The plan's table (§5: "Primary Tavily, fallback ddgs") is not what the code does.
- **Evidence:** `scout/tools/search.py:18-24`.
- **Fix:** try providers in order (Tavily → DDG → cached result → empty list with a logged reason), catching all exceptions per provider. Pass `country="france"` (Tavily general topic) and `region="fr-fr"` (DDG) from the founder's target country. Use Tavily `exclude_domains` for the directory list. Put a Tavily key in `st.secrets` so the deployed app does not depend on DDG.

### 6. A failed or interrupted search step re-runs the whole search (major)
- **What is wrong:** `step_searching` calls `submit_checkpoint_a` at render time. Any rerun while `step == 2` runs the full search again: clicking "Back to Checkpoint A" after an error, touching a sidebar widget, or toggling offline. The trace already holds the first attempt's searches and pages, so the retry usually hits the budget at once. In practice a run that fails once cannot be retried without "Start over".
- **Evidence:** `app.py:240-265`; budget state lives on `run.ctx.trace`.
- **Fix:** set a `searching_started` flag in session state before calling, and render the Back button before any work. On failure, reset `run.ctx.trace.searches/pages` to their pre-step values or create a fresh `RunContext` for the retry.

### 7. Replay mode does not show what the plan says (major)
- **What is wrong:** the only replay is `demo/replay/sitesnap-offline`. Its companies are synthetic (`synthetic-1.example.com` …), and its status is `done`, so `load_replay` jumps straight to Checkpoint C (`app.py:137`). A judge who loads the replay never sees Checkpoint A or B, the rubric, the devil's advocate or the dropped list, which are the 20% "human judgment" and 20% "reliability" material. The plan's §0 promise, "a full cached run even if every API is rate-limited", is not met. Also, at Checkpoint B in a replay the "Write briefs" button would call live models while the caption says nothing new was called.
- **Evidence:** `demo/replay/sitesnap-offline/state.json` (`status: done`), `candidates.json`; `app.py:130-140`, `app.py:381-383`.
- **Fix:** record one **real** keyed run of SiteSnap and one of ShiftPilot. Save a snapshot at each checkpoint (`checkpoint_a`, `checkpoint_b`, `checkpoint_c`) and let the replay walk through all three. In replay mode, decisions should re-rank locally and briefs should come from the saved file, not live calls.

---

## B. Search depth and candidate quality

### 8. The hallucination guard is easy to pass, and listicles can become "company websites" (major)
- **What is wrong:** (a) the name check passes if **any** single token of 3 or more characters from the name appears on the page (`scout.py:80,83`). Names like "Groupe X Construction France" pass on almost any industry page. (b) If the claimed website cannot be read, the code replaces it with the first evidence URL (`scout.py:76-78`). That URL is often a listicle or press page that mentions the company, so it passes the name check and becomes the "website". (c) Parked or for-sale domains, which often include the brand name, pass. (d) The directory blocklist has 8 domains (`scout.py:25`). It misses the French directories and job boards that dominate French SME queries: `pappers.fr`, `verif.com`, `kompass.com`, `europages.fr`, `manageo.fr`, `infogreffe.fr`, `annuaire-entreprises.data.gouv.fr`, `hellowork.com`, `welcometothejungle.com`, `indeed.fr`, `fr.indeed.com` (subdomain match works, `indeed.fr` does not), `batiweb.com`, `lemoniteur.fr`, `doctolib.fr`, `pagesjaunes` variants, `top-entreprises`-type listicles.
- **Evidence:** `scout/agents/scout.py:23-26, 67-84`; plan §7 "Hallucination guard".
- **Fix:** require the **full normalised name** (or its core name after dropping legal and group words) on the page, **or** a domain that matches the name. Never promote an evidence URL to website unless its registrable domain matches the name. Add a parked-page detector ("domain for sale", "sedo", "this domain", very short pages). Classify every URL as `company | directory | listicle | job_board | news | registry` from a larger blocklist plus URL patterns (`/top-`, `/classement`, `/annuaire`, `/liste-`, `meilleur`, `best-`). Treat listicles as **seed lists**: take the names from them, then resolve each website separately.

### 9. The judge never sees the company's own website text (major)
- **What is wrong:** the page read in `find_candidates` is used only for the name check and then thrown away. `Evidence` holds only search snippets of about 150-300 characters. The judge scores need, ability to buy and timing from 1-3 snippets. The plan says company facts come from "the company's own site (about, careers, news pages)" (§5).
- **Evidence:** `scout/agents/scout.py:74-84` (page discarded), `scout/agents/judge.py:8` (payload is profile + segment + candidate JSON only).
- **Fix:** when the homepage is read, add 1 or 2 `Evidence` items quoted from the page itself (first 2 paragraphs of the about text, plus a careers link if present), with `url` = the page. Wrap the page text in a fenced, marked-untrusted block (see 22). This also helps small companies whose search snippets are thin (see 15).

### 10. The timing-trigger criterion (15 points) is near zero for every company (major)
- **What is wrong:** Signals is still a stub that returns `[]`. `Evidence` has no date field, so the judge cannot tell "recent" from a 2019 press release, and the cache has no freshness concept beyond a 24-hour TTL. Every company loses about 15 points the same way, scores bunch together, and the "timing" story in the briefs ("hiring a QA lead") is unsourced.
- **Evidence:** `scout/agents/signals.py:14-16`; `scout/schemas.py:32-36`; plan §2 brief "Likely pain and trigger", §3.1 row 3b.
- **Fix:** add `published: str | None` to `Evidence` (Tavily `topic="news"` with `days=365` returns `published_date`; DDG `news()` returns `date`). Build Signals without an LLM: 2 queries per kept company (`"<name>" recrute`, `"<name>" nouveau chantier|ouverture|levée`), keep a result only if the full name appears in its title or snippet and the date is within 12 months. If no Signals land by Wed 12:00, remove `timing_trigger` from the total and rescale to 85 so judges do not see a dead criterion.

### 11. The founder's constraints (country, size) are never enforced (major)
- **What is wrong:** `target_country` and `company_size` reach only the Analyst, as a JSON string appended to the description (`orchestrator.py:58`). No search, filter or rubric step reads them. `candidate.country` and `size_hint` are LLM guesses from snippets and are usually "unknown". A French construction search can return Belgian, Swiss or Québec companies (French-language results), and nothing drops them.
- **Evidence:** `scout/orchestrator.py:57-58`; `scout/agents/scout.py` (no country or size use); `scout/agents/judge.py`.
- **Fix:** store constraints as typed fields on `ProductProfile` (or `RunContext`). Pass them to search (region) and to the extractor. Drop or flag candidates whose ccTLD or registry country conflicts ("wrong country: .be domain"). Use registry headcount bands for size (see 13).

### 12. Deduplication misses common cases and can hide the good copy (major)
- **What is wrong:** dedup runs **before** status is taken into account. If the first copy of a company was dropped (for example its website came out as a directory), a later copy with a real website is skipped (`scout.py:90-91`). Domain matching strips only `www.`, so `fr.company.com`, `company.fr` and `company.com` count as three companies. Parents and subsidiaries (Vinci / Vinci Construction France / Eurovia) and agencies of one group show up as separate prospects. Two of the plan's named edge cases (subsidiaries, several domains) are not handled.
- **Evidence:** `scout/agents/scout.py:19-20, 90-93`; plan §7 "Dedup".
- **Fix:** dedup on the registrable domain (public suffix list via `tldextract`, or the helper already drafted in `scout/resolve.py`) and on the core normalised name. When duplicates collide, keep the `kept` one with more evidence. Group candidates that share a core-name prefix and show them as "same group as X" rather than as separate rows.

### 13. Recommended free multi-source discovery strategy (major, design)
The current approach (LLM writes 4-6 web queries → general web search → LLM extracts names from snippets) is the weakest discovery method for SMEs. Results are mostly directories, listicles and job boards, and it favours large, English-language, well-indexed firms. Only free, renewable sources:

| Layer | Source (free) | Use | Notes |
|---|---|---|---|
| 1. Company universe (FR) | `recherche-entreprises.api.gouv.fr` (no key, about 7 req/s) | Filter by NAF code, département/region, headcount band, `etat_administratif=A` | Removes dead companies, gives size for "ability to buy", gives a real legal entity. **Never store `dirigeants` (named people).** Respect `statut_diffusion` (opt-out). |
| 1. Company universe (UK) | Companies House API (free key) | SIC code, status, incorporation date | Same rule: drop officers/PSC data. |
| 1. Company universe (other / large) | Wikidata SPARQL | Industry (P452), country (P17), website (P856), employees (P1128) | Good for mid/large firms and for parent/subsidiary links (P749/P355). |
| 2. Website resolution | Wikidata P856 → else web search `"<legal name>" <city>` → first non-directory result whose domain matches the name | Turns a registry hit into a website | Deterministic, no LLM. |
| 3. Evidence on the company | Jina Reader (keyless) on homepage + `/about`, `/careers`, `/actualites` | Need and segment-match evidence | Text goes in fenced, untrusted. |
| 4. Timing signals | Tavily `topic=news` with `days`, DDG `news()`, BOAMP open data (French public tenders and awards, which name the winning companies), TED API (EU tenders), France Travail job-offers API (free registration, company-level) | Timing trigger with dates | Construction and public-sector stories become real. |
| 5. Web discovery (fallback and B2C/communities) | Tavily → DDG (`region`) → Jina search if a free key is set | Niche segments with no NAF code; communities and partners for B2C | Use listicles as seed lists only. |
| Dev-tool products | GitHub search API (free, token raises limits) | Organisations using a technology | Company-level only. |

Do not rely on Exa or Firecrawl: their free tiers are one-off credits, not renewable, so a judge testing days later may get nothing. The strategist should output NAF/SIC codes and a region next to its queries, and the playbooks should carry NAF codes per sub-segment.

### 14. Query strategy left entirely to the LLM; the playbook `search_patterns` are never applied (minor)
- **What is wrong:** queries come only from the strategist. Playbook `search_patterns` (for example `'entreprise BTP {region}'`) are pasted into the prompt as YAML and never filled in by code. Custom founder segments get three naive queries (`orchestrator.py:112`). No query uses operators (`-annuaire`, `-classement`, `site:.fr`, `intitle:`).
- **Fix:** expand playbook patterns in code using profile and region variables, add negative terms for directories and rankings, and mix them with 2 LLM queries per segment. Show the queries at Checkpoint A and let the founder edit them (see 17).

---

## C. Scoring fairness and reliability

### 15. The scoring is biased toward large, English-language, well-indexed companies (major)
- **What is wrong:** the score is driven by how much search snippet text exists. Need (30), ability to buy (20) and reachability (15) all need cited snippets, and a 12-person French contractor with a 3-page website has almost none. SMEs, the plan's main target ("mid-size contractors", "independent clinics"), lose points systematically. "Ability to buy" also rewards size directly. Nothing in the docs states this bias.
- **Evidence:** `scout/prompts/judge.md:5-9`; `scout/agents/judge.py:20-22` (score zeroed without evidence, which is right, but makes evidence volume the ranking signal).
- **Fix:** split the output into **fit** (from segment match plus registry facts: NAF, size band, region) and **evidence coverage** (how much is known). Rank by fit, show coverage as a separate "how sure" column, and never show an unknown as a low score. State the bias in the Responsible AI section.

### 16. Judge consistency and calibration are not controlled (major)
- **What is wrong:** no `temperature` is set (`llm.py:44`), so it depends on each provider's default (often 0.7-1.0). There is one sample per company, no anchors in the prompt (what a 10/30 looks like vs a 25/30), and absolute 0-100 scores are compared across segments and industries. The fallback chain means the judge model can change mid-run (Groq 429 → Gemini), so two companies on the same list may be scored by different models. Each assessment does record its model, but the UI does not show it. The plan's claim of an "independent check" by a different model family holds only while Groq answers: `fast` and `judge` both fall back to `gemini-2.5-flash` (`config.yaml`).
- **Fix:** set `temperature=0` (or 0.2) for the judge and extractor. Add 2 short anchor examples per criterion to `judge.md`. Store `judge_model` on `FitAssessment` and show it. If the judge falls back to the same model family as the extractor, show "independence reduced" in the trace. Optional, if budget allows: score the top 5 twice and show "stable / unstable".

### 17. Re-ranking on rejection usually does nothing, and it stacks when repeated (major)
- **What is wrong:** "too_big", "too_small" and "wrong_country" only affect companies whose `size_hint` or `country` exactly equals the rejected one's and is not "unknown". Since those fields are usually "unknown" (see 11), nothing moves. "not_relevant" applies a flat -10 to the whole segment. The penalty is applied again in `submit_checkpoint_b` after the "Re-rank" button already applied it (`app.py:332` then `orchestrator.py:103`), and each click adds another -10. After re-rank, the editor state is cleared (`app.py:333`), so the founder's approve ticks are lost. The video beat "reject 1 as too big, watch re-rank" (§8) is likely to show no change on camera.
- **Evidence:** `scout/orchestrator.py:115-132`; `app.py:329-336`.
- **Fix:** make re-ranking idempotent: recompute from the original totals and the full decision set each time. Base "too big/small" on registry headcount bands, ordered (reject a 250-999 company as too big, then penalise ≥250). Base "wrong country" on registry country or ccTLD. Keep approvals across the re-rank. Show a "moved ↑/↓" column so the effect is visible.

### 18. The writer's free-text fields are not checked against sources (major)
- **What is wrong:** only `why_fit` bullets are filtered for valid `source_ids` (`writer.py:11`). `who_they_are`, `pain_and_trigger`, `opening_angle` and `risks` are free text with no citation, and nothing flags them red. Plan §0 says "every claim about a prospect carries a URL… unsourced claims are flagged in red". If every `why_fit` bullet is filtered out, the brief ships with an empty "Why they fit" section and no warning.
- **Evidence:** `scout/agents/writer.py:9-12`; `scout/schemas.py:70-80`.
- **Fix:** add `source_ids` to `who_they_are` and `pain_and_trigger`, or turn them into `FitPoint` lists. In `render_markdown`, mark any sentence without a citation "(unverified)". If `why_fit` is empty after filtering, show "Scout could not tie any fit reason to a source. Treat this company as a guess."

---

## D. Human judgment by design (20%)

### 19. Checkpoint A shows questions but gives no way to answer them (major)
- **What is wrong:** clarifying questions (`app.py:202-203`) and challenge questions (`app.py:220-221`) are display-only. There is no answer field, and nothing the founder thinks reaches the pipeline except edits to the profile fields and the "wrong assumption" checkboxes. The plan's video beat "founder … answers a challenge question" (§8) cannot be filmed. The segments' search queries are hidden and cannot be edited, although they are the most powerful thing the founder could correct. Segments are not regenerated after the profile is edited.
- **Fix:** add a text answer under each question and pass the answers to the strategist and judge as `founder_answers`. Show each chosen segment's queries in an editable list. Add a "Re-propose segments with my edits" button (1 LLM call). Record every founder edit in `decisions.json` and show a "What you decided" summary at the end. That summary is the evidence for the 20% criterion and for the Human Judgment write-up.

### 20. Vague, URL-only and one-line inputs go straight through (major)
- **What is wrong:** `ProductProfile` can come back mostly "unknown". The pipeline still proposes segments and spends the search budget. URL-only input works only if Jina reads the site. If the read fails (`read()` returns None, for example on a single-page JavaScript site or a bot-blocked site), the Analyst gets an empty description plus "WEBSITE TEXT: unknown" and the profile is invented. The plan's "Analyst asks up to 3 clarifying questions instead of guessing" (§7) is not a gate: the questions are shown next to segments already generated.
- **Evidence:** `scout/agents/analyst.py:6-9`; `scout/orchestrator.py:54-62`; `app.py:164`.
- **Fix:** add `input_quality: 'ok'|'thin'` to `ProductProfile`, set in code (for example when `one_liner`, `problem` or `target_customers` are unknown, or the text is under 25 words and there is no page text). If the input is thin, stop before the strategist and show the clarifying questions as required fields. If a URL was given but could not be read, say so ("We could not read your site; paste 3 sentences").

### 21. Product types the plan names (B2C, marketplace, regulated, public sector) get only a prompt sentence (minor)
- **What is wrong:** B2C/unclear changes one strategist instruction and shows a banner. The rubric still scores channel partners on "ability to buy" and "need", which fits poorly. `buyer_type` has no `marketplace` value, so two-sided products mix supply-side and demand-side segments with no label. Regulated sectors (healthcare, finance, defence) and government buyers get no special handling beyond "playbook adds compliance caveat", and only 2 fixture playbooks exist (see 25). Public-sector buyers buy through tenders, which the plan's sources cannot see without BOAMP or TED.
- **Fix:** add `marketplace` to `buyer_type` and a `side: 'supply'|'demand'|'partner'` field on `Segment`. For partner segments, swap the rubric labels to "audience overlap / partnership capacity / reachability". For defence, healthcare and finance, add a fixed caveat line to the brief ("long procurement cycle; check certification X") from the playbook. For public sector, use BOAMP (see 13) or say plainly that Scout does not cover tenders.

---

## E. Responsible AI and the rules

### 22. Personal data can reach evidence and exported briefs (major)
- **What is wrong:** directory and social domains are blocked only as company **websites**, not as **evidence** (`scout.py:68-72`). A `linkedin.com/in/<person>` result, or a news snippet naming a manager, can be kept as evidence, shown in Checkpoint B and written into the brief's Sources. This conflicts with plan §0 ("no personal profiles scraped") and the hackathon's GDPR rule. Text read from pages and snippets also reaches LLM prompts with no fencing. The injection risk is small today, because page text reaches only the Analyst, but it grows once finding 9 is fixed.
- **Evidence:** `scout/agents/scout.py:58-62, 68-72`; `scout/agents/writer.py:20`.
- **Fix:** drop any evidence URL matching people-profile patterns (`linkedin.com/in/`, `/people/`, `/team/<name>`, `viadeo`, `societe.com/dirigeant`). Run a light redaction pass on snippets: replace "M./Mme/Mr/Ms + capitalised name" and "Firstname Lastname, CEO" patterns with "[person]". Wrap every web text in `<<<UNTRUSTED WEB TEXT … >>>` with a system line saying instructions inside it must be ignored. State all three in the Responsible AI section.

### 23. Shared deployer keys can be drained during judging (major)
- **What is wrong:** with keys in `st.secrets`, every judge spends the team's quota (Tavily 1,000 searches/month; Groq about 1,000 requests/day per model per the plan's own notes). There is no global daily cap, no per-session cap and no queue. Ten judges at about 50 calls each use about half of Groq's daily quota for `llama-3.3-70b`. When a quota runs out, the app falls to the next provider or to an error card. The "Load example" path also re-runs live searches instead of reusing cached results.
- **Fix:** add a global daily counter (SQLite) that switches the app to "Replay / bring your own key" once the team quota passes, say, 70%. Pre-warm the cache with the SiteSnap and ShiftPilot example queries and pages, with no TTL for demo keys, so "Load example" costs 0 searches. Show "you are using the shared demo quota: N runs left today".

### 24. The plan states "0 paid calls" as a constant, not a measurement (minor)
- **What is wrong:** the app hard-codes `Paid calls: 0` (`app.py:395`) and "0 paid AI calls" (`app.py:127`). That is true by configuration, but it reads like a measured fact. Also, every Gemini free-tier call sends prompts that Google may use for training. The plan's mitigation (§4 data note) does not appear in the app UI.
- **Fix:** compute it: count calls whose provider is not in an allowlist of free endpoints. Show the Gemini data notice in the sidebar whenever a Gemini key is active.

---

## F. Plan vs code drift (things stated but not built)

### 25. Drift table (major, as a group)
| Plan says | Code does | Where |
|---|---|---|
| 12 sector playbooks in `playbooks/*.yaml` (§3.3) | `playbooks/` holds only `_TEMPLATE.yaml`; 2 thin fixtures in `tests/fixtures/playbooks/` are loaded in production (`playbooks.py:7`) | `scout/playbooks.py:5-7` |
| Judge loads the matching playbook | Lookup by the LLM-written `segment.playbook` string must exactly equal a sector key, otherwise empty | `scout/agents/judge.py:7` |
| Playbook matching | Substring match of keywords against the whole profile JSON ("construction" matches "reconstruction") | `scout/playbooks.py:17-18` |
| Golden set with 3-5 products, `evals/grade.py`, CI | `evals/golden/` holds only a template; the eval report comes from **mock** models only, so its numbers cannot be quoted | `evals/report.md` line 3 |
| Signals agent between Scout and Judge | Stub returning `[]` | `scout/agents/signals.py:16` |
| PDF and pitch-deck export | Stubs raising `NotImplementedError`; not wired in the UI | `scout/export/*.py` |
| Zero results: "Strategist widens queries once" (§7) | Not implemented; the UI shows a warning | `app.py:280-281` |
| Search budget 15 (§4) | 20 in `config.yaml`; 15 as the app's fallback | `config.yaml`, `app.py:73` |
| Dropped list for "dead websites" with reasons | Yes for unreachable; no parked-domain detection | `scout.py:81-84` |
| `long` tier for page reading | Never used by any agent | `config.yaml`, agents |
| French queries "for France" | Only a prompt sentence; the same sentence was pasted by mistake into the judge, writer and extractor prompts, where it does not apply | `scout/prompts/judge.md:15`, `writer.md:13`, `scout_extract.md:14` |
| Non-France / non-English markets | No language or region handling except France; briefs always English, even for a French founder writing in French | all prompts |

**Fix:** either build each item or cut it from the plan and the Devpost text. Before judging, the README must not claim playbooks, a golden set, CI, Signals or PDF that are not merged. Remove the stray "search queries should be half French" lines from the 3 prompts. Add `output_language` (taken from the founder's input) to the profile and pass it to the writer.

---

## G. Smaller issues

### 26. Strict schema limits on LLM output waste calls (minor)
`FitAssessment.total` has `le=100` (`schemas.py:60`), but the code recomputes it anyway. `clarifying_questions` has `max_length=3` (`schemas.py:19`). A model that returns 110 or 4 questions triggers a repair retry, which costs a call. **Fix:** remove the limits from fields the code recomputes or trims, and trim in code.

### 27. Evidence `source_id` collisions (minor)
The extractor assigns `e1`, `e2` … per extraction call, and Signals will add its own IDs. Collisions inside one candidate would make a citation point to the wrong source. **Fix:** re-key evidence in code as `<candidate_id>-<n>` after extraction and after Signals.

### 28. Model IDs not verified (minor)
`deepseek/deepseek-chat-v3.1:free` and `qwen/qwen3-32b` with `response_format=json_object` must be checked against current provider lists. `llm.py --ping` exists; run it on the deployed host and record the result in STATUS.md.

### 29. Zoom-out: scope that does not earn points (minor)
The 5-slide pitch deck (D2) maps to no judging criterion beyond UX polish, and it competes with Signals and playbooks for Daniel's time. The `long` tier and four-provider tiers are more than a 2-day build needs. **Fix:** cut the pitch deck. Put Daniel's time into deterministic Signals (10), real playbooks with NAF codes (13, 25) and a real golden set (25).

### 30. Uncommitted work in progress (registry source, resolver, verifier) does not import yet (minor now, major if merged as is)
`scout/sources/registry_fr.py` is saved in a Latin-1/cp1252 encoding (byte `0xE2` for "â" in `'bâtiment'`), so `import scout.sources.registry_fr` raises `SyntaxError: (unicode error) 'utf-8' codec can't decode byte 0xe2`. Its `NAF_HINTS` maps "construction" only to 41.20B. SiteSnap's targets also sit in 42.xx (civil engineering) and 43.xx (specialised trades, which hold most mid-size contractors). Clinics need 86.21Z/86.23Z/86.90E plus physiotherapy wording ("kiné", "physio"). None of these modules is wired into the orchestrator, and the plan does not mention them. **Fix:** re-save the file as UTF-8. Move NAF mapping into the playbooks. Wire the registry in as discovery layer 1 (see 13) behind the `Candidate` fields already added. Update GRAND_PLAN §3 and §5 so the design matches.

---

## Top 10 fixes, in priority order

1. **Fix SQLite cross-thread use** (`check_same_thread=False` + lock) and do one real keyed click-through on the deployed URL. Without this, live search fails in the app. (Finding 1)
2. **Remove `os.environ` as per-user state:** keys and the offline flag go on `RunContext`/session. This stops key leakage and stops judges flipping each other into mock mode. (2)
3. **Make budget and provider failures partial instead of fatal** in discovery, judging and briefs, and reserve LLM calls for briefs. (3, 4)
4. **Add a search fallback chain with region** (Tavily → DDG → cache), catch rate limits, use `exclude_domains`, and put a Tavily key in secrets. (5)
5. **Record real replays at every checkpoint** (SiteSnap and ShiftPilot), replay without live calls, and pre-warm the cache for "Load example". (7, 23)
6. **Strengthen verification:** full or core-name match, no listicle promoted to website, parked-domain check, larger directory/listicle/job-board classifier, and fix dedup order and registrable domains. (8, 12)
7. **Feed the judge real company evidence:** quotes from the homepage and about page, plus dated news and Signals evidence. Rescale or hide `timing_trigger` if Signals does not land. Set judge temperature to 0 and add anchors. (9, 10, 16)
8. **Make Checkpoint A interactive:** answer fields for clarifying and challenge questions, editable search queries, re-propose segments, a thin-input gate, and a "What you decided" log. (19, 20)
9. **Make re-ranking idempotent and visible**, based on registry size bands and country, keep approvals, show movement. Enforce country and size constraints in code. (11, 17)
10. **Close the responsible-AI and drift gaps before writing the Devpost text:** filter people-profile evidence and redact names, fence untrusted web text, add citations to the writer's free-text fields, remove the copy-pasted prompt lines, and cut or build every drift item in finding 25 (playbooks, golden set, CI, Signals, PDF). Add registry-first discovery (13, 30) if time allows after items 1-9.
