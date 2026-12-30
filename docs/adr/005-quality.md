# ADR-005: independent QA
Date 2026-12-27 | Accepted
Decision: independent evaluator owns oracle and acceptance code; reads artifacts and approved input snapshots, not producer assertions. Validate actual coordinates, page boxes, decoded pixels, attribution, accessibility, source rights, semantic parity and visual quality. Model critique advisory only. Browser screenshots depend on OS/fonts/browser versions [R16]; pin or document environment. Missing/failed blocking checks block acceptance.
Alternatives: single producer self-check is fast but circular; pixel comparison alone ignores meaning.
Consequences: freeze adversarial cases, independent expected geometry, human cartographic review for benchmark. S6 calibrates rubric and keeps producer changes out of acceptance baseline.
