# ADR-031 · Vary print rendering, palettes and symbols independently

2026-12-30 · Accepted for local synthetic rehearsals · [Operator guide](../s13-pilot.md)

## Problem

The two compositions in [ADR-030](030-independent-print-layouts.md) shared a drawing engine, color choices and symbol construction. A reader might recognize the producer. Giving a new renderer an exclusive palette or stop shape would create a fresh cue.

## Decision

Two agents independently developed a direct PDF writer and alternative cartographic treatments against the same planned-print contract. A third agent owns acceptance. The operator freezes three explicit choices together on a neutral print edition with a composition. Intake, MapSpec resolution, job evidence and replay preserve the choices through placement repairs. Requests without the trio retain the previous behavior. The atlas contract adds the Press adapter and diamond symbol. The frozen Meridian Reach contract stays unchanged.

| Axis | Options | What changes |
|---|---|---|
| Drawing | ReportLab or Press | ReportLab embeds local TrueType faces. [Press](../../services/factory/chart_chandler/renderers/print/press.py) writes PDF paths, text, page furniture and resources directly with pypdf. It measures standard PDF faces with pdfminer.six and uses WinAnsi text. |
| Palette | Standard or alternative | Each approved profile has a second set of role colors. Survey uses cool land and a raspberry trail, Heath uses straw and olive with a dark red trail, and Ink remains grayscale. |
| Symbols | Round or diamond | Round stops accompany continuous contours. Diamonds accompany dashed contours with phase set from line distance. The legend changes with the map. Filled and open centres retain the selected edition's hierarchy. |

The two writers share geographic preparation, clipping, collision rules, design requirements and the final PDFium rasterizer. Press can draw without the ReportLab canvas or its font measurement. Standard fonts may differ across PDF viewers. Only the pinned 300 dpi PNGs enter the common reading interface. PDFs, font evidence and treatment names stay with the operator. The [browser check](../../tests/renderers/web/pilot-preview.mjs) allows only the image header, 300 dpi resolution, pixel data and end marker in a version 5 PNG.

## Checks and limits

The [schedule](../../services/factory/chart_chandler/pilot_schedule.py) crosses the three binary choices with composition. Each combination occurs three times across 48 main assignments. The [measurement plan](../research-pilot-methods.md) describes what remains confounded. The separate Copper Vale comparison varies one axis at a time.

[A6](../../services/factory/chart_chandler/evaluate/pipelines.py) checks the actual delivered marks, font resources, map and key against separate expectations. Tests also exercise changed registration, visible production cues, missing files and altered assignment records. A passing software check grants no visual approval or release. Partial rehearsals remain incomplete.

Shared geography, label strategy, typography conventions, notices and UI could still identify a common source. Both writers belong to one deterministic factory condition. No human recognition, superiority or learning claim follows. A separate study decision is required before recruitment.
