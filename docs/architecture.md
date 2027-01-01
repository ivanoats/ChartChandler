# ChartChandler architecture

This page describes the code as it is now. Decisions and their history are in the [decision log](ADL.md), current capabilities in the [status page](status.md) and dated evidence in the [progress log](progress.md).

ChartChandler runs on one computer for one trusted operator. Running it needs no hosted service, account or paid model. The [public website](../apps/site/README.md) is a separate static site and does not run the factory.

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

| Route | Effect |
|---|---|
| `GET /health` | Health check |
| `POST /v1/proposals`, `POST /v1/proposal-drafts` | Calculations. Nothing is stored |
| `GET /v1/drafts`, `GET /v1/drafts/{id}` | Read drafts |
| `POST /v1/drafts` | Register a draft. The only route that writes |
| `GET /v1/recent`, `GET /v1/jobs/{id}` | Read job status |
| `GET /v1/jobs/{id}/events` | Replay events after a cursor |
| `GET /v1/jobs/{id}/preview/{asset}` | Read listed files from a checkpoint |

The [Studio server](../apps/studio/app/factory.ts) reads `CHART_CHANDLER_API_URL` and accepts only a loopback HTTP origin. The browser subscribes to the selected job through the [same-origin event route](../apps/studio/app/events/%5Bjob%5D/route.ts). The server forwards the event cursor and marks the end of each finite replay. Studio applies only complete batches. After three unchanged batches it checks every five seconds until activity resumes. It stops listening at a terminal state.

Both web preview formats run in script-only sandboxed frames with an opaque origin. The [preview handler](../apps/studio/app/preview/document.ts) assembles the standard map’s checkpointed JS, CSS, worker, brief and features in memory. Atlas sheets already contain their assets. HTML previews have an 8 MiB input limit across the document and its assets. PDF and PNG responses stream separately. A response policy allows the document's script by hash and blocks network connections. The saved exports and their hashes stay unchanged.

Approving, running, cancelling and reviewing a job are CLI commands. There is no publication command.

## Trust

- Schemas and deterministic checks decide what is valid. No model runs in a normal job. The opt-in [AI cartographer](ai-cartographer.md) makes separate advisory proofs and cannot approve or accept a map.
- Sources must be registered synthetic files with matching hashes. Paths outside the allowed folders, symlinks and remote addresses are refused.
- The evaluator and its expected values are maintained separately from the renderers. See the [ownership rules](../AGENTS.md).
- The guarantees assume one machine, trusted local files and cooperating processes. A shared or hosted version would need authentication, isolation and a new decision record.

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
