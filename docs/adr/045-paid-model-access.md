# ADR-045 · Authorize paid model access as a product requirement

2026-12-31 · Accepted on the owner's decision · Changes [ADR-006](006-local-security.md) for model access, leaves [ADR-042](042-agent-jobs.md) in place

2027-01-01 amendment. [ADR-060](060-outside-maps.md) lets a model see real maps and source code in Phase 8 jobs, after the software user approves the model, budget and exact files. The synthetic-input limit below still covers every other job.

2027-01-02 amendment. The owner chose Claude as the model for Phase 7 runs. The operator, who is the software user below, sets the USD cap for each map job. The operator still approves the exact Claude model and cap before each real run. Comparisons with other hosted models remain permitted under the same approval.

## Context

[ADR-006](006-local-security.md) keeps work local by default with no paid models, and requires explicit consent for external access and spend. The only exception was a person running the [Copper Vale comparison script](../ai-cartographer.md#repeat-copper-vale-with-codex-and-claude-code) with their own Codex and Claude subscriptions.

Chart Chandler needs at least one frontier model subscription as a product capability. The brief assistant and map critic in phase 7 may use a hosted model or a local harness such as Ollama, and comparing hosted models against each other is part of how the factory will be judged. The rules in [AGENTS.md](../../AGENTS.md) and two places in the [plan](../implementation-plan.md) still described paid services as prohibited, so an authorized capability had no decision behind it.

## Decision

The owner authorizes paid model access on 2026-12-31 as a product requirement, within these limits:

- At least one paid subscription to a frontier model may be used. More than one may be used when a run compares hosted models, including putting Claude against Codex.
- A local harness such as Ollama may be used instead of or beside a hosted model.
- ChartChandler proposes the model and budget for the run. The software user must explicitly approve both before the first real call, including local inference. A changed model or higher spending cap needs fresh approval. A configured provider, suggested value or agent decision never grants permission.
- Show the combined cap in USD per map job across all agents and retries. Offer Fibonacci presets such as 3, 5, 8, 13, 21, 34, 55, 89 and 144. Keep zero available for replay. The suggestions confer no spending authority and leave existing zero-cost workers unchanged.
- CI and automated tests use saved answers and make no model calls.
- Models may only process synthetic inputs. The [San Juan proof](044-san-juan-proof.md) remains isolated from model use. No client data, no online data sources, and never send data off-device automatically.

## What this does not change

- [ADR-006](006-local-security.md) keeps its default for everything except paid models: loopback binding, no hosted accounts, no external data access, no remote Git, and explicit consent for licence, deployment and publication.
- [ADR-042](042-agent-jobs.md) keeps the zero spending limit in `factory-0.3.1-agents`. Letting a job call a model at a cost is a separate decision.
- No recruitment, human response, publication of evidence, real dataset, deployment, package or map publication is authorized here.
- The comparison script keeps its status as a person-run example.

## Consequences

- Model identity and cost already have records. [ADR-036](036-advisory-provenance.md) binds advice to a frozen run, and [ADR-042](042-agent-jobs.md) records each turn with its model and cost. Authorized runs use those records rather than a new ledger.
- The user chooses the model and amount for a specific run. No provider or spending amount is approved by this record.
- ADR-045 does not amend [ADR-003](003-orchestration.md). The orchestration engine stays local and unpaid.
