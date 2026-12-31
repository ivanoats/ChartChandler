# Active Meridian Reach worker

> Names that start with `runs/` refer to proofs on the maintainer's Mac. They are not in this repository.

Open `review.html` in the diagnostic proof (`runs/candidate-6a3ed72a51`). Expand **Worker evidence** to see the resumed and uninterrupted jobs for each medium. Follow **Independent QA** for each job's own findings. The paired report answers questions that require both media or multiple runs. The form downloads notes locally. It cannot approve a job.

## What the worker ran

Each approved synthetic draft went through the same seven checkpoints. The input is still the registered MapSpec and separate synthetic test approval. S9 documents are evidence only.

| Checkpoint | Evidence | Condition for continuing |
|---|---|---|
| Source | Original snapshot and source metadata | Known fixture, rights, CRS and digest |
| Design | Existing design plan | Approved source and route hierarchy |
| Selection | MapPlan, intent ledger, source manifest, reference catalog, style profile and design plan | All six validate and reference the same job, approved inputs and frozen style |
| Render | Native PyQGIS exports or offline MapLibre bundle | Exact committed selection and approved source |
| Candidate | Manifest of the actual render, attempt, files, tools and fonts | File inventory and hashes match the render |
| Evaluate | Original independent report | The evaluator inspects the recorded candidate |
| Evidence | v0.3 QA report | Every observation matches the original report, with visual review still open |

The final worker state is BLOCKED. Examine the terminal event and all seven checkpoints to distinguish the expected review stop from a failed validation. No repair, approval, publication or final v0.3 run manifest follows from this experiment.

## Reproduce locally

Use the [workspace setup](../README.md#set-up-the-workspace), local Chromium and [pinned native QGIS](../tests/renderers/print/README.md). Run from the repository root with the factory environment active. Each benchmark prints a fresh directory. Substitute those paths for the recorded pair below.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
python scripts/benchmark.py --example fictional-print --pending
python scripts/benchmark.py --example fictional-web --pending
export CHART_PENDING_PRINT_RUNS=runs/benchmark-uchwy44f
export CHART_PENDING_WEB_RUNS=runs/benchmark-46oaw9xe
chart-chandler proofs "$CHART_PENDING_PRINT_RUNS" "$CHART_PENDING_WEB_RUNS"
python scripts/benchmark_records.py "$CHART_PENDING_PRINT_RUNS" "$CHART_PENDING_WEB_RUNS"
node scripts/proof-smoke.mjs runs/candidate-6a3ed72a51
python scripts/worker_faults.py
```

The full regression suite also exercises the original four-stage worker. Keep the two benchmark generations separate.

```sh
export CHART_PRINT_RUNS=runs/benchmark-p5fhpugs
export CHART_WEB_RUNS=runs/benchmark-r4r5rnr1
CHART_CHANDLER_NATIVE=1 python -m unittest discover -s tests -v
```

## Results and limits

Each medium had one interrupted and one uninterrupted render. Both interrupted jobs resumed without rerendering. Repeated print pixels and web files matched. All five shared positions agreed with zero measured error and the two print crossings were within 0.17 m of the browser crossing. Individual reports retain RUN-01 and VIS-01 as unverified, plus GEO-03 on web. The comparison resolved RUN-01, GEO-02 and GEO-03. VIS-01 remains open.

The record export (`runs/pending-d7dr76uj`) and proof folder hold the same eight records and style reference per job. The export identifies its origin as `worker`. The retrospective export path remains available for old jobs. The browser fallback fonts remain unpinned.

Seven real browser job interruptions (`runs/worker-faults-j54dsr5m`) covered four recoveries after directory rename, cancellation, a changed design and a ten-byte partial GeoJSON write. Only the partial write needed a retry. The abandoned bytes remain isolated in staging. The separate runner tests injected exits during all five callbacks from selection onward and before and after each rename. Neither an expired budget nor a stale approval could authorize a retry.

The comparison accepts only the fixed four-job trial. Fault exercises use separate ledgers. No human identity was simulated for final approval. Live reviewer authentication and decision recovery remain open under [ADR-018](adr/018-pending-worker.md).
