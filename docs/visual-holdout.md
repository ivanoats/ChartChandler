# Can a walker match the names and follow the route?

A name can be perfectly legible and still sit between two stops. A road can attract the eye before the path the walker needs. This [Phase 7 screen](adr/059-visual-critic-screen.md) isolates these problems on fictional five-stop walking guides.

## Try the practice maps

From the repository root after [setup](../README.md#set-up-the-workspace), run the following command with an unused destination.

```sh
services/factory/.venv/bin/python scripts/visual_holdout.py build runs/visual-practice --practice
```

Open `runs/visual-practice/index.html` locally. Find the ambiguous name or compare the walking route with the road. Reveal the matching control. These two pairs are for rehearsal only. The script never contacts a model.

## What changes

| Task | Clean map | Altered map |
|---|---|---|
| Associate a name with its circle by direct proximity | Each stop center wins by at least 15 pt measured from the label center and 12 pt measured from the backing’s nearest edge | One name moves above two circles. Their distances agree within 2 pt by both measures and each center is within 40 pt of the backing |
| Trace the walking route before secondary lines | A 2.5 pt red route stands out against the 1.5 pt brown road | A muted brown 0.85 pt route recedes against the road. Its key sample changes too. The light casing stays in place |

An independent verifier reads the page content streams and checks the 144 dpi images. It reproduces the route and key changes using the original resources and requires an exact pixel match across the sheet. It checks that the original stop is one of the two tied circles, that label backings keep clear of mapped lines and water, and that visible changes stay within the moved name or the route and key. The single-sheet diagnostic uses the same proximity and style rules on one PDF. Its access to exact geometry and palette gives it an advantage over an image-only critic.

## Prepare and replay a private assignment

```sh
services/factory/.venv/bin/python scripts/visual_holdout.py build runs/visual-set
```

Save the printed `pin` outside the set and use it as `PIN` below. Each fresh set pairs six examples of each change with twelve clean controls. Each list gets three of each change and six controls, one member of every pair. The verifier rebuilds the set before export and scoring. Changes to the files, tools, printer, verifier or scoring code, or a pin from the [obstruction screen](critic-holdout.md) block replay.

```sh
services/factory/.venv/bin/python scripts/visual_holdout.py verify runs/visual-set --pin "$PIN"
services/factory/.venv/bin/python scripts/visual_holdout.py export runs/visual-set A runs/visual-a --pin "$PIN"
services/factory/.venv/bin/python scripts/visual_holdout.py export runs/visual-set B runs/visual-b --pin "$PIN"
```

Keep both lists, their parent set, PDFs, key, replies and results local. Only an operator with explicit model, transmission and budget approval may send an individual synthetic `map.png` and its `question.json` **request**. Keep the envelope fields local. Use a fresh conversation with tools and workspace access disabled for every image. Never share earlier replies, list membership, proportions or scores. Stop after one response per sheet. This protocol has no live adapter in the factory.

## Score only after both lists finish

The request contains instructions, the reading task and a response schema. Match an association concern to the exact printed name and a hierarchy concern to `route`. A clear answer or abstention has null kind and feature. Preserve the original observation and uncertainty locally. Use `scripts.visual_holdout.decode(reply, request)` on each parsed response. Supply `None` for malformed or truncated output. Attach the envelope’s `id` and `sha256` to the three returned fields and save the records as a JSON array outside the set. Omit only unanswered packets.

```sh
services/factory/.venv/bin/python scripts/visual_holdout.py score runs/visual-set --pin "$PIN" runs/visual-answers.json
```

The scorer binds normalized decisions to packets. It rejects unknown, repeated or mismatched bindings. It cannot authenticate the source of a decision or verify the prose against the pixels. Missing, invalid and abstained replies stay in the denominators. A pair counts only when both the fault and its clean companion are right. Compare the report with `private/baseline.json` locally.

The screen requires at least six pairs per kind, at least 75% exact detections **in each kind** (five of six), zero false alarms and no missing, invalid or abstained judgments. One family, one style change and one type of spatial tie give limited evidence. A human reading study and separate repair tests remain open.
