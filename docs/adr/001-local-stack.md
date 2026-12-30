# ADR-001: studio and backend
Date 2026-12-27 | Accepted direction
Context: interactive interviews, map previews, stateful progress and local GIS execution, existing TypeScript/Python expertise.
Decision: Next.js App Router + React/TypeScript studio, FastAPI API, Python worker. Keep Python the authority; Next does not duplicate jobs. Astro for optional public editorial site; Vite for independently portable map outputs. Vite SPA is a credible simpler studio alternative if server proxy is unnecessary. Next self-host supports streaming, but deployment/proxy buffering must be tested [R1]. Astro islands favor content-first pages [R2]. Vite supports static bundles [R3]. FastAPI advises external worker patterns for heavy computation [R4].
Consequences: two runtimes; server fetch and same-origin boundary simplify browser integration. Build and typecheck on Mac in S1; if Next footprint/complexity unjustified switch the studio to Vite. No serverless rendering.
