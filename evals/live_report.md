# Live evaluation: two products, real free models, real data

Run on 18 December 2026 with free-tier keys only (Groq and Google AI Studio free tier, no billing), the French
company register (no key) and DuckDuckGo. Command: `python -m scout.orchestrator --product evals/golden/<id>.json --auto`,
which accepts the suggested segments and the top candidates at each checkpoint without human edits.
Every number below comes from the run's own trace (`python -m evals.live_summary runs/<id> <seconds>`).
This is a small, honest sample, not a benchmark.

## Headline

| | SiteSnap (drone progress reports, construction, FR) | ShiftPilot (staff scheduling, dental and physio clinics, FR) |
|---|---|---|
| Wall time, product text to 5 briefs | 152 s | 342 s |
| AI calls (answered / total) | 26 / 37 | 30 / 36 |
| Tokens in / out | 50k / 18k | 58k / 22k |
| Paid calls | 0 | 0 |
| Companies kept after verification | 13 of 19 | 16 of 16 |
| Briefs written | 5 | 5 |
| Confidence of scored companies | 11 low, 2 medium | 10 low, 5 medium, 1 high |

Every company in both shortlists is a real, active company from the official French register. No company was invented.

## What went wrong on the way, and what was fixed

The first live runs failed. They are listed here because the failures are the useful part.

1. **Run 1 failed in 14 s.** Groq rejected its own JSON mode on `gpt-oss-20b` (`400 json_validate_failed`), and the
   Gemini model id in the config had been retired for new keys (`404`). Fix: the router now retries in plain mode and
   parses the JSON itself, and the Gemini ids were updated from the live model list.
2. **Run 2 scored 22 companies, then failed while writing briefs.** The judge ran on Groq's `qwen3.8-27b`, whose free tier
   allows 1,000 output tokens per minute, about one assessment. Fix: the judge now runs on Gemini first (also a different
   model family from the `gpt-oss` research models, which is the point of an independent judge), with a 503 retry.
3. **Run 3 completed, but every company had one source and "low" confidence.** Discovery had used all 36 searches, so the
   Signals agent and the new evidence follow-up got none. Fix: a third of the search budget is now held back for evidence.
   Effect on the next run: follow-up research found new sources for 2 of 4 thin candidates, and 2 companies reached medium confidence.
4. **ShiftPilot run 1 returned psychiatric hospitals for "independent dental clinics".** The sector map added the generic
   hospital code for the word "clinic" on top of the dental code. Fix: specific sector codes now win over generic ones.
5. **ShiftPilot run 2 returned sole practitioners listed under their own names.** In France a self-employed dentist is
   registered as a private person. Fix: sole traders (legal form 1xxx) are now excluded from discovery, as Scout targets
   companies, never individuals.

Run 3 of ShiftPilot (below) returned dental centres and associations only.

## Top of each shortlist (final runs)

SiteSnap:

```
Rank  Company                          Score
1     Eiffage Construction Alpes Dauphine  52.0
2     Giesper - Travaux Publics         47.0
3     Scma                              42.0
4     Privat Bati-Concept               40.0
5     Inca Maisons Individuelles        32.0
6     Maisons France Style              32.0
```

ShiftPilot:

```
Rank  Company                          Score
1     Association Du Sourire Et Du Bien-Etre Bucco-Dentaire  52.0
2     Paro - Implantologie              35.0
3     Centre Dentaire Colonel Fabien    35.0
4     Dentasmile                        30.0
5     Association Pole Dentaire         20.0
6     Centre Dentaire Mutualiste Paris 13  20.0
```

Scores are deliberately low. The judge gives zero on any criterion whose cited source does not mention the claim, and a
registry entry proves the company exists and its sector, not that it has the pain. In these runs the evidence checks removed
6 and 19 rubric points the models had claimed.

## Known limits these runs show

- **Thin evidence.** The median candidate still has one source (the register entry). The free search budget (36 searches per
  run) is the binding limit; a Tavily or Brave key, or a larger budget, would raise it.
- **Rate limits are the normal case, not the exception.** 4 to 11 calls per run hit a 429 or 503 and were answered by the
  next model in the tier. The run still finished each time.
- **Scores are for ranking, not for absolute fit.** A 52 does not mean "52% likely to buy".
- **Two products is not a benchmark.** The offline golden set (`evals/run_evals.py`) covers more cases but uses mock models.

## Detailed measurements

### Run `3e6ba4945a964f2ab1ecf9e224c4bd49`

- Wall time: **152 s**
- AI calls: **37** (26 answered, 11 failed and fell back)
- Tokens: **50,291 in / 17,591 out** (answered calls)
- Web searches: 36, pages read: 1
- Candidates kept: 13 of 19; evidence per kept candidate: min 1, median 1, max 3
- Scored: 13; confidence: low 11, medium 2
- Rubric points removed by the evidence checks: 6
- Briefs written: 5

| Tier | Provider | Model | Calls | OK | Tokens in | Tokens out | Median latency |
|---|---|---|---|---|---|---|---|
| fast | gemini | gemini-3.5-flash-lite | 1 | 1 | 1,147 | 27 | 1.0s |
| fast | groq | openai/gpt-oss-20b | 9 | 6 | 15,917 | 4,189 | 1.2s |
| judge | gemini | gemini-3.5-flash-lite | 17 | 12 | 34,598 | 5,756 | 2.0s |
| judge | gemini | gemini-flash-lite-latest | 1 | 1 | 1,994 | 441 | 1.9s |
| smart | gemini | gemini-3.5-flash-lite | 1 | 1 | 1,685 | 540 | 1.8s |
| smart | groq | openai/gpt-oss-120b | 8 | 5 | 14,462 | 6,638 | 3.3s |

Failures seen (the router moved to the next model each time):

- 5x `Error code: 503`
- 3x `Error code: 429 - Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…`
- 3x `Error code: 429 - Rate limit reached for model `openai/gpt-oss-120b` in organization `org_`

### Run `cb6b3903b8044ba8af17e969dbd2d722`

- Wall time: **342 s**
- AI calls: **36** (30 answered, 6 failed and fell back)
- Tokens: **58,117 in / 21,652 out** (answered calls)
- Web searches: 36, pages read: 3
- Candidates kept: 16 of 16; evidence per kept candidate: min 1, median 1, max 5
- Scored: 16; confidence: low 10, medium 5, high 1
- Rubric points removed by the evidence checks: 19
- Briefs written: 5

| Tier | Provider | Model | Calls | OK | Tokens in | Tokens out | Median latency |
|---|---|---|---|---|---|---|---|
| fast | groq | openai/gpt-oss-20b | 9 | 8 | 15,830 | 7,702 | 1.6s |
| judge | gemini | gemini-3.5-flash-lite | 16 | 16 | 31,933 | 7,186 | 1.7s |
| smart | gemini | gemini-3.5-flash-lite | 2 | 2 | 3,448 | 992 | 2.0s |
| smart | groq | openai/gpt-oss-120b | 9 | 4 | 16,438 | 5,772 | 3.1s |

Failures seen (the router moved to the next model each time):

- 5x `Error code: 429 - Rate limit reached for model `openai/gpt-oss-120b` in organization `org_`
- 1x `Error code: 400 - Failed to validate JSON. Please adjust your prompt. See 'failed_generati`
