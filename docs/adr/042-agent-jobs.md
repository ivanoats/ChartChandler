# ADR-042 · Record agent decisions as stages of a job

2026-12-31 · Extends [ADR-003](003-orchestration.md) and [ADR-041](041-saved-answers.md), changes [ADR-011](011-bounded-repair.md) for one new kind of job

Agents could review a map and choose a label repair, but only in a detached proof. A normal job used a fixed policy and had no place to record what an agent said, which model said it or who allowed it.

Add a third kind of planned job, `factory-0.3.1-agents`. It has two more stages in each attempt, after the evidence stage:

1. **critique**. The review agent looks at each sheet on its own, as in the proof. The stage is empty if a check failed that no label change can fix.
2. **choice**. If names overlap and an attempt remains, the repair agent picks alternate positions, leader lines or nothing. Otherwise the stage records why no choice was needed.

The worker treats both like any other stage: checkpointed, bound to the inputs, retried within the same limits and checked again on resume. It calls them through callbacks and never imports the agents. The next render follows the recorded choice, so a resumed job makes no new decision.

## What changes in earlier decisions

ADR-011 tried alternate positions, then leader lines. In this kind of job the agent picks the order and may stop. Everything else in ADR-011 stands: only a measured label fault opens a repair, each placement runs once, the limits are the same and every check runs again on the new map.

[ADR-015](015-quality-authorities.md) stands. The critique can inform a repair but cannot start one, pass a check, accept a map or approve it. The job stops for a person, as before. Letting a finding start a repair needs evidence that findings are reliable, which is step 7.4 of the [plan](../implementation-plan.md).

## Permission and records

- `spec/agents/approval.schema.json` wraps an ordinary approval. It names the model for each agent, the moves the repair agent may choose and a spending limit. The limit must be zero. It is stored under its own contract, so an ordinary job refuses it and this job refuses an ordinary approval. If the ordinary approval stops being valid, so does this one.
- `spec/agents/run-manifest.schema.json` adds a record for each attempt. It lists every turn with its model, revision, prompt digest, input digest, image digest, answer digest and cost, then the findings, the outcome and the decision. It binds the approval, the drawn files and the independent report. The worker and the review reader rebuild this record from the saved advice and refuse a difference.

The existing schemas, approvals, job versions and stage keys are unchanged.

## Where answers come from

Each answer is saved in the job folder before a stage uses it, so a crash does not ask again. The only adapter that the command line offers for a job is a replay of answers saved by an earlier `ai-proof` of the same approval. The questions match because both use the same sheets and scope. A missing answer blocks the job. An adapter must declare a cost of zero or the job refuses it, which the local Ollama adapter does not do. No job can call a model today. Allowing one is a separate decision for the owner.

## Limits

- Synthetic print maps from the planner only. Web maps and the stream and inset experiments are refused.
- The digests show that a record matches its advice. They do not prove which model wrote a reply.
- As in ADR-041, a crash between a reply and its save asks that one question again.
- The review packet does not show the agent's findings yet. A reviewer can read them in the job's critique and choice outputs.
