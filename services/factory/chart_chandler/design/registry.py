"""S10–S11 synthetic route atlas planning, before separate approval for each draft.

Profiles describe the existing atlas renderer. Briefs are reading tasks over its
sheets. Neither this registry nor the experiment grants permission to render.
"""
import json
from math import dist

from ..contracts import ROOT, digest
from ..data import LICENSE
from ..data.atlas import PROFILES, draft, read
from .atlas import OVERLAP, SCALES, layout
from .color import delta_e00

LEGACY_EXPLORATION = "atlas-exploration-1"
EXPLORATION = "atlas-exploration-2"

_SURVEY = "atlas-survey-v1"
_INK = "atlas-ink-v1"
_HEATH = "atlas-heath-v1"
# Changes to the pinned renderer palettes require a new registry revision.
_TREATMENTS = {
    _SURVEY: ("Field survey", "crossings", "7ef3ea52201a49a69e0dbf4ba1f347e2b3881c558f7c8f976b3b1ae28b9d5cb8"),
    _INK: ("Ink", "reproduction", "694eea3d636ba84fbe6ccb5042a14e86e8631f9c85e24c121bd7224313593e32"),
    _HEATH: ("Heath", "woodland", "9aba55e49f1197dde42facc0cd676fe8b8df00c29be8ffcf505fb3b6d164ae16"),
}


def profiles():
    """Return detached, content-addressed entries. Web label units scale with the SVG."""
    records = []
    for key, (title, purpose, expected) in _TREATMENTS.items():
        palette = PROFILES[key].copy()
        if digest(palette) != expected:
            raise ValueError(f"Unregistered palette revision for {key}")
        entry = dict(
            profile_id=key, revision=1, title=title, purpose=purpose, palette=palette,
            media=["print", "web"], scales=list(SCALES), grayscale=key == _INK,
            roles=dict(route="focus", stop="reference", road="context", stream="context",
                       water="context", contour="context", woodland="context"),
            legend=dict(route="Trail", stop="Stop", road="Road", stream="Stream",
                        water="Water", contour="Contour", woodland="Woodland"),
            symbols=dict(route="cased-line", stop="circle", road="double-line", stream="line",
                         water="fill", contour="line", woodland="fill"),
            typography=dict(family="Arial", print_pt=11, web_svg_units=11),
            layout=dict(print="spread", web="viewport", overlap=OVERLAP, frame_pt=[342, 468]),
            license=LICENSE, permitted_use="local-synthetic-test",
        )
        records.append(dict(entry, sha256=digest(entry)))
    return records


def briefs():
    """Three focused sheets and three complete series. Keep every sheet in the deliverable."""
    tasks = [
        ("copper-vale", "crossings", 2, "Walking group",
         "Trace the trail past Pine Flats and identify where streams cross it."),
        ("copper-vale", "woodland", 1, "Habitat class",
         "Compare the woodland edge at Mill Gate and Copper Ford."),
        ("copper-vale", "reproduction", None, "Readers of a photocopied guide",
         "Find Rail Cut on both sheets and continue east to North Bluff without color."),
        ("juniper-wash", "crossings", None, "Trail survey group",
         "Track the stream crossings from Willow Draw to Juniper Pass across all sheets."),
        ("juniper-wash", "woodland", None, "Field sketching group",
         "Compare the proximity of woodland to Split Rock, Sage Hollow and Dry Gulch."),
        ("juniper-wash", "reproduction", 2, "Readers of a monochrome handout",
         "Distinguish Raven Ridge and Rim Spur and follow the trail to Sage Hollow without color."),
    ]
    return [dict(id=f"{source}-{task}", source=source, task=task, audience=audience, purpose=purpose,
                 view="series" if sheet is None else "sheet", sheet=sheet,
                 baseline=_INK if task == "reproduction" else _SURVEY,
                 constraint="grayscale" if task == "reproduction" else "color")
            for source, task, sheet, audience, purpose in tasks]


def _lab(color):
    """sRGB to CIELAB under D65, for comparing flat swatches before rendering."""
    def linear(channel):
        c = channel/255
        return c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4

    def curve(t):
        return t**(1/3) if t > (6/29)**3 else t/(3*(6/29)**2) + 4/29

    r, g, b = map(linear, bytes.fromhex(color[1:]))
    x = curve((.4124564*r + .3575761*g + .1804375*b)/.95047)
    y = curve(.2126729*r + .7151522*g + .0721750*b)
    z = curve((.0193339*r + .1191920*g + .9503041*b)/1.08883)
    return 116*y-16, 500*(x-y), 200*(y-z)


def _contrast(task, palette, version):
    # Within each task compare one relevant distinction. This is a planning
    # heuristic, never a reader success metric or an acceptance test.
    a, b, description = {
        "crossings": ("route", "stream", "Trail and stream"),
        "woodland": ("woodland", "land", "Woodland and open ground"),
        "reproduction": ("ink", "paper", "Stop text and paper"),
    }[task]
    first, second = _lab(palette[a]), _lab(palette[b])
    de76 = dist(first, second)
    if version == LEGACY_EXPLORATION:
        # The original record ranked on rounded values. Preserve it byte for byte.
        return dict(delta_e76=round(de76, 2),
                    reason=f"{description} differ by {de76:.2f} ΔE76 in the reference palette.")
    de00 = delta_e00(first, second)
    return dict(delta_e76=de76, delta_e00=de00,
                reason=f"{description} differ by {de00:.2f} ΔE00 and {de76:.2f} ΔE76 in the reference palette.")


