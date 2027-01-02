# ChartChandler

[![CI](https://github.com/ivanoats/ChartChandler/actions/workflows/ci.yml/badge.svg)](https://github.com/ivanoats/ChartChandler/actions/workflows/ci.yml)

ChartChandler turns a reader’s brief into a map proposal, then produces print and offline web maps from an approved specification. It checks the delivered files for scale, geometry, legibility and label collisions. When it moves a label, it keeps the earlier attempt for comparison.

**Experimental and local.** Explore the workflow with fictional geographies or build the [San Juan Islands ferry orientation map](docs/salish-sources.md#rebuild-and-review-the-map) from a pinned public Census subset. The maps are unsuitable for navigation. A human reviews each candidate before acceptance.

Explore the [interactive examples](https://chartchandler.netlify.app/#examples), [quickstart](https://chartchandler.netlify.app/docs/) and [professional services](https://chartchandler.netlify.app/services/). The [public site](apps/site) uses original illustrations, separate from the factory acceptance fixtures.

Start with a [paragraph and a replayable print repair](docs/visual-jobs.md). The user reviews the design, models and combined USD cap per map job. The rehearsal uses fictional data and costs $0.

For help with map design, lettering, terrain, color, independent critique or reader feedback, [choose a cartographic skill](docs/cartographic-skills.md). Run `chart-chandler skills` to list the six local guides.

To compare an approved local vision model with rules on the same print maps, [prepare a paired trial](docs/local-agent-trials.md). The proposal step makes no model calls.

Try the [AI cartographer and visual critic](docs/ai-cartographer.md) on a fictional trail map. The opt-in prototype can revise print label placement after independent checks.

Start with the [workshop example](#try-a-map-proposal), [cartographic design guide](docs/cartography.md), [quality checks](docs/quality.md) or [architecture decisions](docs/ADL.md).

## Quickstart

On macOS or Linux, install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). To download Python 3.12.14 automatically, use **uv 0.12.5 or later**. Check with `uv --version`. Older versions may work if the pinned Python is already installed. The first sync downloads dependencies and Python if needed. The proposal exercise needs no Node.js, QGIS or API key.

```sh
git clone https://github.com/ivanoats/ChartChandler.git
cd ChartChandler
uv sync --project services/factory --frozen
```

From the repository root, verify the installation with one command. After the first sync this works offline.

```sh
uv run --project services/factory --frozen python scripts/verify_setup.py
```

The check confirms that the CLI uses this checkout and the pinned Python. Look for `2 sheets at 1:30,000`, `1 sheet at 1:40,000` and `Setup verified`. The check runs the installed CLI on the Juniper Wash example and checks both JSON proposals and their HTML reviews in a temporary directory. It leaves existing work alone. If uv cannot find Python 3.12.14, update uv and repeat the sync.

The standalone Python wheel supports proposals and synthetic atlas print jobs. Web rendering and browser checks need the [source workspace](#set-up-the-workspace) with pnpm dependencies and Chromium. The wheel refuses those jobs before enqueue or resume.

### Try a map proposal

A sketch club wants a large-print field map and an offline tablet view. The readers need to find where a trail leaves tree cover near a stream. Their [workshop brief](examples/intake/workshop.json) covers the fictional Juniper Wash trail and allows two sheets of paper.

```sh
mkdir -p runs
uv run --project services/factory --frozen chart-chandler propose examples/intake/workshop.json --html runs/proposal.html > /dev/null
```

Open `runs/proposal.html` in a browser. It proposes two overlapping sheets at 1:30,000, explains why and lists the other layouts it considered. This is a plan for a map. You haven't approved or drawn anything yet.

What if the club can only afford one sheet? Pass a one-sheet copy of the brief to the planner without editing the original.

```sh
sed 's/"page_budget": 2/"page_budget": 1/' examples/intake/workshop.json |
  uv run --project services/factory --frozen chart-chandler propose - --html runs/one-sheet.html > /dev/null
```

Open `runs/one-sheet.html`. The whole trail now fits on one sheet at 1:40,000, with less room for detail. Remove `> /dev/null` to see the full proposal JSON in your terminal. To try other changes, save a copy of the brief, edit its purpose or needs and pass that filename to `propose`. The command won't overwrite an existing HTML file, so give each attempt a new name.

### Make a web map

This part also needs the Node.js version in `.nvmrc` and the pnpm version in `package.json`. It draws a small interactive map of Meridian Reach, another fictional place, and checks it in Chromium.

```sh
pnpm install --frozen-lockfile --ignore-scripts
pnpm build
pnpm exec playwright install chromium
uv run --project services/factory --frozen python scripts/benchmark.py --example fictional-web
```

The script makes the map twice and interrupts the first run on purpose to test recovery. Both runs end as `BLOCKED` because no person has reviewed the map. That's the expected result. Serve the newest map locally to look at it.

```sh
MAP="$(ls -t runs/benchmark-*/*/attempts/*/artifacts/index.html | head -n 1)"
uv run --project services/factory --frozen python -m http.server 8080 --bind 127.0.0.1 --directory "$(dirname "$MAP")"
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080), and press Ctrl+C in the terminal when you're done. The page needs a local server, so opening `index.html` directly shows no map.

To draft and approve a map yourself, [set up the full workspace](#set-up-the-workspace) and follow [the operator workflow](#interview-draft-and-run). Stuck, or made something good? [Open an issue](https://github.com/ivanoats/ChartChandler/issues).

## Review a map you already have

Measure a PDF, an image or a web map that ChartChandler did not draw. It runs locally, uses no AI model and lists what it could not check. See [map review](docs/map-review.md).

## What runs where

| Workflow | Requirements |
| --- | --- |
| Proposals and draft review | Python and uv |
| Studio and interactive web maps | Node.js, pnpm and Chromium for browser checks |
| Route atlas | Python and uv, with Chromium for browser checks. [Typefaces](assets/fonts/README.md) are included |
| Native print sheets, Larchwater guides and terrain study | [Standalone QGIS renderer](adapters/qgis/README.md) with its pinned macOS environment. Print maps and the study also run in a [Linux container](docs/portability.md#native-print-in-a-container) |

## Licensing

The original factory, CLI, Studio, web exporter and shared specifications use [Apache 2.0](LICENSE). The optional QGIS renderer has a separate [GPLv3-only license](adapters/qgis/LICENSE). Data, fonts, artwork and third-party code retain their own terms. See the [distribution checks](docs/adr-023-verification.md).

## Development and review

The [CI workflow](.github/workflows/ci.yml) checks pull requests and updates to main. It builds all three apps, compares schemas, tests the worker on fresh synthetic runs, checks the two distributions and exercises an offline map, the Studio and the public site in Chromium. It also draws the native print maps in a container. It has read-only repository access. The Mac QGIS runtime and [human review](docs/human-review.md) require a separate local check. Package releases remain manual. Netlify builds a [website preview](apps/site/README.md#deployment) for pull requests targeting `main` and publishes the static site on pushes to `main`.

Use a feature branch and a pull request. See [contributing](CONTRIBUTING.md) for local checks. Earlier [progress reports](docs/progress.md) reference private development revisions and files under `runs/`. A fresh clone generates its own proof directories. The [S13 research rehearsal](docs/s13-pilot.md) requires private study inputs.

## Set up the workspace

Use the versions pinned in `.nvmrc`, `.python-version`, `package.json` and the lockfiles. Run from the repository root. Dependency installation on a new machine may require access to the public package registries. Map production needs no online data, model, keys or hosted service.

```sh
export NEXT_TELEMETRY_DISABLED=1
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --project services/factory --frozen
pnpm install --frozen-lockfile --ignore-scripts
pnpm typecheck
pnpm build
pnpm exec playwright install chromium
```

For a repeatable offline build, run `sh scripts/clean-build.sh` after warming the package caches. The original `requirements.txt` covers only the historical schema tests. Use the uv project for the application. On a Mac, PyQGIS runs under its own app interpreter. See [native prerequisites](tests/renderers/print/README.md) for the exact bundle, fonts and PROJ data. Playwright uses its installed Chromium or the executable in `CHART_CHROMIUM`.

For native sheets, both Larchwater guide media and the terrain study, install `chart-render` on PATH or select this local copy in the worker shell. The route atlas can run without it.

```sh
export CHART_CHANDLER_RENDERER="$PWD/adapters/qgis/chart-render"
"$CHART_CHANDLER_RENDERER" --capabilities
```

## Interview, draft and run

The interview takes structured answers and returns a draft plan, design options and unanswered questions. It does not infer permission to use a dataset. The CLI registers an explicit MapSpec as a new immutable draft, including when the example file contains an approved status.

```sh
export PATH="$PWD/services/factory/.venv/bin:$PATH"
chart-chandler interview tests/intake/brief.json
chart-chandler draft examples/fictional-print.json
chart-chandler review "$DRAFT_ID"
```

Use the returned draft ID and inspect the exact contents and SHA-256. Only the trusted local operator should issue an approval. A second medium needs a separate decision. The following commands use the values returned by the preceding step.

```sh
chart-chandler approve "$DRAFT_ID" --sha256 "$REVIEWED_SHA256" --reviewer "$REVIEWER"
chart-chandler enqueue "$APPROVAL_ID"
chart-chandler work "$JOB_ID"
chart-chandler status "$JOB_ID"
chart-chandler events "$JOB_ID" --after 0
```

Run `work` in a separate process. After interruption, resume the same job once the 30-second lease expires. Use `chart-chandler cancel "$JOB_ID"` to stop a nonterminal job. Runtime includes queue time. A blocked run returns nonzero and retains its evidence. The individual run cannot supply its own human review or repeatability evidence. Do not edit files under attempts.

The optional read-only studio previews the operator registry, separate from the benchmark ledgers. Start the API and studio in separate terminals.

```sh
uv run --project services/factory --frozen uvicorn chart_chandler.api:local_app --factory --no-proxy-headers --host 127.0.0.1 --port 8000
pnpm dev
```

Open [Studio](http://127.0.0.1:3000) and select a recent run. **Run history** shows stages, retries and the reason a run stopped. The selected run updates automatically. A completed render can still be blocked pending independent checks or human review. No HTTP route grants approval or runs the worker.

Studio connects to `http://127.0.0.1:8000` by default. If the API uses another port, match it when starting Studio, for example `CHART_CHANDLER_API_URL=http://127.0.0.1:8050 pnpm dev`. Use a loopback HTTP origin only (`127.0.0.1`, `localhost` or `[::1]`). If the registry is offline, start the API and reload Studio. On the planning page you can retry with the same answers.

## Repeat the local benchmark

Each benchmark command prints a new directory. Each creates an isolated ledger using a test reviewer, interrupts a real render after rename, recovers it and runs an uninterrupted comparison. These test decisions have no authority in the operator registry.

```sh
python scripts/benchmark.py --example synthetic-print
python scripts/benchmark.py --example fictional-print
python scripts/benchmark.py --example fictional-web
```

Set `CHART_PRINT_RUNS` and `CHART_WEB_RUNS` to the last two directories. The next commands recheck the paired evidence, create an unsigned proof folder and run the complete suite. Set `PROOFS` to the path printed by `proofs`.

```sh
chart-chandler proofs "$CHART_PRINT_RUNS" "$CHART_WEB_RUNS"
CHART_CHANDLER_NATIVE=1 python -m unittest discover -s tests -v
node scripts/studio-smoke.mjs "$CHART_WEB_RUNS"
node scripts/proof-smoke.mjs "$PROOFS"
uv run --project services/factory --group gis-check --frozen python scripts/check-gis.py "$PROOFS"
```

The Studio smoke test uses temporary loopback ports and stops both processes. Without the benchmark paths or native flag, the associated integration tests skip. The full suite runs the Ajv corpus, so install the JavaScript dependencies first.

## Owner decision

Follow the [review protocol](tests/acceptance/review.md). Download a separate review file from the proof page. Keep the original form intact. The provisional benchmark threshold requires each applicable score to be at least 1 and the average at least 1.5. Only terrain may be inapplicable for this example, with a reason. The form is unsigned by default.

Only after actual owner approval, the local operator can use `chart-chandler package-benchmark "$CHART_PRINT_RUNS" "$CHART_WEB_RUNS" --review "$REVIEW_FILE" --confirm-owner-review`. The evaluator rechecks all four jobs, observations, timestamps and hashes. The result is a separate local benchmark copy. No publication, job-history rewrite or authorization for other maps follows.
