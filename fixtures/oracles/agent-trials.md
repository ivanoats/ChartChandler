# Phase 7.6 public screening protocol

A6 froze the public cases, repetitions and maximum error counts in [agent-trials.json](agent-trials.json) before the first rehearsal. Any change invalidates older result sheets. These are development controls. Keep independent holdouts out of the checkout and out of all producer prompts. No holdout, live model, manual intake timing or blind preference evidence has been collected.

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
