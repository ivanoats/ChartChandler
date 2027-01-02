# Verifying the factory across platforms

Run the [local checks](../CONTRIBUTING.md) in a clean checkout with the locked Python and pnpm environments. The [Linux workflow](../.github/workflows/ci.yml) calls the same [six steps](../scripts/check_portability.py). Dependency installation stays separate so rerunning a test does not reinstall Chromium. No public run needs study inputs, map approval or a hosted model.

## What must match

The workshop proposal includes projected coordinates at full precision. The last digits can vary by platform. [Historical replay](../tests/acceptance/test_atlas_catalog.py) uses the [projected Juniper Wash route](../fixtures/oracles/juniper-wash-2cdf4a6.json) from `2cdf4a6` for exact byte checks. This test fixture comes from the project's synthetic route and uses the same license. The live projection is checked separately. Both MapSpec formats must bind the exact local proposal. Preserve the original job and toolchain for replay. If a proposal no longer matches, review a fresh draft before authorizing new work.

The [standard atlas](adr/027-bundled-typefaces.md) uses three [Liberation 2.1.5 files](../assets/fonts/README.md). The [independent test](../tests/acceptance/test_atlas_portability.py) checks those files against its own digests and examines the results of clean and interrupted jobs on six synthetic briefs in both media.

- A PDF embeds only the glyphs it uses. Rebuild each subset from the pinned file and the character map in the PDF. Compare the embedded font bytes and check the face used for stop names. A deliberately swapped font stream must fail even if its name stays the same.
- Decode the font embedded in each web page and check the CSS for stop labels. Check both media against their candidate manifests and recorded font set.

Both the PDF producer and the subset reconstruction use ReportLab. The independent file pins and swapped-stream check detect substitution. A shared subsetting defect could escape detection. It makes no claim that every PDF, screenshot or operating system draws identical pixels. Existing profiles retain their historical rules.

## Independent print stages

The [public dispatch tests](../tests/renderers/print/test_stage_dispatch.py) run Press and ReportLab on Reed Fen with Survey preparation, Compositor lettering and PDFium. They project eight stop coordinates from the original geographic features and inspect the PNG at those locations. The frame offsets and sheet size are fixed Folio test controls. A layout change requires reviewing those controls. Nine samples per marker check the diamond’s centre, arms and outside corners. This is a placement and shape check at selected points. It cannot certify the complete outline. Only the portable ReportLab test supplies bundled fonts in place of the local Field faces. The real edition test still requires its original files.

Explicit Poppler requests require the pinned local macOS binary. Both painters must reject a missing binary before producing a file. The standard atlas needs neither Poppler nor the proprietary edition faces. See [ADR-032](adr/032-independent-stages.md).

## Native print in a container

[One image](../docker/print.Dockerfile) holds QGIS 4.4.1, the adapter, the factory and the bundled fonts. It needs Docker on an amd64 machine and about 6 GB of disk. Docker on an Apple silicon Mac would have to emulate amd64, which has not been tried.

```sh
docker build -f docker/print.Dockerfile -t chart-chandler-print .
docker run --rm --network none chart-chandler-print python scripts/check_print.py
```

[check_print.py](../scripts/check_print.py) runs the adapter and native factory tests, then an interrupted and a clean job for the synthetic sheet, Meridian Reach and both print guides. The independent checks read each delivered map. It also draws the terrain study and measures its files. Any skipped native test fails the run. To keep the maps, add `--user "$(id -u):$(id -g)" -v "$PWD/runs:/work/runs"` after creating `runs/`.

On 2027-01-02 the three terrain study plates were compared with the Mac originals. Away from the names, fewer than 1 pixel in 100,000 differed by more than 8 levels out of 255. The names use different fonts and need a person's review. See [ADR-072](adr/072-linux-print-container.md).

## What stays local

GitHub runs these checks on Linux. The macOS checks run locally. CI has no coverage of the pinned Mac binaries or proprietary edition faces. Windows is outside the supported setup.

The [strict runner](../scripts/run_tests.py) lists the exact optional cases. It checks the reason and prerequisite for each reported skip. A new test in the same file has no automatic exemption. The runner requires every listed test and the atlas delivery test to be present. It compares the discovered and executed counts in every test module. On an equipped Mac, use `--require-all` with the public trials and all optional inputs to fail on even one skip.

- The [QGIS checks](../tests/renderers/print/README.md) require the separate renderer. CI runs the print ones in the [container](#native-print-in-a-container). The [benchmark instructions](../README.md) cover both media. The checkpoint tests additionally need clean and recovered `--pending` benchmark pairs in `CHART_PENDING_PRINT_RUNS` and `CHART_PENDING_WEB_RUNS`.
- Masked tasks and practice examples require local rosters. The optional replay checks use a completed study, a revised attachment proof and a matched gallery. Keep their paths, logs and answers out of CI. See the [pilot guide](s13-pilot.md).
- Keep the Mac runtime's checks on the equipped Mac. A scheduled runner would need the same pinned QGIS application, font files and PROJ database, a clean disposable profile and a trusted checkout. A general Linux or hosted macOS image does not establish those prerequisites. No scheduled host or new expense is authorized. Never execute unreviewed PR code on a machine holding private research material.

## Timing and audits

The [Linux baseline](https://github.com/ivanoats/ChartChandler/actions/runs/52994446805) spent 4 seconds installing Chromium, 228 seconds in worker trials and 9 seconds on the combined web benchmark and Studio preview. Keep the cold install for now. The shared command prints separate durations for rendering and Studio so future measurements can distinguish them.

Use the [scheduled audit](../.github/workflows/audit.yml) for ongoing monitoring. To review the full Python report, export all locked groups with `uv export --project services/factory --frozen --all-groups --no-emit-project` and pass the resulting requirements file to `pip-audit --disable-pip --require-hashes -r` without exclusions. Run `pnpm audit` separately. Recheck the [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) before changing the existing exception or using ImageMath.
