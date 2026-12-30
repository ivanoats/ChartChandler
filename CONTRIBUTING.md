# Contributing to ChartChandler

Start a feature branch from the public `main` branch. Keep examples fictional and explain the reader’s task when proposing a cartographic change. The maintainer reviews changes and decides what goes into official releases. Include the checks you ran, any skipped checks and what reviewers should inspect.

After [workspace setup](README.md#set-up-the-workspace), run these commands at the repository root.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
node scripts/s9-types.mjs
node scripts/atlas-types.mjs
pnpm typecheck
pnpm build
python -m unittest discover -s tests -v
python -m unittest discover -s adapters/qgis/tests -v
python scripts/check_distributions.py --portable
```

The portable check builds both distributions offline, checks their licenses and boundaries, and registers a draft using the installed core wheel. On a Mac with the required fonts, omit `--portable` to render and inspect that draft. For native changes, run the [QGIS checks](tests/renderers/print/README.md). Keep evaluation fixtures independent of renderer changes. A passing CI run does not approve a map.

Keep client material, keys, local job databases, proof files and private research inputs out of patches, issues and CI logs. Do not attach restricted fonts, source data or generated maps without redistribution rights. The public source snapshot excludes the original rehearsal roster and the test containing its answer key.

The CLI and web apps run locally. Publishing packages, hosting a service, collecting research responses or deploying a website requires a separate maintainer decision. Before a release, review the [licensing decision](docs/adr/023-apache-core-gpl-adapter.md) and the [launch checklist](docs/launch-checklist.md).
