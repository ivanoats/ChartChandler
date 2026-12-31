# ADR-046 · Let a sheet finding start a bounded repair

2026-12-31 · Proposed for Phase 7

## Decision

Extend [ADR-003](003-orchestration.md) with a versioned local policy, `factory-0.3.1-visual`. Change [ADR-011](011-bounded-repair.md) and [ADR-015](015-quality-authorities.md) only for that policy. A serious, localized label finding can start another attempt after the independent machine checks pass. The critic has no vote on acceptance. Keep [ADR-042](042-agent-jobs.md) jobs and validators intact.

1. The Studio brief endpoint and the CLI can draft requirements from synthetic text. The API can import the brief reader only. The user confirms the requirements, selects a print treatment and approves its exact MapSpec. Intake and design use local rules with replayable evidence. They hold no registry or approval authority.
2. The software user separately confirms a proposed model per role and **one combined USD ceiling per map job**, including retries. Under [ADR-045](045-paid-model-access.md), suggested amounts confer no authority. The proposal digest covers the draft approval, selected spec, optional rebuilt design offer, both model names, amount, unit and repair bounds. Positive proposals produce a planning receipt only. The unreleased v2 grant stores the confirmed budget digest alongside the zero cap. Store the reviewed design offer atomically with the grant. At enqueue, recovery and review, check the stored offer against its digest and the exact chosen MapSpec, then rebuild the approved terms. A future paying adapter needs a decision on cost enforcement and one-use authorization before dispatch.
3. The [visual grant](../../spec/agents/approval-v2.schema.json) allows zero-dollar replay only. The [attempt record](../../spec/agents/run-manifest-v2.schema.json) binds the run and QA, role identities, request, prompt, input, answer and image digests, cost, findings and choice. Verify each archived attempt on recovery. Reject stale or missing evidence. Keep one provider, model and revision per role across attempts. The record attributes answers without authenticating a provider.
4. Measured label failures go to placement repair first. Other failed checks veto the drawing. On an independently clean sheet, ask about one image with the task and known stop IDs, withholding design rationales. A serious label concern must name an actual stop on that sheet. The only moves are alternate positions and leaders. Each can be tried once under the shared stage and job limits. The approved range for all other values is zero.
5. Redraw and recheck every attempt. Prefer the earliest eligible candidate unless a different image reduces a reported concern with no new concern, increase in severity or loss of coverage. Keep all attempts. If none qualifies, there is no recommended candidate. A person always decides on the exact review packet. Keep the unblinded summary separate from first impressions and rubric scores.

## Consequences

The [rehearsal](../visual-jobs.md) exercises control flow and rendered artifacts. It cannot establish that a model detects a problem, makes better maps or saves time. A single finding per sheet may miss coexisting problems. A person must propose a new draft for changes to symbols, type, ink, linework, framing or data. San Juan and human-subject work remain outside this workflow.
