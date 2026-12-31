# ADR-032 · Select geography, label placement and rasterization separately

2026-12-30 · Accepted for local synthetic rehearsals · [Operator guide](../s13-pilot.md)

## Problem

[ADR-031](031-independent-pipelines.md) varied vector drawing, palette and symbols. Both writers still consumed the same clipped linework, the same placement policy and the same PDFium images. Giving Press exclusive access to new processing stages would make the new stages a cue for the writer.

## Decision

For planned neutral print jobs with all version 5 choices, add three optional fields as one complete group. Either PDF writer can use any of the eight combinations. Omitting the group leaves previous plans and approvals intact. The group participates in the requirements fingerprint, profile, proposal, MapSpec, run and candidate evidence. Repairs can only change the allowed placement strategy inside the approved algorithm. The bound source and page constraints remain fixed.

| Field | First implementation | Independent implementation |
|---|---|---|
| `preparation` | `atlas` uses PROJ, an analytic count of overlapping windows and GEOS intersections in projected metres | [`survey`](../../services/factory/chart_chandler/design/survey.py) uses a fourth-order Krüger series on WGS84, searches feasible centred frames, clips lines by segment fraction and cuts polygons in sheet coordinates. It tracks distance along the original lines to register dashes across joins. |
| `lettering` | `classic` tries local offsets and bounded backtracking during repair | [`compositor`](../../services/factory/chart_chandler/renderers/print/compositor.py) searches groups of placements from west to east. It retains up to 24 partial solutions, protects trail clearance and scores nearby stops, roads, water and leader costs. |
| `rasterizer` | `pdfium` draws pages in process | [`poppler`](../../services/factory/chart_chandler/renderers/print/poppler.py) runs the separate local pdftoppm executable for one 300 dpi RGB page at a time. The PDF enters on stdin and the page returns as a binary PPM. |

The pilot records the installed Poppler 26.12.0 executable and its SHA-256. The worker uses a fixed path, page limits and timeout. A missing or changed binary fails the selected path. No downloads, implicit fallback, linking or bundling. Version 6 planning and verification need this build. The tool remains optional for previous rehearsals and other maps. The executable pin does not pin every dynamic library or system font. As in [ADR-023](023-apache-core-gpl-adapter.md), distribution review stays open.

## Evidence and limits

A6 compares the approved stage identities to the registered tools and checks the projected vertices, scale, visible marks and individual labels. For Poppler pages it separately invokes the pinned executable in PNG mode and compares every decoded pixel. This detects substituted exports and byte-level processing mistakes that change pixels. Both Poppler calls rely on the same renderer, so independent vector and geographic checks still matter. The common Pillow export keeps PNG packaging neutral.

A direct name must be closer to its intended stop than to its neighbours. Compare distances to the text envelope, including the writer’s baseline offset. Prefer a larger margin where there is room. Use a leader when direct placement is ambiguous. A6 independently checks the delivered labels against the stop positions.

The [matched gallery](../../scripts/pilot_stages.py) varies one stage at a time. Geography should coincide within tolerance. Label placement may change without moving features. Rasterizers must receive identical PDF bytes for the matched pair. Public regression tests disable the original stage calls and repeat both writers. The reader gets only the neutral interface and PNGs.

The paths share the source catalog, print brief, cartographic requirements, Shapely/GEOS geometry operations, writer-specific type metrics, PNG packaging and evaluation criteria. All tasks still come from one deterministic producer. [The schedule](../research-pilot-methods.md) balances pairwise exposure across the main set. It cannot measure human recognition or rule out learning. There is no recruitment, human response capture or release authority.
