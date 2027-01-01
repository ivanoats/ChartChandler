# ADR-055 · Keep paired map faults out of the critic’s input

2026-12-31 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

A critic can report that a sheet looks crowded without finding the right stop. It can also guess that every sheet has a problem. The public stream experiments exposed the same routes during development. We need fresh maps, exact localization and a way to count unnecessary interventions.

## Decision

Generate a new local assignment after development. Keep the procedure and three practice pairs public. Keep each assignment’s seed, questions, PDFs, key and results on the operator’s machine. Two lists split the twins and balance clean and altered sheets. Deliver one image and its task per fresh conversation. A critic must have no access to the workspace, the companion sheet, prior answers or evaluation results.

The printer makes five-stop trail plates without receiving any expected stop name. The evaluator reconstructs the answer from the two PDFs. It requires one rigid label translation, unchanged stop associations, a clean original, meaningful coverage of one specified feature class and loss of visible ink. Reject an invalid comparison before scoring. Compare the critic with a vector check that sees one PDF at a time. Its access to geometry gives it an advantage on these tasks.

The [protocol](../critic-holdout.md) fixes the screen before capture. Preserve every scheduled sheet, even if an answer is missing. Tie each answer to the request and image, verify the sealed files and rebuild the assignment before scoring. A result describes supplied answers only. It cannot authenticate their source.

## Consequences

The screen covers label obstruction in one family of fictional walking maps. Passing warrants further study. It cannot justify automatic repair, replace human review or change the worker. These are standalone test plates, outside the MapSpec catalog and the private S13 study. Existing approvals and replay evidence stay unchanged. [ADR-045](045-paid-model-access.md) still requires separate approval of the model and job budget before live capture.
