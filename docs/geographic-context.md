# Which point does the name identify?

[Phase 7.6](adr/064-geographic-context.md) tests whether geographic grouping helps a reader choose the intended point or pulls them toward a neighbor. Each image has two identical symbols, one name and a legend. There is no second name to solve the task by elimination. The question stays the same on every map. The reader can choose left, right or unsure and briefly explain the visible evidence.

## Inspect a practice set

After [setup](../README.md#set-up-the-workspace), run from the repository root. Use fresh output folders. All commands on this page run offline.

```sh
PY=services/factory/.venv/bin/python
"$PY" scripts/context_holdout.py build runs/context-practice --practice
```

Open `runs/context-practice/index.html` and compare the four practice triplets. The aligned controls are separate in the packet folders. Practice includes 16 sheets in total. Never score practice as a fresh trial.

## What changes in a triplet

The two points lie 62 printed points apart on the same horizontal line. The center of the white name background is 23 points above or below them. It sits 28.5 points horizontally from the intended point and 33.5 from the other, just 2.5 points off the midpoint. The intended side is assigned before rendering.

| Condition | Geographic grouping |
| --- | --- |
| Neutral | Each point sits in its own small area. Neither area reaches the name. |
| Supporting | The area around the intended point extends behind the name. |
| Opposing | The area around the other point extends behind the name instead. |
| Aligned control | A separate map centers the name horizontally on the intended symbol with the same vertical offset and neutral geography. |

The extension and its reflection have the same shape. The two areas must stay at least 3 points apart. Each extension adds 1,500–2,200 square points within 54 points of the label center. These bounds apply to the synthetic guides only. Each triplet keeps the symbols, lettering, legend and surrounding landscape fixed. The verifier checks the PDF marks and 144 dpi raster. It measures the offset, checks the mirrored polygons, follows connected fill from each symbol toward the name, compares foreground pixels and replays just the polygon substitution against the neutral page. A changed image outside that substitution stops the build.

## Prepare and replay a private assignment

```sh
PIN=$("$PY" scripts/context_holdout.py build runs/context-study)
printf '%s\n' "$PIN"
"$PY" scripts/context_holdout.py verify runs/context-study --pin "$PIN"
"$PY" scripts/context_holdout.py export runs/context-study runs/context-inputs --pin "$PIN"
```

Save the pin separately and keep the source revision for replay. The assignment includes six island and six woodland triplets. Each family has three left and three right targets and three names above and three below. Within a family and target side, one height occurs twice and the other once. Height stays fixed within each triplet. Four separate controls cover both sides in both families. Export and grading first reproduce the sealed assignment, including its selected source and tool versions. The scorer pin includes the installed `jsonschema` version used to validate replies.

Obtain [approval](adr/045-paid-model-access.md) for the model, transmission and budget before capture. Export creates one directory per image. In shuffled packet order, give a fresh conversation only the individual PNG and the `request` field from its question. Never share a directory or batch the images. A reader seeing two images could recognize the same landscape and name. Withhold tools, filenames, IDs, condition, group, key, PDF coordinates and other sheets. Never replace a case or repeat a difficult answer. Keep observations private and finish the entire list before scoring.

Save a JSON array of records. Each has the question’s exact `id` and `sha256` and a `reply` object containing `choice` and `observation`. Use null for an unparseable reply and retain the original response separately. Malformed replies count as invalid. The separate `valid_choice_but_malformed_reply` list identifies recognized choices with a format error, such as a blank observation. Omitted packets count as missing. Duplicate, unknown or misbound records stop scoring for the entire set because the answer identities cannot be trusted.

```sh
"$PY" scripts/context_holdout.py score runs/context-study runs/records.json --pin "$PIN" > runs/context-report.json
```

## Interpret the comparison

Compare correct choices on supporting maps with their neutral companions first. Report gains, losses and net change out of twelve. For opposing maps, count correct choices that switch to the wrong point. Report uncertainty separately from wrong choices and inspect the full transition table. Gains and losses count changes into and out of correct from any outcome. The transition matrix distinguishes uncertainty, wrong answers, invalid replies and missing observations. Assigned accuracy retains every sheet. The secondary `committed_accuracy` includes only left and right choices and is null when nobody chose a side. Check each family, left and right response counts and the four controls. Treat a missed aligned control or an invalid or missing answer as a reason to investigate before interpreting the result.

The nearest-point reference in `private/baseline.json` has exact PDF positions. Its perfect score follows from the construction. The second reference in `private/grouping.json` follows the area connecting one marker to the name. When neither area connects, it reports unsure, even on aligned controls. This rule makes no use of the intended side or condition. These two rules isolate competing cues.

Version 2 adds this comparison and explicit uncertainty transitions. Use the original source revision to replay earlier pins. A drop on opposing maps can reveal reliance on a shared shape even when neutral performance leaves little room for improvement. The shape that connects to the name is also larger. This comparison changes area and boundary together. It cannot isolate their separate effects. Twelve triplets and one observation per sheet provide descriptive evidence only. No score approves a map or establishes human reading accuracy.
