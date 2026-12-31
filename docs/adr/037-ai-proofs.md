# ADR-037 · Local AI cartography proofs

2026-12-30 · Experimental decision for synthetic print proofs

Use two opt-in CLI operations. Planning translates a brief into questions or an unregistered proposal and drafts. Proofing requires a separate, verified approval for a planned Copper Vale or Juniper Wash print draft. Reuse the existing source, design, rendering and independent inspection functions. Leave the SQLite worker, frozen manifests, pilot conditions and owner decisions unchanged. No proof creates an accepted job.

Each model turn has a role, input, narrow response schema and optional page. Keep the request and response digests alongside the proof. A critic sees the reader task and one sheet in a new context. A cartographer sees findings and measured label failures. It can choose an unused placement strategy or stop. Only an isolated, measured LBL-01 failure permits repair under [ADR-011](011-bounded-repair.md). A visual concern alone goes to review. No model can remove a feature, overrule a check or grant approval.

Use a loopback model with locally installed weights or exchange files explicitly with a separate assistant. Keep cloud connections and credential handling outside this experiment. The operator controls any sharing. The prototype trades crash recovery for isolation from the production ledger. Revisit that tradeoff before worker integration. [ADR-015](015-quality-authorities.md) still applies to every candidate.
