"""Compare the raw production catalog to the independent A6 controls, including the actual fixture bytes."""
from hashlib import sha256
import json
import math
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import ROOT, canonical, digest
from chart_chandler.evaluate import atlas, pipelines, planned, registry


# Editorial terms of the six registered trials, frozen before the catalog migration.
_TRIAL_TERMS = {
    "copper-vale-crossings": (2, 0, "Walking group",
                              "Trace the trail past Pine Flats and identify where streams cross it.",
                              "Use two detailed sheets to separate trails from streams."),
    "copper-vale-woodland": (1, 0, "Habitat class",
                             "Compare the woodland edge at Mill Gate and Copper Ford.",
                             "Show both woodland edges on a single landscape sheet."),
    "copper-vale-reproduction": (None, 3000, "Readers of a photocopied guide",
                                 "Find Rail Cut on both sheets and continue east to North Bluff without color.",
                                 "Cover at least 3 km per sheet and repeat Rail Cut at the join."),
    "juniper-wash-crossings": (None, 0, "Trail survey group",
                               "Track the stream crossings from Willow Draw to Juniper Pass across all sheets.",
                               "Fit the whole route on two facing survey pages."),
    "juniper-wash-woodland": (None, 0, "Field sketching group",
                              "Compare the proximity of woodland to Split Rock, Sage Hollow and Dry Gulch.",
                              "Use three sheets for close comparisons across the valley."),
    "juniper-wash-reproduction": (2, 0, "Readers of a monochrome handout",
                                  "Distinguish Raven Ridge and Rim Spur and follow the trail to Sage Hollow without color.",
                                  "Keep the whole route on one landscape handout in grayscale."),
}


def controls():
    sources = {
        slug: dict(group=row.group, file=f"{slug}.geojson", sha256=row.sha256, title=slug.replace("-", " ").title(),
                   scale=row.scale, sheets=row.sheets)
        for slug, row in atlas.SOURCES.items()
    }
    profiles = {}
    treatment = dict(composition="folio", pipeline="press", symbols="diamond", inks="alternative")
    for key, (title, purpose, _) in registry._PROFILES.items():
        standard = registry._palette(key)
        profiles[key] = dict(title=title, purpose=purpose, palette=standard, palette_sha256=digest(standard),
                             alternative=pipelines.palette(treatment, key))
    trials = {}
    for case, (_, scale, pages, profile) in atlas.TRIALS.items():
        sheet, min_width_m, audience, purpose, reason = _TRIAL_TERMS[case]
        trials[case] = dict(source=case.rsplit("-", 1)[0], task=profiles[profile]["purpose"], sheet=sheet,
                            audience=audience, purpose=purpose, pages=pages, min_width_m=min_width_m,
                            scale=scale, reason=reason)
    frames = {key: dict(frame_pt=size, max_pages=1 if key == "overview" else 6) for key, size in planned.FRAMES.items()}
    return dict(version="atlas-catalog-1", crs=atlas.CRS, projected_crs=atlas.PROJECTED_CRS,
                scales=list(registry.SCALES), render_scales=list(planned.RENDER_SCALES), frames=frames,
                sources=sources, profiles=profiles, trials=trials)


def differences(expected, actual, path="atlas-catalog"):
    if isinstance(expected, dict) and isinstance(actual, dict):
        for field in sorted(expected.keys() | actual.keys()):
            child = f"{path}.{field}"
            if field not in actual:
                yield f"{child} missing from catalog"
            elif field not in expected:
                yield f"{child} has no A6 control"
            else:
                yield from differences(expected[field], actual[field], child)
    elif canonical(expected) != canonical(actual):
        # Canonical comparison distinguishes 1 from true and 20000 from 20000.0.
        yield f"{path} expected {expected!r}, got {actual!r}"


class AtlasCatalog(TestCase):
    def test_production_matches_independent_controls(self):
        actual = json.loads((ROOT / "spec/atlas-catalog.json").read_bytes())
        drift = list(differences(controls(), actual))
        self.assertFalse(drift, "\n".join(drift))

    def test_new_source_requires_an_independent_control(self):
        actual = json.loads((ROOT / "spec/atlas-catalog.json").read_bytes())
        # Simulate adding a real, correctly hashed catalog source before A6 registers it.
        with patch.dict(atlas.SOURCES), patch.dict(atlas.PINS):
            del atlas.SOURCES["copper-vale"]
            del atlas.PINS["fixtures/copper-vale.geojson"]
            drift = list(differences(controls(), actual))
            self.assertIn("atlas-catalog.sources.copper-vale has no A6 control", drift)
            self.assertFalse(atlas.registered({"id": "planned-example", "medium": "print"},
                                              "fixtures/copper-vale.geojson"))

    def test_pins_match_original_fixtures(self):
        for uri, pin in atlas.PINS.items():
            with self.subTest(uri=uri):
                self.assertEqual(sha256((ROOT / uri).read_bytes()).hexdigest(), pin)

    def test_legacy_mapspec_digests_match_before_migration(self):
        # Frozen digest of 26 sorted MapSpec hashes captured at 2cdf4a6.
        from chart_chandler.data.atlas import draft
        from chart_chandler.design import atlas as projection, feasibility
        from chart_chandler.design.briefs import draft as trial
        from chart_chandler.intake import propose
        from chart_chandler.intake.bridge import drafts

        workshop = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
        # PROJ can differ in the last bits across platforms. Check the live
        # projection first, then replay the exact pre-migration coordinates for
        # the two workshop drafts whose proposal hash includes every vertex.
        baseline = json.loads((ROOT / "fixtures/oracles/juniper-wash-2cdf4a6.json").read_bytes())
        route = baseline["route"]
        stops = {key: route[i] for key, i in baseline["stop_indices"].items()}
        crs, extent, actual, actual_stops = feasibility._targets(workshop["geography"], projection.project)
        self.assertEqual((crs, extent), (baseline["crs"], baseline["extent"]))
        self.assertEqual(actual_stops.keys(), stops.keys())
        for a, b in zip(actual, route, strict=True):
            self.assertLessEqual(math.dist(a, b), 1e-6)
        for key, point in stops.items():
            self.assertLessEqual(math.dist(actual_stops[key], point), 1e-6)

        with patch.object(feasibility, "_targets", return_value=(crs, extent, route, stops)):
            proposal = propose(workshop)
            specimens = drafts(proposal, version="0.1")
            revised = drafts(proposal, version="0.2")
        for spec in specimens + revised:
            self.assertEqual(digest(planned.binding(spec)),
                             "71e76fb997d868e092922f3bbc79f338057850e4953b25b9eb8e3a88363c4089")
        for medium in ("print", "web"):
            for slug in ("copper-vale", "juniper-wash"):
                for profile in ("atlas-survey-v1", "atlas-ink-v1", "atlas-heath-v1"):
                    specimens.append(draft(slug, medium, profile))
                for task in ("crossings", "woodland", "reproduction"):
                    specimens.append(trial(f"{slug}-{task}", medium))
        self.assertEqual(digest(sorted(map(digest, specimens))),
                         "04c65a15672284f7d1c0705789401e79ae5ddea1499b9d1d4ac376563955f474")
