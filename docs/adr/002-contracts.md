# ADR-002: contracts and approval
Date 2026-12-27 | Accepted
Context: heterogeneous renderers must preserve map intent, rights and geography.
Decision: JSON Schema Draft 2020-12 authority; jsonschema runtime validation, Pydantic boundary models, Ajv 2020, generated TS types only after tested parity [R5,R6]. Server owns serialization and SHA-256. Separate cryptographic approval record from a draft's status. One medium per v0.1 spec, sibling specs for multi-medium group. No auto-approval based on model output.
Alternatives: TS/Zod or Pydantic-first schemas duplicate or risk changing existing contract; protobuf less human-editable.
Consequences: semantic checks beyond schema and negative fixtures needed; S2 defines approval and manifest schemas. No schema migration or implicit defaults yet.
