# Daniel's Tasks (Scout)

Hi Daniel. This file is your brief. You can hand it straight to your own AI agent: it says what you own, what you do not own, the exact file formats, and when each piece is due. Read `docs/GRAND_PLAN.md` first (15 minutes), especially sections 0, 2 and 3.3.

**Deadline for everything: Thursday 18 Dec, 13:00 Paris time** (hard Devpost deadline is 17:00 Paris).

---

## Your role in one line

You make Scout *smart about industries*, *provably useful*, and *ready to submit*. Mahdiyar builds the app; you build the knowledge it reads, the tests that prove it works, and everything the judges read and watch.

## What you own

1. `playbooks/*.yaml`: industry common sense files the agents read at runtime.
2. `evals/golden/*.json`: demo products and expected answers (our test set).
3. The **Time-Saved study** (manual baseline timing).
4. `docs/submission/*.md`: all Devpost text sections.
5. The **demo video** (script, edit, upload) and gallery images in `media/`.
6. **Founder testing**: use the deployed app with no help and report what confuses you.

## What you do NOT own (please don't change)

- Anything in `scout/`, `app.py`, `requirements.txt`, `config.yaml`, `evals/run_evals.py`. That is Mahdiyar's code.
- The `main` branch. Work on `daniel`; Mahdiyar merges.
- API keys. **Never commit a key, `.env` file, or screenshot that shows a key.** The repo is public.
- Model or provider choices (they must stay free-tier; ask Mahdiyar before suggesting a change).

## Rules your AI agent must follow

- Write in clear, plain English. No hype words.
- Industry facts must be general and reasonable (how a sector buys, what it worries about). No invented statistics. If you cite a number, add a source URL.
- **No real people's names or personal data** anywhere (GDPR rule of the hackathon). Use roles like "Operations Director".
- Demo companies in golden sets are fictional products; expected prospects can be real *types* of companies, not named people.
- Everything AI-drafted must be read and corrected by you before committing. We declare AI-assisted writing in the AI Disclosure.

## How your work connects to Mahdiyar's

See the hand-off table in `docs/GRAND_PLAN.md` section 12. In short: you hand over **H1** (construction + healthcare playbooks, Tue 14:00), **H2** (golden set + remaining playbooks, Tue 22:00) and **H4** (test notes, Wed 20:00). Mahdiyar hands you **H3** (deployed link, Wed 13:00) and **H5** (real run numbers for the AI Disclosure, Wed 22:00). If you are early, push early; if you are late, tell Mahdiyar, because his test runs wait on H1 and H2.

---

## Task 1: Industry Playbooks (highest priority, start now)

**Due:** construction + healthcare clinics by **Tue 16 Dec 14:00**; the rest by **Tue 16 Dec 22:00**.

Make one YAML file per sector in `playbooks/`, copying `playbooks/_TEMPLATE.yaml` exactly (same keys, the code depends on them). File names are lowercase with underscores.

Sectors, in priority order:
1. `construction.yaml` (needed for the SiteSnap demo)
2. `healthcare_clinics.yaml` (needed for the ShiftPilot demo)
3. `retail.yaml`
4. `logistics.yaml`
5. `manufacturing.yaml`
6. `hospitality.yaml`
7. `professional_services.yaml` (law, accounting, consulting)
8. `saas_tech.yaml`
9. `education.yaml`
10. `public_sector.yaml`
11. `agriculture.yaml`
12. `finance_insurance.yaml`

Quality bar for each file: a sales person new to that industry should read it and know who buys, what triggers a purchase, what scares them, and how to search for good-fit companies. Include French search patterns where useful (our jury is in Paris).

**Done when:** at least 8 files exist, each passes the template keys, and you have read every line.

## Task 2: Golden test set

**Due:** Tue 16 Dec 22:00.

Make 3 files in `evals/golden/` following `evals/golden/_TEMPLATE.json`:
1. `sitesnap.json`: drone photo progress reports for mid-size construction contractors in France.
2. `shiftpilot.json`: staff scheduling for independent dental and physio clinics (France or UK).
3. `b2c_edge.json`: a consumer product (for example a meal-kit app) where the right answer is "this is B2C; target channel partners and communities, not companies as buyers".

