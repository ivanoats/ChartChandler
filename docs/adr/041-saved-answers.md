# ADR-041 · Save each AI answer before using it

2026-12-31 · Extends [ADR-037](037-ai-proofs.md) for detached proofs

ADR-037 gave up crash recovery. An interrupted run lost every answer, and starting again asked the model for all of them. That costs time now and would cost money with a hosted model. A second answer can also differ from the first, so a restart could change the map.

Wrap each model so that its answer is saved before the caller sees it. The key is the digest of the whole request: role, instructions, input, schema, image digest and scope. An identical request gets the saved answer. Any change is a new question. The scope already includes the approval, the attempt and the images, so an answer cannot move to another approval.

- Save the complete request, the answer, the model identity and a digest of the answer in one private file. Publish it in one step and never overwrite it. If two runs race, both use the first answer.
- Refuse a damaged file, or an answer from another model. Never treat either as a reason to ask again. After a restart, the local adapter also refuses different weights.
- Save an answer that breaks its schema too, and refuse it again on a restart.
- Rebuild the proof from the start on each run. Rendering is repeatable, so the requests match and only missing answers are asked for.

A crash after the model replies and before the save finishes asks that one question again. No client can close that gap alone. The digests detect damage, not a deliberate edit by someone who can write to the folder.

Only the command line may import the agents. Tests keep them out of the renderers, the evaluator and the worker. The worker needs its own record of agent stages, attempts and cost, which is a separate decision. The subscription comparison script creates a new approval on each run, so it does not resume.
