# Phase 7.6 public screening protocol

A6 froze the public cases, repetitions and maximum error counts in [agent-trials.json](agent-trials.json) before the first rehearsal. Any change invalidates older result sheets. These are development controls. Keep independent holdouts out of the checkout and out of all producer prompts. The public rehearsal supplies no holdout, live model, manual intake timing or blind preference evidence.

From the checkout with the factory environment active, run the offline rehearsal in a new scratch directory.

```sh
python -m chart_chandler.evaluate.agent_trials --template
python -m tests.acceptance.rehearse_agent_trials runs/trial-check
python -m chart_chandler.evaluate.agent_trials --runs runs/trial-check --trials runs/trial-check/trials.json
python -m unittest tests.acceptance.test_agent_trials
```

The rehearsal builds one rules row with local extraction, two independent synthetic print jobs, test approvals and no paid calls. It times planning through rendering and worker checks. Its cost is zero. Keep the scratch directory local. The scorer opens the supplied factory ledger read-only. Use only a trusted local ledger.

## Recording observations

Use one template row per condition and repeat. Retain the protocol hash. Remove entire unobserved rows. Every recorded row needs all five briefs and two different print jobs. Save each brief output before corrections. Supply the saved brief JSON or a manual transcription with `requirements`, `questions` (missing field IDs) and `unsupported` (quoted requests). Record the job ID, elapsed seconds and observed human seconds per map. Leave unknown human time null. The scorer rejects repeated job IDs within one file. It cannot detect reuse across files. Combine all rows into one file before comparing conditions.

The four condition labels describe experimental assignments. Only the worker portion is observable. Rules and team-without-review both use jobs without visual turns, so the scorer cannot verify which assignment produced them. Single and team require agents-2 records. Single also requires one observed model identity per job. The report checks observed names against the grant, binds the images, and lists the recorded turn identities. It cannot authenticate a provider, attribute an upstream design to a model or prove a four-agent rollout. Even a complete rehearsal grants no release or spending authority.

## Reading the report

- Each requested need counts separately. A substituted value counts as missing and invented. Unsupported requests must appear in the reported limitations.
- Independent checks cover the print PDF, raster, source and applied treatment. RUN-01 and VIS-01 must remain unverified. Variety means the checked palette, type or frames differ across the two tasks. Human preference remains open.
- Review uses positive-area label collisions and a separate stream visibility proxy. Both tasks concern streams. Flag a name when its measured box covers more than one type size of stream centerline. This approximates hidden detail, without judging the reader's ability to trace a stream. The unit tests plant one collision or one stream conflict against a clean copy.
- Report detections by sheet and feature. A hit means correct localization only. The scorer does not interpret the prose diagnosis. Each attempt counts separately. Every condition counts collisions in both `automatic_hits` and `faults_found`. Subtract the former from the latter for additional critic hits. The visual critic only sees sheets after blocking checks pass. Abstentions leave targets missed.
- Count new defects after every attempted move, including rejected moves. Count resolved and residual defects against the selected candidate. Preserve the prior candidate for ties, lost coverage, fresh concerns or claimed gains on identical images. A print can pass the factory checks and still exceed the trial limits.
- Compare each condition with the corresponding rules repeat. Missing results remain unobserved. A retention decision requires withheld cases, real operator time, blind judgments and actual model comparisons against the alternatives in the implementation plan.

## Paired local screen

Score a local trial directory offline once its writer has stopped. Substitute the directory containing its approved proposal for `DIR`.

```sh
python -m chart_chandler.evaluate.agent_screen --runs DIR/ledger \
  --activity DIR/activity.json --proposal DIR/proposal.json DIR/schedule.json
```

The schedule predeclares both Juniper Wash tasks and both conditions for every repeat. Rules handle upstream work in both conditions. One local model handles critique and repair in the experimental condition. Compare the reported proposal hash to the one approved before capture. Supplying the proposal checks the repeat count, model, protocol and exact MapSpec hashes. The scorer never calls a model or grants permission.

- A null job ID keeps a planned slot visible. Every assigned job must occur exactly once in the dedicated ledger and schedule. An activity entry or worker start counts as an attempt, including failed captures. Activity and elapsed time are operator records. Without the activity file, a capture that failed before its worker started looks queued. The time summary gives its own denominator.
- Independent measurement requires a completed, intact worker record. Invalid evidence and partial jobs remain in coverage. They supply no quality score. A measured job may still lack an eligible candidate. The scorer counts every sheet critique across all attempts, including discarded candidates. An abstention on a discarded sheet still contributes to the job’s abstention count and earns no hit. The job is marked `abstained` when every critique abstains and `partial-abstention` when only some do.
- Each pair must contain a rules control and a local review and repair job for the same case and repeat. Every pair stays visible. Only the selected candidates with identical input hashes contribute to the difference in remaining conflicts. Negative values mean fewer remaining measured conflicts on the local candidate. An abstention does not remove a pair. Compare the number paired with the number planned before interpreting any difference. Even complete paired coverage leaves the full Phase 7.6 matrix, independent human evidence and model retention decision open.
