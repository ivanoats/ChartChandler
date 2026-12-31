# Contract implementation work order (S9)
The following work order comes from the staged package. Local schemas live under `spec/v0.3/`. See the [assessment](handoff-v0.3.md) and [progress report](progress.md) for implementation status. MapSpec v0.1 remains byte-identical. Do not enable execution merely because these contract descriptions exist.

## Common envelope and lifecycle
Each new artifact has schema version, server-generated ID or safe local identifier, created_at, upstream versioned artifact IDs/digests, and type. Reject unknown fields by default; reject duplicate IDs, dangling references, unsupported version, nonfinite/out-of-domain numbers, ambiguous units, unapproved paths and symlink escapes. Use SHA-256 of immutable stored bytes with a documented canonicalization version for structured JSON; server is authoritative. Validate content *and* reference linkage, media, scale, CRS, licenses and capability constraints. The approval record binds an immutable MapSpec and authorized source policy/snapshots, scope, budget, owner identity and time. Intent ledger references that approval; amendments to material intent require a new approved scope, not silently updating hashes. Select candidate in a recorded decision. Review binds exact candidate manifest, QAReport digest, reviewer identity/time and scope. Never infer approval from JSON status or allow a model to sign off.

## Artifact schema inventory
| File to implement | Key fields / linkage | Owner |
|---|---|---|
| mapspec.schema.json (existing) | v0.1 frozen; one medium, sibling specs share approved input and style | A0 |
| mapplan.schema.json | approved_spec_hash, medium, task clauses, stage plan, assumptions, limits, capabilities; link approvals | A0/A1 |
| intent-ledger.schema.json | approved_spec_hash; brief_clauses (id, audience_task, priority, evidence, uncertainty); decisions (id, clause_ids, subject_ref, choices, selected, reason, sources, author_role, exception, requires_reapproval) | A0/A1 |
| source-manifest.schema.json | approved source IDs, rights + permitted use, snapshot/version/hash, CRS/units/extent, required features and uncertainty, transformations, lineage | A0/A2 |
| style-profile.schema.json | profile ID/version, permitted scales/media/genre, semantic roles, palette/ordered encoding, typography/units, symbol definitions, layer priority/visibility, label rules, generalization limits, layout primitives, allowed deviations, licenses and reference hashes | A0/A3 |
| design-plan.schema.json | approved inputs + source/intent/profile hashes, decisions, layer data-to-style mappings, scale, extent, layout, omission/generalization rationale, legend/accessibility, adapter capabilities; no executable code | A0/A3 |
| candidate-manifest.schema.json | run/attempt ID, spec/source/plan/registry/intent hashes, exploration/render seeds, pinned adapter/tool/font versions, paths and artifact digests, status not authority | A0/A4/A5/A7 |
| run-manifest.schema.json | approved spec, attempts, stage hashes, idempotency keys, tool/model versions, costs, start/end, QA and review IDs, status derived from SQLite journal | A0/A7 |
| qa-report.schema.json | exact candidate + approved input hashes, evaluator version, checks, critiques, evidence and human-review refs | A0/A6 |
| review-decision.schema.json | exact candidate and independent QAReport hash, authenticated/local accountable reviewer identity, scope, decision, reasons, unresolved advisory issues, timestamp; no blocking override | A0/A6/A7 |
| reference-catalog.schema.json | local asset hash, creator, origin, license/permitted use, genre/scale, region/element, positive/negative annotated examples, principle, exceptions, reviewer/version | A0/A3/A8 |

QA checks include id, dimension (geographic_integrity, cartographic_craft, aesthetic_quality, communication_effectiveness, or cross_cutting operational/rights), severity (blocking/advisory), expected/observed/tolerance, evidence_ref, verdict (pass/fail/unverified/not_applicable), applicability_reason. Required absent, unverified, or failing checks prevent acceptance; not_applicable requires documented reason validated against required-check set. Findings include finding_id, element/region, detection, evidence, hypothesis of cause, confidence or abstention, proposed repair, uncertainty, and reviewer/tool/model version. Shape and confidence are not proof. Record QA independently then ReviewDecision; if the QA schema includes human_review_refs, use refs to pre-existing consultation evidence, not a cyclic final reviewer hash. Final run ledger links both QAReport and ReviewDecision. Repair generates a new candidate and invalidates prior review; A6 revalidates required observations and affected checks; no stale approval.

