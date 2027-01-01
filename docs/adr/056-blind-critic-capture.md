# ADR-056 · Capture one isolated local judgment per map

2026-12-31 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

[ADR-055](055-critic-holdout.md) pairs maps with and without visible obstructions. Its offline scorer can grade a list of submitted judgments but cannot establish what a particular reviewer saw. A useful trial needs an exact assignment, a fixed model, one attempt per sheet and no feedback between turns.

## Decision

Add a separate operator command for a local visual critic under [ADR-045](045-paid-model-access.md). Reuse [ADR-047](047-local-agent-trials.md) for manifest checks, loopback transport and reservations. The [operator guide](../critic-holdout.md#capture-a-local-critic) describes the commands. This changes no ordinary job, approval schema or map.

- Rebuild the pinned synthetic set before proposing, running or scoring. A separate proposal per model identifies the saved questions and images, wire format, adapter, installed and runtime revisions, trial directory, unique trial ID, one call per map and a zero USD cap. A human must explicitly approve the exact proposal. The assignment pin already binds the scorer. The proposal also binds the capture script, validation and recovery modules and JSON Schema library version. Require the same code at first use, on resume and during offline replay.
- The trusted operator process rebuilds both lists, retains the images and requests in memory and closes the temporary rebuild before inference. Each inference uses a new stateless client with one PNG, the task, all stop names and centers and the response format. No file access, list name, packet ID, other map, prior answer, private key or scores reach the critic.
- Reserve before dispatch. A missing response consumes its place. Recheck the proposal, consent and installed model before a new call. Store returned model text and its completion flag before parsing, along with model identity and elapsed seconds. Malformed or truncated text counts as an invalid judgment. A concern naming a second known stop in its prose is invalid even when that name is a landmark. Clear and abstaining answers require null targets. Their prose never selects a target, so we do not apply the second-name rule to them. Incomplete coverage, invalid judgments and abstentions count against the screen.
- Hold feedback until both lists have been attempted. Recheck the records and reuse the independent scorer without contacting the model. Preserve the raw observations for review. They cannot trigger repairs, vetoes or approval.

## Limits

The local trust model assumes a cooperating operator, intact records and a local Ollama installation serving its advertised weights. The operator must obtain approval separately. Anyone with shell access can type a name and a digest. A terminal prompt would not establish the approver’s identity. The command cannot authenticate human consent, prevent an operator from deleting a trial, or isolate a reviewer with independent access to the filesystem. A stateless turn removes chat history. It does not guarantee independent errors from the same model. The manifest and returned request metadata cannot establish which weights actually ran. A second check after reservation may fail before dispatch. Failed or interrupted requests may have no measured response time. The screen covers three obstructions in one fictional map family.
