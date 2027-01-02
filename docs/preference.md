# Which map helps the reader?

Use one offline packet for one person and one question. Keep the operator's files apart from the reader. Participation is optional. No response, including a unanimous preference, grants approval, changes a design, or authorizes a call. There is no upload.

For single-map accuracy and timing alongside a separate preference cohort, see the [blind skill study](skill-study.md).

## Choose the comparison before looking at answers

All three use the two Juniper Wash briefs in [the print comparison](visual-jobs.md#compare-print-designs). The counts below describe the local proof run. Each map has two sheets.

| Mode | Baseline | Alternative | Pairs |
|---|---|---|---|
| clearance | Ordinary final proof | Final proof with joint road and stream clearance in the same edition | 6 |
| repair | First ordinary attempt sent to repair | Final proof of that same job | 5 |
| design | First joint offer in each brief | Each other joint offer for that brief, in turn | 4 |

Clearance compares complete workflows. Placement engines may differ. Repair includes only jobs with an archived first attempt. Design compares packages of choices, repeats one option and omits a head-to-head comparison of the other two. It cannot rank all three reliably. The first offer is a reference, with no presumption of quality.

## Operator steps

From the project root after [setup](../README.md#quickstart), use a closed synthetic run from the current version of `scripts/compare_design_clearance.py`. If needed, that separate script generates test jobs with disposable approvals and prints their run directory first. Use trusted local inputs. Set RUN to that directory, then use a **new** directory for each packet.

```sh
PY=services/factory/.venv/bin/python
OUT=$(mktemp -d runs/feedback-XXXXXXXX)
"$PY" scripts/preference.py prepare "$RUN" --mode clearance --output "$OUT/packet" > "$OUT/receipt.json"
PIN=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sha256"])' "$OUT/receipt.json")
"$PY" scripts/preference.py verify "$OUT/packet" --sha256 "$PIN"
```

Keep the original receipt separately. Its digest binds the exact private key and HTML bytes. Verification decodes the embedded sheets and compares the displayed order, prompts, frame offsets, descriptions and page hashes to the private study. Only the trusted pin binds the private roles and measures. Calling the scorer alone cannot establish which arm was the baseline. Verify against that trusted value before handing over **only** `packet/reader/Reader.html`. Keep the key, receipt, original proofs and measures out of view. Use a neutral file path. If preparation fails, start in a fresh folder. Editing or regenerating files invalidates the original comparison.

## Reader steps

Open Reader.html directly in a desktop browser. Read the audience and task. Look at both sheets with the sheet arrows. Fit shows each entire page. Zoom and pan either map to compare the same area across layouts with different header heights. Choose A, B, both equally, neither or unsure. A blank pair pauses the entire report. Answer every pair for results. Choose unsure if you cannot decide and neither if both maps fail the task. An optional note can name a place and describe what you saw. Leave out personal details.

Use **Save responses** to download `preference-responses.json`, including unfinished work. Downloads have no sequence number. Confirm a replacement only if you want to discard current progress. An older import can roll back choices and time. Set aside the final file and confirm which copy to use. Browser storage can be disabled, shared or cleared. Use one tab and a private browser profile. Reopen the same HTML and use **Load responses** if needed. The resume notice shows the number answered in this profile. **Clear all responses** resets this comparison after confirmation and leaves downloaded copies intact. Keep your file private. Returning a copy is a separate choice.

## Interpret the result privately

Set RESPONSES to the returned file. Use the original trusted PIN, even after interruption.

```sh
"$PY" scripts/preference.py score "$OUT/packet" "$RESPONSES" --sha256 "$PIN"
```

Incomplete responses give only progress, timing and identifiers. Wait for completion before discussing which map was which. A complete report includes each note, counts of choices by side (A is left, B is right), both candidate digests, per-sheet image hashes and changes in measured totals (alternative minus baseline). Check the task, individual outcomes and any side bias first. Count ties, neither and unsure separately. The share among decisive choices excludes all three and is null without a decisive choice. The pairs share geography and are not independent trials. Keep one final response per packet. If copies conflict, compare the responses_sha256 field of each local report with the reader’s intended copy, scored using the same packet. Rescoring the same file produces the same result.

Road and stream hits count label text footprints intersecting centerlines. Water hits include the shoreline radius. These totals omit painted backing tests. Leader length uses PDF points and leader crossings include touches. The full [clearance checks](adr/067-press-clearance.md) still apply independently.

Active milliseconds estimate time on a displayed pair, including note taking. The reader pauses when hidden or unfocused, after a minute without activity, and discounts long timer gaps. Loading a sheet starts a fresh minute even if the reader leaves. Long quiet reading can be undercounted. Intervals of five seconds or more between ticks contribute zero. Both time and sheet visits are self-reported and cannot prove attention. The reader includes a text description for each image. Interpreting the description is a different task from seeing the artwork. Keep feedback on those experiences separate. The export does not detect assistive technology or establish visual inspection. Screen images omit color profiles and physical resolution metadata. Judge print color and size on separate proofs. A reader may recognize a design or remember the route. These are stated preferences on screen, with no estimate of individual map reading time, task accuracy, agent benefit or population preference. For those questions use fresh geography, separate timed tasks with known answers, repeated participants and predeclared comparisons. See [Phase 7.6](implementation-plan.md#76-prove-that-each-agent-earns-its-place).