## State and authorization test matrix
- Valid baseline old examples still validate; same corpus in Python and Ajv; generated TS types do not weaken runtime checks.
- Refuse missing/duplicate/dangling clause, wrong dimension, unsupported capability, hidden required layer, stale spec/source/profile/plan/QA hash, invalid enum/units, NaN/Infinity, arbitrary code, unapproved source, unsafe path, unbound reviewer.
- A producer cannot alter oracle expectation, bypass EVALUATING, edit accepted bytes, mark unverified as pass, waive a blocking check, bypass approval, repeat cost-bearing calls or publish.
- Allow explicit advisory exception only with authorized reviewer decision consistent with approved scope. Unknown rights or critical geography remain blocked.

S9 produces actual schema files, typed interface, positive and negative fixtures, semantic/approval validators, test commands and observed parity. Keep drafts off execution path until S3/S6/S7/S9/S14 pass for applicable stages. Contract changes after freeze require explicit versioning and review.

## Local S9 interface freeze

The ten [Draft 2020-12 schemas](../spec/v0.3/versions.json) are the authority for the isolated v0.3 contract spike. Each record has a fixed type and version, local ID, UTC creation time at second precision, an approved MapSpec digest and exact upstream references. The [generated declarations](../spec/v0.3/contracts.d.ts) assist TypeScript consumers. Python alone determines valid semantic links. The parity corpus checks structural validation, including nested unknown fields, separately from execution policy.

The [validator](../services/factory/chart_chandler/s9.py) is read-only. It accepts a single Meridian Reach attempt per record, print or web. It requires the existing separate approval from the local registry. The caller supplies trusted directories and independently obtained digests for registry, candidate, evaluator, human decision and run, plus expected review scope. Never calculate those pins from a submitted package. Validation of an explicit rejection or repair request succeeds when the records agree. There is no acceptance return value or state transition. The [opt-in Meridian Reach worker](worker-v0.3.md) checkpoints the first eight records in SQLite through QA. The final review decision and run manifest remain outside this worker.

1. Resolve the immutable approval, draft, rights and source bytes. Match the audience task, stage plan, limits, ledger decisions and material assumptions to the approved scope. Reject exceptions in this spike.
2. Resolve the catalog assets, semantic profile, source features, visible route, typed line symbol, nominal encoding and approved medium. Print uses the fixed 1:12,500 layout. A web design scale is a reference scale for the profile. It does not assert a fixed on-screen scale.
3. Check the selected plan and linked inputs, required output paths, exact file set, regular files and byte digests. A path cannot escape a trusted root through a symlink. Test payloads exercise binding only. Independent render inspection remains necessary.
4. [A6](../services/factory/chart_chandler/evaluate/s9.py) requires all declared checks and rejects stale or downgraded evidence. Every check must pass for an approving decision. The current profile permits no N/A waiver. Critiques are advisory. The QA human review list is reserved and empty so it cannot point forward to a decision. The evaluator needs prior evidence for VIS-01. A final decision binds both QA and candidate.
5. Confirm the run identifies that same attempt and orders stages within budget. A repair requires a fresh candidate and fresh evidence. Multi-attempt recovery and reviewer authentication belong to the worker integration. This validator does not authenticate a person from a role string.

### Hash protocol

The version manifest names `cc-python-json-v1`. Use [canonical](../services/factory/chart_chandler/contracts.py) on the authoritative Python value. Sort object keys, use compact comma and colon separators, preserve Unicode without normalization, reject nonfinite numbers and encode as UTF-8. Hash exactly these bytes with SHA-256. A file writer's trailing newline is outside this structured digest. Numbers use the pinned Python serializer, so preserve the stored representation. For binary files and versioned schema files hash the exact bytes, including any terminal newline. The browser consumes hashes and has no authority to recreate them.

### Advisory provenance under review

[ADR-036](adr/036-advisory-provenance.md) describes a separately versioned E4 companion. The frozen validator continues to require a null model. Only the offline provenance helpers read the companion. Keep it outside the S9 inventory.

### Verify without changing the contracts

Use the [locked workspace](../README.md#set-up-the-workspace) and its activated Python environment.

```sh
node scripts/s9-types.mjs
pnpm exec tsc --noEmit --strict --module nodenext --target es2022 spec/v0.3/contracts.d.ts spec/mapspec.d.ts
python -m unittest tests.test_foundation tests.test_s9_contracts tests.acceptance.test_s9 -v
```

The [fixtures](../tests/test_s9_contracts.py) use isolated test decisions and non-deliverable payloads. A6 maintains the [independent adversarial cases](../tests/acceptance/test_s9.py). Change a frozen contract through a reviewed version increase. The generator's `--write` flag creates declarations and the version inventory during development.
