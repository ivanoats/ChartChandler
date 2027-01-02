# Working in this repository

Read [PRODUCT.md](PRODUCT.md), the [architecture](docs/architecture.md), the [current status](docs/status.md), the [decision log](docs/ADL.md) and the [quality rules](docs/quality.md) before changing code.

## Rules

- Work on a feature branch and open a pull request. The maintainer reviews and merges it. Never push to `main`, rewrite its history or merge your own change.
- Use synthetic data except for the two pinned [San Juan proof drafts](docs/adr/044-san-juan-proof.md). Do not add client data, online data sources or paid data feeds. Do not publish a package or map.
- [ADR-045](docs/adr/045-paid-model-access.md) permits a frontier model subscription, optional local harnesses such as Ollama and comparisons between hosted models. Use only synthetic inputs for agents. The software user must explicitly approve the proposed model and budget for the run before any real call. Neither a default nor an agent can approve it. Never send data off-device automatically or call a model in CI or automated tests. The [Copper Vale comparison script](docs/ai-cartographer.md#repeat-copper-vale-with-codex-and-claude-code) remains a person-run example.
- [ADR-060](docs/adr/060-outside-maps.md) makes one exception for Phase 8 jobs. They may read real maps and repositories the software user names, show approved files to an approved model, and push to GitHub after the software user confirms the exact change. Keep input copies and full reports out of Git and CI. Only the confirmed patch, text and images may be published.
- [ADR-073](docs/adr/073-hosted-target.md) makes a hosted version a target beside the local one. The owner approves each Phase 9 step before it is built, and the provider, monthly cap and deployment before anything goes live or costs money. Keep the local API and Studio on loopback. Never put customer uploads in Git, tests, issues or logs.
- Pushing to `main` publishes the public website through Netlify. Treat changes under `apps/site/` as public.
- Never supply a human approval, visual judgment or review decision from code or an agent. Only record a decision explicitly provided by a person for that exact candidate. Test approvals stay in throwaway registries.
- Keep generated proofs, job ledgers, credentials, caches and the private S13 material out of commits, issues and CI logs.
- A6 alone changes expected results in `tests/acceptance/` and `fixtures/oracles/`. Never weaken a check so that a renderer passes.
- The schemas in `spec/` are frozen. Changing one needs a decision record.
- Do not add font, data or artwork files without redistribution rights. Record their source and license.

Run the [local checks](CONTRIBUTING.md) before opening a pull request, and say which ones you skipped.

## Cartographic work

Use the [local skill catalog](docs/cartographic-skills.md) for relevant map tasks. Select design, typography, terrain or color as needed. Give an independent critic only the task, audience, viewing conditions and neutral proof for the first pass. Keep preferences separate from critique and approval. These guides grant no authority to start a model trial or change an approved design.

## Owned paths

One agent may take several roles, except that A6 stays independent of the code it judges. Agree with A0 before editing outside your paths.

| Role | Owns | Evidence to hand over |
|---|---|---|
| A0 Foundation | `spec/`, root manifests and locks, `scripts/`, `.github/`, `docs/ADL.md`, `.agents/skills/catalog.json`, and the `chart_chandler` API, CLI, skills, contracts, approval, store and workflow modules | Schema parity, types and distribution checks |
| A1 Intake | `chart_chandler/intake/`, `tests/intake/` | Script cases, with ambiguous briefs blocked and nothing approved automatically |
| A2 Data | `chart_chandler/data/`, source files in `fixtures/` | License, hash, CRS and geometry checks. Unknown rights and path escapes refused |
| A3 Cartography | `chart_chandler/design/`, `tests/design/`, design, typography, terrain and color guides in `.agents/skills/` | Design plans that keep the required features and explain choices |
| A4 Print and GIS | `chart_chandler/renderers/`, `assets/fonts/`, `adapters/qgis/`, `tests/renderers/` except `web/` | PDF, PNG, QGZ and GeoPackage with measured dimensions |
| A5 Web | `apps/`, `tests/renderers/web/` | Build, browser, offline and accessibility checks |
| A6 Independent evaluator | `chart_chandler/evaluate/`, `tests/acceptance/`, `fixtures/oracles/`, critique and preference guides in `.agents/skills/` | Rejection of seeded faults, separate from renderer evidence |
| A7 Orchestration | `chart_chandler/runner/`, `chart_chandler/agents/`, `chart_chandler/agent_records.py`, `tests/runner/` | Interruption, retry, limit and cancellation tests |
| A8 Research | `docs/research-*`, proposed decision records | Primary sources, versions and limits |

`chart_chandler/` is short for `services/factory/chart_chandler/`. Native QGIS drawing lives only in `adapters/qgis/`, under its own GPL license. The factory must never import it.

## Handoff

State the base commit, changed paths, decision records, commands run with their results, skipped checks, open problems and the next owner. Never invent a test result. Report a blocked step instead of substituting another. Record a reviewed decision in `docs/adr/` and list it in `docs/ADL.md`.
