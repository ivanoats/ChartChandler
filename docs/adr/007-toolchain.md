# ADR-007: package and native toolchain
Date 2026-12-27 | Provisional
Decision: pnpm workspace and uv Python project, Node LTS and Python 3.12 candidate, separate QGIS-managed Python. uv supports lock/sync [R18]; pin exact versions after successful Mac smoke tests. No Docker requirement on Mac; containerized Linux renderer can be optional reproducibility path. Preserve local development and CLI.
Alternatives: npm/pip work but workspace/locking convention less aligned; a single Python environment risks native QGIS/GDAL mismatch.
Consequences: package ranges are starters, not locks. Verify dependency resolution, native ABI, architecture, licensed font/source inputs and build reproducibility in S1/S4.
