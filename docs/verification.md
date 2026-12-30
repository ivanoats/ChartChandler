# Verification record

For target Mac results see the [current progress report](progress.md). The following historical notes describe the supplied package before extraction.
2026-12-27, isolated Linux staging workspace, not the target Mac. No Git operations or remote changes.
- Original v0.1 ZIP extracted and nine contract tests passed before changes.
- Python 3.12.16, FastAPI 0.141.1, Pydantic 2.13.4, uvicorn 0.52.1, jsonschema 4.26.0, httpx 0.28.1 (preinstalled). Ran `PYTHONPATH=services/factory python -m unittest discover -s tests -v`: 14/14 passed, including five new HTTP/draft registry tests. TestClient emitted a dependency deprecation warning; investigate during S1.
- Node 24.24.0, pnpm 11.25.0. `pnpm install --offline --ignore-scripts` failed because cached TypeScript metadata was unavailable (ERR_PNPM_NO_OFFLINE_META). No Next typecheck/build/browser test or lockfile verified. No online dependency installation attempted.
- QGIS, GDAL Python, LangGraph not installed; no orchestration engine or actual map rendering run. No approval or job execution implemented.
- Initial code includes draft-only API, SQLite persistence, schema validation, server hash, server-rendered draft-list studio source. API integration tests use temporary SQLite databases and no external services. It is not a secure multi-user service.
- The original schema, fixtures and nine contract tests are unchanged. Historical workflow moved under docs/archive rather than enabling CI. The original ZIP remains unchanged.
- Target ~/dev/chartChandler is not mounted in this execution environment; stage and transfer the ZIP. Do not overwrite existing files without review.
