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

## Compare print designs

Use the two example briefs to compare locating crossings with reading woodland edges. Both cover Juniper Wash at 1:30,000 on two sheets. Review the request and plan before seeking alternatives. This command uses local rules, costs $0 and creates no job or approval.

```sh
mkdir -p runs/designs
for task in crossings woodland; do
  chart-chandler propose "examples/agents/$task.json" > "runs/designs/$task.json"
done
cat runs/designs/crossings.json runs/designs/woodland.json
```

```sh
for task in crossings woodland; do
  chart-chandler agent-design --explore "runs/designs/$task.json" --output "runs/designs/$task"
done
```

Open each **comparison.pdf** at 100% or print at actual size. Each column shows the same invented linework, the actual stop type and symbols, a small page diagram and the matching draft filename. The diagrams and sample marks illustrate choices. Check stop associations on the full map after rendering.

Read **designs.json** for the confirmed request, proposed additions, rationale, pairwise differences, repair limits and full draft hashes. The first choice reflects a task rule. Water prioritizes trail and stream separation. Woodland prioritizes land cover. An affirmative crossing cue breaks a tie in favor of water. Otherwise the priority is text on paper. The second choice tries a contrasting layout and the less separated qualifying palette. A requested large type size holds for every option. Other briefs may include a suggested enlargement.

The planner checks each layout and the agent checks name width and title fit. The provisional minimum reference differences in ΔE00 are 50 for ink and paper, 40 for route and paper, 18 for route and stream, 4 for land and woodland and 10 for land and water. Inspect the printed result even when all pass. Some stop names can obscure streams. Check the stream contact report before relying on a crossing.

Inspect `rejections` in the expanded offer for failed checks by edition and ink set. A rejected combination never removes a map feature. If all fail, there is no offer. A change to the approved scope or frames stops the comparison entirely. `proposed_additions` in this version contains the proposed fields, including the full revised needs list when type is enlarged.

Use a local folder that supports hard links. The CLI saves answers for replay and stages the PDF and drafts before linking them into place. Treat the set as incomplete until `designs.json` appears and the command succeeds. Retry an interruption with the same input and output directory. If the files have changed, use a fresh destination.

Use a standard print-only brief for Juniper Wash or Copper Vale. Leave edition settings to the design agent. For [joint clearance](intake.md#keep-names-off-roads-and-streams), include `water` in `needs` and set both `stream_clearance` and `road_clearance` to true **before** proposing the plan. Every alternative retains that requirement and uses classic placement. Omit the road option for stream-only placement. Neither setting can be introduced by a repair.

To exercise both tasks without a live model or a human decision, run `services/factory/.venv/bin/python scripts/compare_design_clearance.py` from the project root. The script uses a fresh synthetic test registry under `runs/` and requests water on both woodland variants. Each folder contains a specimen sheet, offer and `measurements.json` with paths to actual proofs, attempt history, per-sheet measurements and a diversity comparison. Standard designs may use different placement engines. Compare these as complete workflows. In each joint folder, `classic-first-prints.json` records a third set of diagnostic prints without clearance, holding classic placement and the other choices fixed. Compare their sheet metrics with the first joint prints. These controls stop before repair and review.

Omit `--explore` for the earlier design policy. To replay an expanded offer, keep the same software version, use `--explore --answers runs/designs/crossings/answers` with the original plan and choose a fresh output directory.

To select a draft, run `chart-chandler draft runs/designs/crossings/option-1.mapspec.json` with the chosen filename, then `chart-chandler review DRAFT_ID`. The person approves only that draft. If requesting agent work, pass the corresponding `--design runs/designs/crossings/designs.json` at both budget proposal and confirmation. Keep repair within alternate placements and leaders. For changes in type size, line weight, color or frame position, make a new draft for approval. On press clearance jobs the summary flags any concern left on the selected proof with `suggest_new_draft`, including when the last attempt was discarded. The workshop answers below apply only to the workshop. After rendering two choices from the same offer use `chart-chandler agent-compare DESIGNS_FILE JOB_A JOB_B` to compare measured marks. An E3 difference carries no preference or approval.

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
