# ADR-034 · Rank atlas treatments with CIEDE2000

2026-12-30 · Adopted for synthetic comparisons · Extends [ADR-017](017-synthetic-comparisons.md)

## Decision

Use unrounded CIEDE2000 for the task-specific shortlist and selection in `atlas-exploration-2`. Keep the baseline in the shortlist and prefer it on an exact tie. A series lock or monochrome requirement takes priority. Retain CIE76 alongside CIEDE2000 in the plan, the operator view and the independent palette checks. Record the conversion from sRGB to CIELAB under D65 and the unit parametric factors.

The evaluator computes differences independently and checks the selected treatment against its own palette registry. Earlier records use their original rounded CIE76 ordering and original preflight fields. Rebuild the full plan under its recorded version to verify its digest. A mixture of old and new plans fails replay.

## Limits

The two scales can rank the same pair differently. The [synthetic experiments](../experiments.md) record a reversal for water and woodland and unchanged recommendations across six reading tasks. Neither metric measures reader success. Keep existing CIE76 thresholds on their original scale. Lightness checks and independent vetoes remain in force. There is no new acceptance threshold.
