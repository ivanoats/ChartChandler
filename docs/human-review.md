# Review a rendered atlas

> Names that start with `runs/` refer to proofs on the maintainer's Mac. They are not in this repository.

Start with the two-sheet Juniper Wash sketch workshop. The maintainer's copy is in `runs/human-proof-okdp6c6v`. Open `print/review.html` and `web/review.html` in a local browser. To make your own, run `python scripts/review_trials.py`. Each medium needs its own decision. The underlying drafts use synthetic test approvals. Neither worksheet confers permission to publish.

## Inspect and save

1. Check the audience and task against the [original request](../examples/intake/workshop.json). Open **Design choices** and **Independent checks**. Compare the ink treatment and woodland hatching with the requested monochrome output.
2. Inspect the PDF at actual size, including both sheet edges. In the web map try keyboard navigation, zoom and both sheets. Can a reader find the trail leaving cover near water? Look for ambiguous crossings, misplaced names, missing context and visual competition. See the [cartography guide](cartography.md).
3. Name the sheet and feature in each of the four observations. Explain the decision. A revision request also needs an actionable change and a way to check it. Approval requires complete measured evidence, including a matching recovered run. Rejection and revision remain available without that second run.
4. Use **Save notes** before leaving. Keep the original `review-notes.json` outside the folder. **Resume notes** on a fresh copy of the same page restores text only for that candidate and repeat. Choose **Request a revision** to reveal unfinished change text. Unsaved typing can be lost.
5. Choose a decision and download `decision.json` outside the folder. Inspect its contents before confirming. Keep the packet intact. Renaming the downloaded file is fine. Changing any file in the packet or adding files invalidates confirmation.

## Confirm locally

From the project root, [after setup](../README.md#set-up-the-workspace), select the registry containing these jobs. This example selects print. Substitute `medium=web` for web. The default factory uses the repository root for other projects.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
export CHART_CHANDLER_ROOT="$PWD/runs/human-proof-okdp6c6v"
medium=print
packet="$CHART_CHANDLER_ROOT/$medium"
job=$(jq -r '.binding.job_id' "$packet/template.json")
chart-chandler review-status "$job"
```

Only the local owner should run the next command, after reviewing the exact edition and checking the downloaded filename. It permanently records one decision under the local OS account. There is no HTTP write route for review.

```sh
chart-chandler record-review "$job" "$packet" "$HOME/Downloads/decision.json" --confirm-owner-review
chart-chandler review-status "$job"
```

| Review state | Meaning |
|---|---|
| `AWAITING_REVIEW` | No committed receipt. Resume saved notes or retry the same confirmation. |
| `REVISION_REQUESTED` | Read the request in `receipt.form.revision`. Check `successor` before preparing a new draft. |
| `REJECTED` | This candidate is closed. Its evidence and reasons remain available. |
| `REVIEW_APPROVED` | The owner accepted this benchmark candidate. The receipt carries the assessed QA. Packaging and release remain separate. |

If the process stops before returning a result, check `review-status` first. Repeating an identical confirmation by the same account returns the original receipt and timestamp. A different decision is refused. A validation error means the evidence or input could not be trusted. Keep the files for investigation. The worker's `status` continues to show `BLOCKED` and its original pending report remains intact.

## Answer a revision request

Change a copy of the original requirements in light of the request. Review the regenerated proposal before registering its response. Keep the same source and medium. The factory cannot tell whether prose feedback has been adequately addressed. A person must check the result.

```sh
out=$(mktemp -d runs/revision-XXXXXX)
chart-chandler propose revised-requirements.json --html "$out/design.html" > "$out/proposal.json"
receipt=$(chart-chandler review-status "$job" | jq -er '.receipt_sha256')
chart-chandler revision-draft "$job" "$out/proposal.json" --receipt-sha256 "$receipt" \
  --response "Describe what changed and how to verify it" > "$out/draft.json"
chart-chandler review "$(jq -r '.id' "$out/draft.json")"
```

One request can have one linked response. Retrying the same proposal and response returns the same draft. The registered draft starts at `NEEDS_APPROVAL`. Follow [draft review and execution](proposal-trials.md#prepare-a-review) separately. Open a fresh packet for the resulting job. It shows the prior request and the response, with blank observations and no decision.

## Export another completed planned job

Run `chart-chandler prepare-review JOB_ID --output NEW_DIRECTORY --repeat-job OTHER_JOB_ID` in the correct registry. Omit the repeat for a review limited to revision or rejection. Use a fresh destination outside all job trees. Open `review.html` locally. The CLI stages and checks the export before renaming it. If interrupted, inspect the target before retrying. A different software version may require a fresh export and reinspection.

## Reproduce the interruption tests

Use the pinned environment and Playwright Chromium. Run `python scripts/review_trials.py` and set `CHART_REVIEW_TRIAL_RUNS` to the new directory it prints. The script creates a separate synthetic registry and forces a process exit during each medium's render commit. It writes only unsigned packets. The tests copy this registry to temporary directories before simulating decisions.

```sh
node tests/renderers/web/human-review.mjs "$CHART_REVIEW_TRIAL_RUNS/print"
node tests/renderers/web/human-review.mjs "$CHART_REVIEW_TRIAL_RUNS/web"
python -m unittest tests.runner.test_human_review tests.runner.test_review_inputs tests.acceptance.test_human
```

[ADR-022](adr/022-candidate-review.md) covers evidence, local trust and durability. The original benchmark review, study authorization and publication gates are unchanged.

## Interpret the recovery record

In `history.json`, `true` means the job reconciled a durable rename, `false` means the ledger shows no interruption, and `null` means a retry or between-stage takeover alone cannot establish either control. Use fresh controls for new tests. Older ledgers cannot reveal previously unrecorded handoffs. The [S14 results](s14-recovery.md) explain what was tested.
