# Review and repair a synthetic print map

Use the [local setup](../README.md#quickstart) and activate `services/factory/.venv`. These steps use local rules and saved answers. They cannot call a provider, publish a map or approve cartography. Keep the examples under an ignored local directory. The registration and approval steps below are for the person reviewing the map.

## Start with a paragraph

In Studio, open **Plan → Start from a brief** and try the example. Inspect the quotes, answer questions, correct the form and confirm. Studio and the command line send the same requirements to the planner. The English reader recognizes a limited vocabulary for Copper Vale and Juniper Wash. A draft can contain mistakes.

Studio saves each paragraph and its answer in `runs/brief-answers` under the local factory root. Keep this folder private. Studio reuses an answer only for the same request and reader revision. A change to the reader rules gets a separate record. Keep the original software revision for replaying older answers.

Studio stops adding files at 256 entries. Existing answers remain available. If the folder fills up, move older files to a private archive outside the folder. If Studio cannot verify a saved answer, move just the file named in the alert to that archive. Retry **Draft requirements** with the same paragraph or return to manual entry. Studio never replaces a saved answer automatically.

```sh
mkdir -p runs/demo
echo 'Help families locate woodland along the trail in Juniper Wash. Use three printed pages.' > runs/demo/request.txt
chart-chandler agent-brief runs/demo/request.txt --output runs/demo/reader
```

Read `brief.json`. Exit 1 means clarification is needed. Edit the paragraph and choose a new output directory. On success review `requirements.json` before submitting it. For a replay pass `--answers` with the previous `answers` folder. Use a fresh destination for a different input.

```sh
chart-chandler propose runs/demo/reader/requirements.json > runs/demo/plan.json
chart-chandler agent-design runs/demo/plan.json --output runs/demo/design
```

Review `designs.json` and the numbered MapSpecs. Option 1 preserves the confirmed answers. The other choices can propose large type or a monochrome treatment. They list each addition separately. The planner keeps the source, page frames, scale, route and names fixed. Compare the type, rationale and palette ΔE00 values. A difference in a palette does not prove legibility. To measure the marks after rendering two choices from one offer, run `chart-chandler agent-compare DESIGNS_FILE JOB_A JOB_B`. E3 uses the verified print artifacts.

## Rehearse a known repair

For the scripted example start from the two-sheet workshop request **instead of** the paragraph above. It uses different geometry and typography. The script fits this particular print option.

```sh
mkdir -p runs/demo
chart-chandler propose examples/intake/workshop.json > runs/demo/workshop.json
chart-chandler agent-design runs/demo/workshop.json --output runs/demo/workshop
chart-chandler draft runs/demo/workshop/option-1.mapspec.json
chart-chandler review DRAFT_ID
```

If you accept that exact specification, replace the placeholders with the displayed ID, digest and your name. Use the resulting approval ID to preview both proposed models and the combined cap.

```sh
chart-chandler approve DRAFT_ID --sha256 SPEC_SHA256 --reviewer 'YOUR NAME'
chart-chandler agent-budget APPROVAL_ID --design runs/demo/workshop/designs.json > runs/demo/budget.json
cat runs/demo/budget.json
```

The default proposal is `scripted-critic` and `scripted-repair` at **$0 per map job**. To plan a comparison, give `--critic-model` and `--repair-model` together and optionally `--max-cost-usd`. Named models default to a suggested $3. The whole-dollar presets are 3, 5, 8, 13, 21, 34, 55, 89 and 144 USD per map job across roles and attempts. The software user approves both names and the total. A changed proposal requires fresh confirmation. A positive amount records a non-executable decision on stdout. No money is reserved or spent.

For the zero-cost workshop only, after reviewing the proposal and its SHA-256, confirm it and use the returned `grant.id`.

```sh
chart-chandler agent-confirm runs/demo/budget.json --design runs/demo/workshop/designs.json \
  --sha256 PROPOSAL_SHA256 --reviewer 'YOUR NAME' --confirm-user-approval
chart-chandler agent-rehearse GRANT_ID examples/agents/visual.json --output runs/demo/answers
chart-chandler enqueue GRANT_ID
chart-chandler work JOB_ID --answers runs/demo/answers
```

The rehearsal renders in scratch space and binds the six scripted answers to the exact requests and images. Rerun `work` with the same job and answers after interruption. A missing or invalid answer stops work. A review stop reports `BLOCKED` and exits 1. Inspect the status and prepare the unsigned packet. Record your own first impression before reading the agent summary.

```sh
chart-chandler status JOB_ID
chart-chandler prepare-review JOB_ID --output runs/demo/review
# Open runs/demo/review/review.html and inspect the print PDF first.
chart-chandler agent-summary JOB_ID
```

Paths in the summary are relative to `runs/`. Attempt 0 has measured conflicts. Attempt 1 tries alternate positions. The scripted critic reports that Willow Draw covers a stream on sheet 1 and abstains on sheet 2. Attempt 2 moves just that name and adds a leader. The independent checks run again. On a regression the packet can reference an earlier attempt. Use the packet’s binding for [human review](human-review.md). No review is recorded by these commands.

See the [independent screening protocol](../fixtures/oracles/agent-trials.md) for the baseline, blind comparisons still needed and limitations of the stream-interference measure.

## Rehearse concurrent reservations

The [budget rehearsal](adr/058-shared-budget-rehearsal.md) exercises the accounting that multiple workers would need. It has no network transport. Existing commands keep their current behavior. To run the rehearsal from a configured checkout, use the independent tests with a temporary registry.

```sh
services/factory/.venv/bin/python -m unittest tests.acceptance.test_budget_rehearsal
```

Four workers compete against one balance. For example, a $2 pool can cover only two requests for $0.666667 each. The third would exceed the pool by one millionth of a dollar. The tests also interrupt the caller after a reservation, reopen the registry, look up the receipt and verify that the hold is still counted.

For local simulations, `BudgetRehearsal(factory, total_usd)` sets the registry ceiling on first use. Use a disposable factory. Supply a positive planning decision and the original proposal digest to `reserve`, together with its role, exact model name, stable request digest, maximum cost in millionths of a dollar and any original design offer. Retain the same request digest when recovering the same attempt. Use `lookup` with the draft approval ID and request digest to recover the receipt. Call `settle` only with a simulated final amount. Inspect held, spent and available amounts with `status`.

Save the exact planning decision before reserving. After a restart, reload that record. A second confirmation has a new timestamp and cannot recover the original decision.

On `DuplicateRequest`, look up the existing receipt. Verify its decision digest, role, model and ceiling before using it. A changed request or decision is a refusal. On `BudgetBusy`, wait for the writer and look up the request before retrying. A committed reservation remains held. An interrupted transaction that never committed leaves no receipt. A `simulated-` receipt is a lookup key visible to any trusted caller.

Do not use this simulation to dispatch a job or manage real funds. See [what would change on a server](architecture.md#what-would-change-on-a-server).
