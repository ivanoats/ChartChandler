# ADR-036 · Bind advisory provenance to a frozen run

2026-12-31 · Accepted for offline advisory provenance · Extends [ADR-013](013-intent-contracts.md), [ADR-015](015-quality-authorities.md) and [ADR-016](016-research-provenance.md)

## Decision

Keep the [v0.3 run](../../spec/v0.3/run-manifest.schema.json) intact, with a required null model and zero cost. Changing that schema in place would change its published digest and allow old consumers to encounter advice where they expect none.

Add a separate [v0.4 run manifest](../../spec/v0.4/run-manifest.schema.json) in the Apache-2.0 core. This version applies only to this record. The worker, QGIS adapter, journal and evaluation protocols stay unchanged. Store each companion separately from the sealed evidence. A deterministic companion still requires `model: null`. A populated companion describes one piece of advice.

For private storage, use a separate root and the key `advisory/v0.4/<base_run_sha256>/<companion_sha256>.json`. Compute the last component from the full validated companion with `cc-python-json-v1`. Distinct answers for the same run get distinct keys. Never overwrite existing evidence or use inherited `id` or `run_id` as a storage key. Both identify the source run. These helpers perform no file writes.

## What the digests cover

All pins use lowercase hexadecimal SHA-256. The [offline helpers](../../services/factory/chart_chandler/provenance.py) use two distinct inputs.

- `base_run_sha256` covers the entire original v0.3 object using [cc-python-json-v1](../contracts-v0.3.md#hash-protocol), including the null model. Supply the original from independently verified evidence. Only the version, model and new base pin may differ. Even a different numeric representation of cost fails the canonical comparison.
- The four model pins each cover a separate, nonempty byte string. Preserve every byte including encoding, whitespace and line endings. Never trim, normalize, reserialize or concatenate the inputs before hashing. For structured material, retain the exact serialization used.

| Required model field | Meaning |
|---|---|
| `id` | ASCII namespace/name, up to 128 characters. Each part starts with a letter or digit and may also contain dots, underscores and hyphens. |
| `revision_sha256` | Exact immutable model artifact bytes. A mutable alias cannot establish a revision. |
| `prompt_sha256` | Full resolved prompt or configuration bytes, including instructions and settings that affect the answer. |
| `input_sha256` | Exact input payload supplied for advice. |
| `output_sha256` | Exact returned answer, before parsing or display. |
| `advisory_only` | Literal boolean true. Unknown fields, including verdicts and permissions, are rejected. |

The field names distinguish the four roles. Identical bytes may legitimately produce identical pins, for example when the answer echoes the input. Python computes structured digests. Ajv checks shape only. The model ID is a caller-supplied label with no independent authentication.

Keep source material private. Digests allow a holder to detect a mismatch. They cannot authenticate a provider or prove a call took place. If an immutable artifact is unavailable, this record cannot verify its provenance.

## Authority and verification

1. Replay the original bundle with the existing S9 checks and trusted evidence pins. Keep it as the only run used for QA and review.
2. Use `record_run(base)` for the null example or pass the result of `advisory_model` as `model`. The helper makes a detached copy.
3. `validate_run(record, base=base)` checks shape and binding. Use `verify_advice` with independently supplied identity and all four byte strings to check actual material. A null companion cannot pass that check. Neither helper approves a candidate, changes a stage, repairs a map or records a human decision.

A6, the runner, S9 and the QGIS adapter must never read a companion as an input or import the helper. The inherited status and cost describe only the frozen run. A companion marked `reviewed` gives no indication that anyone reviewed the advice. E4 uses synthetic bytes and authorizes no model calls, spend or new study conditions. Any future live use requires a separate decision on model access, data handling and cost accounting.

## Reproduction

Use the [workspace setup](../../README.md#set-up-the-workspace). The shared [frozen](../../tests/fixtures/provenance/base.json), [deterministic](../../tests/fixtures/provenance/null.json), [advisory](../../tests/fixtures/provenance/valid.json) and [malformed](../../tests/fixtures/provenance/malformed.json) examples test the wire format. The [byte fixtures](../../tests/test_provenance.py) reproduce the advice. [Independent tests](../../tests/acceptance/test_advisory_provenance.py) replay full throwaway print and web bundles and try to substitute each companion.

```sh
node scripts/s9-types.mjs
python -m unittest tests.test_provenance tests.acceptance.test_advisory_provenance tests.test_s9_contracts tests.acceptance.test_s9
```
