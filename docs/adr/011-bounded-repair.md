# ADR-011 · Bounded cartographic repair

2026-12-28 · Local synthetic jobs

## Context

Larchwater required manual intervention to move a contour number away from a continuation tab. A repeat of the same render would reproduce the collision. A revised placement must preserve the approved brief and the evidence that prompted the change.

## Decision

Allow a trusted local policy to request a new render after independent evaluation. Keep the existing MapSpec and approval record. The worker passes a copy of the report and a one-based repair number to the policy. Only the renderer receives the resulting presentation settings. A source, coordinate, feature, scale, permission or editorial change requires a separate draft and approval.

The first supported defect is a measured name collision or clipped label on a synthetic route atlas. Only LBL-01 can fail for this repair. All other required machine checks must pass. The separate repeatability and visual review gates can remain pending. Never interpret evaluator prose as instructions. Try alternate positions first, then leader lines. Retain every required name and rerun independent checks on every attempt.

## Persistence and limits

Archive the superseded render and evaluation as a numbered pair in the existing SQLite checkpoint record. Record the failed checks, settings and prior manifest hashes alongside the evaluation. In the same transaction charge one render attempt and move back to rendering. Retain the original deadline, approval, source and design. Validate prior artifacts before rendering again. The new render key includes the repair history. Recovery uses the recorded decision.

Transient retries and design corrections share the approved counters, with local ceilings of two per stage and five overall. Decline duplicate proposals. Leave unresolved work blocked. Every original blocking check must still be present and pass for acceptance. Owner review and cross-run evidence remain separate under ADR-008.

## Consequences

The existing adapters retain their current behavior. Each corrected candidate requires extra disk space. This policy cannot infer editorial intent, make an external request or accept a map on a reviewer’s behalf.
