# Contributing to ChartChandler

Start a feature branch from the public `main` branch. Keep new examples fictional outside the [approved San Juan study](docs/adr/044-san-juan-proof.md) and explain the reader’s task when proposing a cartographic change. The maintainer reviews changes and decides what goes into official releases. Include the checks you ran, any skipped checks and what reviewers should inspect.

After [workspace setup](README.md#set-up-the-workspace), install the lint tools once with `uv sync --project services/factory --locked --group lint`. From the repository root, run the same checks as Linux CI with one command.

```sh
services/factory/.venv/bin/python scripts/check_portability.py
```

The Studio and public site tests use temporary loopback ports. For a targeted rerun, append one of the following step names. Each step stops on the first failed command and prints elapsed times.

| Step | Checks |
| --- | --- |
| `build` | Schema declarations, type checks and all three application builds |
| `lint` | Ruff, relative Markdown targets and headings, and mypy |
| `trials` | Synthetic print and web jobs, strict test discovery and browser checks |
| `packages` | License separation and offline source and wheel builds |
| `web` | Coordinates, API settings, web recovery, planning, offline errors, live run status and preview isolation |
| `site` | Workshop diagrams and browser tests against the static export |

Run `build` before testing the web apps. The [portability notes](docs/portability.md) explain which checks use local equipment. On both a local checkout and Linux CI, the public suite runs `scripts/run_tests.py --trials --strict`. Every skip requires the exact test ID, documented reason and an unavailable prerequisite. With the corresponding inputs enabled that test must run. Missing required atlas coverage, empty files and incomplete test runs fail the check. On an equipped Mac with every optional input configured, run `services/factory/.venv/bin/python scripts/run_tests.py --trials --require-all` to forbid any skips.

The distribution check builds both packages offline, checks their licenses and boundaries, then renders and inspects an atlas with the installed core wheel. To stop after registering the draft, run `services/factory/.venv/bin/python scripts/check_distributions.py --portable` directly. For native changes, run the [QGIS checks](tests/renderers/print/README.md). Keep evaluation fixtures independent of renderer changes. A passing CI run does not approve a map. A weekly job audits the locked packages.

Keep client material, keys, local job databases, proof files and private research inputs out of patches, issues and CI logs. Do not attach restricted fonts, source data or generated maps without redistribution rights. The public source snapshot excludes the original rehearsal roster and the test containing its answer key.

The CLI and web apps run locally today. A hosted version is [planned](docs/implementation-plan.md#phase-9--offer-a-hosted-version), and the maintainer approves each step, its cost and its deployment under [ADR-073](docs/adr/073-hosted-target.md). Publishing packages, collecting research responses or deploying another website requires a separate maintainer decision. Before a release, review the [licensing decision](docs/adr/023-apache-core-gpl-adapter.md) and the [launch checklist](docs/launch-checklist.md).