For each, write: the product description a founder would paste, the segments a good analyst would pick, what should never be suggested, and 3 to 5 "example good-fit company types" with the signals that make them good.

**Done when:** 3 valid JSON files (paste each into jsonlint.com to check).

## Task 3: Time-Saved study

**Due:** Tue 16 Dec, before you go to bed (manual part); Wed 17 Dec evening (Scout part).

1. **Manual run (do this before you see Scout's output):** for SiteSnap, with a stopwatch, find 5 real companies that would be good prospects and write 3 lines on why each fits, with sources. Use only Google and normal browsing. Record total minutes and minutes per prospect. Note what was slow.
2. **Scout run (once the app is deployed):** same product, count only your own time (typing input, three checkpoints, edits). Record minutes.
3. Write `docs/submission/time_saved.md`: task description, method, both timings, per-prospect numbers, honest caveats (one tester, you knew the product, etc.).

## Task 4: Devpost submission documents

**Due:** drafts Wed 17 Dec 13:00; final Thu 18 Dec 11:00.

Create in `docs/submission/`:
- `story.md`: Devpost project story (Inspiration, What it does, How we built it, Challenges, Accomplishments, What we learned, What's next). English.
- `ai_disclosure.md`: table of every model, provider and tool, its role, plan (free tier / open-weight / build-time only), and calls and tokens per run. **Important:** Claude, Claude Code and Codex are *build-time only*; Scout's runtime uses only free tiers. Mahdiyar gives you the per-run numbers from the run trace on Wed evening.
- `human_judgment.md`: what Scout does vs what the founder decides at each of the 3 checkpoints, and why (see plan section 2).
- `responsible_ai.md`: data used (public web pages + founder's input only), privacy (no personal data, companies only; Gemini free-tier data note), known limitations, bias (sector and country bias of web search, English-first models, large companies being easier to find), failure cases (hallucinated companies, stale pages, rate limits) and how Scout handles each.
- `time_saved.md` (from Task 3).

Your AI agent can draft these from `GRAND_PLAN.md`, but every number must come from real runs, not guesses.

## Task 5: Demo video and images

**Due:** script Wed 17 Dec 18:00; final video uploaded Thu 18 Dec 11:00.

- Script follows plan section 8 (max 3:00, must show the human checkpoints).
- Mahdiyar records the screen run; you write the voice-over, edit, add captions, and upload to YouTube (public or unlisted).
- Make 4 to 6 gallery images for Devpost in `media/` (screens of each checkpoint, architecture diagram, time-saved chart). Export the architecture diagram from the Mermaid block in the plan (mermaid.live, PNG).

## Task 6: Founder testing

**Due:** Wed 17 Dec 20:00.

When Mahdiyar posts the deployed link, use Scout as if you were a founder who has never seen it. Do not ask for help. Write every confusing moment, error or slow step into `docs/submission/test_notes.md` (or as GitHub issues). If you can, get one or two classmates to try it and write down one honest quote each (first name only, with their permission).

---

## How to hand in your work

- You are a collaborator on GitHub. Accept the invite if you have not, then clone: `git clone https://github.com/mahdiyar-A/Scout.git`.
- `git checkout daniel`, commit often with clear messages, `git push`. Tell Mahdiyar when a batch is ready to merge.
- Only touch: `playbooks/`, `evals/golden/`, `docs/submission/`, `media/`.

## Checklist

- [ ] construction.yaml, healthcare_clinics.yaml (Tue 14:00)
- [ ] 8+ playbooks total (Tue 22:00)
- [ ] 3 golden JSON files (Tue 22:00)
- [ ] Manual baseline timing (Tue night)
- [ ] Submission doc drafts (Wed 13:00)
- [ ] Video script (Wed 18:00)
- [ ] Founder test notes (Wed 20:00)
- [ ] Scout timing + final numbers in docs (Wed night)
- [ ] Video uploaded, images ready (Thu 11:00)
- [ ] Devpost submitted together with Mahdiyar (Thu 13:00)
