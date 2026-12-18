# The agents

Scout uses six agents. Each one has a single job, a typed input and output, and its own prompt file in `scout/prompts/`.

| # | Agent | File | Input | Output | Model tier |
|---|---|---|---|---|---|
| 1 | Product Analyst | `agents/analyst.py` | Founder text, optional product page (read through Jina Reader), constraints | `ProductProfile` with explicit `assumptions[]` and open questions | fast |
| 2 | Segment Strategist | `agents/strategist.py` | Profile, matching playbooks | 3 to 5 `Segment`s with queries, signals, red flags, `challenge_questions[]` | smart |
| 3 | Prospect Scout | `agents/scout.py` | Chosen segments, discovered companies | `Candidate[]` with verbatim evidence and verification notes | fast |
| 4 | Signals | `agents/signals.py` | Candidate, segment, playbook signals | Extra `Evidence[]` about timing triggers | fast |
| 5 | Fit Judge | `agents/judge.py` | Profile, segment, candidate with evidence | `FitAssessment` with per-criterion scores, devil's advocate, confidence | judge (different family) |
| 6 | Brief Writer | `agents/writer.py` | Approved candidate, assessment, profile | `Brief`, every claim tied to a source id | smart |

## 1. Product Analyst

Turns a messy description into a structured profile and, crucially, **writes down what it assumed**: "contractors need recurring site reports", "they will pay 900 EUR per month per site". The founder ticks the wrong ones at Checkpoint A, and those corrections are carried into every later prompt as constraints. It also detects B2C or unclear buyers and says so, so the Strategist targets channel partners and communities instead of pretending consumers are companies.

## 2. Segment Strategist

Proposes segments a founder could actually work. Each segment includes:

- why it fits, and which **industry playbook** informed it,
- likely buyer roles (roles, never people),
- buying signals and red flags,
- 4 to 6 search queries, in the target country's language,
- **challenge questions** for the founder, for example "You said SMBs, but your price is 2k per month. Is that realistic for a 10-person contractor?"

The founder picks one to three segments or writes their own.

## 3. Prospect Scout

Receives companies from the discovery engine (see [SEARCH_ENGINE.md](SEARCH_ENGINE.md)) and extracts evidence. Rules enforced in code, not only in the prompt:

- The model only *names* companies and *points* at snippets. Quotes stored as evidence are the verbatim search or page text.
- A cited URL must be one the search actually returned.
- Emails, phone numbers and personal profile pages are removed.
- Directory pages, listicles and the founder's own site are not evidence.

## 4. Signals

Looks for reasons to buy **now**: hiring for a related role, new sites or offices, tenders won, funding, regulation changes. It starts from the signals listed in the matching playbook, searches within the run budget, and returns extra evidence items. A Signals failure never breaks the run: the orchestrator catches it and continues.

## 5. Fit Judge and devil's advocate

Scores each candidate against a fixed rubric:

| Criterion | Max | Question |
|---|---|---|
| Need evidence | 30 | Is there public evidence they have the problem? |
| Segment match | 20 | Do industry, size and country match the chosen segment? |
| Ability to buy | 20 | Do size and signals suggest budget at this price point? |
| Timing trigger | 15 | Is there a recent event that creates urgency? |
| Reachability | 15 | Is there a plausible buyer role and public channel? |

Rules:

- Any score above zero **must cite evidence ids**. Uncited points are moved to `unsupported_claims[]`, shown in red, and excluded from the total.
- The judge runs on a **different model family** from the Scout and at temperature 0, so it is an independent check rather than the same model grading itself.
- Every assessment includes a **devil's advocate**: the strongest reason this company might not be a fit.
- Confidence is reported separately from the score. A high score on thin evidence is still "low confidence".
- When the founder rejects candidates with a reason (too big, too small, wrong country, competitor, not relevant, already a customer), penalties are recomputed from the judge's scores, so re-ranking twice never stacks penalties.

## 6. Brief Writer

Writes a one-page brief per approved company:

- Who they are (two lines, sourced)
- Why they fit (three bullets, each tied to a source id)
- Likely pain and trigger
- Likely buyer role
- Suggested opening angle, in the founder's voice
- Questions to validate on the first call
- Risks and unknowns
- Numbered sources

Links and images in rendered briefs are limited to the evidence URLs, so injected web text cannot smuggle links into the founder's document. One failed brief never blocks the others.

## Industry playbooks

`playbooks/*.yaml` hold the industry common sense a small free model would not have on its own. There are twelve: agriculture, construction, education, finance and insurance, healthcare clinics, hospitality, logistics, manufacturing, professional services, public sector, retail, and SaaS and tech. Each one lists:

- match keywords,
- typical buyer roles,
- buying signals and budget cycle,
- regulation and compliance concerns,
- vocabulary the sector uses,
- red flags,
- good search query patterns.

`scout/playbook_check.py` validates every file in CI. The Strategist, Signals and Judge load the matching playbook into their prompts.

## Prompt design

- One Markdown prompt per agent in `scout/prompts/`.
- Every prompt asks for JSON that matches a Pydantic schema; output is validated, repaired once, then falls back.
- Web text is fenced and sanitised before it reaches any prompt, and prompts tell the model to treat it as data. See [RESPONSIBLE_AI.md](RESPONSIBLE_AI.md).
