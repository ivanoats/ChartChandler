# Can the critic find the right stop?

Trace a walking route and the nearby streams, roads and shores. Does a stop name or its white background hide part of a feature? Name the stop and the affected feature class, say the sheet is clear or abstain.

## Try the public examples

From a [configured workspace](../README.md#set-up-the-workspace), create a fresh practice directory.

```sh
services/factory/.venv/bin/python scripts/critic_holdout.py build runs/practice --practice
```

Open `runs/practice/index.html` offline. Each of three examples shows an altered map first. Reveal the original to see where a label moved. These repeatable examples are for learning the task. Their results cannot meet the sample minimum.

## Prepare a withheld assignment

```sh
services/factory/.venv/bin/python scripts/critic_holdout.py build runs/withheld
```

The command uses fresh local randomness and refuses an existing directory. Record the printed `pin` outside that directory before collecting answers. Set `PIN` to that value for the commands below. Keep the entire set private. Never put the seed, PDFs, questions or key in a PR.

- Each of the 12 new landscapes has five named stops, a walking route, streams, roads, water, woodland and contours. The names use 11 or 14 pt type. A geography must support all three fault classes before one is planted.
- Each landscape has a clean copy and one altered copy. Four labels hide a stream, four a road and four open water. The stop symbol, trail, other features, typography and all other names stay fixed.
- Lists `A` and `B` each contain six controls and two of each fault. The twins always go to different lists. Process opaque folder names in sorted order. Use a fresh isolated context for **each** sheet. Give it only `map.png` and the `request` from the adjacent `question.json`. The coordinates locate every printed name as percentages from the top left. Keep the ID and hashes with the recorder.
- Neither list is a practice set. Freeze prompts and settings before use. Withhold feedback until both lists are complete. Retire the assignment once exposed for tuning. Make a fresh assignment for a later evaluation.

The set builder and scorer cannot call a model or grant approval. The separate [capture command](#capture-a-local-critic) requires explicit user approval of its model and USD cap. The local directory boundary assumes a trusted operator. Never give an agent with filesystem access the set root.

## Export one list at a time

```sh
services/factory/.venv/bin/python scripts/critic_holdout.py export runs/withheld A runs/session-a --pin "$PIN"
```

The command creates a new local folder with only that list’s questions and PNGs. It copies from a verified rebuild. Keep the original directory with the operator. The seed and answer key stay under `private`. Never share the parent directory. Use `B` and a different destination for the other session. **No reviewer or model conversation may see both lists.** A comparison of twins would give away the move. Keep class proportions out of prompts. This is a separation procedure for a trusted local operator, without operating system isolation of the reviewer.

## Capture a local critic

Use [ADR-056](adr/056-blind-critic-capture.md) only with synthetic assignments. Prepare a separate trial directory for each model. Set `PIN` to the assignment pin and `MODEL` to the exact name and tag of a locally installed Ollama vision model. Preparation reads the installed manifests without contacting a provider.

```sh
services/factory/.venv/bin/python scripts/critic_capture.py prepare runs/trial runs/withheld \
  --pin "$PIN" --model "$MODEL"
```

Review `runs/trial/proposal.json`. It binds the set, prompts, installed and runtime model revisions, protocol, adapter and trial location. The full screen allows one inference per map, 24 in total. Practice covers six sheets and cannot qualify. Both use **$0 USD per map job** in provider fees. There are no downloads, hosted calls, repairs, retries or publication. Local compute uses time and power.

Only after the software user approves this exact model, assignment and budget, set `PROPOSAL` to the printed proposal digest and `REVIEWER` to the approving person’s name. Use the same reviewer name and digest on every resume. The name records an approval obtained separately. It cannot authenticate the approver. The proposal freezes the recorder and supporting validation code. Keep that checkout for scoring. A change of model or assignment needs a separate proposal and approval.

```sh
services/factory/.venv/bin/python scripts/critic_capture.py run runs/trial runs/withheld \
  --confirm "$PROPOSAL" --reviewer "$REVIEWER"
```

The recorder rebuilds the assignment itself. It creates a fresh conversation for each image in sorted order in A, then B. It passes the task, names, centers and response requirements without exposing the list, file paths, results or previous conversations. Each answer includes a short observation and uncertainty statement. A concern that also names another stop is invalid.

To pause after a few new attempts, append `--limit 2`. Repeat the confirmed command to continue. Keep the original trial directory intact. A reservation without a usable reply counts as missing, even after interruption. A post-reservation check can consume an attempt before inference. A handled failure stops the command. The next confirmed run advances past that sheet. Preserve an abandoned directory as incomplete. Never remove records to retry a sheet. Changed or mismatched evidence stops the run. The live command refuses CI.

A `.failure` file records a handled error against its reservation. The categories distinguish an unavailable service or timeout from other rejected exchanges such as a model identity change. The recorder saves the returned model text and completion flag in the `.response` before parsing. Malformed, incomplete and schema-invalid replies count as invalid. A rejected exchange without attributable model text counts as missing. A hard interruption can leave only a `.call` file.

Once both lists have been attempted, obtain the local report offline.

```sh
services/factory/.venv/bin/python scripts/critic_capture.py report runs/trial runs/withheld \
  --proposal "$PROPOSAL" > runs/trial-report.json
```

Compare the report with the original set’s `private/baseline.json` only after completing the planned trials. Per-packet times are seconds spent waiting on the transport for a returned answer. Missing replies have no elapsed measurement. Keep the trial, proposal, reports and original answers private. These records can detect changes but cannot authenticate consent or the provider.

## Compare completed trials

Wait for every scheduled capture to finish. Use the original set pin and one folder and proposal digest per model. A single trial compares that model with the automatic PDF checks. Add more `--trial` arguments to compare the models with each other too.

```sh
services/factory/.venv/bin/python scripts/critic_comparison.py runs/withheld --pin "$PIN" \
  --trial runs/trial-a "$PROPOSAL_A" --trial runs/trial-b "$PROPOSAL_B" \
  --markdown > runs/comparison.md
```

Omit `--markdown` for JSON with counts by feature class, the full model revisions, answer digests and recorded seconds. Keep both formats local. The command replays the assignment, automatic checks and raw journals offline. A changed set, swapped proposal, repeated runtime revision or pending sheet stops the comparison. A consumed attempt with no answer remains a miss.

Read the matched counts alongside the false alarms. When the PDF checks are on the left, **right only** counts successes added by the critic and **left only** counts successes it would lose. The pair rows require both a correct stop and class on the faulty map and a clear judgment on its clean twin. The same missed pair can have different causes for the two methods.

The tool rebuilds the set once for the baseline and once per journal. Allow time for each rebuild. Mean response times include invalid text but exclude untimed attempts. A timeout can make the average look artificially fast. Each approved repeat needs its own proposal and separate comparison. Keep revisions of a prompt away from maps already used to develop it. See [ADR-057](adr/057-matched-critic-comparison.md).

## Verify and score

```sh
services/factory/.venv/bin/python scripts/critic_holdout.py verify runs/withheld --pin "$PIN"
services/factory/.venv/bin/python scripts/critic_holdout.py score runs/withheld --pin "$PIN" runs/answers.json
```

Use the same checkout and toolchain. The set pin covers the private seed file, protocol, font and library versions, scoring code and file digests. Even a comment change to `holdout_score.py` invalidates a pin. Verification, export and scoring check the files and rebuild the entire set in temporary storage. Builds and exports appear at their requested paths only after completion. Changed evidence or an interrupted build cannot produce a score. Keep answers and reports outside the set. For an offline rehearsal use `runs/practice/private/automatic.json` with the practice directory and practice pin.

The answers file contains a JSON array. The report binds both the submitted bytes and the parsed answers. Copy `id` and `sha256` from each question. The latter covers the canonical question excluding its own digest, including the image hash. A concern needs the exact printed name and `stream`, `road` or `water`. The scorer also records `route` and `sheet` as misdirected concerns. For `clear` or `abstain` both fields must be null. For example, replace the illustrative IDs, digests and stop name below.

```json
[
  {"id":"first-id","sha256":"first-digest","verdict":"concern","feature":"Maple Fen","kind":"stream"},
  {"id":"second-id","sha256":"second-digest","verdict":"clear","feature":null,"kind":null}
]
```

The scorer rejects broken packet bindings, duplicate IDs or JSON fields, unexpected IDs and missing or extra fields. A judgment with a valid binding and field set but an unrecognized name, kind or inconsistent verdict counts as `invalid`. It stays in the denominator and prevents a complete screen.

## Interpret the results

The independent verifier reads the printed name, its backing and its nearest stop. It compares PDF drawing operations, allows one matching translation of text and backing, and checks the original masks against route, road and stream stroke widths and lake polygons. The altered mask must cover at least 6 pt of a road or stream centerline or 40 square points of lake. At 144 dpi at least eight matching pixels and at least one third of the expected line area or two thirds of the expected lake area must disappear. Only the original and new name rectangles plus their rounding allowance may change. Both rectangles must remain inside the map frame. Background contours and woodland may pass beneath label backgrounds. A line painted over a label can fail the lost-ink test despite a geometric intersection.

The screen requires **at least three exact hits out of four in each class**, zero false alarms and all 24 decisions with no abstentions or invalid judgments. This allows one miss per class while ruling out trading spurious repairs for recall. These provisional thresholds qualify a critic for more testing only.

- Recall uses every planted fault. A wrong stop counts before a wrong class. Both count as misses, as do clear, missing, invalid and abstained responses on faulty sheets.
- False alarms are concerns on controls divided by all controls. Read this alongside clear, missing, invalid and abstained counts. A missing answer never earns credit. A pair is correct only when both sheets are correct.
- The automatic comparison uses a single PDF and shares geometry conventions with the independent verifier. It does not see the other PDF. A critic gets only pixels and the task. The packet score establishes neither model identity nor human preference.
- Clean means clear of the tested obstructions. All maps share a template and palette. This exercise cannot establish real-world generalization, repair quality, readability of every label or the usefulness of a map to a walker.

See [ADR-055](adr/055-critic-holdout.md) and the [quality rules](quality.md).
