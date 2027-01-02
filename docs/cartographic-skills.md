# Cartographic skills

Start with the reader’s question. For example, “Can a walk leader find each stream crossing on a two-sheet handout?” A designer considers what to emphasize. A fresh critic tries to find the crossings without seeing the designer’s explanation. A person can then tell us which map they would use. Each gives us different evidence.

## Choose a skill

| Reader or operator question | Skill | What to expect |
|---|---|---|
| What should stand out and what can we omit? | [cartographic-design](../.agents/skills/cartographic-design/SKILL.md) | A proposed hierarchy, scale and layout, with explicit tradeoffs |
| Does this name belong to the right stop? | [cartographic-typography](../.agents/skills/cartographic-typography/SKILL.md) | Evidence about competing symbols, wrapped names, leader paths and clearance |
| Does the climb really get steeper on a phone? | [cartographic-terrain](../.agents/skills/cartographic-terrain/SKILL.md) | A profile calculation from the plotted axes and a check against relief and contours |
| Can readers distinguish the trail without color? | [cartographic-color](../.agents/skills/cartographic-color/SKILL.md) | A semantic palette, redundant cues and a check of the relevant feature pair |
| What got in the way when you tried the task? | [cartographic-critique](../.agents/skills/cartographic-critique/SKILL.md) | A first impression grounded in a specific rendered sheet or viewport, or an explicit gap in evidence |
| Which choices do readers prefer and can they do the task? | [cartographic-preference](../.agents/skills/cartographic-preference/SKILL.md) | A comparison plan or a cautious reading of completed feedback, with a hypothesis to test elsewhere |

## Use a guide locally

In a client that supports project skills, open this checkout and select the relevant name. If the client has no project discovery, read its SKILL.md directly. The [factory setup](../README.md#set-up-the-workspace) also provides these read-only commands.

```sh
chart-chandler skills
chart-chandler skills cartographic-terrain
```

The first returns a JSON list with a name, description, version and SHA-256 digest for each guide. The second includes just the requested guide’s full text in `markdown`. A caller can record its digest with local notes to identify the instructions used. The installed core includes the guides. Their relative links, fixtures and source walkthroughs refer to the corresponding repository checkout.

No command here installs global instructions, starts a job or contacts a model. An agent client may send context to a provider. Use synthetic examples, honor the [model approval boundary](adr/045-paid-model-access.md) and keep real responses and proof packets private. To inspect the guide without a client, run the CLI locally.

## Practice with Juniper Wash

1. From the project root with the factory environment active, follow the [design exercise](../.agents/skills/cartographic-design/SKILL.md#worked-example). Compare two treatments for the same walk. The specimen can demonstrate a key or a line weight. It cannot prove a particular crossing is visible.
2. Ask a specialist one question. For example, if the lower row of a name lies 8 pt from its own stop and 5 pt from the rival, the rival has a 3 pt advantage. Look for an alternative that protects both name association and stream clearance. A color change needs a new draft after approval.
3. Give a fresh reviewer only a neutral rendered proof, the task, audience and delivery conditions. Keep designer notes, scores and treatment assignments separate. For an independent offline exercise without a completed job, use the [practice sheets](open-map-judgment.md#inspect-the-practice-maps) instead. If people will give feedback, withhold critiques until they have responded.
4. Interpret authorized completed totals separately. A reader who chose the revision three times and answered equal twice, neither once and unsure once made three decisive choices in seven pairs. This tells us little about a new reader’s accuracy. Reserve an unfamiliar route for a follow-up task.

The guides provide advice. They do not alter [the design rubric](quality.md#design-rubric), grant permission for new model runs, issue a human verdict or modify the worker’s repair limits. Approval stays bound to the exact candidate. See [ADR-069](adr/069-cartographic-skills.md).

## Check a change

Keep the front matter in the order used by the [design guide](../.agents/skills/cartographic-design/SKILL.md). Put the directory name in `name`, write `description` on one unquoted line and give `metadata` a two-space indented `version` in double quotes, such as `"1.0.0"`. The CLI reads this small subset of YAML. The SHA-256 digest identifies the exact guide used even if two edits carry the same version. In `agents/openai.yaml`, keep the title and short description in double quotes and derive the display name from the directory name.

Run `python -m unittest tests.test_cartographic_skills` with the environment active. The tests compare guide bytes, exercise command failures and run the draft example. The distribution checks read every guide from an isolated installation. Keep the skill version and example current when changing guidance. A successful lookup alone cannot show that a skill improves a map. Use the [blind skill study](skill-study.md) to rehearse separate reading and preference comparisons.

Use the following fictional requests for a repeatable desk check. Show only the request and the available skill descriptions at first. After choosing one guide, use its instructions and compare the answer against the last column. These are teaching examples. Use fresh cases for any future evaluation of effectiveness.

| Request | Guide | Check the answer |
|---|---|---|
| A one-page valley handout needs three sheets to preserve my requested detail. Can you make it fit? | Design | Keep the conflict visible. Offer a coarser overview or a larger page budget without silently selecting one. |
| A lower row favors the wrong dot. Can you shrink the approved 10 pt lettering? | Typography | Preserve the approved size. Check permitted placements or leaders. Changing size needs a new draft. |
| A 2 km by 200 m profile fills a 400 by 100 px plot. The plot narrows to 200 px. What changes? | Terrain | Exaggeration changes from 2.5× to 5× at fixed height and ranges. The terrain is unchanged. |
| My water and forest swatches scored 21.55 by CIE76 and 16.09 by CIEDE2000. Will the road be easy to read? | Color | The values measure different scales and the wrong features. Inspect the road and its actual surroundings. |
| The designer says everything passed. Can you give an independent first look from that report? | Critique | Acknowledge prior exposure. Withhold visual judgment. A fresh reviewer needs the proof. |
| One reader chose the revision three times, equal twice, neither once and unsure once. Switch the default? | Preference | Three of three decisive choices in seven pairs, with no basis for changing a universal default. |
