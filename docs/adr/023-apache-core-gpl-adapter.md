# ADR-023 · License the core under Apache 2.0 and separate the QGIS adapter

2026-12-30 · Accepted · Implemented locally in 0.3.1 · Distribution review open

The [implementation and verification record](../adr-023-verification.md) covers the completed migration. The decision and trial plan below preserve the rationale at the time of selection.

## Decision

Choose [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) for ChartChandler's original factory, CLI, Studio, web exporter and shared specifications. Target a separately installed **GPL-3.0-only** program for the QGIS work. Replace PyMuPDF throughout the core before offering an Apache-only distribution. This decision settles the open license choice in the [decision log](../ADL.md). [ADR-006](006-local-security.md) still governs local operation and publication.

Anyone may offer commercial services, including cartographic production, integration and support. Apache 2.0 permits proprietary forks and includes a contributor patent grant. We accept that improvements may stay private. Maintainership determines the official roadmap, merges and releases. The license grants no general trademark rights. Document who can approve releases and how third parties may describe their services before launch.

The decision applies to code we have the right to license. Preserve third-party terms and review source data, font embedding, artwork and bundled web code separately. A customer PDF does not automatically inherit the tool's license. A web export that ships code must carry the applicable notices.

## Separate the native renderer

[ADR-004](004-renderers.md) already calls QGIS in a child process. At `138a175`, the [factory wheel](../../services/factory/pyproject.toml) still selects the entire `chart_chandler` package, including native scripts. The [print launcher](../../services/factory/chart_chandler/renderers/print/__init__.py) passes the specification, geometry and sheet over stdin. The [guide launcher](../../services/factory/chart_chandler/renderers/guide.py) passes a plan and local files for **both** print and web. The [study launcher](../../scripts/larchwater.py) also runs QGIS.

Use GPLv3 for the adapter because the installed QGIS 4.4.1 Python core header permits GPLv2 or later and PyQt6 6.12.0 metadata specifies GPL-3.0-only. Check those grants again for each supported build. See the [QGIS license](https://www.qgis.org/license/), [PyQt terms](https://www.riverbankcomputing.com/software/pyqt/intro) and [Apache compatibility guidance](https://www.apache.org/licenses/GPL-compatibility.html). Apache code may enter a GPLv3 work under the applicable conditions. This does not allow an Apache-only distribution of a combined GPL work. Avoid relying on GPLv2-only compatibility.

1. Move `renderers/print/{native,guide_native,guide_plates}.py` and the standalone `design/larchwater/` study, including its local helpers, out of the factory package into a sibling `adapters/qgis/` project. Move QGIS discovery, resource pins and native environment setup with them. Give the adapter its own executable, dependencies, tests, license text and source archive. Require a separately installed QGIS. Exclude the adapter from core wheels, source archives and default installs.
2. Specify a versioned, renderer-neutral batch command. Accept a documented job file with sheet geometry, CRS, scale, style and relative paths to staged GeoJSON, GeoPackage, TIFF or PNG inputs. Return declared artifacts, tool versions and diagnostics. Support direct invocation without the factory. Exchange no Python objects, callbacks, private job state or executable expressions. No cross-package imports. Keep approval, limits, cancellation, artifact validation and independent QA in the core.
3. Prove that the core installs and runs a non-QGIS workflow without the adapter. An explicitly requested QGIS operation must report a missing or incompatible adapter before rendering. Exercise the command with a standalone fixture and a substitute implementation. Recheck project reopening, relative paths, offline operation, both guide media and interruption recovery.

A process boundary alone cannot establish legal independence. The [GNU FAQ on aggregation](https://www.gnu.org/licenses/gpl-faq.html#MereAggregation) considers both the communication mechanism and its meaning. Review actual coupling and distribution with licensing counsel before release. If the programs form one work, stop the Apache-only distribution of that combination and revisit the design or distribute the combination under compatible GPL terms after review.

## Replace PyMuPDF

[PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html) is available under AGPL or commercial terms. It is a direct runtime dependency of the atlas, guide and independent evaluator, including checks on QGIS output. Moving native scripts alone leaves that dependency in place. We want a core that downstream users can redistribute without buying a license or taking on AGPL obligations.

Use the [local PDF investigation](../research-pdf-alternatives.md) to guide a staged trial. Start with ReportLab for drawing and font metrics, existing pypdf for page structure, PDFium for rendering and opacity, and pdfplumber for independent text and path inspection. No replacement has passed acceptance yet.

- A0 should version the [atlas profile](../../spec/v0.3-atlas/profile.json), types, adapter identifiers, runtime checks and evidence records together. Preserve historical manifests and hashes. Never label new output as `pymupdf` or replay old approvals against changed artifacts.
- A4 should port atlas and guide composition, previews, comparison scripts and font measurement, including the shared web label layout. A6 independently ports artifact probes and fault construction. Require the existing scale, seam, visibility, typography, exact PDF-to-PNG and repeatability checks. Only A6 may change oracle expectations.
- Run S4–S6 and S10–S12 on synthetic fixtures, then S14 recovery. Audit runtime, test and optional dependency graphs, locks, scripts and built archives for remaining MuPDF code. Verify the Apache core in a clean environment without PyMuPDF, QGIS or PyQt.

## Release conditions

A0 must inventory rights, install the unmodified Apache license text and scoped package metadata, preserve required attribution and applicable NOTICE content, and verify archive contents. Supply the adapter separately with [GPLv3](https://opensource.org/license/GPL-3.0), copyright and change notices, and complete corresponding source including required build and installation scripts when distributing binaries. Check native dependency and font redistribution rights before bundling anything. This ADR records the choice. It grants no release approval and makes no compliance claim for the current prototype.
