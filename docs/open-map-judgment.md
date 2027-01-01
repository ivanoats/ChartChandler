# What would most hinder the visitor?

[Phase 7.6](adr/063-open-map-judgment.md) asks a critic to choose the most consequential problem on one map. A first-time visitor wants to see which places the route serves and in what order. The critic can raise one concern, say the map is clear or abstain. It sees the same instructions on every map, with no coordinates, suggested defects or place-name choices.

## Inspect the practice maps

After [setup](../README.md#set-up-the-workspace), run these offline commands from the repository root. Choose new output folders.

```sh
PY=services/factory/.venv/bin/python
"$PY" scripts/judgment_holdout.py build runs/open-practice --practice
```

Open `runs/open-practice/index.html`. Decide what matters before revealing each companion. Practice has six pairs with the change on the left half only. It cannot satisfy the full screen.

## What changes

The full assignment has twelve pairs. Each city rail diagram, island ferry map and ridge trail guide has six named places. Each family has two pairs per change, one on each half of the sheet. The two lists each contain one altered sheet per family and change, plus six controls. Each control has its own altered companion on the other list.

- **Association.** Move one name and its background toward a neighboring point. Its own point is still nearest. The next point is only 1–5 printed points farther away, measured from the text rectangle to each symbol center. The margin exceeds 16 points on controls. A visitor might still pair the names by elimination.
- **Contrast.** Lighten one name to `#869597` on white. Controls use both `#243744` and `#425660`. Someone might interpret lighter text as a difference in service or importance.

The verifier checks PDF drawing operations, marker positions, label ink and raster differences at 144 dpi. It rejects annotations and unexpected page geometry. Both the route and its white casing must clear all name backgrounds. The legend, route and background stay fixed within each pair. Only the pixels go to the critic. These checks do not establish identical metadata, document catalogs or font resources. A separate single-sheet PDF check uses the same definitions and has vector access. It can detect the planted changes without deciding whether they matter.

## Capture one observation per map

```sh
"$PY" scripts/judgment_holdout.py build runs/open-set
# Keep the printed pin outside the assignment. Set PIN to that value.
"$PY" scripts/judgment_holdout.py verify runs/open-set --pin "$PIN"
"$PY" scripts/judgment_holdout.py export runs/open-set A runs/open-a --pin "$PIN"
"$PY" scripts/judgment_holdout.py export runs/open-set B runs/open-b --pin "$PIN"
```

Use the [operator procedure](visual-holdout.md#score-only-after-both-lists-finish). Obtain the software user’s approval for the model, transmission and budget first. Send only one PNG and the corresponding request in each fresh context. Do not expose filenames, tools, practice, the key or other conversations. Save the original reply and receipt. Finish both lists before grading. Never replace a difficult map or repeat a failed answer.

Create a private JSON array in `runs/records.json`. Each record contains the packet’s `id` and `sha256` plus `reply`, the parsed response with `verdict`, `feature` and `observation`. Use null for an unparseable reply. Keep the original bytes separately. Omitted records count as missing.

## Classify the observations before opening the key

```sh
"$PY" scripts/judgment_codes.py runs/records.json > runs/notes.json
```

Give two independent readers only the notes and these rules. Each returns a JSON array of objects with the note’s `id` and a `kind`. Use the main problem described, even if the reader disagrees with it.

- Use `association` if placement makes it unclear which point a name belongs to, including an apparently misplaced name.
- Use `contrast` if weak text contrast makes a name hard to read or makes it look less important or inactive.
- Use `other` for any other priority, insufficient evidence or no single predominant diagnosis.

Record any contradiction between the observation and feature separately. Do not infer a name from prose or repair spelling. Freeze both code files before looking at outcomes. Tokens bind the full reply and packet. The software checks completeness and bindings. Independence and any clues in the free text need operator oversight.

```sh
"$PY" scripts/judgment_codes.py runs/records.json --combine runs/first.json runs/second.json > runs/coding.json
"$PY" -c 'import json, sys
print(json.dumps(json.load(sys.stdin)["answers"]))' < runs/coding.json > runs/answers.json
"$PY" scripts/judgment_holdout.py score runs/open-set --pin "$PIN" runs/answers.json > runs/report.json
```

A hit requires the exact printed name in the feature field and agreement on the seeded diagnosis. Version 2 keeps a disagreement as `unresolved` in the answers and report. It stays in the denominator and prevents the screen from passing. Two readers must agree on `other` for that code to count. Use the original revision to replay older assignments. On controls either seeded diagnosis is a study false alarm. Other priorities count separately and merit inspection. Only a hit paired with a clear control counts as a correct pair.

Require at least 75% recall per change (five of six), no study false alarms and no missing, invalid or abstained answers. The criteria cover only the planted categories. A critic that raises an unrelated priority on every control can meet them with zero correct pairs. Always report matched pairs, other concerns and coding disagreements. The wrong-feature and wrong-kind counts both include cases wrong on both dimensions.

Family breakdowns are descriptive. Apply the recall threshold only to the six examples per change across families. The route-order task and the request to copy an affected name can draw attention to names even without a list of possible defects. Two examples per condition, one shared route structure and a single reading per sheet cannot establish consistency or predict human wayfinding. Never treat the screen as map approval.

Keep assignments, notes, codes and results private. Save the source revision, manifest pin, records and both coding files for offline replay. The score alone omits the prose and disagreements. Repeat the combination step and verify that the entire coding file and answers match before trusting the score. The commands here never call a model.
