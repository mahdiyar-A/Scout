# The search engine

The hardest part of prospect discovery is not ranking. It is making sure every company on the list **exists, is active, and is the company you think it is**. Scout's discovery is therefore **registry first, then web, then deterministic verification**. Models only help where language understanding is needed; matching and verification are plain code.

## Pipeline

| Step | Module | Source | Key | What it adds |
|---|---|---|---|---|
| 1. Registry pass | `sources/registry_fr.py` | French company register, `recherche-entreprises.api.gouv.fr` | none | Real, active companies by industry code (NAF) and headcount band |
| 1b. Registry pass | `sources/registry_uk.py` | UK Companies House advanced search | free key | Active UK companies by SIC code and location |
| 2. Web pass | `sources/web.py`, `tools/search.py` | Exa, Tavily, Firecrawl, Brave if a free key is set, DuckDuckGo always | optional | Companies with public evidence: news, tenders, hiring, projects |
| 3. Code pass | `sources/github_orgs.py` | GitHub organisations | none | Software buyers, only for tech segments |
| 4. Name lookups | `sources/wikidata.py` | Wikidata | none | Official names and websites for known entities |
| 5. Resolve | `resolve.py` | | | One entity per registry id, domain or near-identical name |
| 6. Website lookup | `discovery.py` | name plus city search | | Official site for registry companies, directories ignored, domain must match the name |
| 7. Verify | `verify.py` | | | Site loads, is public, is not parked, and names the company |
| 8. Prioritise | `discovery.py` | | | Deterministic prior so the judge budget goes to the most plausible candidates per segment |

## Registry rules

- **Closed companies are dropped.**
- **Companies that have opted out of commercial prospecting are never shown.** The French register exposes this flag; Scout respects it.
- **Directors' names are never stored**, even when the register returns them.
- Registry companies without a findable website are kept but flagged, so the founder can decide.

## Web rules

- The model extracts company *names* from results; it never writes evidence. Snippets stored as evidence are the engines' verbatim text.
- A URL the model cites must be one of the URLs the search returned. Anything else is discarded.
- Listicles, directories, review aggregators and the founder's own domain are not accepted as company evidence.
- Queries are written in the target country's language.

## Entity resolution (`resolve.py`)

Real-world data is messy. Resolution is deterministic and covered by scenario tests:

- Registry and web hits for the same company merge on registry id, then domain, then a strict normalised-name match.
- **Franchisees in different cities stay separate**; groups and their branches are flagged rather than merged blindly.
- The same company proposed in two segments appears once, with both segments noted.

## Website verification (`verify.py`)

A candidate is kept only if its website:

1. resolves to a **public** address (private, loopback and link-local addresses are refused, and every redirect is re-checked),
2. loads within the size and time limits,
3. is **not parked** or a for-sale placeholder,
4. **names the company** on the page.

Each check is recorded in `candidate.verification` and shown in the app ("Found by: register, web · Website verified (loads and names the company)"). Failures go to *Dropped candidates and why* with the exact reason.

## Budget and failure behaviour

- Searches and page reads count against the run budget and the cache prevents paying twice for the same query.
- If every search provider fails, Scout still returns registry results, and says what failed.
- If the page budget runs out, remaining candidates are returned as partial results with a reason, never a crash.

## Tested edge cases

`tests/test_scenarios.py`, `tests/test_resolve_verify.py` and `tests/test_sources.py` cover, among others: registry and web duplicates, franchisees in different cities, groups and branches, closed companies, opted-out companies, registry-only companies, website lookup that ignores directories, parked domains, listicle pages, injected instructions in pages, a model citing URLs it never saw, garbage model output, every search provider failing, page budget running out, the founder's own site, the never-suggest list, wrong country, the same company in two segments, personal profile pages, internal URLs, and URLs without https.
