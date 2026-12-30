# S13 measurement rehearsal

**Generated software controls only.** This exercises the [research plan](research-integration-v0.3.md) and [ADR-016](adr/016-research-provenance.md). A slot is a deterministic test identity. All responses, times, preferences and ratings are artificial. They cannot establish readability, safety, superiority, reviewer agreement in a population or a recruitment target. No human study is authorized.

## Freeze before generating rows

[The analysis module](../services/factory/chart_chandler/evaluate/pilot_metrics.py) returns the following provisional exercise settings from `plan()`. They let the harness test units and signs with known inputs. They have no empirical or reviewer endorsement. For a future study, obtain authorization, consent and privacy review, and agree on meaningful effects and margins with reviewers **before** collecting data. Freeze the eligible tasks, comparison conditions, randomization, budget, accessibility measures, handling of incomplete tasks and stopping rules at that point.

| Measure | Direction of improvement | Example meaningful change | Noninferiority boundary | Equivalence band |
|---|---|---|---|---|
| Accuracy, primary | Higher | +5 percentage points | −3 percentage points | ±3 percentage points |
| Elapsed time, including incorrect responses | Lower | −5 seconds | +3 seconds | ±3 seconds |

Differences always subtract the deterministic baseline from the comparison. Accuracy uses fractions internally. The runner must stop on a critical independent failure even when these diagnostics look favorable. No margin automatically accepts a candidate.

## Unit of analysis

Each complete condition covers twelve distinct briefs, three in each of four purpose families. Four artificial slots answer each task. The calculator rejects missing, duplicate, inconsistent or unbalanced cells. Extra identifying fields are invalid. A baseline alone has no paired estimates. A second generated control can exercise the comparison arithmetic without implying another production method was available.

Average slots within each brief before estimating accuracy, elapsed seconds and confidence. Report each separately. Confidence uses a descriptive mean of 1–5 codes. Paired effects use the twelve within-brief differences with the same slots in each arm. Count a preference once per matched brief and slot. A tie and no preference have distinct categories. One-arm rows must say `none`.

Report the sample variance among the twelve brief values. For approximate diagnostic intervals, use a private seeded random generator and 2,000 resamples. Each draw samples three briefs with replacement in each family. Keep all slots and both conditions together. Reuse each draw for every outcome. Report the interpolated 2.5th and 97.5th percentiles of the resampled means. With no observed variation within families, emit a null interval. Repeated synthetic geographies and shared slots limit generalization. Three briefs per family provide little information about uncertainty.

## Agreement

Keep geographic integrity, cartographic craft, aesthetic quality and communication effectiveness separate under [ADR-015](adr/015-quality-authorities.md). For each dimension and condition, show the 1–5 rating distribution. For each brief, compute the fraction of its six unordered slot pairs giving exactly the same rating and their mean absolute difference in rating steps. Apply the same brief analysis to both measures. Also give descriptive Fleiss' kappa for exact agreement. If the pooled rating shares are p, expected chance agreement is the sum of p squared. Kappa is observed agreement minus chance, divided by one minus chance. One occupied category makes kappa undefined, reported as null. The absolute gap treats adjacent steps as equally spaced. No composite quality score substitutes for task accuracy.

## Illustrative sensitivity

Only a complete matched comparison with positive within-family variance can exercise the size calculation. Let v be the mean of the four sample variances of within-brief accuracy differences, each based on three briefs. For equal allocation to the four fixed families, the software calculates

```
4 × ceil(v × ((z(0.975) + z(power)) / 0.05)² / 4)
```

Here z is a standard normal quantile. This illustrates the number of matched **briefs** under a two-sided difference test at 5% alpha and hypothetical powers of 80% and 90%. No test is run. This approximation assumes independent brief differences with the same family mix and fixed slots. It does not account for reader effects, geographic dependence, small-sample uncertainty or multiplicity. Noninferiority and equivalence require their own design. The study sample size stays null until real pilot variance, the intended population and an approved analysis plan exist.

[Acceptance tests](../tests/acceptance/test_pilot_metrics.py) include a known variance control, a purpose-only difference with zero within-family variance, identical ratings with undefined kappa, shuffled input, inconsistent preferences and corrupt or incomplete rows.
