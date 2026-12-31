# Run a paired local trial

This opt-in experiment compares two synthetic Juniper Wash print tasks. Each repeat runs a rules-only control and the same approved MapSpec with one local model for review and label repair. The upstream designs are held constant. The [public protocol](../fixtures/oracles/agent-trials.md) defines the controls and screening measures.

## Propose before calling a model

Use the [checkout environment](../README.md#quickstart), activate `services/factory/.venv` and use a new directory under `runs/`. Choose a local vision model already installed in the default Ollama library. Replace the example name and tag with an installed model. The proposal reads manifest files only.

```sh
mkdir -p runs
python -m chart_chandler.agents.local_trials propose runs/juniper-screen \
  --model MODEL:TAG --repeats 1
```

Review `proposal.json`, `sketch.mapspec.json` and `walk.mapspec.json`. Confirm the full printed SHA-256, the two drafts, number of repeats and the installed model. Each live map job costs **$0 USD in provider fees**, with at most eight inference calls across critique and repair and two placement changes. Three repeats mean six live jobs and six controls. Local compute takes time and power. This command cannot authorize hosting, spending, map approval or publication.

## Run only with the software user's explicit approval

The approved local Ollama service must already be available on this computer. Replace the placeholders only after the software user has approved the exact proposal.

```sh
python -m chart_chandler.agents.local_trials run runs/juniper-screen \
  --sha256 PROPOSAL_SHA256 --reviewer 'YOUR NAME' --confirm-local-trials
```

Use `--limit 2` to stop after the first pair. Repeat the same approved command without the limit to continue. That confirmation covers the control drafts and the local jobs’ draft and replay approvals. Only the trial receipt permits local inference. The command refuses to run in CI. It records the named reviewer without authenticating them. After an interruption, the command can recover an unstarted job from its enqueue record. It reserves each call before inference and reuses a saved answer or an intact matching response. A reservation with no valid response stops that slot. Cancellation or an expired job deadline stops subsequent calls. An active worker lease pauses the command. After the lease expires, repeat the same command to resume replay without capturing again. Finished or failed slots remain in the record. Preserve the entire directory after an interruption. A disagreement between the schedule and ledger requires investigation. Never clear a reservation to force another call.

## Score without model access

After the run stops, open the comparison locally. The report links to the exact selected PDFs and both sheets, and keeps model observations collapsed until you open them.

```sh
python -m chart_chandler.agents.local_report runs/juniper-screen
# Open runs/juniper-screen/index.html
```

To score the whole schedule separately, use the independent evaluator. Missing jobs and failures stay visible.

```sh
cd runs/juniper-screen
python -m chart_chandler.evaluate.agent_screen --runs ledger \
  --proposal proposal.json --activity activity.json schedule.json > report.json
```

Only pairs with two selected candidates from the same input contribute to the comparison. An abstention still counts even on a discarded attempt. A negative `delta_unresolved_faults` means fewer measured problems in the selected local candidate. Check the selected PDF hashes to distinguish changed maps from different commentary on identical maps. The automatic checks count overlapping names. An additional probe flags a stream centerline hidden by a label for more than one type size. It is a proxy for lost detail. A matching sheet and feature alone earns a localization hit. No score establishes the quality of the prose, reader success or readiness for public use.

The printed time includes capture, independent checks and fresh replay for the local arm. Repeats of the same two tasks are not independent geographies. Keep the ledger, answers, images and judgments private. See [ADR-047](adr/047-local-agent-trials.md) for the consent, transport and recovery boundaries.

## Compare stream placement

To try placement alone in Studio, open **Plan a map**, select **Waterways**, then open **Media, layout and scale limits**. Choose **Print** and check **Keep labels clear of streams**. Inspect the proposal and download the draft MapSpec. The control is off by default. Planning a map starts no model calls.

For a paired trial, use a new directory for each installed model. This proposal reads only local files.

```sh
python -m chart_chandler.agents.local_trials propose runs/stream-screen \
  --streams --model MODEL:TAG --repeats 1
```

Review the four MapSpecs. Alder Fork uses two color sheets at 1:20,000 with 11 pt labels. Basalt Brook uses two monochrome sheets at 1:30,000 with 14 pt labels. The reference draft uses ordinary placement. The other draft requests stream clearance, which permits short leaders on the first pass. Both versions preserve the features and type sizes.

Each repeat schedules four local jobs and four rules controls. The model can review or repair each of the four drafts. Each local job permits eight calls and two repairs at $0 USD in provider fees. Obtain explicit approval for the entire proposal and use the same run and report commands above with the new directory, digest and reviewer. Never reuse a prior decision for a different proposal.

The [new protocol](../fixtures/oracles/agent-streams.json) asks the critic to choose from printed names on the current sheet, with text centers derived from the PDF. The positions locate names, without revealing geometric measurements. A cited name inconsistent with the selected target counts as an abstention. Compare only successfully measured jobs. Inspect where the model missed a target, chose another feature or raised a concern on a sheet without a measured target. Each sheet allows one finding.

Read `placement_pairs` for changes from reference to stream-aware placement within each method. Only selected PDFs contribute to these differences. An attempted repair still consumes a slot if the PDF stays identical. Look for `unchanged_repairs` in the counts and check individual attempts before crediting a repair. Negative values mean fewer measured problems. Read `pairs` for the local model’s effect within one draft. A selection on only one side leaves the comparison incomplete. The renderer records `stream_clearance_fallback` in its version manifest when it relaxes the stream constraint or retains the previous placement. Each entry gives the page, placement mode, reason and outcome. A `limited` search ran out of its node budget. Other reasons mean the candidate pool had no suitable position. Neither establishes that the map is impossible to label. See [ADR-048](adr/048-stream-clearance.md) for limits.
