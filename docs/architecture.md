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
  E -->|label collision only| X
  E --> B[Blocked, waiting for a person]
  B -->|CLI decision, planned jobs| V[(Review receipt)]
```

1. A brief becomes a [proposal](intake.md) with a medium, layout and scale. This is a calculation and stores nothing.
2. A proposal or a hand-written [MapSpec](../spec/mapspec.schema.json) becomes a draft. Each draft covers one medium.
3. The operator approves the exact draft by its hash in the CLI. The approval is a separate record.
4. The worker runs the approved job in stages and checks the approval again at each checkpoint.
5. The evaluator inspects the delivered files, not the renderer's own report. A name collision in an atlas can trigger a new placement, within the approved limits. Every attempt is kept.
6. Every job ends `BLOCKED` until a person has judged the map. Code cannot supply that judgment.

## Three versions of a job

The ledger stores the version with each job, and a worker refuses a version it does not know.

| Version | Used for | Stages |
|---|---|---|
| `factory-0.3.1` | Ordinary synthetic drafts: Meridian Reach, Larchwater guides and route atlases | source, design, render, evaluate |
| `factory-0.3.1-pending` | Fixed benchmark specs and the six registered reading tasks, under a test approval only | source, design, selection, render, candidate, evaluate, evidence |
| `factory-0.3.1-planned` | Drafts made from a proposal | The same seven. The last four repeat with a numbered suffix for each attempt |

The first version writes the original run and evaluation records. The other two also write the [v0.3 records](contracts-v0.3.md) that link each decision, candidate and finding. Only planned jobs accept an [owner decision](human-review.md) through the CLI.

## Where things live

| Path | Contents |
|---|---|
| `spec/` | JSON Schemas, the authority for every record. TypeScript types are generated and checked against them |
| `services/factory/chart_chandler/` | Python package: `intake`, `data`, `design`, `renderers`, `runner`, `evaluate`, plus the API and CLI |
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

Approving, running, cancelling and reviewing a job are CLI commands. There is no publication command.

## Trust

- Schemas and deterministic checks decide what is valid. No model runs in the factory.
- Sources must be registered synthetic files with matching hashes. Paths outside the allowed folders, symlinks and remote addresses are refused.
- The evaluator and its expected values are maintained separately from the renderers. See the [ownership rules](../AGENTS.md).
- The guarantees assume one machine, trusted local files and cooperating processes. A shared or hosted version would need authentication, isolation and a new decision record.
