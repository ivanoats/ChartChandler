# Where is the walking route crowded?

[Phase 7.6](adr/061-route-competition.md) tests whether a critic can locate competing lines without relying on a change to the legend. Read the map from left to right. Find two roads or two stream channels running close beside the walk for much of one leg. Give the name at its left end and the competing layer.

## Try it offline

After [setup](../README.md#set-up-the-workspace), run from the repository root with a new output directory.

```sh
services/factory/.venv/bin/python scripts/competition_holdout.py build runs/competition-practice --practice
```

Open `runs/competition-practice/index.html`. Look for each crowded leg, then reveal its companion. The practice sheets illustrate the task and cannot satisfy the screen. None of these commands call a model.

## What stays fixed

Each pair has five labeled stops and four walking legs. The route geometry, symbols, colors, line widths, names, relief and legend stay unchanged. The control contains closely spaced groups of roads and streams farther from the walk. In the altered sheet two paths in one group approach the walk on one leg. Both sheets keep the same question and answer choices in the same order. The footer containing the legend must match pixel for pixel across the entire set.

The evaluator samples each leg at 101 positions equally spaced by distance along the walk. A position qualifies when two distinct paths of one layer have centerlines within 11 printed points of the walk. That is about one stop symbol across. The affected leg needs at least 40 consecutive qualifying positions for the two moved paths. Each other leg and layer combination, including all controls, allows at most 20 qualifying positions in total. Reject intermediate cases. Only the two paths spanning the frame west to east can move. The verifier compares their coordinates to the changed page operators and checks that the other layer stays put. Rendering the permitted substitutions with the original resources also catches unexpected resource changes. At least 90% of qualifying positions must show both competing lines and the route in 3 × 3 pixel neighborhoods at 144 dpi.

The full screen has 16 fresh pairs. Each layer appears once at each leg and spacing combination. One treatment brings the lines closer for a longer stretch. The other leaves more space and shortens that stretch. Each list contains one member per pair, eight controls and eight altered sheets. A control may contain crossings or busy terrain. Two legs have close groups on each side of the walk. On the control, each of these groups stays back from the walk.

Measure the median vertical distance to the nearer path over the central 21 positions. The small nominal difference of 0.9 pt between the treatments accompanies a change in length. Both measurements must match the scheduled treatment.

| Treatment | Median gap in points | Longest consecutive run out of 101 |
|---|---:|---:|
| Wider and shorter | 5.45–6.15 | 40–56 |
| Closer and longer | 4.55–5.25 | 57–70 |

The reader instruction rounds the extent to roughly half a leg. Each layer, position and spacing combination occurs only once. Within a list the spacing is fixed for a given layer and position. These counts support checking for systematic misses. They give no estimate of the separate effects of gap and length, repeated-run variability or performance on other styles.

## Prepare a private assignment

```sh
services/factory/.venv/bin/python scripts/competition_holdout.py build runs/competition
```

Save the printed pin outside the set as `PIN`. A verified rebuild precedes export and scoring. The set binds its files, tool versions and selected rendering, inspection and scoring sources. Keep its original revision available for replay. An out-of-range map stops the build before any packets are released. Investigate the failed check first. For a rejected fresh build, use a new destination and seed before capture. Never replace an assigned sheet or discard an answer after capture begins.

```sh
services/factory/.venv/bin/python scripts/competition_holdout.py verify runs/competition --pin "$PIN"
services/factory/.venv/bin/python scripts/competition_holdout.py export runs/competition A runs/competition-a --pin "$PIN"
services/factory/.venv/bin/python scripts/competition_holdout.py export runs/competition B runs/competition-b --pin "$PIN"
```

Keep assignments, model answers and findings private. Follow the [operator procedure](visual-holdout.md#score-only-after-both-lists-finish) and obtain user approval of transmission, model and budget before any live trial. Deliver only the individual PNG and the `request` field of its question, in a fresh conversation each time. Disable tools and project access. Never supply filenames, packet IDs, class proportions, earlier answers, the companion sheet or PDF geometry. Capture once per sheet. Finish both lists before looking at scores.

## Grade the decisions

As in the [visual screen](visual-holdout.md), decode each parsed response with `scripts.visual_holdout.decode(reply, request)`, using `None` for malformed or truncated responses. Attach the local `id` and `sha256` fields from the question envelope. Save the array outside the set and omit only unanswered packets.

```sh
services/factory/.venv/bin/python scripts/competition_holdout.py score runs/competition --pin "$PIN" runs/decisions.json
```

A concern needs both the exact western stop name in `feature` and `road` or `stream` in `kind`. A clear decision or abstention requires both fields null. Inspect `detected`, `localized` and `layer_correct` separately. The easternmost stop is offered like every other name to avoid disclosing stop order. It cannot start a leg. Reporting a leg’s right endpoint counts as a location error. Use `by_leg` (1–4 from the west) and `by_spacing` to check for concentrated misses even when the screen passes. A dual error contributes to each error margin and counts as one miss. A correct pair requires both an exact hit and a clear control. The screen requires at least six of eight exact hits **per layer**, no false alarms and no missing, invalid or abstained answers.

The reference in `private/baseline.json` sees vector geometry and uses the verifier’s proximity rule. Its score helps check the construction of the set. Neither method measures human wayfinding. See [ADR-061](adr/061-route-competition.md) for limitations.
