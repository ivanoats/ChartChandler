# Product requirements
## Purpose
Deliver the simplest map or spatial product that satisfies a communication or analytical task. The user defines intent, not implementation. The factory proposes a medium and design, obtains approval of consequential assumptions, then executes bounded autonomous production.

## Workflow
Intake → proposed MapSpec and alternatives → approval → source and verify data → design → render → independent checks → targeted repair → package or escalate. Persist each stage so work resumes without repeated prompting.

Interview adapts to purpose, audience, extent, currency, data rights, accessibility, delivery medium, style references, essential layers, omissions, and budget. Style preference lives in a reusable profile, but geography and semantics never change to satisfy aesthetics. Show the user why the chosen technology is sufficient and where it is limited.

## Cartographic design
A reader should see the subject first, understand its relationship to the surrounding geography and know how much precision the map supports. Every proposal explains its visual hierarchy, figure–ground contrast, label priorities and choices about what to leave out. Generalization must preserve topology and essential features. Color, symbol shape, line weight and typography must remain legible at delivery size, including when color alone cannot convey the distinction.

Print and web may differ in composition and detail by scale. Both must preserve the approved geography, feature meaning, attribution and relevant uncertainty. Review the rendered map against its audience’s task using the [cartographic design guide](docs/cartography.md) and [quality rubric](docs/quality.md).

## Scope
MVP: CLI/project folder, JSON MapSpec, local durable runs, reproducible static print PDF and PNG plus editable GIS source, and a static interactive web-map adapter for the same approved geographic intent. Select print for fixed publication, graphics for single-view communication, web for exploration, GIS for editing/analysis; full application only when simpler options fail. First implementation is print; web follows. GIS editable artifacts are supported through print adapter; general spatial-app generation is backlog.
The MVP runs locally. A hosted version is the next target: [Phase 9](docs/implementation-plan.md#phase-9--offer-a-hosted-version) adds accounts, private storage and isolated jobs, starting with invite-only map review. The local version needs no ChartChandler account. It is meant to use paid AI models by default because they give better results, with local Ollama models as an option. See [ADR-073](docs/adr/073-hosted-target.md).

No payment flows, autonomous purchasing, proprietary data ingestion without permission, or navigation certification in the MVP or the hosted pilot.

## Development inputs
Build and evaluate Chart Chandler as a general-purpose factory before any client application. Use invented test geography and openly licensed, version-pinned generic examples. A synthetic print map and web map of the same fictional route validate shared intent and cross-medium rendering. Add a real public-data map benchmark after synthetic integration. No client data, real route investigation or client-specific templates during this phase.

## Success criteria
- Synthetic job completes without repeated prompting, and recovers after an injected interruption.
- Print and later web outputs retain approved route and layer semantics; only presentation differs.
- Independent checks detect bad CRS/extent, omitted eligible feature, wrong scale/units, missing attribution, cut-off labels and false completion.
- Every map records input checksums, versioned specification, renderer versions, decisions and evaluation results.
- No deliverable declared accepted with any blocking check failing or unverified.
- Factory proves a generic print and web job, including adjacent map sheets and repeated execution. Owner signs off the visual rubric before client adoption.

## Design and review goals for v0.3

Trace map decisions to the audience and task. Show alternatives when they clarify a tradeoff. Preserve essential features at the intended scale and explain omissions. Report geographic integrity, cartographic craft, aesthetic quality and communication effectiveness separately. Show evidence and uncertainty for each issue. Models may advise only when approved. Every revised candidate needs fresh independent checks and accountable review. See the [local handoff assessment](docs/handoff-v0.3.md).
