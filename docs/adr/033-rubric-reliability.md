# ADR-033 · Measure rubric agreement independently of acceptance

2026-12-30 · Adopted for synthetic controls · [ADR-015](015-quality-authorities.md) and [ADR-022](022-candidate-review.md)

## Decision

Keep the original nine dimensions and ordinal scale in a [versioned instrument](../../spec/rubric/rubric-1.json). Pin its digest. The original benchmark retains its owner requirement, minimum score of 1 per applicable dimension and mean of at least 1.5. A blocking failure still vetoes approval. Only terrain contrast can be marked inapplicable in that historical form.

Store generated observations in a separate SQLite table, created on first submission. The immutable key contains the verified candidate digest, delivered PDF or offline HTML digest, instrument version, reviewer pseudonym and scoring round. Validate the final planned job and recheck live evidence under the existing job and authority locks. A resubmission with identical content returns the same digest. Conflicting content is refused.

A blank template and a submission receipt reveal no other scores. Only the requested [operator report](../rubric-reliability.md) shows differences. The single-user operator can access all records. Pseudonyms cannot prove that two people scored independently. A future study needs separate consent, identity and access controls.

## Measurement

Compare each fixed reviewer pair within a round, one dimension at a time. Group by exact candidate and artifact. Report exact agreement, mean absolute step difference and linearly weighted Cohen’s kappa. Resample whole artifacts together across dimensions, keeping multiple bindings to identical bytes together. Use the seeded percentile convention from S13 with 2,000 draws. Ignore undefined estimates and publish the number of defined draws. A null interval means there was insufficient variation. A zero expected gap leaves kappa undefined.

## Consequences

One score leaves reliability unmeasured. Missing ratings, differences in applicability and disagreements stay visible. This does not pool the nine scores with the four 1–5 pilot ratings or change the four separate v0.3 quality authorities. No calibration, recruitment, acceptance, repair, packaging or release follows from a score.
