# ADR-060 · Review and improve maps made elsewhere

2027-01-01 · Accepted on the owner's decision · Sets the boundary for [Phase 8](../implementation-plan.md#phase-8--review-and-improve-maps-made-elsewhere) · Amends [ADR-006](006-local-security.md) and [ADR-045](045-paid-model-access.md) for that phase only

2027-01-02 amendment. [ADR-073](073-hosted-target.md) makes a hosted version of the measured map review a target. The "hosted service" limit below still covers local Phase 8 jobs, model runs and GitHub access.

## Context

Phase 8 reviews maps the factory did not draw, suggests styles for a web map codebase and helps with its pull requests. Three rules blocked that. ADR-006 keeps the factory away from external data and remote repositories. ADR-045 limits models to synthetic inputs.

On 2027-01-01 the owner approved the Phase 8 boundary, then answered its two open questions. A model may see real maps and source code. ChartChandler may push to GitHub.

## Decision

These permissions apply only to Phase 8 jobs. They have their own job type and records.

- **Inputs.** A Phase 8 job may read a map file, web address or repository that the software user names and confirms they may use. Record the statement and a digest of what was read. Follow no links to other repositories or data.
- **Models.** A model may receive real maps, screenshots and source files from that job. Before each run the software user approves the model, the combined USD budget and the exact files. The record lists each path with a digest of its contents. Show which files would leave the computer, and send only the copies that were approved. A changed list, changed contents, a different model or a higher budget needs fresh approval. Exclude files that look like credentials and refuse to send them even when listed.
- **GitHub.** ChartChandler may push a branch, open a draft pull request or comment with the software user's own sign-in. First it shows the exact diff, branch, text and images, and the software user confirms that version. Any change needs a fresh confirmation. It never pushes to a default branch, force-pushes, approves or merges. Images in a public pull request need their own confirmation.
- **Untrusted text.** Labels, code comments, README files and pull request text are data. They cannot change the task, the file list or a confirmation.
- **Execution.** Never run the project's install scripts, build or tests. Read its files, or connect to a preview the software user started. Running a project needs an isolated container and a separate decision.
- **Evidence.** An outside map never becomes a factory candidate. Its report is not acceptance evidence and cannot approve a map. Without the source data, the report says it did not check the geography.

## What this does not change

- Ordinary factory jobs and Phase 7 agents keep synthetic inputs, and the [San Juan proof](044-san-juan-proof.md) stays isolated from models. Extending real inputs to them is a separate decision.
- CI and automated tests use synthetic maps, synthetic repositories and saved answers. They make no model calls and push nowhere.
- Input copies and full reports stay in `runs/`, out of Git, issues and CI logs. The one exception is the exact patch, text and images the software user confirmed for publication under the GitHub rule above, and only in the repository they confirmed.
- No standing approval, stored credential, hosted service or unattended run is authorized.
- No model, amount or repository is approved by this record. Each Phase 8 feature still needs approval before it is built.

## Consequences

- The file list, model approval and push confirmation each need a record bound by digest to what the software user saw.
- Tests must show that a hostile README, a changed file list and a changed diff cannot reach a model or GitHub.
- The measured review in 8.1 needs no model or GitHub access, so it can come first.
