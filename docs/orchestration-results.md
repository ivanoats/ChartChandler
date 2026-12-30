# Durable worker spike

2026-12-27, macOS 27.3 arm64, CPython 3.12.14, SQLite 3.53.1. The SQLite baseline in ADR-003 passed 17 local tests in 3.375 s. These checks cover the worker portion of S3 and S7 under ADR-005 and ADR-006. The QA responses and approval decisions in this suite are test doubles. No real output was accepted by this experiment.

```sh
PYTHONPATH=services/factory uv run --project services/factory --frozen python -m unittest discover -s tests/runner -v
```

The original run used the installed Python 3.12.14 interpreter directly in place of the uv command. All worker dependencies are in the standard library.

| Experiment | Observed result |
|---|---|
| Crash immediately before and after renaming the render attempt | Each child exited with code 42. After a 0.3 s test lease expired, the new worker recovered the saved attempt, skipped all three producer callbacks, then evaluated it. |
| Edit an orphan or a candidate during evaluation | Both runs ended BLOCKED. |
| Concurrent claim during a callback longer than one lease | Heartbeat kept the claim. Second worker raised Busy. |
| Cancel a job while waiting for a subprocess | Child stopped. Only source and design remained checkpointed. |
| Supply malformed evidence with a forged success flag | Missing, duplicate, downgraded, inapplicable, failed and unverified required checks all blocked acceptance. |
| Set a positive cost or omit the budget | Rejected before enqueue. Runtime exhaustion blocked a late commit. |
| Force transient and permanent failures | Only explicit transient faults retried. Per-stage and overall caps held. |
| Withdraw approval before packaging | Worker retained evaluation and blocked the package. |

## Integration contract

A trusted CLI verifies the decision before enqueue. The worker loads the stored pair and requires the same verification on claim and before packaging. The local job ID selects a row, never a caller-chosen path. The dispatcher supplies four fixed callbacks in order, named source, design, render and evaluate. They receive a fresh spec, a map of completed artifact directories and an empty output directory. The evaluator returns the v0.1 QAReport. The worker journals its own checkpoint manifest for each stage. The adapter version argument covers the whole pipeline and must change when its behavior changes.

The job directory is the local bundle. The status includes the relative paths of committed stages, including candidates on blocked jobs. Only PACKAGED means the independent gate passed. Consume events by replaying IDs greater than the last seen one. Re-run a nonterminal job with the same verified adapters after the lease expires to resume it.

## Limits

- The runtime budget includes queue and recovery time. To test with 0.3 s leases the suite uses a shorter setting than the 30 s default.
- Callbacks are trusted local functions. Long-running work must use cooperative checkpoints. The wait_process helper can terminate and then kill a single child with no pipes. It cannot stop an arbitrary hung Python callback or detached descendants.
- An interrupted callback before its manifest reaches SQLite can run again. Keep it deterministic and local. Failed temporary directories are retained for diagnosis. No payment, publication or external side effect belongs in these adapters.
- The job ledger and local user are trusted. Content hashes detect artifact changes at stage recovery and packaging. Historical status reads do not re-audit files after packaging.
- Failed QA preserves evidence for review. Automatic repair of a rejected map remains separate from transient retries. Temporal and Prefect remain untested.

## LangGraph checkpoint comparison

On the same Mac, two offline runs of all eight cases gave identical traces with Python 3.12.14, LangGraph 1.3.6 and langgraph-checkpoint-sqlite 3.2.0. The 17 baseline tests also passed again. The script uses a separate uv lock and environment. It disables tracing, rejects network connection attempts and runs without credentials or models.

```sh
# First run may fetch locked packages into the uv cache.
uv run --frozen --script tests/runner/langgraph_spike.py
uv run --offline --frozen --script tests/runner/langgraph_spike.py
```

Each mock job paused for a decision, except the over-budget job. A new SQLite connection resumed it. The experiment enabled synchronous checkpointing. For the crash cases a child exited with code 42 immediately after renaming its candidate, before returning from the render node. The parent reopened the durable thread and resumed it without submitting the original inputs again.

| Experiment | Observed result |
|---|---|
| Plain resume | Source and design each ran once. Render ran twice and wrote twice. Evaluation ran once. |
| Explicit recovery | The second render identified matching fixture bytes, reused the candidate and evaluated once. |
| Tampered fixture | The recovery check stopped the job before another write or evaluation. |
| Overlapping invocations | While one render callback was still live, another connection resumed the same thread. Both callbacks wrote and both evaluated. |
| Cancel at approval and positive budget | Both stopped before production. Active subprocess cancellation was only tested in the baseline. |
| Temporary fault and retry exhaustion | A single fault recovered. The persistent fault stopped after three attempts in one invocation. Cross-restart retry caps remain untested. |

**ADR-003 disposition.** Retain the SQLite ledger, explicit leases, hash reconciliation and independent gate. LangGraph recovered completed stages and approval pauses, but these trials reproduced both duplicate writes and overlapping execution. The guarded trial adds an application-level byte comparison for a known fixture. It does not establish general exactly-once behavior. If bounded reasoning later warrants graph nodes, keep them inside a leased stage. The synthetic evaluation here is a byte check, never a map acceptance decision.
