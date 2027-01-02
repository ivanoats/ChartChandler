# Diagnose a worker failure

Run from the [configured checkout](../README.md#set-up-the-workspace). The CLI uses the same `CHART_CHANDLER_ROOT` as the worker.

```sh
chart-chandler status JOB_ID
chart-chandler events JOB_ID
```

For an exception, look for `failure.stage`, `type`, `message` and `diagnostic`. The last field names a file directly under `runs/JOB_ID/`. It contains up to 32 stack frames with package-relative locations and line numbers. External frames omit names and paths. A null filename means the file could not be saved. Check permissions, free space and whether this job has already reached eight diagnostic files. The original exception class or its safe category is still available in event detail. A normal stop for human review has no failure trace.

If a web check reports that Chromium could not start, check `CHART_CHROMIUM` or install the Playwright browser from the checkout. Rerun the check before relying on the output. A missing browser leaves the check unverified.

## Upgrade a registry

Stop older workers and back up the complete registry before switching versions. The first writable open upgrades each compatible database automatically. Existing checkpoints, approval records and reviews remain in place. For an unsupported version, use the worker that created the file. For an incompatible schema, recover a known good backup. Do not manually reset SQLite's version flag. Open sealed evidence through the original read-only evaluation tools.

## Preview interrupted enqueues

```sh
chart-chandler prune
```

Upgrade or stop all earlier workers first. Older versions do not share the enqueue lock. Use local storage on one host only. Network filesystems are unsupported.

The default command only reads a current ledger. It reports protected IDs as a count, candidate folders, their immediate entries, file bytes and a preview pin. It never initializes or migrates a registry. If an enqueue is in progress, retry after it finishes.

Only a worker UUID directory with an empty `attempts` folder can qualify. An empty `staging` folder and single-link input files named `spec.json` and `approval.json` are the only other permitted entries. Check the preview carefully. A match describes the shape of an interrupted enqueue, and cannot prove who created those files. Any job row, event or owner receipt protects the ID, including cancelled and failed work. Review exports, studies and other trees are outside this scan.

Only after the operator authorizes removal of every listed folder, pass the exact pin from the preview.

```sh
chart-chandler prune --confirm PIN
```

The worker checks the ledger and fingerprints again. A changed candidate invalidates the preview. Stop other software that writes to these folders first. Removal uses individual files and empty directories only. If interrupted, preview again. See [ADR-065](adr/065-worker-maintenance.md).
