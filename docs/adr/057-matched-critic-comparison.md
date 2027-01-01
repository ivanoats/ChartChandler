# ADR-057 · Compare critics on the same maps

2027-01-01 · Proposed for [Phase 7.6](../implementation-plan.md#76-prove-that-each-agent-earns-its-place)

## Context

A model can flag every altered sheet by flagging every clean one too. Two critics can have the same hit rate while missing different features. The factory needs to show whether a critic found anything the single-sheet PDF checks missed and what happened on the matching clean maps.

## Decision

Add a local, offline [comparison command](../critic-holdout.md#compare-completed-trials). Rebuild the [assignment and baseline](055-critic-holdout.md). Replay each [confirmed journal](056-blind-critic-capture.md) with its proposal digest. Ignore saved report files. Compare only distinct runtime revisions on one assignment. Retain the independent scorer’s thresholds, denominators and treatment of missing answers.

For each combination of methods, count where both succeeded, only the left succeeded, only the right succeeded or neither succeeded. Do this separately for altered sheets, clean controls and complete pairs. A correct pair requires both judgments from the same method. Do not combine a hit from one method with a clear control from another.

Record how many replies have timings and show their mean. A missing duration is unknown. Include the provider cost per scheduled map job. Keep summaries, digests and trial material local.

## Limits

The PDF checks use vector geometry that the visual critic cannot see. This comparison measures performance on the assigned task. It cannot measure human preference, demonstrate causality, select a provider or authorize repairs. Practice sets are too small to pass. Repeats require separate approvals and reports. They do not add new geography.
