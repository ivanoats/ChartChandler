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

Register the draft with `chart-chandler draft runs/plan/print.mapspec.json`. Follow the [existing review and approval procedure](proposal-trials.md#prepare-a-review) for that exact draft. After separate authorization, use the resulting approval ID. The proof uses the same local atlas fonts as the print worker.

```sh
chart-chandler ai-proof APPROVAL_ID --model qwen3-vl:4b --output runs/proof
```

Specify `--critic-model NAME:TAG` for a second installed vision model. Otherwise both roles use the same weights. Each critic call receives one PNG and the audience and task in a fresh context. No producer reasoning, previous criticism or QA findings enter that call. The roles can share biases. The local adapter uses loopback port 11434, checks the model digest around each turn, and limits requests to 512 generated tokens and a 120-second socket timeout. A missing model, invalid output or timeout stops the experiment. A partial folder without a summary is incomplete.

Open each `attempt-N/render/atlas.pdf` and compare it with `attempt-N/qa.json`. The producer sees the findings and the measured label failure. It can stop, try other positions or allow leader lines. Each strategy can run once, up to two changes. Other failures block repair. Visual concerns alone go to the reviewer. A fresh report is required after every render.

`summary.json` lists decisions and issues. `advice.json` records raw input, prompts, responses, model identity and digests. Treat it as private, untrusted evidence. The proof cannot write acceptance, satisfy VIS-01 or RUN-01, or publish. Run the [normal worker](proposal-trials.md) separately for a durable job. It retains its deterministic repair policy and may produce different sheets.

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
