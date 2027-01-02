# Do cartographic skills help people read a map?

Would a walker find the next stop more reliably if the designer had the [cartographic guides](cartographic-skills.md)? Would another walker choose that map? The answers can disagree. This pilot tests **which map a designer selects** from three fixed alternatives. It cannot establish how well an agent creates a new map from scratch.

The current deliverable is an offline rehearsal. **No human study or live model run has been authorized by this protocol.** Do not recruit readers, send a kit to a provider or collect responses without separate authorization. Keep keys, receipts, source selections, pages and responses private and outside Git. No command contacts a provider or changes a job, design or approval.

## Decide what would count as improvement

Freeze the guide list, selector revision, settings, viewing conditions, assignment procedure and analysis before running selections. The pilot uses four fictional walks, two north comparisons and two next-stop tasks. The evaluator owns the ordered stop coordinates, questions and correct answers separately from the artist. Terrain is schematic. The maps support neither navigation nor quantitative elevation readings.

| Measure | Comparison planned in advance |
|---|---|
| Primary reading outcome | Proportion correct on first answer with guidance minus without. Each arm has 16 answers. Count unsure in the denominator and report it separately from errors. |
| Secondary reading outcomes | Compare median active milliseconds for all answers and inspect correct-only medians alongside accuracy. Speed alone cannot establish improvement. |
| Preference | Compare choices for guided and control selections among distinct maps. Report both counts and the guided share of decisive votes. Retain equal, neither and unsure. No decisive choices gives a null share. |
| Checks | Report both raw side totals and responses to identical pairs. Inspect individual readers and cases for disagreement. Keep all cases, including unchanged designs, in the primary reading comparison. Inspect `reading.overall_nonidentical` separately for distinct selections only. It is null when every selection matches. |

A positive accuracy difference favors guided selection on these tasks. A guided share above half favors it among decisive votes. Report each direction separately with the underlying counts. A gain in one cannot cancel a loss in the other. When both selections always match there is no visible intervention, even if two groups answer differently. No threshold here promotes a default. This small exercise has four design decisions in each arm and repeated measures per reader. It cannot support a population claim. A larger test needs new held-out cases, independent selection repetitions and a sample plan justified by the smallest useful change.

## Rehearse locally

