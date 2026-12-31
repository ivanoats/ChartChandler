# Contributing to ChartChandler

Start a feature branch from the public `main` branch. Keep examples fictional and explain the reader’s task when proposing a cartographic change. The maintainer reviews changes and decides what goes into official releases. Include the checks you ran, any skipped checks and what reviewers should inspect.

After [workspace setup](README.md#set-up-the-workspace), run these commands at the repository root.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
node scripts/s9-types.mjs
node scripts/atlas-types.mjs
pnpm typecheck
pnpm build
uv sync --project services/factory --locked --group lint
ruff check .
(cd services/factory && mypy)
python scripts/check_links.py
python scripts/run_tests.py
python scripts/check_distributions.py
```

`check_links.py` fails when a Markdown link points to a file or heading that is not in the repository. Name local proofs under `runs/` in plain text.

`run_tests.py` runs every test file in parallel and lists each skipped test. Add `--trials` to create the synthetic worker runs and use Chromium, which takes about four minutes. CI also passes `--strict`, which fails when a test outside the list in that script is skipped. Only tests that need QGIS on a Mac or the private S13 material belong on that list.

The distribution check builds both packages offline, checks their licenses and boundaries, then renders and inspects an atlas with the installed core wheel. Pass `--portable` to stop after registering the draft. For native changes, run the [QGIS checks](tests/renderers/print/README.md). Keep evaluation fixtures independent of renderer changes. A passing CI run does not approve a map. A weekly job audits the locked packages.

Keep client material, keys, local job databases, proof files and private research inputs out of patches, issues and CI logs. Do not attach restricted fonts, source data or generated maps without redistribution rights. The public source snapshot excludes the original rehearsal roster and the test containing its answer key.

The CLI and web apps run locally. Publishing packages, hosting a service, collecting research responses or deploying a website requires a separate maintainer decision. Before a release, review the [licensing decision](docs/adr/023-apache-core-gpl-adapter.md) and the [launch checklist](docs/launch-checklist.md).
