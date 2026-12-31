# ADR-044 · Limit the first public map to a pinned San Juan proof

2026-12-31 · The owner approved this subset and its terms. The implementation is proposed for review.

## Context

Phase 6 needs a test of real geography without enabling arbitrary data or claiming that a human has accepted a map. The owner requested the first real map and approved the 2025 San Juan County Census subset for the repository. The earlier synthetic benchmark remains open for a separate decision.

## Decision

Allow exactly the [San Juan files and rights](../salish-sources.md) in a checkout-only proof worker. The data digest is `7c786afea2b551a27b908e9c5a27a10a245c9c4b2b63b2010c6cac11bc2b328f`. The [provenance](../../fixtures/public/san-juan.provenance.json) digest is `a1e6c2ff71d092fbc22e7567275265cdb931a3ee44e09330d665063320bfc987`. A new source, digest, license or purpose requires fresh review. No client files, live fetches, model calls or paid operations enter the worker.

The source is approved. Both MapSpecs stay drafts. Only `factory-0.3.1-salish-proof` can enqueue these two exact drafts with a zero-cost proof request. The existing ledger slot and run field named for approval contain the request and its digest. The request has no human authority. Jobs start at `QUEUED`, reuse the normal source, design, render and evaluate checkpoints, and stop at `BLOCKED`. A worker may retry an interruption once. It cannot repair geography, package, publish or accept this proof. Existing policies and the synthetic registry keep their original boundaries.

Compare two separate jobs per medium, including their manifests, output bytes and QA. Keep recovery evidence in independent tests. Record the owner's decision separately against the exact review file and its six named files. A changed pair requires another review. The receipt is a local annotation under the single trusted operator model. It cannot authorize release.

## Consequences

The orientation study may proceed while the synthetic pair awaits review. General public inputs, benchmark promotion and publication remain closed. The [original Census controls](../../fixtures/oracles/salish.md) test source fidelity. They cannot establish current service, hydrographic accuracy or a safe navigation route.

## Scope of the decisions

The owner approved the data and terms, requested revision of the first local pair, then approved the corrected local pair on 2026-12-31. The revised review file has SHA-256 `fc613f6f2f3ff1a24f20766cbd46b2a37b9bb2552918663031646925abb51a35`. This identifies the file on the reviewer's machine. It includes four random job IDs, so a fresh run has a different review digest. The receipt and files remain local. Approval of the software change is a separate pull request decision.

The decision command checks the original jobs, manifests, source, design, QA and rendered bytes again. It also checks both repeats and the complete exported review. The ledger distinguishes a failed evaluation from a proof that reached human review. Only a person can make a decision. The confirmation flag records an attestation by a trusted local operator and provides no identity authentication.
