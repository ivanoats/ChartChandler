# Try the AI cartographer

This experiment takes a short English brief, prepares a proposal and, after separate approval, inspects rendered sheets and tries to fix overlapping labels. It runs outside the normal job queue. Use fictional data only. No automatic uploads, keys, paid model calls or publishing. See [ADR-037](adr/037-ai-proofs.md).

## Make a proposal

Use the [workspace setup](../README.md#set-up-the-workspace) and a running local Ollama with an installed model, or use the file exchange below. The CLI never downloads models. Use a new output directory for each run.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
mkdir -p runs
printf '%s\n' 'Make a two-page paper trail map of fictional Copper Vale for walk leaders. Show where each bend lies relative to the nearest stream. Use large type and prioritize detail.' > runs/brief.txt
chart-chandler ai-plan runs/brief.txt --model qwen3-vl:4b --output runs/plan
```

Include one source (Copper Vale or Juniper Wash), the audience, reader task, medium and page budget in words such as “two sheets” or “one page”. The planner checks the route and count against the text and submits the interpreted needs to the existing layout search. The model can misread the task, add preferences or miss constraints. Check the interpretation, proposed omissions, scale and type in `proposal.json` against the original. Revise the brief and rerun if needed. Questions stop the run before registration.

## Inspect a print proof

Register the draft with `chart-chandler draft runs/plan/print.mapspec.json`. Follow the [existing review and approval procedure](proposal-trials.md#prepare-a-review) for that exact draft. After separate authorization, use the resulting approval ID. The proof uses the same bundled atlas fonts as the print worker. The recorded experiments below predate the bundled typefaces and stricter leader checks. Their byte comparisons apply within each original trial.

```sh
chart-chandler ai-proof APPROVAL_ID --model qwen3-vl:4b --output runs/proof
```

Specify `--critic-model NAME:TAG` for a second installed vision model. Otherwise both roles use the same weights. Each critic call receives one PNG and the audience and task in a fresh context. No producer reasoning, previous criticism or QA findings enter that call. The roles can share biases. The local adapter uses loopback port 11434, checks the model digest around each turn, and limits requests to 512 generated tokens and a 120-second socket timeout. A missing model, invalid output or timeout stops the experiment.

Each answer is saved in a folder beside the output, such as `runs/proof-answers`, before it is used. If a run stops, repeat the same command. It rebuilds the proof and asks only for the missing answers. The output folder appears once the proof is complete. An answer that breaks its schema is saved too and stops the run again, so choose a new output name to start over. See [ADR-041](adr/041-saved-answers.md).

Open each `attempt-N/render/atlas.pdf` and compare it with `attempt-N/qa.json`. The producer sees the findings and the measured label failure. It can stop, try other positions or allow leader lines. Each strategy can run once, up to two changes. Other failures block repair. Visual concerns alone go to the reviewer. A fresh report is required after every render.

`summary.json` lists decisions and issues. `advice.json` records raw input, prompts, responses, model identity and digests. Treat it as private, untrusted evidence. The proof cannot write acceptance, satisfy VIS-01 or RUN-01, or publish. Run the [normal worker](proposal-trials.md) separately for a durable job. It retains its deterministic repair policy and may produce different sheets, unless you give it these answers as described below.

## Use the answers in a normal job

A finished proof leaves its answers in `runs/proof-answers`. A job can replay them with the durable worker, so the agents' choices become recorded stages of the job. No model runs. See [ADR-042](adr/042-agent-jobs.md).

```sh
chart-chandler approve-agents APPROVAL_ID --critic-model qwen3-vl:4b --repair-model qwen3-vl:4b --reviewer "YOUR NAME"
chart-chandler enqueue AGENT_APPROVAL_ID
chart-chandler work JOB_ID --answers runs/proof-answers
```

Use the approval ID from the proof and the same model names. The first command prints a second approval, which is a person's permission for those agents to work on that draft. It works for print maps without the stream and inset options. A missing answer or another model blocks the job. The job then stops for [review](proposal-trials.md#prepare-a-review) like any other. Its `choice` outputs hold `agent-run.json`, with each turn, finding and decision.

## Use a ChatGPT or Claude conversation

Replace `--model NAME:TAG` with `--exchange runs/turns` for either operation. This is a manual file handoff. ChartChandler does not call a hosted service. Only share synthetic packets you authorize.

1. The command returns `awaiting_reply` and identifies a request hash and folder. Start a fresh conversation for each request. Provide only that folder's `request.json` and, for the critic, its `sheet.png`.
2. Ask the assistant to follow the instructions in the request, treat input as data and return only JSON matching the provided schema. Save the response as the value of `answer` in a sibling `reply.json`. Replace the placeholders in this example with the printed hash, reported model and complete answer.
3. Rerun the same command. It reconstructs the proof from scratch, validates replies and pauses at the next missing one. Keep the same exchange and output paths. Use a new exchange for an independent trial. Attribution is self-reported.

```json
{"request_sha256":"HASH","model":"MODEL","answer":{}}
```

Exit 0 means a proposal or a proof awaiting human review. Exit 1 means questions, missing replies, escalation or blocked work. Exit 2 means a refused request. No exit code grants acceptance.

## First synthetic trial

On the local macOS build, Qwen3-VL 4B proposed two 1:20,000 sheets for the example above. A test-only registry supplied a synthetic approval. Independent QA found three overlapping pairs on sheet 1 involving Aspen Terrace, Quarry Steps and Copper Ford. The critic saw garbled text near Copper Ford but also questioned Rail Cut on sheet 2. The cartographer chose leader lines. The second render passed all nine automated checks. The critic still questioned the relationship between bends and streams at Mill Gate and Rail Cut. The explanation focused on Rail Cut despite the measured collisions being on sheet 1.

Replaying those six model responses through the file exchange reproduced both PDF hashes. This tests the handoff, not a second model. A vague workshop request produced questions. This one trial does not establish better design, reliable visual diagnosis or reader success. Owner review and the separate repeatability gate remain open.

## Repeat Copper Vale with Codex and Claude Code

This separate [benchmark](../scripts/copper_vale_cli.py) uses only the fixed fictional brief above. It leaves the ordinary worker, Ollama and manual exchange unchanged. The second command sends synthetic material to the providers and consumes account usage. Check plan limits and any enabled usage credits before running. No model calls occur on preview.

```sh
python -m scripts.copper_vale_cli
python -m scripts.copper_vale_cli --use-subscriptions
```

Use the factory environment from the repository root. The local trial used Codex CLI 0.179.0 signed in with ChatGPT and Claude Code 2.1.358 signed in with Claude Max. The script checks the sign-in methods, omits API keys and provider overrides from each process environment and makes no changes to account settings. These checks cannot establish the balance or prevent the account from consuming additional credits.

Codex receives the brief, then the measured failure and visual findings if repair is permitted. Each Claude Code process receives just the review instructions, response schema, reader task, sheet number and one PNG. It has no file tools, prior review, QA findings or producer explanation. CLI defaults select the models. The benchmark uses a temporary test registry and synthetic approval, never an owner receipt. It records model replies, candidate files and QA in a new local directory under `runs/`. A missing summary indicates an incomplete trial.

### Observations from the first paired run

On 2026-12-31 the CLIs reported `gpt-6.3-astra` and `claude-opus-5-6`. Two Codex turns and four separate Claude reviews produced the same initial and revised PDF bytes as the earlier Qwen trial. Claude identified all three crowded stop names on sheet 1. Codex chose leader lines. All nine machine checks passed after one revision. Human review and the formal repeatability gate remain open.

Claude also flagged a problem outside the label collision check. On sheet 1 the revised label backgrounds still interrupt streams at Aspen Terrace, Quarry Steps, Copper Ford and Rail Cut. On sheet 2 the backgrounds cleared the streams, but the Pine Flats marker still obscures a crossing.

| Stream length beneath label backgrounds at print size | Original | Revised |
|---|---:|---:|
| Sheet 1 | 26.9 mm | 27.3 mm |
| Sheet 2 | 21.0 mm | 0.0 mm |

For this diagnostic, intersect the blue vector stream paths with the union of the stop label rectangles on each page and convert points to millimetres. This measures overlap with translucent backgrounds. It excludes marker coverage and does not measure how much a reader can see. The nearest crossing lies about 5.46 projected metres from Pine Flats, or 0.27 mm at 1:20,000. These are observations on one brief. They do not establish model superiority or authorize wider repair.

### Stream visibility trial

To repeat the [stream review](adr/038-stream-review.md) with the same synthetic brief, run the following command from the repository root. As above, omit `--use-subscriptions` for a preview without model calls.

```sh
python -m scripts.copper_vale_cli --use-subscriptions --stream-review
```

On 2026-12-31 the new baseline matched the previous leader-line PDF byte for byte. Both sheets stayed at 1:20,000 with 14 pt stop labels. Codex received Claude Code’s independent findings along with per-sheet measurements. It chose to move labels, open stop symbols and draw streams over the trail. After fresh criticism, Codex chose a pale edge on the streams and fewer short leaders. Each render passed the nine automated checks. The loop used three Codex turns including planning and six independent sheet reviews.

| Across both sheets | Previous proof | Open rings | Pale edges |
|---|---:|---:|---:|
| Label backgrounds over streams | 4 | 0 | 0 |
| Stream beneath label backgrounds | 27.26 mm | 0 mm | 0 mm |
| Crossing samples showing stream color | 0/6 | 6/6 | 6/6 |

One crossing appears on both sheets. For each printed intersection of the trail and stream centerlines in the PDF, sample the corresponding PNG pixel. Count a match within 16 RGB units of the stream ink. The sample shows which color is on top. Readers could still infer a crossing on the earlier sheets from the visible approaches.

Claude still questioned the shallow crossing between Mill Gate and Aspen Terrace and the red trail bend under the Pine Flats ring. The second change gave the stream more separation at the cost of trail continuity. Claude judged downscaled sheets. Inspect those two areas at print size before choosing a treatment. Visual signoff remains open.

Replaying the recorded proof responses offline reproduced all three PDF files and all six sheet images byte for byte. This checks the renderer with fixed decisions. It leaves the formal repeatability gate open.

Inspect `proof/summary.json` for measurements, findings and decisions. Each `proof/attempt-N/` contains its own `qa.json`, PDF and sheet images under `render/`. These proofs remain local and advisory.

### Enlarged crossing trial

Use the same fictional brief and subscription checks as above. The [inset option](adr/039-crossing-insets.md) includes stream review and starts with the previous pale-edged map. Omit `--use-subscriptions` for an offline preview. Inspect `proof/summary.json` for the cartographer’s choices and the critic’s observations.

```sh
python -m scripts.copper_vale_cli --use-subscriptions --crossing-insets
```

On 2026-12-31 both runs started from a byte-identical copy of the previous PDF. In the first trial, only centered crops were available. Claude Code could locate both crossings but lost the next bend at Pine Flats even at 16×. The second trial gave Codex nearby trail and stream vertices, a choice of north, south or center framing, and smaller stop rings at moderate magnification. Each trial used three Codex turns and six separate Claude sheet reviews.

| Sheet | First revision in the second trial | Final choice and Claude’s assessment |
|---|---|---|
| Mill Gate to Aspen Terrace | 4× north. Claude spotted a gap where the lower bend left the frame. | 2× centered, 1:10,000, stream in front. One crossing was clear. The next bend still looked close enough to touch the stream. |
| Pine Flats | 8× south with the trail in front. | Retained at 1:2,500. Claude could place the crossing northwest of the stop and the next bend east of the stream. It questioned a separate crossing east of Gull Point. |

The Gull Point crossing fell outside the shallow-angle and stop thresholds. The cartographer could not select it. The projected source contains a single intersection with each of the three streams in question. A change in drawing order carries no information about a bridge or ford.

All three second-trial proofs passed nine machine checks and kept every label clear of streams. The final enlarged paths differed by less than 0.001 pt from the corresponding transformed main map paths. An offline replay of the recorded decisions reproduced three PDFs and six sheet PNGs byte for byte. Claude reviewed downscaled images. Both final sheets received concerns. Reader testing at print size and the formal repeatability gate remain open.

### Paired crossing trial

Run the [paired experiment](adr/040-paired-insets.md) with the same fictional brief and subscription safeguards. Omit `--use-subscriptions` for an offline preview.

```sh
python -m scripts.copper_vale_cli --use-subscriptions --paired-insets
```

On 2026-12-31 the trial reproduced the previous two-page PDF byte for byte. The original intersection test found just 5.14 pt of nearby stream east of Gull Point, below its 8 pt threshold. The new approach test found a continuous 7.50 pt stretch southwest of the crossing where the cased strokes could meet. The source trail crosses this stream once.

Claude Code independently described the ambiguity on the baseline. Codex kept Pine Flats at 8× and added a crop shifted southwest along the approach at 2.5×, keeping north up and drawing the trail in front. Claude saw the stream beside the trail without a second crossing. Codex then widened the crop to 2× to show more of the approach.

| Sheet 2 detail | Final scale | Claude’s reading |
|---|---|---|
| Pine Flats, violet circle | 1:2,500 | The crossing is northwest of the stop. The upper edge crops a bend on the western approach. |
| East of Gull Point, ochre square | 1:10,000 | The trail crosses between two nearby bends. The stream runs alongside it to the southwest. |

Claude questioned whether the locators describe the exact coverage of the details. They mark the crossing centers. It also noted the tight western crossing near Rail Cut and differing line order between the main map and details. Line order conveys no bridge or ford information.

All three proofs passed nine machine checks. The enlarged lines in both final windows matched transformed PDF geometry within 0.001 pt. Sheet 1 stayed byte-identical as a PNG. Offline replay reproduced all three PDFs and six sheet images. Independent visual and formal repeatability gates remain open. See `proof/summary.json` for each decision, measured approach and review.
