# Responsible AI

## Privacy and data protection

- **Companies and roles, never people.** Scout never searches for, stores or shows named individuals. Briefs name a likely buyer *role* ("Operations Director"), not a person.
- **Personal data is stripped.** Emails, phone numbers and personal profile pages are removed from evidence before any model or the founder sees them.
- **Directors' names from registers are never stored.**
- **Opt-outs are respected.** Companies flagged in the French register as refusing commercial prospecting are never shown.
- **No contact is ever made.** Scout has no ability to send email or messages.
- **No scraping of login-walled networks**, and no paid enrichment APIs.
- **Your keys stay yours.** Keys typed in the app live only in that browser session (`scout/runenv.py`), never in the shared process environment, and are never written to disk or logs. `.env` is git-ignored.

## Data sent to model providers

Scout sends the founder's own product description and public web text to the selected free model provider. Some free tiers (for example Gemini's) may use prompts to improve their products, so **do not paste confidential information** when using a hosted provider. For full privacy, run with **Ollama**: everything stays on your machine.

## Prompt-injection defences

Web pages are untrusted input. Scout:

- fences and sanitises all web text before it enters a prompt and instructs models to treat it as data,
- never lets a model's claimed URL through unless the search actually returned it,
- limits links and images in rendered briefs and decks to verified evidence URLs,
- runs the judge at temperature 0 against a fixed rubric with mandatory citations,
- refuses internal and private network addresses when fetching, re-checking every redirect.

Scenario tests include pages that contain injected instructions.

## Known limits and biases

- **Coverage bias.** Companies with a strong web presence are easier to find and to evidence. Small, offline or non-English businesses can be under-represented; the register-first approach reduces but does not remove this.
- **Country coverage.** Registers are integrated for France (keyless) and the UK (free key). Elsewhere Scout relies on web search only, with lower recall.
- **Free model quality.** Small free models can misjudge nuance. Mitigations: playbooks give sector context, the judge is a different model family, every score must cite evidence, and the founder reviews everything.
- **Scores are not probabilities.** A fit score is a structured opinion about public evidence, not a prediction of purchase. Confidence is shown separately for that reason.
- **Freshness.** Evidence reflects what was public at search time. Briefs show sources so the founder can check dates.
- **Rate limits.** Free tiers can slow or stop a live run. The budget guard, fallbacks, cache, offline demo and replay mode keep the product usable.

## AI disclosure

- **Runtime:** only free tiers and open-weight models (Groq, Gemini, OpenRouter `:free`, Ollama). Every call is traced and the app shows the count of paid calls, which is zero.
- **Build time:** AI coding assistants (Claude Code and Codex CLI) helped write, review and test the code, draft the industry playbooks and the golden set, and produce documentation. Every playbook, prompt and test was reviewed by a human. Build-time assistants are not part of the runtime.
