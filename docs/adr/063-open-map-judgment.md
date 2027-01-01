# ADR-063 · Let the critic choose what matters to a visitor

2027-01-01 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

The [route competition study](061-route-competition.md) describes the problem before asking the critic to find it. A production reviewer needs to decide what matters without that hint. Giving the critic named defect categories, even just in an output schema, would supply the hint again.

## Decision

Ask what would most hinder a first-time visitor reading a fictional route. Use the [same task and unrestricted observation](../open-map-judgment.md) on a city rail diagram, a ferry map and a ridge trail. Compare two modest changes to individual place names against unchanged companions. Split twins across lists and give the critic one image per conversation.

Freeze the answer key and independent PDF check before capture. Two independent readers code the first concern without seeing the key, map or companion. Preserve the critic’s exact feature field. Leave any disagreement unresolved and block a passing screen. Report disagreement, other concerns, control performance and matched success alongside recall. A control lacks the planted changes but might have a different legitimate problem.

## Consequences

The code can replay saved observations without a provider. The assignment, replies and findings stay private under [ADR-045](045-paid-model-access.md). This small experiment tests whether the critic volunteers a specific issue ahead of other priorities. The reader task constrains the judgment. It cannot establish a human preference, reader success or authority to repair or approve a map.
