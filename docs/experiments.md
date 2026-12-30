# Reading tasks and independent checks

Open the [atlas comparison](../runs/treatments-c18haikb/index.html) or extract the [offline ZIP](../runs/treatments-c18haikb.zip) and open index.html. Both are local artifacts. Start with Copper Vale, choose the woodland task and compare the edge of the trees at Mill Gate. Then switch to crossings on sheet 2. Follow the trail under North Bluff. Open the linked PDFs at actual size to judge line weight. Screen crops enlarge the page.

The [native Meridian Reach proof](../runs/candidate-7ff472060e/review.html) exercises QGIS and MapLibre separately. The linked atlas used PyMuPDF and SVG. [Current runs](adr-023-verification.md) use ReportLab and SVG. Neither trial changes the Larchwater editions.

## What changed when the task changed

A3 registered three profiles for two synthetic routes. The factory planned three single-sheet tasks and three whole-series tasks at 1:20,000. Each choice applies across the entire route. The table shows the CIE76 distance between the relevant swatches under D65, calculated before rendering. Larger distances mean more separation for that pair.

| Task | Field survey | Heath | Ink | Recommendation on both routes |
|---|---:|---:|---:|---|
| Follow trail across streams | 91.11 | 48.60 | 31.08 | Field survey |
| Distinguish woods from open land | 10.41 | 16.04 | 8.02 | Heath |
| Reproduce in monochrome | Excluded | Excluded | Eligible | Ink |

Exploration changed two of six baseline choices. In grayscale the water and woodland lightnesses in Heath differ by just 0.49 L* units, compared with 9.25 in Ink. The viewer flags this tradeoff. The [results](../runs/treatments-c18haikb/results.json) include the selection reasons and preflight checks. These are planning measurements. Reader accuracy, aesthetic preference and additional layouts or scales remain untested.

The single-plan baseline needed four distinct source and style pairs. Fourteen eligible comparisons used six pairs. Identical jobs were shared across tasks. Summing uninterrupted render stages for the corresponding subsets gives 5.983 seconds for the baseline and 8.717 seconds for all alternatives. These are overlapping subsets of one run. The complete harness including recovery took 47.599 seconds, then 47.254 seconds on a fresh run. Each trial ran 12 clean and 12 interrupted jobs. Copper Vale needed two rounds of label placement and Juniper Wash needed one.

## What independent inspection caught

The earlier North Bluff label backing covered 14 consecutive samples along the trail. The new placement search checks the trail and road before accepting an offset. A6 tests the earlier defect and checks actual PDF pixels, labels, symbol visibility, legend, scale and trim. Palette measurements include simulated color vision deficiencies. A short stream segment near Fox Spring still merits visual inspection.

The [blind PDF trial](../runs/treatments-c18haikb/challenge.json) shuffled eight cases for each of six PDFs. A6 detected all 36 seeded faults on the correct page and element. Cases covered a wrong water key, false scale, covered stop, hidden name, faint trail and incorrect trim. All six unchanged PDFs and six valid folio variants passed. There were no abstentions. Diagnosis and repair of the injected faults remain unverified. The following separate trial covers browser maps.

## Blind web trial

Run `node tests/acceptance/atlas_blind.mjs runs/treatments-c18haikb` with local Chromium. A6 pins the six trusted final HTML files. A changed edition needs independent review before its hashes can enter the test. The script renders those pages from memory with network requests blocked. It applies shuffled changes to the displayed sheets. The measurement function receives the rendered page and geographic and palette controls. It has no access to the case label.

The [browser findings](../runs/atlas-web-blind.json) cover 15 sheets at 390 and 1280 CSS pixels. In each view the probe caught an obscured trail, covered stop, hidden name, wrong water swatch and false scale. All 150 planted faults were located on the expected element. All 30 clean and 30 decorated controls passed, with no abstentions. All six clean views of Copper Vale sheet 2 showed 334 of 334 sampled trail points. The measurements use composed screenshots and browser geometry at the initial fit. The views are correlated and cover a single synthetic edition. Diagnosis, repair of these defects and reader comprehension remain unverified.

## Reproduce locally

Use the [workspace setup](../README.md) and a local Chromium executable. The first command prints the run directory and then the viewer directory. Use the printed directories in place of the examples below. Inspection of existing runs produces a new viewer.

```sh
python scripts/atlas_experiment.py --seed 731
python scripts/atlas_experiment.py --inspect runs/explore-6zgj0fwk
node tests/renderers/web/treatments.mjs runs/treatments-c18haikb/index.html
```

The two fresh trials matched on plans, series geometry, repair counts, page pixels, web hashes and all challenge findings. All 15 generated atlas PDFs, including intermediate attempts, matched byte for byte. Only the six in-memory false-scale redactions made by the independent test harness changed hashes. Compare findings separately from those hashes and elapsed time.

```python
from pathlib import Path
import json
def read(folder, name):
    return json.loads((Path(folder) / (name + ".json")).read_bytes())

def signature(folder):
    results = read(folder, "results")
    blind = read(folder, "challenge")
    assert blind["verdict"] == "pass" and len(results["series"]) == 6
    for row in results["series"]:
        row.pop("timings")
    for case in blind["cases"]:
        if case["perturbation"] == "false-scale":
            case.pop("sha256")
    return results["plans"], results["series"], blind

first, second = "runs/treatments-c18haikb", "runs/treatments-6mnmw_xb"
assert signature(first) == signature(second)
pdfs = {p.relative_to(first): p.read_bytes() for p in Path(first).rglob("*.pdf")}
assert len(pdfs) == 15
assert pdfs == {p.relative_to(second): p.read_bytes() for p in Path(second).rglob("*.pdf")}
```

## Evidence and recovery

The following commands use the fresh Meridian Reach sibling jobs. Run from the repository root with the factory environment active.

```sh
export CHART_PRINT_RUNS=runs/benchmark-p5fhpugs CHART_WEB_RUNS=runs/benchmark-r4r5rnr1
python scripts/benchmark_records.py "$CHART_PRINT_RUNS" "$CHART_WEB_RUNS"
CHART_CHANDLER_NATIVE=1 python -m unittest discover -s tests -v
node scripts/s9-types.mjs
pnpm typecheck
```

The [pending export](../runs/pending-wy8quyuy/manifest.json) contains eight linked records per job, ending at independent QA. The export timestamp records conversion time. Existing renders had no random seed. The export uses zero as a placeholder and records the limitation. Browser fallback fonts remain unpinned. Individual observations stay intact even where [paired evidence](../runs/pending-wy8quyuy/paired-evidence.json) resolves a comparison. No human decision or final v0.3 run manifest is present.

A7 replayed completed synthetic test records with externally supplied evidence hashes. Separate processes exited immediately before and after each SQLite commit for selection, render, QA and review. All eight restarts reproduced the uninterrupted history. The journal checks cancellation, duplicate claims, stale bindings and cumulative repair limits. Replay always returns `accepted=False`. It cannot authorize work. [ADR-017](adr/017-synthetic-comparisons.md) describes the remaining worker integration.
