# ADR-047 · Record local inference separately from replay

2026-12-31 · Proposed for the first paired trials

## Decision

Use the permission boundary in [ADR-045](045-paid-model-access.md) for a local, operator-started experiment. Keep [ADR-046](046-visual-repair.md) unchanged. A zero-cost replay grant cannot start inference. The separate local trial command requires the user to confirm a specific proposal, with a reviewer identity and a digest. This is the same single-user trust model as draft approval. It cannot authenticate who typed a command.

The proposal fixes the public protocol, two exact synthetic print MapSpecs, the installed model and revision, roles, repeats, zero USD cap, allowed repairs and maximum number of inference calls per map job. Run one to three repeats. No remote providers, automatic downloads, billed jobs, client inputs, private study materials, public geography, publishing or map acceptance. Changing the proposal requires new consent. One explicit user confirmation covers the two drafts for every scheduled repeat, including controls, and the local arm’s visual replay grants. The registry records derive from that decision. They do not represent additional human reviews. The CLI refuses trial execution when CI or GITHUB_ACTIONS is set.

## What a trial records

- Declare both arms for every repeat before dispatch. Use a dedicated registry and a directory lock. Enqueue each job immediately before its turn so earlier runs do not consume its deadline. Write the slot and the prior registry IDs to disk first. After an interruption, resume only the matching draft, approval, grant and unstarted job. Reject ambiguous or inconsistent records.
- The live arm renders privately using the approved specification and visual grant. Run the same checks and questions as the worker. The model sees one small sheet image at a time, the reader task and label identities. It receives neither held-out answers nor an evaluator's stream-interference measurements.
- Pin the local manifest. Some installations wrap the registry manifest. Verify the nested bytes and identical configuration and ordered layers, and require the running tag to match the nested digest. Keep both digests. This checks manifest contents and layer references. It trusts the local model store and runtime to serve the referenced weights and does not rehash the weight files. Never pull a model. The existing Ollama transport uses numeric loopback only.
- Reserve an inference in a new file before sending it. Save the full-resolution image digest, reduced preview digest, wire prompt and schema, response and adapter identity. The adapter encodes a concern as a severity and feature pair. Decode it and enforce the original schema before acting. Publish the reservation and response atomically as separate records. A restart can recover an intact reply matching the reservation even if the process stopped before saving the decoded answer. Retain failed attempts. Do not repeat an unanswered reservation or resample an invalid result.
- Hand saved answers to the replay-only factory. It checks cancellation before both critique and repair, rebuilds the maps and stops for independent human review. No model can override an independent veto. A separate scorer reopens every job, including missing, failed or abstaining slots. Report elapsed operator time separately from any human judgment.

## Limits

This is a comparison of local review and repair against rules. Intake and design stay deterministic. A live job includes capture and replay, so elapsed time includes two render passes. One finding per sheet cannot identify every problem. Geometry probes approximate lost detail. The scorer can check the provenance and artifacts it receives, but cannot independently authenticate inference or measure human preference. Keep live evidence local. CI uses doubles only.
