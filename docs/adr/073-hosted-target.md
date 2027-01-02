# ADR-073 · Make hosting a product target

2027-01-02 · Accepted on the owner's decision · Sets the direction for [Phase 9](../implementation-plan.md#phase-9--offer-a-hosted-version) · Amends [ADR-006](006-local-security.md) and the hosting limit in [ADR-060](060-outside-maps.md) for hosted mode only

## Context

ADR-006 keeps the factory on one computer with no hosted accounts. Later rules repeated that limit, and the plan treated a hosted service as out of scope. On 2027-01-02 the owner asked for a version that can be both hosted and local, then said hosting is definitely a target now.

## Decision

- ChartChandler has two modes from one codebase. **Local** stays the default and needs no ChartChandler account. It is meant to use paid AI models by default because they give better results, and a user can choose local Ollama models instead. [ADR-045](045-paid-model-access.md) sets the model and budget approvals. **Hosted** runs on a server and may have accounts, private storage and isolated jobs.
- Hosted mode gets its own entry point. The local API and Studio keep refusing every address but the local computer, so no setting can put them on a network by accident.
- Hosted mode starts with [map review](../map-review.md) for invited people. The steps and their order are in Phase 9.
- Paid hosting is allowed once the owner approves the provider, the region and a monthly cap. An agent or a default cannot approve them.

## What still needs the owner

- A go-ahead before each Phase 9 step is built.
- The open choices in [step 9.0](../implementation-plan.md#90-finish-the-boundary): who is invited, the provider and cap, how long files and backups last, and the terms and privacy notice.
- A separate approval for the first deployment, and before any real person's map is uploaded.

## What this does not change

- Development, CI and automated tests use synthetic maps. Customer uploads never enter Git, issues, CI logs, examples or training data.
- The first hosted feature, map review, calls no AI model. Adding models to hosted jobs needs its own decision.
- Only a person approves a map. Publishing packages or maps stays a separate decision.

## Consequences

Local trust does not carry over to a server. Hosted mode needs sign-in, a check on every request that the file belongs to the person asking, a locked-down container for each upload, limits on size, time and cost, and a written threat list before any hosted code.
