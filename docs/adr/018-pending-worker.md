# ADR-018 · Record evidence during synthetic execution

2026-12-29 · Adopted for the local Meridian Reach trial

[ADR-017](017-synthetic-comparisons.md) allowed retrospective projections. Those records could not establish when the worker selected a plan or which attempt the evaluator actually received. The opt-in worker now writes its own evidence. Keep the original job version and review protocol for all other workflows.

## Scope and authority

The existing approval store still controls the exact MapSpec and source. Only the two pinned Meridian Reach drafts in the isolated benchmark may select `factory-0.3.0-pending`. The benchmark uses the existing synthetic test identity. Neither the HTTP API nor the operator approval command can submit a v0.3 document for execution. An identifier, a role string and an approval field alone confer no authority.

The worker checkpoints the six planning records and the style reference before rendering. It binds the candidate to the render key, versions and exact files before evaluation. After evaluation it preserves the original observations in a separate v0.3 QA report. Selection and candidate validation run before their consumers, and final verification repeats on restart. S9 timestamps have second precision. Wait until a full second can represent the prior fractional approval time.

## Recovery

Keep the SQLite job version fixed across restarts. Use the existing lease and deadline, with a fresh private staging directory for each callback. A failure before durable intent leaves incomplete files in staging. An interrupted callback consumes a retry from the existing per-stage and total limits before it runs again. A validated durable intent on either side of the rename permits recovery without rerunning the callback. Sync both directories after the move. Preserve existing checkpoint paths for earlier jobs. Never promote an abandoned partial directory. Cleanup remains manual.

## Review

The new path always stops at BLOCKED. The four-job comparison requires the exact event trace, stage hashes, original approval, actual artifacts and independent observations. It rejects mixed versions. Review copies include the original records and bind selection, candidate, evaluation and QA digests. Notes from this form cannot approve or package the job. The prior single-attempt replay simulation stays separate. Real reviewer authorization, a final decision and a v0.3 run manifest remain open. See the [worker verification](../worker-v0.3.md).
