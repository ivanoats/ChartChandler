# Independent agent work orders
Read PRODUCT.md, docs/architecture.md, docs/ADL.md, docs/spikes.md, docs/quality.md and spec/mapspec.schema.json. No remote repositories, client data, paid APIs, external publishing or destructive changes. Work in separately scoped local copies/worktrees only after local repo setup is authorized; otherwise exchange patches. A0 freezes boundary contracts before integration. Do not overwrite files outside owned paths without integration lead approval. A6 owns independent acceptance checks and producers cannot edit oracle expectations.

| Agent | Owns paths and deliverables | Dependencies | Acceptance and handoff |
|---|---|---|---|
| A0 Foundation | spec/, root manifests, services/factory/chart_chandler/api.py, docs/ADL.md; dependency locks, schema/approval contracts, CLI entry point | existing baseline | S1/S2; contract corpus, typed API and version manifest |
| A1 Intake | services/factory/chart_chandler/intake/, tests/intake/; structured interview, medium decision, draft revisions | A0 contracts (can mock) | S8 script cases, ambiguous cases blocked, no automatic approval |
| A2 Data | services/factory/chart_chandler/data/, tests/data/; sources, license/provenance, CRS, geometry and cache | A0 source manifest | S7 and frozen dataset, unknown rights/traversal denied |
| A3 Cartography | services/factory/chart_chandler/design/, tests/design/; style profiles, hierarchy, layer omission, generalization and layout intents | A0 + A2 metadata interface | S8 design plans, required semantics preserved, documented choices |
| A4 Print/GIS | services/factory/chart_chandler/renderers/print/, tests/renderers/print/; isolated PyQGIS runner | A0/A2/A3 interfaces | S4 PDF/PNG/QGZ/GPKG and actual metrics |
| A5 Web/studio | apps/studio/, apps/map-export/, tests/renderers/web/; preview, static web bundle, accessibility | A0/A2/A3 interfaces | S1/S5 build, browser, offline and parity evidence |
| A6 Independent evaluator | tests/acceptance/, fixtures/oracles/, services/factory/chart_chandler/evaluate/; QAReport and human-review protocol | A0 contracts only; can build before renderers | S2/S6 adversarial rejection, separate evidence, no producer oracle edits |
| A7 Orchestration | services/factory/chart_chandler/runner/, tests/runner/, docs/orchestration-results.md; job lifecycle and worker bridge | A0 and A6 report contracts | S3/S7 interruption/restart, classification, limits, cancellation, no QA bypass |
| A8 Research | docs/research-*, docs/adr/ proposed amendments; benchmark selection | none | primary docs, versions, limitations; no external resources without approval |

## Integration sequence
A0 starts from code in this package. A1/A2/A3/A6/A8 prepare independent tests and interface proposals concurrently. A7 develops state machine against fake stage adapters. A4/A5 use agreed input and output artifacts, not shared mutable code. A0 integrates reviewed patches in dependency order. A6 alone owns oracle changes; integration lead refuses any changes that weaken tests to pass a renderer. Compare both output media against shared independent input semantics. Only after synthetic acceptance choose unrelated generic public data with approved license. No client dependencies.

## Local Git milestones

Commit completed, verified milestones locally. The integration lead reviews the staged changes and records the checks run. Use a local feature branch for new work. Keep generated proofs, job ledgers, credentials, caches and unrelated edits out of commits. Do not create a GitHub repository, add a remote, push or publish.

## Handoff template
Agent ID, base revision (or file hash if no git), changed paths, decision/ADR references, interface version, commands run, observed test results, artifact hashes, unresolved assumptions/failures, dependency readiness, explicit next owner. Never invent test results. Report blocked rather than silently substitute. ADRs in docs/adr/, update docs/ADL.md for a reviewed decision.
