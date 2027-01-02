# ADR-006: local by default
Date 2026-12-27 | Accepted

2026-12-30 update. The owner authorized a public source repository and a first push. [CI](../../.github/workflows/ci.yml) checks synthetic examples. The factory stays on loopback. The original decision below applies to runtime access and future publication decisions.

2026-12-31 amendment. [ADR-045](045-paid-model-access.md) permits model access under the software user’s explicit approval of the model and budget for each run. The local default remains in force.

2027-01-01 amendment. [ADR-060](060-outside-maps.md) lets a Phase 8 job read a map or repository the software user names, and push to GitHub after they confirm the exact change. Other jobs keep the limits below.

2027-01-02 amendment. [ADR-073](073-hosted-target.md) makes a hosted version a product target with its own entry point. It may have accounts and paid hosting once the owner approves the provider, cost and deployment. Local mode keeps the limits below.

Decision: bind to loopback, no hosted accounts, external data access or paid models by default; no GitHub repository creation/modification. Explicit consent for external access, license, spend, deployment and publication. SQLite and local files, no PostGIS until concurrency/scale needs it. Model-proposed tool calls pass allowlisted parameters; no general shell. MCP optional protocol, not a security boundary [R17].
Consequences: local user trust is not multi-user auth; future remote service needs auth, tenant isolation, resource limits and threat model. S7 verifies blocked paths, cross-origin writes, cost caps, cancellation and data rights. Current draft-only code has no renderer/model/network input.
