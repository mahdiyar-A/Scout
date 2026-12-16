# Scout

**A team of AI agents that finds who should buy your product, and shows you why.**

Paste your product. Scout proposes target segments, searches the public web for real companies that fit, scores each one with evidence and a devil's advocate, and writes a one-page brief per prospect. You stay in charge at three checkpoints, and Scout never contacts anyone for you.

Built for the [AI Agents for Founders Challenge, HETIC 2026](https://ai-agents-founders-hetic-26.devpost.com/).

## Status

Planning done, build in progress. See:
- [`docs/GRAND_PLAN.md`](docs/GRAND_PLAN.md): architecture, agents, models, demo, timeline
- [`docs/MAHDIYAR_TASKS.md`](docs/MAHDIYAR_TASKS.md): Mahdiyar's code: model router, core agents, pipeline, Streamlit app
- [`docs/DANIEL_TASKS.md`](docs/DANIEL_TASKS.md): Daniel's code: Signals agent, pitch deck + PDF export, industry playbooks + validator, golden test set, grader and CI

## Free by design

Scout's runtime uses only free tiers and open-weight models (Groq, Gemini, OpenRouter free models, or Ollama locally), and free search and reading tools (Tavily free tier or DuckDuckGo, Jina Reader). AI coding assistants (Claude Code, Codex CLI) were used to *build* Scout and are declared in the AI Disclosure; they are not part of the runtime.

## Run locally

Install steps will be added when the first milestone lands. You will need Python 3.11+ and at least one free API key (or Ollama). Copy `.env.example` to `.env` and fill it in. Never commit `.env`.

## Team

Mahdiyar and Daniel.

## License

MIT
