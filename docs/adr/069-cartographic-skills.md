# ADR-069 · Give agents task-specific cartographic guidance

2027-01-01 · Proposed

## Context

A map can meet a geometric constraint while leaving its reader unsure which symbol a label names. Design, diagnosis and reader feedback require different evidence. Sending design reasoning to a critic before the first look can bias the critique.

## Decision

Maintain six [cartographic skills](../cartographic-skills.md) in the source checkout. Use one guide per task. Allow the planning agent to consult typography, terrain and color guidance as relevant. Keep the critic’s first look independent. Interpret human feedback in a separate step.

Keep a local list of names in `.agents/skills/catalog.json`. The core distribution includes the catalog and the listed SKILL.md files. The CLI lists summaries and returns a selected guide with a digest of the file bytes. It never searches personal skill directories. UI metadata belongs to the checkout. Use the checkout for linked docs and rendering exercises.

The guides are opt-in advice for operators and their tools. Preserve [independent checks](015-quality-authorities.md), [explicit model and budget approval](045-paid-model-access.md) and the [approved repair boundary](067-press-clearance.md). No worker loads new prompts implicitly. An approved job still requires a new draft for changes to type size, weight, color or framing.

## Consequences

A client can choose a guide by name and record its version and digest. The digest identifies instructions, without proving the agent followed them. Existing jobs, costs, approvals and replay inputs stay unchanged. Evaluate any future runtime integration on unseen cases with independent checks and human evidence before changing defaults.
