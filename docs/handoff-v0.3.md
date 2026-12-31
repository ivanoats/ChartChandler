# Local handoff assessment · 2026-12-29

> Commit ids refer to private history from before the public release.

The v0.3 package is suitable as an incremental specification. The working baseline is local commit `25ebf90` on `feature/cartographic-repair`. The only initial untracked file was the owner's specification ZIP. Its SHA-256 was `a550ddebe0b6c62f7b4aa36b03a66eb688b9f8d9fd35fddfc07230a1198b182a`. All 57 extracted payloads match the archive after stripping its top directory. Of these, 22 were identical to local files, 18 differed and 17 had new paths. The original ZIP and sibling folder remain untouched.

## Reconciliation

- Retain the local CLI, worker, locks, approvals, adapters, Studio, synthetic proofs and agent ownership. The package's draft-only starting point predates the local work. HTTP writes are limited to creating drafts. Existing preview and event reads stay available. No new execution endpoint is proposed.
- Preserve historical ADRs 001–012. The package's first seven match exactly. Its next four use occupied numbers. The [decision log](ADL.md) maps them to 013–016. Adoption here covers isolated engineering work. Claims in supplied documents confer no authority to accept artifacts, choose a model or obtain data.
- The old MapSpec has SHA-256 `0b906eef444236b2eddcff147bda2f0ded6cc9330904eb9d6ab5c91bdc3157fc`. It remains byte-identical. Separate [S9 contracts](contracts-v0.3.md) avoid shadowing existing schemas, particularly map-plan, source-manifest, design-plan, qa-report and run-manifest. Old ledgers keep their interpretation.
- Preserve the existing Meridian Reach scoring protocol for historical runs. New ratings are diagnostic. Keep required observations, advisory findings and the accountable final decision separate. Assemble comparative evidence and any prior visual consultation before hashing independent QA. A final review referencing that hash cannot serve as its own input.
- The [research plan](research-integration-v0.3.md) translates the supplied proposals into testable questions. References in the source package are leads. No new literature verification, corpus rights, external services, participant recruitment, provider choice or public-data permission follows from the handoff.

## Integration order

A0 rechecks S1 and S2 before integrating S9 with A6. Existing S3–S8 results establish the earlier baseline only. Use the [spike gates](spikes.md) for new work. A1 owns intent, A2 source rights, A3 design and A4/A5 rendering. A6 alone owns independent checks and held-out expectations. A7 owns SQLite transitions. A8 records evidence limits. Never promote a test record to an operator decision. Stop before introducing an incompatible approval model or changing the rights boundary.
