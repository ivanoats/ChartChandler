# Map Factory
## Research, product specification and independent-agent implementation plan
**Date:** December 27, 2026 · **Status:** Proposed v0.1

## 1. Original request and product vision

Ivan Storck proposed a software factory crossed with a professional cartographer, tentatively called Map Factory. The factory should:

- Interview the requester about their goal, audience, geography, intended use, constraints and visual preferences.
- Determine whether a printed map, static graphic, web map, GIS project, or more complete spatial application is appropriate. It should understand competing technologies and recommend the simplest sufficient one.
- Apply cartographic principles, including figure-ground separation, visual hierarchy, edge matching, generalization, scale, labeling and deliberate information reduction.
- Ask which maps and styles the requester likes, propose visual directions, and retain reusable preferences.
- Capture the intent in a structured map specification. Once the requester approves the brief, work independently, sourcing data, designing, rendering, testing, resolving failures and packaging the results without a human repeatedly prompting each step.
- Support parallel development by coding and research agents with well-defined interfaces, ownership and acceptance criteria.

The initial deliverable is a project plan, not an implemented product. All architectural choices below are recommendations, not commitments.

**Positioning:** An open, specification-driven cartographic production system that selects the right medium, combines real geographic data with intentional design, and delivers independently verified, reproducible map artifacts.

## 2. Competitive and academic landscape

Research snapshot as of December 27, 2026. This is a targeted discovery pass, based on project documentation, vendor announcements, plugin release records and published research; it is not an exhaustive patent, trademark, or market search. Capabilities described by vendors and maintainers are not independently tested.

### Commercial and open-source implementations

