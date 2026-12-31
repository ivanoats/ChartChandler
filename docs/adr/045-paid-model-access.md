# ADR-045 · Authorize paid model access as a product requirement

2026-12-31 · Accepted on the owner's decision · Changes [ADR-006](006-local-security.md) for model access, leaves [ADR-042](042-agent-jobs.md) in place

## Context

[ADR-006](006-local-security.md) keeps work local by default with no paid models, and requires explicit consent for external access and spend. The only exception was a person running the [Copper Vale comparison script](../ai-cartographer.md#repeat-copper-vale-with-codex-and-claude-code) with their own Codex and Claude subscriptions.

Chart Chandler needs at least one frontier model subscription as a product capability. The brief assistant and map critic in phase 7 may use a hosted model or a local harness such as Ollama, and comparing hosted models against each other is part of how the factory will be judged. The rules in [AGENTS.md](../../AGENTS.md) and two places in the [plan](../implementation-plan.md) still described paid services as prohibited, so an authorized capability had no decision behind it.

## Decision

The owner authorizes paid model access on 2026-12-31 as a product requirement, within these limits:

- At least one paid subscription to a frontier model may be used. More than one may be used when a run compares hosted models, including putting Claude against Codex.
- A local harness such as Ollama may be used instead of or beside a hosted model.
- Every real call needs an approved model and an approved budget first. Which model phase 7 uses, local or hosted, and any spending limit stay open owner decisions. This record authorizes the capability, not a vendor or an amount.
- CI and automated tests use saved answers and make no model calls.
- Models may only process synthetic inputs. The [San Juan proof](044-san-juan-proof.md) remains isolated from model use. No client data, no online data sources, and never send data off-device automatically.

## What this does not change

- [ADR-006](006-local-security.md) keeps its default for everything except paid models: loopback binding, no hosted accounts, no external data access, no remote Git, and explicit consent for licence, deployment and publication.
- [ADR-042](042-agent-jobs.md) keeps the zero spending limit in `factory-0.3.1-agents`. Letting a job call a model at a cost is a separate decision.
- No recruitment, human response, publication of evidence, real dataset, deployment, package or map publication is authorized here.
- The comparison script keeps its status as a person-run example.

## Consequences

- Model identity and cost already have records. [ADR-036](036-advisory-provenance.md) binds advice to a frozen run, and [ADR-042](042-agent-jobs.md) records each turn with its model and cost. Authorized runs use those records rather than a new ledger.
- The phase 7 entry condition stands unchanged: an approved model and budget before the first real call. This record names the capability that condition guards, not the values it needs.
- [ADR-003](003-orchestration.md) still says "No paid or hosted service". Read as written, that is about the orchestration engine rather than model access. A broader reading would need its own record.
