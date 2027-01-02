# ChartChandler architecture

This page describes the code as it is now. Decisions and their history are in the [decision log](ADL.md), current capabilities in the [status page](status.md) and dated evidence in the [progress log](progress.md).

ChartChandler runs on one computer for one trusted operator today. A [hosted version](implementation-plan.md#phase-9--offer-a-hosted-version) is a target and is not built yet. The local version needs no hosted service or ChartChandler account. No model runs in a normal job today. The [public website](../apps/site/README.md) is a separate static site and does not run the factory.

The next three sections follow the [C4 model](https://c4model.com/): the system and its surroundings, the programs inside it, then the parts of the Python package. Arrows point from the caller to what it uses. Dashed boxes are outside the system.

## System context

```mermaid
flowchart TD
  operator(["<b>Operator</b><br>Trusted owner of this computer"])
  reader(["<b>Map reader</b><br>Opens a PDF or an offline web map"])
  factory["<b>ChartChandler</b><br>Plans, draws, checks and reviews maps<br>on one computer"]
  outside["<b>Maps made elsewhere</b><br>A PDF, an image or a web address"]
  qgis["<b>QGIS</b><br>macOS application<br>Draws native print sheets and plates"]
  ollama["<b>Ollama</b><br>Local model server<br>Advice in opt-in experiments"]
  hosted["<b>Codex and Claude Code</b><br>Signed-in command-line tools<br>One comparison on a fictional map"]

  operator -->|plans, approves, runs, reviews| factory
  operator -->|shares map files| reader
  factory -->|measures on request| outside
  factory -->|sends render jobs| qgis
  factory -->|asks on request| ollama
  factory -->|one script asks| hosted

  classDef ext stroke-dasharray:5 4
  class outside,qgis,ollama,hosted ext
```

Every outside program is optional. Route atlases and the Meridian Reach web map need none of them. There is no publish command, so a map reaches a reader only when the operator shares the file.

## Containers

A container here is a program or a data store, as C4 uses the word.

```mermaid
flowchart TD
  operator(["<b>Operator</b>"])

  subgraph system["ChartChandler, on one computer"]
    studio["<b>Studio</b><br>Next.js, apps/studio<br>Planning, drafts, progress, previews"]
    api["<b>Local API</b><br>FastAPI on loopback<br>Cannot approve or run a job"]
    cli["<b>Command line and worker</b><br>Python, chart-chandler<br>Approves, runs and reviews jobs<br>Measures maps made elsewhere"]
    subgraph runs["runs/, never committed"]
      drafts[("<b>Draft registry</b><br>SQLite")]
      jobs[("<b>Job ledger</b><br>SQLite")]
      files[("<b>Files</b><br>Maps, check reports,<br>brief answers, map reviews")]
    end
    adapter["<b>QGIS adapter</b><br>Separate GPL program<br>adapters/qgis"]
    viewer["<b>Web map viewer</b><br>MapLibre app and page templates<br>apps/map-export"]
    browser["<b>Browser scripts</b><br>Node and Playwright<br>Open and measure web maps"]
  end

  qgis["<b>QGIS</b>"]
  ollama["<b>Ollama</b>"]
  web["<b>Web map made elsewhere</b>"]

  operator -->|plans, previews| studio
  operator -->|approves, runs, reviews| cli
  studio -->|HTTP from its server| api
  api -->|reads all, writes drafts<br>and brief answers| runs
  cli -->|reads and writes| runs
  cli -->|starts with a job file| adapter
  cli -->|copies files from| viewer
  cli -->|starts| browser
  cli -->|asks on request| ollama
  adapter -->|runs in its Python| qgis
  browser -->|opens the address<br>the operator named| web

  classDef ext stroke-dasharray:5 4
  class qgis,ollama,web ext
```

There is no background worker or queue server. `chart-chandler work` runs one job in its own process, and the job ledger is the queue. The Codex and Claude Code comparison is a [separate script](../scripts/copper_vale_cli.py) that a person starts.

## Components of the Python package

```mermaid
flowchart TD
  api["<b>API routes</b><br>api.py"]
  cli["<b>Commands</b><br>cli.py, agent_cli.py"]
  intake["<b>Intake</b><br>intake/<br>Requirements to proposal and drafts"]
  drafts["<b>Drafts and approvals</b><br>store.py, approval.py<br>Ties an approval to one exact draft"]
  factory["<b>Factory</b><br>workflow.py<br>Picks the worker policy and stages"]
  agents["<b>Agents</b><br>agents/, agent_records.py<br>Brief reading, advice, saved answers"]
  runner["<b>Runner</b><br>runner/<br>Leases, checkpoints, recovery, repair limits"]
  subgraph stages["Stages, in order"]
    direction LR
    source["<b>1. Source</b><br>data/"] --> design["<b>2. Design</b><br>design/"]
    design --> render["<b>3. Render</b><br>renderers/"]
    render --> evaluate["<b>4. Evaluate</b><br>evaluate/"]
  end
  records["<b>Evidence records</b><br>pending.py, records.py"]
  review["<b>Human review</b><br>human_review.py<br>Worksheet and receipt"]
  outside["<b>Outside map review</b><br>outside/<br>Measures maps made elsewhere"]

  api -->|asks for a proposal| intake
  api -->|reads a paragraph with| agents
  api -->|adds and reads drafts| drafts
  api -->|reads status and files| runner
  cli -->|calls| factory
  cli -->|records a decision with| review
  cli -->|map-review| outside
  factory -->|checks approval| drafts
  factory -->|queues and runs| runner
  agents -.->|add critique and choice<br>to agent jobs| runner
  runner -->|runs one at a time| stages
  stages -->|recording policies also write| records
  review -->|rechecks the saved job with| runner
```

The diagram shows the main connections only. Most components also validate their records through `contracts.py`. The evaluator imports no renderer or design code. `outside` reuses its color measurements, but never reads or writes a job. The [San Juan proof](adr/044-san-juan-proof.md) in `salish.py` and the pilot modules are left out.

## How a map is made

```mermaid
flowchart TD
  R[Reader brief] --> P[Proposal]
  P --> D[(Draft registry)]
  D -->|CLI approval| J[(Job ledger)]
  J --> W[Worker]
  W --> S[Source] --> G[Design] --> X[Render] --> E[Independent evaluation]
  X -.->|print sheets, guides| Q[QGIS adapter, separate program]
  E -->|isolated label placement defect| X
  E --> B[Blocked, waiting for a person]
  B -->|CLI decision, planned jobs| V[(Review receipt)]
```

1. A brief becomes a [proposal](intake.md) with a medium, layout and scale. This is a calculation and stores nothing.
2. A proposal or a hand-written [MapSpec](../spec/mapspec.schema.json) becomes a draft. Each draft covers one medium.
3. The operator approves the exact draft by its hash in the CLI. The approval is a separate record.
4. The worker runs the approved job in stages and checks the approval again at each checkpoint.
5. The evaluator inspects the delivered files, not the renderer's own report. Clipping, collisions or ambiguous direct names can trigger bounded repositioning in an atlas. A leader pointing to the wrong name blocks the job. Every attempt is kept.
6. Every job ends `BLOCKED` until a person has judged the map. Code cannot supply that judgment.

The [local paired screen](adr/047-local-agent-trials.md) records model answers outside the worker, under a separate user confirmation. The existing visual worker then replays the saved turns. The API and Studio cannot start a screen. The [stream comparison](adr/048-stream-clearance.md) uses a separate protocol and printed label centers derived from each rendered sheet. The opt-in placement policy works with or without a model. [Road clearance](adr/049-road-clearance.md) extends the stream option. It changes the reviewed request, uses bounded sheet-level search, and adds independent checks of the printed backgrounds and leader geometry. [Version 2](adr/050-label-association.md) adds two-line names and measures association against competing stops on the delivered sheets.

## Worker policies

The factory selects a [policy](../services/factory/chart_chandler/runner/policies.py) by the version stored in the ledger. It refuses unknown versions. All policies share one checkpoint and recovery loop. [MapSpec 0.2](adr/043-reviewed-mapspec.md) changes the proposal field independently of this choice.

| Version | Used for | Stages |
|---|---|---|
| `factory-0.3.1` | Ordinary synthetic drafts: Meridian Reach, Larchwater guides and route atlases | source, design, render, evaluate |
| `factory-0.3.1-pending` | Fixed benchmark specs and the six registered reading tasks, under a test approval only | source, design, selection, render, candidate, evaluate, evidence |
| `factory-0.3.1-planned` | Drafts made from a proposal | The same seven. The last four repeat with a numbered suffix for each attempt |
| `factory-0.3.1-agents` | Eligible planned print jobs with separate agent authorization | The planned stages plus critique and choice in each attempt |
| `factory-0.3.1-visual` | [Opt-in synthetic print jobs](adr/046-visual-repair.md) under a zero-dollar visual grant | Replay sheet critique after machine checks, permit targeted label repair and select the best checked candidate |
| `factory-0.3.1-salish-proof` | Two fixed [San Juan proofs](adr/044-san-juan-proof.md) with source permission only | source, design, render, evaluate |

The ordinary and San Juan workers write run and evaluation records. San Juan uses a separate proof request and stays outside the draft approval flow. The other policies also write the [v0.3 records](contracts-v0.3.md) linking each decision, candidate and finding. The planned and agent policies retain complete attempts for [owner review](human-review.md). Agent jobs replay [saved answers](adr/042-agent-jobs.md).

## Where things live

| Path | Contents |
|---|---|
| `spec/` | JSON Schemas, the authority for every record. TypeScript types are generated and checked against them |
| `services/factory/chart_chandler/` | Python package: `intake`, `data`, `design`, `renderers`, `runner`, `evaluate`, plus the API and CLI. `outside` [reviews maps made elsewhere](map-review.md) and touches no job |
| `.agents/skills/` | [Cartographic guides](cartographic-skills.md) for agents. The CLI reads the catalog and skill text locally, outside the worker |
| `adapters/qgis/` | GPL-3.0-only PyQGIS program that draws native sheets, guide plates and the terrain study |
| `apps/studio/` | Next.js app for planning, drafts, job status and previews |
| `apps/map-export/` | Vite and MapLibre web map, and the offline atlas and guide pages |
| `apps/site/` | Public static website |
| `assets/fonts/` | Pinned typefaces for the route atlas |
| `runs/` | Local ledgers and generated maps. Never committed |

## Rendering

- **Route atlas.** ReportLab draws the PDF and Python writes the SVG web page. Both use the same projected paths and [bundled typefaces](adr/027-bundled-typefaces.md), so it runs on macOS and Linux.
- **Web map of Meridian Reach.** A static MapLibre bundle with GeoJSON.
- **Meridian Reach print sheets, field guides and terrain study.** These use the [QGIS adapter](../adapters/qgis/README.md). The factory sends a `map-batch-1` job, then checks the declared files before accepting them. The adapter never sees approvals or the ledger. It needs the pinned QGIS application and fonts on macOS.

[ADR-023](adr/023-apache-core-gpl-adapter.md) explains why the adapter is a separate program with its own license.

## Storage and recovery

`runs/drafts.sqlite3` holds drafts, approvals and revision drafts. `runs/jobs.sqlite3` holds jobs, events and review receipts. Artifacts go in `runs/<job>/attempts/<attempt>/`.

A worker claims a job with a lease and renews it with a heartbeat. It writes a stage to a staging folder, records the intended hashes, renames the folder and then commits the checkpoint. After a crash, the next worker adopts the renamed folder only if its hashes match. Otherwise it runs the stage again and charges the retry budget. Locks are held only for short commits, and a busy database never fails a job. See [ADR-024](adr/024-planned-recovery.md) and [ADR-026](adr/026-ledger-locks.md).

Each approval sets limits on run time, retries and repairs. The cost limit is always zero.

## HTTP routes

The API listens on loopback and has no authentication, so never expose it to a network. Studio calls it from its server, not from the browser.

Two routes save something, `POST /v1/drafts` and `POST /v1/briefs`. The rest only read or calculate.

| Route | Effect |
|---|---|
| `GET /health` | Health check |
| `POST /v1/proposals`, `POST /v1/proposal-drafts` | Calculations. Nothing is stored |
| `GET /v1/drafts`, `GET /v1/drafts/{id}` | Read drafts |
| `POST /v1/drafts` | Register a draft |
| `POST /v1/briefs` | Read a paragraph into draft requirements without a model. Saves the answer under `runs/brief-answers/` |
| `GET /v1/recent`, `GET /v1/jobs/{id}` | Read job status |
| `GET /v1/jobs/{id}/events` | Replay events after a cursor |
| `GET /v1/jobs/{id}/preview/{asset}` | Read listed files from a checkpoint |

The [Studio server](../apps/studio/app/factory.ts) reads `CHART_CHANDLER_API_URL` and accepts only a loopback HTTP origin. The browser subscribes to the selected job through the [same-origin event route](../apps/studio/app/events/%5Bjob%5D/route.ts). The server forwards the event cursor and marks the end of each finite replay. Studio applies only complete batches. After three unchanged batches it checks every five seconds until activity resumes. It stops listening at a terminal state.

Both web preview formats run in script-only sandboxed frames with an opaque origin. The [preview handler](../apps/studio/app/preview/document.ts) assembles the standard map’s checkpointed JS, CSS, worker, brief and features in memory. Atlas sheets already contain their assets. HTML previews have an 8 MiB input limit across the document and its assets. PDF and PNG responses stream separately. A response policy allows the document's script by hash and blocks network connections. The saved exports and their hashes stay unchanged.

Approving, running, cancelling and reviewing a job are CLI commands. There is no publication command.

## Trust

- Schemas and deterministic checks decide what is valid. No model runs in a normal job. The opt-in [AI cartographer](ai-cartographer.md) makes separate advisory proofs and cannot approve or accept a map.
- Sources must be registered synthetic files with matching hashes. Paths outside the allowed folders, symlinks and remote addresses are refused. Only `map-review` may open a file or web address the operator names, [outside any job](adr/060-outside-maps.md).
- The evaluator and its expected values are maintained separately from the renderers. See the [ownership rules](../AGENTS.md).
- The guarantees assume one machine, trusted local files and cooperating processes. The planned hosted version needs authentication and isolation first. See [ADR-073](adr/073-hosted-target.md).

## What would change on a server

The local [subscription experiment](ai-cartographer.md#repeat-copper-vale-with-codex-and-claude-code) runs as a person on their computer. The installed CLI handles sign-in. A recorded reply can be scored again. Repeating a model request can yield a different answer and consume more usage.

A hosted product would need a service identity and provider credentials held outside the map jobs. Do not copy a personal session onto a worker. [Anthropic’s authentication guidance](https://platform.claude.com/docs/en/agent-sdk/overview) requires prior approval to offer Claude account logins or usage limits through a third-party product.

Before enabling a server, review these requirements with the owner.

1. Authenticate operators. Bind model revisions, permitted inputs, pricing limits and the approved budget to each job. Isolate every customer’s artifacts and credentials.
2. Route tasks through a durable queue. Use one authoritative transactional store for all workers sharing a spending limit. A reservation must cover the worst case before dispatch, including provider overhead. Reject requests without a bounded price.
3. Persist the request identity and reservation before sending. Never hold the database write lock during inference. If the provider outcome is unknown, keep the reservation and reconcile it before retrying. Apply concurrency and rate limits separately.
4. Replay saved replies for independent scoring. Reconcile provider charges against reservations and block further dispatch on unexplained discrepancies. A CLI estimate cannot settle a bill. Keep final map approval separate.

[ADR-058](adr/058-shared-budget-rehearsal.md) tests just the accounting and restart behavior on one computer. No service is enabled.

## Synthetic atlas reading rehearsal

[ADR-025](adr/025-pilot-harness.md) adds three local pilot commands before the normal CLI opens its registry. The planner receives requirements only. A6 keeps question keys separate. Each rehearsal records a frozen plan, executes approved synthetic test jobs in a new registry, checks final evidence and exports read-only decks. Verification reads a separate manifest pin and reconstructs the evidence and decks in a temporary copy.

Under [ADR-028](adr/028-masked-pilot.md), planned print intake can request a neutral imprint. The worker verifies the request before rendering, and the evaluator checks the PDF and PNG imprint separately from the factory’s private provenance. The version 2 pilot adds one distinct landscape per task. The local `pilot-preview` command replays a verified run and copies a single regenerated order to a neutral directory.

[ADR-029](adr/029-guided-pilot.md) adds a neutral print edition to the approved requirements. The renderer measures and paints the selected fonts and symbols. A6 checks the delivered artwork against independent expectations. S13 version 3 creates 48 scored candidates and four separate worked examples through the planned worker. Only the 48 scored assignments enter the generated measurement controls. Replay verifies both assignments, both operator pages and all four exported orders before copying one standalone viewer.

[ADR-030](adr/030-independent-print-layouts.md) separates the overview or series frame from its position and supporting graphics on the physical page. Two independent subclasses of the print canvas compose approved sheets. The evaluator reconstructs the frame and measures symbols against its own expected coordinates. Version 4 binds order, composition and edition in the operator records. Reader files omit the design names. The matched Copper Vale proofs use a separate registry and no private task inputs.

[ADR-031](adr/031-independent-pipelines.md) keeps geometry and placement in the atlas planner. Planned neutral editions can send the same geographic inputs to ReportLab or to Press, which measures standard PDF fonts and writes its own vector marks. Palette and symbol selection are independent of that dispatch. Version 5 freezes all three choices per job. Independent checks inspect the delivered pages and their registered adapter. Reader export shares the pinned rasterizer and excludes private PDFs. Earlier plans replay under their own versions.

[ADR-032](adr/032-independent-stages.md) binds geographic preparation at proposal time. Survey computes its own projected features and feasible windows, then clips and registers paths in sheet space. Either set of prepared paths can use the original label search or the independent compositor. Both vector writers accept either PDFium or the pinned local Poppler adapter. Candidate checks verify stage identity and decoded page pixels through repairs. Earlier plans retain their versioned replay paths.
