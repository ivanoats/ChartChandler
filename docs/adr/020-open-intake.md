# ADR-020 · Plan from requirements before registering a draft

2026-12-30 · Adopted for local planning · [Workflow and evidence](../intake.md)

The six tasks in [ADR-019](019-atlas-profile.md) pin the expected purpose, layout and scale. Those controls let the worker detect drift during production. Using them to decide what fits a new task would limit the answer to previously approved combinations.

## Decision

Give the CLI and Studio one stateless Python planner. Keep the [requirements](../../spec/intake/requirements.schema.json) and [proposal-1](../../spec/intake/proposal.schema.json) contracts outside MapSpec and the frozen worker records. Record the original answers and their canonical hash. Translate explicit reader needs into treatment, typography, hierarchy and delivery. Preserve free text for human interpretation. Do not guess needs from reader identity.

Use the atlas frame calculation to enumerate every feasible scale and family. Apply all hard constraints before ranking. Missing or ambiguous answers require clarification. Conflicting geometric constraints produce suggested revisions. Only the requester can change a constraint. A bounding box allows a coverage estimate before data acquisition. It creates no feature, license or attribution claims.

Studio sends JSON through a same-origin loopback route to one fixed calculation endpoint. The route checks origin, size, media type and response schema. Direct browser writes to Python remain disabled. The endpoint performs no draft, job or approval writes. Only explicit file exports persist results.

## Consequences

The proposal may include a paired medium, a type target, a projection or a scale beyond a current adapter. It has no executable identity. Approval still requires supported, separately reviewed MapSpecs, verified source rights and the worker's independent checks. The existing broad medium interview, six controlled atlas trials and their acceptance oracles retain their original roles. Moving arbitrary proposals into production will require a separate source and capability review.