| Project | Recent evidence | Overlap and limitations |
|---|---|---|
| [CARTO for Agents](https://carto.com/blog/prompt-your-maps-agentic-map-making-carto/) | May 28, 2026, updated August 24 | Coding agents inspect data, choose styles and publish CARTO Builder maps using CLI, skills and MCP. Serious competitor for web and analytical mapping; tied to CARTO ecosystem. |
| [AI GIS AGENT](https://plugins.qgis.org/plugins/ai_gis_agent/) | December 18, 2026 update | QGIS plugin with planning, analysis, processing, cartography and validation agents, paid autopilot and optional external MCP. Hosted planning and QGIS-centered execution. |
| [QGIS AI Agent](https://plugins.qgis.org/plugins/ai_agent/) | December 25, 2026, v0.4.10 | Styles layers, runs processing, finds open data and builds print layouts with optional auto mode. A desktop GIS workflow rather than a demonstrated renderer-neutral factory. |
| [TerraLab AI Agent](https://plugins.qgis.org/plugins/AI_Agent/) | December 25, 2026, v2.3.0 | Data discovery, GIS analysis and map creation within QGIS. Candidate to benchmark or integrate. |
| [GeoAgent](https://github.com/iamtekson/GeoAgent) | [v1.1.0, December 5, 2026](https://plugins.qgis.org/plugins/geo_agent/) | Open-source natural language geoprocessing in QGIS; supports several model providers. |
| [OpenGeoAgent / GeoAgent](https://github.com/opengeos/GeoAgent) | Current repository | Shared agent layer for geospatial Python tools and map widgets; potential reusable tool framework. Distinct from iamtekson/GeoAgent. |
| [qgis-map-workflow](https://github.com/maydengximin-sketch/qgis-map-workflow) | Current repository | Especially close for static mapping: chooses map types, uses explicit styles, screenshots its output for critique and exports editable QGIS projects and layouts. It is explicitly QGIS-centered. |
| [MCP for QGIS](https://github.com/satlyst/mcp-for-qgis/blob/main/docs/design.md) | Current design document | Headless execution and typed GIS tools. Some validation, processing, render and job capabilities are planned rather than shipped. Evaluate actual releases before adopting. |
| [Esri ArcGIS geospatial AI](https://www.esri.com/arcgis-blog/products/arcgis/geoai/whats-new-in-geospatial-ai-november-2026) | November 9, 2026 | MCP access to geographic context and agentic mapping interfaces. Proprietary platform. |
| [Aino](https://www.aino.world/site-analysis-map-generator) | Current product; QGIS plugin update December 1 | Automated sourced site analysis maps for architects and planners. Domain-specific competitor. |
| [Existing Map Factory](https://github.com/mattcline/map-factory/blob/main/README.md) | Current public repository | Existing use of the name for a narrower Cartopy/image styling workflow. Use Map Factory as a working title; investigate naming before public launch. |

### Research to read and reproduce

| Source | Finding and implication |
|---|---|
| [StrongDM Software Factory](https://factory.strongdm.ai/), February 6, 2026 | Specification-led non-interactive software development and external scenarios. The approach has public roots earlier than the past few months. Adopt the separation of production and evaluation, not a blanket rule against human review. |
| [CartoAgent](https://arxiv.org/abs/2505.09936), May 2025 | Multimodal specialists for preparation, design and review. Separates geometry from styling. Experiments cover map restyling and style transfer, not arbitrary new map delivery. [Code](https://github.com/GISense/CartoAgent). |
| [MapMate](https://doi.org/10.1016/j.jag.2025.105073), February 2026 | Structured cartographic knowledge, persistent design context, validation and planning of map refinements; collaborative rather than a demonstrated unattended general factory. |
| [Generative intelligent cartography, Li et al.](https://doi.org/10.20117/j.jsti.202605007), 2026, final issue online December 4 (earlier record September 16) | Very close conceptual overlap: multimodal coordination, shared structured blueprint, specialist agents, skills, MCP, retrieval of standards. Demonstrates a tourist-route web map. Authors call for evaluation across additional map types and quantitative quality metrics. |
| [Chat2Map](https://isprs-archives.copernicus.org/articles/XLIX-B4-2026/203/2026/), 2026 | Web map generation from language with runtime data schemas and an iterative execute/diagnose/repair loop. |
| [GeoAgentBench](https://arxiv.org/abs/2604.13888), April 15, 2026, preprint | 117 GIS tools and 53 spatial tasks; uses visual/model assessment and execution-based checks. Useful benchmark model for the factory. |
| [GISclaw](https://arxiv.org/abs/2603.26845), March 27, revised May 3, 2026, preprint | Open-source Python agent with persistent execution and self-correction. Reports strong results on 50 curated tasks and finds single-agent approaches outperform dual-agent approaches for tested cloud models. Do not assume more agents improve runtime reliability. |
| [GISAgentBench](https://arxiv.org/abs/2608.01645), August 3, 2026, preprint | 349 practitioner-derived multi-step tasks with reference outputs. Best model achieved 32.7% under strict scoring. Different benchmark from GISclaw; results are not directly comparable. Ground-truth data and tolerances matter. |
| [Geospatial Agentic Services](https://www.usgs.gov/publications/geospatial-agentic-services-a-framework-interoperable-geospatial-intelligence), September 28, 2026 | Reusable geospatial services, discoverable skills, distributed execution, provenance and governance. Supports a modular provider/tool architecture. |
| [Systematic literature review on agentic AI and GIS education](https://www.mdpi.com/2220-9964/16/1/1), December 22, 2026 | Recent synthesis of the limitations of agents in GIS, including ambiguous spatial requests, visual quality and validation. |

**Assessment:** The broad idea of agentic cartography is already being pursued, including a near-identical academic blueprint. No single implementation in this search demonstrated the full proposed combination of adaptive intake, cross-medium technology selection, reusable user style profiles, durable autonomous runs, independent spatial and visual evaluations, and portable print/web/GIS deliverables. That combination is the hypothesis to test, not a claim that no competitor exists. The opportunity is engineering, usability, and evidence of quality rather than novelty of the agent architecture alone.

## 3. Product and architecture principles

1. Choose the medium based on the communication problem, not the available toolkit.
2. A map is a geographic artifact, not an AI-generated illustration. Render from real data. Style changes must not silently change feature locations, topology or values.
3. Give every job an explicit specification and acceptance scenarios.
4. Separate data and representation. Maintain a semantic style plan distinct from renderer-specific symbols and APIs.
5. Make cartographic subtraction deliberate. Every layer must earn its place based on a user task.
6. Build durable jobs: resume after interruption, cache expensive data, retry with limits, preserve audit records, and stop on material uncertainty.
7. Evaluate independently. A producer must not be able to rewrite grading criteria to pass its own work.
8. Reuse existing GIS engines and skills. Build orchestration, contracts, quality mechanisms and differentiated product experience.
9. Human approval of consequential assumptions, high-risk outputs, paid/private data, and publication is compatible with an otherwise autonomous workflow.

## 4. Intake and technology selection

Interview adaptively, using only necessary questions. Ask:

- What decision or task must the map enable? Who is reading it? What expertise do they have?
- What geographic extent, scale, time period and level of accuracy matter?
- Where will it be used: screen, book, poster, offline field use, presentation, GIS analyst workflow?
- Which essential features should stand out? Which information can be removed?
- Do you have existing data, source requirements, cost limits, licenses or sensitive information?
- Which visual examples, palette, typography and mapmakers do you admire? What should we avoid?
- Does this require interactive exploration, filtering, editing, spatial computation or accessibility?
- What would make the final map unacceptable?

Return a concise recommendation, alternatives and tradeoffs. If the user wants a simple print map, do not build an app. If they want editing and analysis, recommend a GIS project rather than a static export.

| Need | Candidate output and tools |
|---|---|
| Print, guidebook, atlas | QGIS/PyQGIS vector PDF and editable QGZ; optional high DPI PNG; layout templates |
| Interactive public map | MapLibre GL JS and static web app; GeoJSON for small datasets, PMTiles for large static vector datasets |
| Spatial analysis and ongoing edits | QGIS project, GeoPackage/GeoParquet, GDAL; PostgreSQL/PostGIS only if justified |
| Projection-focused static graphic | QGIS or Cartopy; SVG/PDF for editing |
| Custom geospatial application | MapLibre or OpenLayers as appropriate; add backend only for actual requirements |
| Globe or terrain-intensive 3D | Evaluate Cesium or other 3D engines later |
| Proprietary platform requested | Evaluate ArcGIS, CARTO or Mapbox adapters with explicit licensing and cost decisions |

These are candidate technologies; validate them on representative scenarios. Keep a machine-readable capability registry with media, licensing, projection support, interactivity, offline capabilities, accessibility, scale, deployment, and costs.

## 5. Shared specification contract

The first implementation PR freezes a small JSON Schema v0.1 and example fixtures. YAML input is accepted but normalized to JSON. A draft may have unknowns; a locked specification may not omit material decisions. Proposed example:

```yaml
schemaVersion: "0.1"
id: seattle-parks-pilot
purpose: Public orientation to selected neighborhood parks
audience: Visitors unfamiliar with Seattle
area:
  bbox: [-122.41, 47.65, -122.34, 47.70]
  crs: EPSG:4326
outputs:
  - kind: print
    page: {widthIn: 6, heightIn: 9, orientation: portrait}
    format: pdf
  - kind: web
    interaction: [pan, zoom, park-details]
    responsive: true
content:
  primary: [public-parks]
  context: [water, major-roads, neighborhood-labels]
  exclude: [minor-pois, advertising]
style:
  profile: field-guide
  references: []
  hierarchy: [public-parks, water, major-roads, neighborhood-labels]
  accessibility: color-and-text
  palette: {land: "#EDE3D1", water: "#527E99", parks: "#294E3D"}
dataPolicy:
  licenses: approved-open-only
  snapshotsRequired: true
  paidDownloads: false
quality:
  requiredTests: [extent, required-features, valid-geometry, attribution, clipping, label-collisions]
  review: independent
  navigationGrade: false
execution:
  maxRepairAttempts: 3
  publish: false
```

Coordinates, palette and features are proposed pilot settings, not verified real-world source data. Output-specific projection, map scale, bleed and other values must be resolved by the locked plan.

Related contracts:

- **MapSpec:** user intent, content, medium, design, data/quality policy.
- **MapPlan:** selected adapter, CRS and scale choices, processing graph, dependencies, design strategy, expected artifacts, risk and cost.
- **DataManifest:** URL/source ID, acquisition date, version, checksum, license, attribution, CRS, extent, accuracy/freshness, transformations and redistribution restrictions.
- **CartographicStyle:** layer semantic role, priority, visibility, colors, symbols, label rules, scale/zoom-dependent generalization, typography, legend and layout intent. Adapters can record justified output-specific overrides.
- **RunManifest:** job and task IDs, schema/model/tool versions, inputs/outputs, execution logs, costs, artifacts, validation status, unresolved caveats.
- **QAReport:** tests and tolerances, expected/observed evidence, screenshots, scores, critical failures and review status.

Store schema versions and immutable scenario IDs with each run.

## 6. Factory lifecycle

```mermaid
flowchart TD
  A[Interview and inspect inputs] --> B[Draft spec and recommend medium]
  B --> C[Approve and lock specification]
  C --> D[Plan sources, design and tools]
  D --> E[Acquire and validate geographic data]
  E --> F[Generate and compare design options]
  F --> G[Render and package candidate artifacts]
  G --> H[Independent spatial and visual QA]
  H -->|Pass| I[Deliver artifact, provenance and QA]
  H -->|Repairable| J[Bounded repair and rerender]
  J --> G
  H -->|Blocked or ambiguous| K[Ask for decision or stop]
```

Autonomy means continuing through known, authorized steps. It does not mean inventing missing geography or bypassing licensing, costs or release approvals.

Use a deterministic state machine with checkpointed jobs. Start with SQLite and artifact directories. Expose a CLI for intake, validation, plan, run, resume, evaluate and package. A UI or MCP server can wrap the same services after the CLI works.

Suggested stack: Python with Pydantic/JSON Schema, GDAL/OGR, pyproj, GeoPandas, Shapely and PyQGIS. TypeScript for web rendering and Playwright. Containerized workers pin GDAL, PROJ, QGIS, browser and fonts. Keep model adapters provider-neutral; use structured tool calls and logs. Assess licenses before combining components. Introduce queues/cloud orchestration only when local durable jobs are insufficient.

## 7. Cartographic intelligence and quality

Build a curated, cited library of cartography principles and licensed style examples. Seed it with references from [ColorBrewer](https://colorbrewer2.org/), [MapLibre Style Specification](https://maplibre.org/maplibre-style-spec/), QGIS documentation and well-established cartography textbooks, without copying protected maps or proprietary artwork.

The design module proposes two or three alternatives if visual direction is unsettled, explains tradeoffs and encodes selected choices in a reusable style profile. Profiles should store semantic tokens and rules, not renderer-specific screenshots. Initial profiles: field-guide terrain, minimal editorial and thematic analytical. Reuse preference data only with user consent.

| Principle | Verification approach |
|---|---|
| Figure-ground and hierarchy | Focal feature distinguishable from subdued background, candidate image comparisons; blind human evaluation |
| Selective content | Required features present; exclusions honored; evaluate whether reader can complete task without distracting clutter |
| Edge matching and topology | Coordinate/geometry continuity at tile or sheet boundaries; seam fixtures; distinguish intentional gaps |
| Scale and generalization | Check visible detail against scale/zoom and geometry tolerances; inspect overview and detail |
| Label placement and legibility | Collision and clipping tests; inspect rendered fonts and named features at target sizes |
| Thematic integrity | Correct values, aggregation, legend units, class breaks, missing-value treatment and geographic denominator |
| Color and accessibility | Contrast and color vision simulations; equivalent text/table/list for essential web information; keyboard controls |
| Geospatial truth | Validate CRS, axis order, bounds, source IDs, geometry, units and known outputs |
| Print quality | Page dimensions, bleed/safe margins, effective raster DPI, embedded fonts, vector fidelity, attribution |
| Web quality | Mobile/desktop, relevant zoom levels, runtime/console checks, keyboard interaction, performance budgets and attribution |

Hard gates fail the run. Model-based critiques help detect issues but cannot certify correctness. Test qualitative preferences by task-based human review and compare model judgments to human judgments before trusting automated scoring.

## 8. Independent development workstreams

Foundation agent establishes contracts and synthetic fixtures first. Then agents can work independently using example data and stub adapters. Each agent owns a distinct directory, creates a separate branch/worktree and PR, adds unit and contract tests, and reports assumptions, results and blockers. Changes to shared schema require an explicit integration decision.

| ID / agent | Owns | Deliverables and acceptance criteria |
|---|---|---|
| A0 Foundation | schemas/, fixtures/, ci/ | JSON schemas, CLI skeleton, examples, adapter interfaces, fixture checksum and CI. All examples validate and contract tests run locally. |
| A1 Intake and technology advisor | packages/intake/ | Adaptive interview, capability registry, draft spec, medium recommendation with alternatives. Tests verify ambiguous prompts trigger questions and simple paper requests do not lead to unnecessary web apps. |
| A2 Data and provenance | packages/data/ | Open-data acquisition/cache, safe transforms, CRS validation and manifests. Fixture queries reproducible offline; rejects missing licenses and invalid geometry. |
| A3 Cartographic designer | packages/design/, styles/ | Semantic style representation, layer prioritization, style profiles, scale/zoom logic, rationale. Tests for thematic type, required/excluded layers and preferences. Provide style reference research. |
| A4 Print and GIS adapter | adapters/qgis/ | Headless QGIS runner, editable QGZ containing accessible local dependencies, vector PDF and PNG preview. Tests page boxes, clipping, font availability, CRS, project reopen and attribution. |
| A5 Web adapter | adapters/maplibre/ | Local responsive static web bundle, map style, data and accessibility. Playwright tests validate required features, zoom, keyboard interactions, attribution, browser errors and screenshots. |
| A6 Independent evaluator | evaluation/, scenarios/ | Holdout scenarios, expected outcomes, objective geo/print/web checks, visual rubric and report. Seed known failures to prove each checker detects them. No edits to producer code or locked scenarios. |
| A7 Orchestrator | packages/factory/ | Durable state machine, tool registry, job scheduling, audit logs, bounded retries, stop/resume and packaging. Integration tests show failure recovery and correct stop when permissions or budget are exceeded. |
| A8 Competitive research and reuse | research/, adr/ | Execute comparable examples with selected existing tools; document actual capabilities, license fit, cost, latency, accuracy, quality and reuse decisions. No production adapter changes without approval. |

Dependencies: A0 precedes A1-A7 implementation; A8 can begin immediately. A1-A6 work in parallel against the contract. A7 can build against stubs but merges final integration after A1-A6 pass contract tests. A6 maintains independent scenarios from the beginning. Integration lead owns common files and resolves interface negotiations.

### Common agent instructions

Read this plan and the approved schema before implementation. Stay within your owned paths; use mocks and fixtures so other agents are not blockers. Do not invent data or change acceptance criteria to satisfy your code. Record results with commands and concrete test evidence. Do not deploy, spend money, upload user data, or publish without permission. Stop if a shared contract change is required; submit a proposed ADR with rationale. Report a PR-ready diff, test outputs, remaining limitations and dependencies. Review existing solutions first to avoid redundant work.

## 9. MVP and milestone roadmap

**MVP proposal:** A regional public park orientation map. One stable open-data fixture, one approved spec, two deliverable types: print-ready PDF plus editable QGIS project and a responsive web bundle. Produce provenance and QA reports from the same run. No safety-critical or navigation-grade guarantees.

Use three scenarios: print only, web only, and both from one style intent. The same design need not be pixel-identical across media. Demonstrate an automatic repair of a known error and a stop when source licensing is unknown.

**Milestone 0:** Define schema, scenario library, stack/license ADR and benchmark existing tools. Create repo only after owner approves.
**Milestone 1:** Deterministic offline fixture, data pipeline, print/GIS and web adapters; all required geographic tests pass.
**Milestone 2:** Intake and style recommendations plus independent QA, with deliberately seeded defects.
**Milestone 3:** Durable end-to-end runs and recovery; no human prompting after spec lock except material decisions. Package artifacts and logs.
**Milestone 4:** Real user pilot, human review, baseline comparison, fix quality failures. Add a new medium or map type only after evidence of reliable operation.
**Later:** Atlas series/edge matching, richer source discovery, cloud execution, offline bundles, OpenLayers/Cesium/other adapters, organization style profiles, more advanced GIS analysis and reusable workflows.

Rough planning assumption: six to eight weeks for a prototype with parallel agent-assisted work and human integration/review, not a delivery commitment. Estimate again after M0 benchmarks.

## 10. Evaluation and definition of done

Keep producer tests separate from externally managed acceptance scenarios. Begin with a single-agent baseline and fixed workflow, compare multi-agent runtime orchestration only if it improves cost, quality or reliability.

- All hard checks pass on every delivered pilot artifact; no missing required data, wrong CRS, invalid source rights, or absent mandatory attribution.
- Print page sizes and required output formats verified; GIS project can reopen; web bundle renders on mobile/desktop without blocking errors.
- A reviewer not responsible for generation judges maps using an agreed rubric and completes intended tasks. Target a median score of at least 4/5 for hierarchy, legibility and appropriateness in the pilot; calibrate with actual human reviewers rather than asserting universal validity.
- Test at least 10 predefined scenarios including failures (bad CRS, missing data/license, seam mismatch, overcrowding and a resume after interruption). Record success rate, interventions, runtime, model tokens/cost, quality and repeatability. Holdout scenarios may not be edited by generating agents.
- Compare to hand-created reference, conventional scripted QGIS/MapLibre output and an existing agent tool if available. Include model/engine versions, raw evaluation evidence and known failures.
- Bounded retries and explicit terminal states. Run can resume without redoing completed deterministic stages.
- Deliver original source data only when redistribution permits it; otherwise provide fetch instructions and manifests.

Definition of done: working, reproducible outputs, documented build/run instructions, independent evidence of fidelity and design quality, and no unauthorized external actions. Agent claims or a green unit-test suite alone are insufficient.

## 11. Risks and controls

| Risk | Mitigation |
|---|---|
| Polished but geographically false map | Only trusted data pipelines, deterministic CRS/geometry checks and known-answer tests |
| Design judged by the same model that generated it | Independent evaluator, fixed external scenarios and user task assessment |
| Excessive autonomy or token cost | Allowlisted tools, time/cost/run limits, three repair attempts by default, pause/resume and clear stop reason |
| Untrusted inputs, data or prompt injection | Treat external content as data; sandbox workers, least privilege, network policy and validated structured inputs |
| Privacy or licensing violation | Source registry and explicit permissions; no secrets in logs; no redistribution, paid acquisition or deployment without approval |
| Tool API drift and renderer differences | Version pins, capability-based adapters, contract tests, output-specific overrides |
| Scope explosion | Start with one use case, two media, existing open engines; add capability based on pilot findings |
| Name collision and uncertain novelty | Search names/trademarks before public launch; benchmark competitor workflows; position on demonstrable differentiation |

Safety-critical maps, nautical navigation, emergency evacuation and other regulated products require specialized authoritative sources and professional review; exclude them from the first release. A map labeled for orientation is not a certified navigational product.

## 12. Decisions and immediate next actions

Proposed: open-source, local-first, CLI-first, Python core and TypeScript web adapter, QGIS and MapLibre as first backends, user-approved spec, independent scenario harness, a modest non-navigational pilot. If the public project proceeds, evaluate an appropriate repository name, code licensing, and data/license separation before creation.

1. Assign A0 to define the schema, example fixtures, and dependency contract. Assign A8 to benchmark the closest existing implementations in parallel.
2. Have A6 establish acceptance scenarios and scoring rules independent of map generation.
3. Once the contracts are approved, dispatch intake, data, design, print and web workstreams using stubs.
4. Integrate with the orchestrator; run a complete pilot and publish measured outcomes only after approval.

No repository was created or modified in this research and planning session. No competitors were run, purchased, or technically audited. The next engineering stage should validate these claims against actual software and data before committing to build versus reuse.