def _candidate(brief, profile, pages, seed, version):
    key = profile["profile_id"]
    if any(p["scale"] not in profile["scales"] for p in pages):
        raise ValueError("Unsupported atlas scale")
    specs = {}
    for medium in ("print", "web"):
        spec = draft(brief["source"], medium, key)
        if (medium not in profile["media"] or spec["style"]["palette"] != profile["palette"]
                or spec["sources"][0]["license"] != profile["license"]
                or spec["limits"]["max_cost_usd"] != 0
                or (medium == "web" and not spec["web"]["keyboard_access"])):
            raise ValueError("Unsupported medium, style or use")
        specs[medium] = digest(spec)
    contrast = _contrast(brief["task"], profile["palette"], version)
    # Identical maps keep the same seed even when reused for another reading task.
    # The current atlas renderer is deterministic and needs no random generator.
    render_seed = int(digest([seed, specs])[:8], 16) % 2**31
    return dict(profile_id=key, profile_sha256=profile["sha256"], spec_sha256=specs,
                render_seed=render_seed, **contrast)


def explore(brief, *, seed=0, limit=3, series_profile=None, version=EXPLORATION):
    """Plan a stable baseline or up to three options, with one choice for the whole series."""
    if version not in (LEGACY_EXPLORATION, EXPLORATION):
        raise ValueError("Unknown exploration version")
    metric = "delta_e76" if version == LEGACY_EXPLORATION else "delta_e00"
    if type(limit) is not int or not 1 <= limit <= 3 or type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Expected a limit of 1–3 and a nonnegative 31-bit seed")
    if not isinstance(brief, dict) or not any(digest(brief) == digest(b) for b in briefs()):
        raise ValueError("Unregistered synthetic reading task")
    if series_profile is not None and series_profile not in _TREATMENTS:
        raise ValueError("Unknown series treatment")
    records = profiles()
    source = brief["source"]
    scope = draft(source, "print")
    atlas = layout(json.loads(read(source, ROOT)), scope["geography"]["extent"])
    pages = atlas["pages"]
    if brief["sheet"] is not None and not 1 <= brief["sheet"] <= len(pages):
        raise ValueError("Reading task is outside the atlas")
    if {f["kind"] for f in atlas["features"]} != set(records[0]["legend"]):
        raise ValueError("Incomplete legend coverage")
    eligible, excluded = {}, {}
    for profile in records:
        key = profile["profile_id"]
        if brief["constraint"] == "grayscale" and not profile["grayscale"]:
            excluded[key] = "This brief requires a neutral palette."
        elif series_profile and key != series_profile:
            excluded[key] = "Retain the existing series treatment."
        else:
            eligible[key] = _candidate(brief, profile, pages, seed, version)
    if not eligible:
        raise ValueError("Existing series conflicts with the reproduction requirement")
    primary = series_profile or brief["baseline"]
    others = sorted((k for k in eligible if k != primary), key=lambda k: -eligible[k][metric])
    for key in others[limit-1:]:
        excluded[key] = "Outside the candidate limit."
    keys = [primary, *others[:limit-1]]
    # Seed the display order, not the choice. Identical scores favor the stable baseline.
    selected = max(keys, key=lambda k: eligible[k][metric])
    if series_profile:
        reason = "Keep the existing series treatment across all sheets."
    elif brief["constraint"] == "grayscale":
        reason = "Only Ink supplies neutral colors throughout."
    elif limit == 1:
        reason = "Use the single-plan field survey baseline."
    else:
        reason = "Choose the largest separation for this task’s pair of map symbols."
    candidates = [eligible[k] for k in sorted(keys, key=lambda k: digest([seed, brief["id"], k]))]
    plan = dict(version=version, registry_sha256=digest(records), brief=brief.copy(),
                seed=seed, limit=limit, series_profile=series_profile, crs=atlas["crs"],
                pages=pages, candidates=candidates, excluded=excluded, selected=selected,
                reason=reason + " " + eligible[selected]["reason"])
    if version == EXPLORATION:
        plan["colorimetry"] = dict(conversion="sRGB to CIELAB", white="D65", ranking="CIEDE2000",
                                   comparison="CIE76", kL=1, kC=1, kH=1)
    return dict(plan, plan_sha256=digest(plan))


def verify(plan):
    """Rebuild against pinned inputs. A matching plan is still a proposal."""
    try:
        rebuilt = explore(plan["brief"], seed=plan["seed"], limit=plan["limit"],
                          series_profile=plan["series_profile"], version=plan["version"])
        if digest(rebuilt) != digest(plan):
            raise ValueError("Changed exploration record")
    except (KeyError, TypeError) as error:
        raise ValueError("Incomplete exploration record") from error
