# Inspect agreement on a synthetic atlas

Use generated scores only. This procedure exercises storage and comparison on a copy of a trial registry. It collects no human responses. The nine dimensions and provisional thresholds come from [rubric version 1](../spec/rubric/rubric-1.json).

## Reproduce a disagreement

After [workspace setup](../README.md#set-up-the-workspace), run the following from the project root. The trial creates fresh print and web jobs. For a completed trial, set `source_dir` to the path printed on its first line.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
mkdir -p runs
export CHART_CHANDLER_ROOT=$(mktemp -d runs/rubric-XXXXXXXX)
python scripts/review_trials.py > "$CHART_CHANDLER_ROOT/trial.log"
source_dir=$(head -1 "$CHART_CHANDLER_ROOT/trial.log")
cp -R "$source_dir/runs" "$CHART_CHANDLER_ROOT/runs"
job=$(jq -er .print.clean "$source_dir/jobs.json")
for reviewer in control-a control-b; do
  file="$CHART_CHANDLER_ROOT/$reviewer.json"
  chart-chandler rubric-template "$job" --reviewer-id "$reviewer" --round 1 |
    jq '.scores |= map_values(2) | if .reviewer_id == "control-b" then .scores.visual_hierarchy = 0 else . end' > "$file"
  chart-chandler rubric-record "$job" "$file" --synthetic
  chart-chandler review-status "$job" --rubric | jq '.synthetic_rubric.agreement.artifacts[0].status'
done
chart-chandler rubric-report "$job" --seed 731 | jq '.agreement.pairs[0].dimensions.visual_hierarchy'
```

After the first score the status is **reliability unmeasured**. After the second it is **unresolved**. The reviewers differ by two steps on visual hierarchy. One pair on one artifact cannot establish reliability across a population. Its interval is null. The original review retains its state and receipt.

## Read a report

Pass several distinct job IDs to `rubric-report` to measure a fixed pair across artifacts. Inspect `records` for the original generated scores, `agreement.artifacts` for differences and missing dimensions, and `agreement.pairs` for estimates, 95% intervals and sample counts. Each round starts a separate comparison. Each candidate revision needs fresh templates. Jobs without scores appear under `unscored`.

Score 0 for failure, 1 for revision or 2 for meeting the purpose. Supply at least one score. Remove unknown dimensions from the scores object rather than assigning a default. For inapplicable terrain or edge matching, remove the score and give a specific reason under `not_applicable`. A contour layer or multiple sheets makes the corresponding dimension applicable.

Score entry never returns another reviewer's values. Inspect the paired report only after generating both submissions. All identities are local pseudonyms. The [measurement decision](adr/033-rubric-reliability.md) explains weighting, missing observations and the limits of these controls.