Use the [source checkout](../README.md#quickstart) from the project root. A rehearsal substitutes predetermined letters after randomizing the design order. It includes one identical pair as a check. Never count rehearsal results as skill evidence.

```sh
mkdir -p runs
ROOT=$(mktemp -d "$PWD/runs/skill-rehearsal-XXXXXXXX")
PY=services/factory/.venv/bin/python
"$PY" scripts/skill_study.py plan "$ROOT/plan" > "$ROOT/plan-receipt.json"
PLAN=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sha256"])' "$ROOT/plan-receipt.json")
"$PY" scripts/skill_study.py verify-plan "$ROOT/plan" --sha256 "$PLAN" > "$ROOT/kits.json"
"$PY" scripts/skill_study.py prepare "$ROOT/plan" --sha256 "$PLAN" --output "$ROOT/study" > "$ROOT/study-receipt.json"
PIN=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sha256"])' "$ROOT/study-receipt.json")
"$PY" scripts/skill_study.py verify "$ROOT/study" --sha256 "$PIN" > "$ROOT/queue.json"
```

Retain the two original receipts separately. The first pins both selector kits per case, the questions, answers and guide versions. The second pins the exact HTML pages, assignments, selected map digests and the plan digest. The browser hashes the embedded questions, choices and image data. Each export carries this packet digest. Keep downloads and notes outside the plan and study folders. Unexpected files or directories break verification. Use fresh directories. Do not regenerate packets to change the draw or substitute a newly calculated receipt. Only a trusted operator may inspect `private.json`. A receipt detects changes relative to a retained copy. It cannot prove who ran a selector or answered a question.

## Prepare a comparison with recorded selections

For a future authorized run, make a new plan with both `--selector REVISION` and `--settings-sha256 HEX`. Use a short, non-identifying revision and the SHA-256 of a retained, credential-free settings record. Fix the prompt wrapper, model revision, sampling, tools, time and output limits in that record. By default the guided kit contains the design, typography, color and terrain guides. Repeat `--guide` to specify a subset, for example `--guide cartographic-typography`. Keep independent critique and interpretation of reader choices outside the designer's treatment.

1. Verify the new plan as above. Follow the eight entries in the randomized `kits.json` queue. The operator alone retains the queue. Each entry identifies one `plan/selectors/<folder>/` and the digest of its `brief.json`. Both conditions get the same reader task, three RGB maps in the same order and the same selector instructions. Only the contents of `guides` differ.
2. Give each selection a fresh isolated session outside the checkout, with no automatic skills, prior results, project instructions, linked files or other tools. Present just the brief and its three named images. The designer can see the guidance. The reader cannot see the condition. Stop if isolation fails or a selection is invalid. Never reroll a disappointing choice.
3. Record all eight first selections in one JSON array. Each object needs exactly `request` (the kit digest), `choice` (A, B or C), `session` (distinct opaque token), `selector` and `settings_sha256`. Keep provider session identifiers, names and secrets out. Use the same revision and settings throughout. Retain original evidence privately for checking. The software checks these declarations and digests. It cannot certify actual exposure to a guide.
4. Use the new plan receipt and add `--selections "$ROOT/selections.json"` to the prepare command. Verify and retain the study receipt. A recorded plan requires the selections. A rehearsal rejects them. Leave matching choices intact.

## Keep first impressions independent

The private queue has **16 slots**. After separate authorization, assign the next unused file to each new reader, once. Never give one person both modes. Record consent and eligibility separately from the response. Exclude people who know the tasks, alternatives or answer keys. Use all 16 slots for a complete block. Stop and document withdrawal or missing data without inventing answers or quietly replacing a reader.

Hand over only the corresponding `study/readers/<token>/Reader.html` under a neutral path. Confirm its digest against the verified file list. Do not give a reader the whole directory. No install or server is needed. Use the same desktop viewport, browser zoom and viewing conditions throughout, for example 1280 × 800 at 100%. The task requires vision. Keyboard panning is available. Narrow screens stack A above B at 720 CSS pixels and below, so left/right in exports would refer to top/bottom. Keep these sessions out of a desktop study.

- **Eight readers see one map per question.** Each gets two guided and two control selections, one appearance per place. The first answer is final. Four orders and their complementary assignments balance places, positions and preceding places. There is no correctness feedback.
- **Eight different readers see two maps per question.** The maps pan and zoom together. Each reader sees guided selections on the left twice and the right twice. Choose A or B, both equally, neither or unsure. Time on a pair is a separate measure.

Ask readers to start when ready. Save between questions or at the end. Use one tab in a private profile. Resume there or load the saved `study-responses-<slot prefix>.json` in the same packet. If saved progress is unreadable, the reader blocks a fresh start. Restore the latest export or stop and tell the organizer. A completed answer cannot be replaced through the reader. Time starts after image decoding, ignores hidden or unfocused intervals, gaps of five seconds or more and inactivity beyond a minute. Browser storage can fail. An export contains only completed answers. Switching profiles during a question can lose elapsed time. Timings and identity cannot be verified from the file. Close the private profile after saving.

## Score privately

Keep one agreed export per slot. Store downloads in `$ROOT/returns`, alongside the plan and study directories. Place only those JSON files in a separate folder, with unique filenames. Do not mix downloads from different studies.

```sh
"$PY" scripts/skill_study.py score "$ROOT/study" --sha256 "$PIN" "$ROOT"/returns/*.json
```

Duplicate slots, mismatched packets, reordered answers and changed study files fail verification. With fewer than 64 answers the report shows progress and digests only. The complete report includes overall, per-case and per-slot outcomes for reading and preference, along with the chosen image digests and guides. Keep the report private. A visible style may be recognizable. The public source includes these cases, so use fresh geography for confirmatory work. See [ADR-070](adr/070-skill-study.md) and the [separate print comparison](preference.md).
