# S13 measurement rehearsal

**Generated software controls only.** This exercises the [research plan](research-integration-v0.3.md) and [ADR-016](adr/016-research-provenance.md). A slot is a deterministic test identity. All responses, times, preferences and ratings are artificial. They cannot establish readability, safety, superiority, reviewer agreement in a population or a recruitment target. No human study is authorized.

## Exposure and masking

[ADR-028](adr/028-masked-pilot.md) assigns each task a different landscape in the current print rehearsal. Each of four orders covers all twelve tasks once. They are alternative orders for separate exposures. Repeating the entire set can teach both the task and the answer. Even a single order allows practice with the scale bar, symbols and question types. Each brief occurs twice in the first half and twice in the second half across orders. A future study needs an independent check for style recognition and practice effects. The present orders do not support showing competing editions of the same area to one reader.

The [guided rehearsal](adr/029-guided-pilot.md) adds four optional practice examples before the main set. They share no geography or stop names with scored tasks. The same four teaching maps rotate through the four practice positions. Each example demonstrates one purpose and style. The viewer has no response capture. Only generated controls for 12 briefs × 4 orders enter analysis. Counting the practice items would inflate the denominator from 48 to 64.

Each main task appears once in each style across orders. Within each order, style and purpose change at every step and each occurs once per block of four. The four editions all come from one producer. The style comparison is for visual inspection by the operator. Do not treat styles as independent producers, slots as people or sheet counts as sample sizes. A future protocol must settle whether everyone gets the same practice, how to check recognition, and how to model order and learning before collecting any responses.

[Version 4](adr/030-independent-print-layouts.md) adds two independently designed layouts. Within a block of four questions, two use each layout. Each edition occurs six times with each layout. Each answer position is correct six times per layout. The order alone does not fix a question’s edition across readers. Each scored brief covers four of the eight possible combinations across orders. The remaining combinations are outside the scored schedule, so a direct same-brief comparison isolates neither the edition nor the layout. For matched visual inspection, use the operator’s Copper Vale proofs. Keep them out of the reading session.

[Version 5](adr/031-independent-pipelines.md) adds renderer, palette variant and symbol set. Across 48 main assignments, all 16 combinations of these choices with layout occur three times each. For each of those four binary choices, each level appears twice per brief and six times per order, per edition and per correct choice position. Each four-task block has two maps from each renderer. The schedule uses seeded level permutations on a fixed balanced design. Balance across the full set does not guarantee balance within each order. In order one at seed 13001, four of six Press maps use the alternative palette, compared with two of six ReportLab maps. A given brief has only four presentations, so it cannot isolate every interaction. The four practice examples cover each pair of the three new choices once per order. They do not cover the full design.

The [operator comparison](s13-pilot.md) fixes geography, scale, edition and layout to inspect one change at a time. Shared geometry rules and the common PNG viewer control some sources of variation. Visible type and differences in text widths can reveal the drawing path. Learning the notation or noticing a house style remains possible. No assignment estimates a second producer's performance.

[Version 6](adr/032-independent-stages.md) keeps the same version 5 questions, order, answer permutations, editions and four visual factors. Three independently selectable stages vary within that design. Each of the eight preparation, label placement and raster combinations occurs six times. For each pair of binary factors across all seven choices, all four combinations occur twelve times each. Each new option is used twice per brief and six times per order, edition and correct answer position. These counts apply to the main assignments only. The four practice examples balance the new trio pairwise, separately from the original trio.

The stage assignments use fixed columns derived by splitting each brief's four positions two ways, pairing compatible halves of the twelve-brief set, then checking joint frequencies. The seed shuffles the two levels of each column. This fractional design covers 45 of 128 seven-factor combinations. It cannot isolate every interaction or guarantee balance in every block. The same task, source and edition with changed stage choices can be compared across rehearsals by the operator. A reader who sees both would be exposed to the same answers twice.

For inspection on Copper Vale, keep the sheet constant and switch one stage at a time. The overview uses ReportLab and the two-page series uses Press. Comparing one of those sheets with the overview changes the writer, scale and frame together. The matched proofs do not contribute observations to the measurement plan.

The two designers knew the shared house constraints. An independent evaluator checked for identifying marks, but people may still recognize typography, safety language and the map geometry. If a study is separately approved, predeclare a source-recognition question and confidence measure, ask after the main tasks to avoid priming, include an unknown option and compare against actual matched production conditions. With only one source, the current rehearsal cannot estimate masking effectiveness.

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
