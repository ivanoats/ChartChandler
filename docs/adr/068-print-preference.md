# ADR-068 · Keep reader preferences separate from map approval

2027-01-01 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

An alternate label can clear a stream and still leave a person guessing which stop it names. Showing repair history or automated scores before asking a reader can influence the answer.

## Decision

Use an offline [paired comparison](../preference.md) of existing synthetic jobs. Rebuild the offers, check the job history in a private copy, verify the archived proofs and measure their sheets afresh. Randomize order and balance alternative sides within each packet. The reader gets only the task, audience, opaque identifiers, map frame offsets, neutral sheet descriptions and full resolution RGB maps stripped of file metadata. Keep the private mapping and measurements with the operator.

Bind the version, order, pair IDs, prompts, positions, offsets, descriptions and normalized page digests into one public study digest. Pin the exact HTML and key separately from the packet. Validate exports with the independent evaluator. Keep incomplete results blind. Show individual judgments alongside metric differences only after all pairs have answers. Permit abstention and record uncertainty separately. Preserve the independent vetoes and [approved repair boundary](067-press-clearance.md).

## Limits

A trusted local operator controls the key. A digest cannot attest to the person, the browser session or the honesty of the export. Visible style, repeated maps and prior exposure can identify a treatment. Timing covers the comparison as a whole. Do not learn weights, change defaults, approve maps or conclude that an agent improves outcomes from this exercise. Wider evidence needs new studies.
