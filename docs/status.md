# Status

Last checked 2027-01-02. Update this page when a capability or gate changes, and keep dated evidence in the [progress log](progress.md).

## Works today, with synthetic data

Map review is the one exception. It reads real maps that you name.

| Capability | Where it runs | Guide |
|---|---|---|
| Diagnose failed stages and preview abandoned enqueue folders | Local CLI | [Worker maintenance](worker-maintenance.md) |
| Verify the installed proposal CLI with two Juniper Wash budgets | macOS, Linux | [Quickstart](../README.md#quickstart) |
| Follow a selected job through retries, failure or completion and inspect isolated previews | macOS, Linux | [Studio](../README.md#development-and-review) |
| Compare local visual critique and repair with rules | Opt-in local CLI with a separately approved installed Ollama model | [Paired trials](local-agent-trials.md) |
| Compare two print proofs without showing their origins or scores | Local offline browser, synthetic Juniper Wash | [Reader preference](preference.md) |
| Prepare a blinded critic evaluation and score isolated local replies | Synthetic maps and a separately approved local model | [Critic screen](critic-holdout.md#capture-a-local-critic) |
| Test stop association and route hierarchy on matched walking maps | Local PDF checks and offline scoring of saved decisions | [Visual screen](visual-holdout.md) |
| Locate roads and streams crowding a route with one fixed legend | Offline on paired fictional guides | [Route competition](route-competition.md) |
| Ask which problem matters most across rail, ferry and hiking maps | Offline assignments and independent coding of saved observations | [Open critique](open-map-judgment.md) |
| Isolate geographic grouping at fixed name offsets | Offline island and woodland triplets with aligned controls | [Geographic context](geographic-context.md) |
| Simulate a shared model budget across concurrent workers | Local registry with synthetic decisions and no dispatch | [Budget rehearsal](visual-jobs.md#rehearse-concurrent-reservations) |
| Compare local critics with PDF checks on the same faulty and clean maps | Offline replay of completed synthetic captures | [Matched comparison](critic-holdout.md#compare-completed-trials) |
| Keep names clear of roads and streams, highlight their stops and inspect leader crossings | Studio and local print worker | [Placement comparison](intake.md#keep-names-off-roads-and-streams) |
| Request stream-aware print labels and compare feature identification on two synthetic routes | Print intake and local CLI | [Stream placement](local-agent-trials.md#compare-stream-placement) |
| Look up six cartographic skills and their exact instructions | Local CLI, installed core or project skill directory | [Cartographic skills](cartographic-skills.md) |
| Compare up to three print designs with optional road and stream clearance | Offline CLI for Juniper Wash and Copper Vale | [Compare designs](visual-jobs.md#compare-print-designs) |
| Draft requirements from a paragraph, compare registered print options and replay a sheet repair | Studio intake and local CLI | [Visual jobs](visual-jobs.md) |
| Measure a print or web map made elsewhere and list what could not be checked | Local CLI, no model. Your own files and named web pages | [Map review](map-review.md) |
| Propose a layout and scale from a reader brief | macOS, Linux | [Intake](intake.md) |
| Register an ordinary synthetic route and check independent expectations | macOS, Linux | [Source catalog](atlas.md#register-a-synthetic-route) |
| Route atlas in print and on the web, with label repair | macOS, Linux | [Atlas](atlas.md) |
| Meridian Reach web map | macOS, Linux | [README](../README.md) |
| Meridian Reach print sheets, Larchwater print guides, terrain study | macOS with pinned QGIS, or a Linux container on amd64 | [QGIS adapter](../adapters/qgis/README.md), [container](portability.md#native-print-in-a-container) |
| Larchwater web guides | macOS with pinned QGIS | [Field guide](guidebook.md) |
| Compare final print editions for the same task and geography | Local guided S13 rehearsal | [Design diversity](s13-pilot.md#compare-design-diversity) |
| Offline owner review with a durable receipt | macOS, Linux | [Human review](human-review.md) |
| Recovery after a crash at any stage of a planned job | macOS, Linux | [S14 recovery](s14-recovery.md) |

Pull requests run the [public portability checks](portability.md) on Linux, including atlas font verification, browser tests, recovery and review. A second job draws the native print maps in a container. The Mac QGIS runtime and the private S13 rehearsal are checked only on the maintainer's Mac.

## First public geography

The [San Juan proof](salish-sources.md) draws four ferry terminals and their interisland crossings using the approved 2025 Census subset. It runs locally from the checkout and stops for review. The owner approved the revised local pair after checking the westbound departure from Orcas. Every new pair requires its own decision.

## Waiting on a person

- An owner decision on the synthetic print and web pair. The synthetic benchmark remains open.
- An owner review of the [print maps drawn on Linux](adr/071-linux-print-container.md), which use different fonts from the Mac maps.
- Calibration of the visual rubric with readers.
- Separate authorization for any study with human participants.

## Not built

- Live inference or paid execution in a factory job. Positive USD budgets are planning records only.
- Arbitrary uploads, other public datasets or live sources.
- Hosting, user accounts or publication from the factory.

The [launch checklist](launch-checklist.md) has the full list of gates.
