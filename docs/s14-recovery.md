# S14 recovery results for planned atlases

The local interruption matrix passed on synthetic planned jobs. [ADR-024](adr/024-planned-recovery.md) records the worker and review changes. These tests establish repeatability of the local execution path. Human cartographic acceptance remains open.

## Process exits and races

The [runner matrix](../tests/runner/test_s14_crash.py) starts each case with an isolated copy of the same queued job. Small deterministic adapters make it possible to compare every byte with the control, including the stage manifests. A fresh worker takes over after the child dies. The test advances the dead child's lease expiry, preserving the job deadline.

| Boundary | Exits | Observed result |
|---|---:|---|
| Before rename, after rename and after checkpoint across 15 stages | 45 | Identical manifests and files, no second invocation of a completed stage |
| Before and after each of two repair transactions | 4 | One charge per repair and no lost attempt |
| Before and after the terminal review stop | 2 | Independent verification repeats where needed. Terminal replay changes nothing. |
| Immediately after claiming the job | 1 | Recorded handoff without a retry charge |
| Partial selection, candidate, evaluation or evidence | 4 | Only the unfinished callback ran again |
| Partial third render after two charged repairs | 1 | Blocked without a fourth render |

The [concurrency checks](../tests/runner/test_s14_races.py) cover competing workers, a stale callback returning after takeover, cancellation or withdrawal on either side of a rename, expiry during the move, invalid stage intents and invalid budgets. A moved file cannot become a visible checkpoint solely because it exists. The worker rechecks authority, deadline and lease before it publishes the checkpoint.

## Real print and web jobs

[Native trial records](../runs/planned-faults-2nqkhod1/results.json) · [Process log](../runs/s14-native.log) · [Trial script](../scripts/planned_faults.py)

Each medium used the [Copper Vale trail class](../examples/intake/trail-class.json) with one uninterrupted job and one job that lost six worker processes. The parent waited for each lease to expire naturally. The trial interrupted the selection and evaluation JSON writes at 13 bytes, exited after moving the render, candidate and QA evidence, and exited immediately after the first repair commit.

Each interrupted job retained 15 committed checkpoints and two partial staging files. It made 17 stage calls, including exactly two retries. Three renames were recovered without repeating the callback. A between-stage takeover consumed no retry. Two separately charged placement repairs took the total to four of five available charges. The preferred positions, alternate positions and leader lines matched the control at each attempt. Delivered files were byte-identical within each pair. Candidate identities and QA digests remained distinct. All four jobs stopped for review.

| Copper Vale evidence | Clean job | Interrupted job |
|---|---|---|
| [Print history](../runs/planned-faults-2nqkhod1/print/history.json) | `5c8aa7ca4d534198904a94e6ba7699ef` | `7b329e96f359419eb829f368f18af916` |
| [Web history](../runs/planned-faults-2nqkhod1/web/history.json) | `5bc621e4728c47e1b7461c8babad4990` | `89066079071f46c590e498ae07c78070` |

The Python trial rejects attempted socket connections, datagram sends and DNS lookups. The existing independent Chromium checker serves the page from memory and rejects unexpected requests and WebSockets. Additional negative controls reject remote inputs before DNS or process launch and reject nonzero, unknown and Boolean budgets. These are application-level tests. They do not certify isolation of every operating-system process.

## Evidence and review

A6 [independently inspected](../tests/acceptance/test_s14.py) 44 checkpoints across four fresh workshop jobs. The tests reconstructed the expected event sequence, recomputed the file hashes and checked each attempt against its own candidate and report. They rejected a substituted report with refreshed hashes, altered receipt observations, a modified event timestamp, stale draft authority, remote input and paid execution. Every review simulation used a temporary copy of the [new control registry](../runs/human-proof-osh65num/jobs.json).

[Decision tests](../tests/runner/test_human_review.py) terminate child processes on both sides of the SQLite commits for synthetic approval, revision request and successor draft. After interruption an identical submission returns the same receipt. A competing decision cannot replace it. A changed repeat artifact or withdrawn draft authority during adjudication leaves no receipt. A revision needs fresh approval and fresh review. No test records an owner decision against a live review packet.

## Reproduction

After [workspace setup](../README.md#set-up-the-workspace), use the pinned Python environment, local atlas fonts and Chromium. The two scripts allocate new directories under `runs/`. Set the environment variable to the **fresh workshop directory** printed by the first script. Use a new control set for each exercise.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
python scripts/review_trials.py
export CHART_REVIEW_TRIAL_RUNS="runs/human-proof-REPLACE_WITH_FRESH_SUFFIX"
CHART_CHANDLER_NATIVE=1 python -m unittest -v \
  tests.runner.test_s14_crash tests.runner.test_s14_races tests.runner.test_review_inputs \
  tests.runner.test_human_review tests.acceptance.test_s14
python scripts/planned_faults.py
```

Without the control directory, the paired review tests skip. Check the test count and skip list. Results apply to process interruption and local SQLite recovery only. Actual reviewer participation and reader studies remain separate.
