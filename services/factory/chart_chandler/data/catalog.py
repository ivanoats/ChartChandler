"""Read the local, versioned synthetic atlas catalog once per process.

Only producers use this module. The evaluator keeps independent controls.
The file describes registrations, never permission to approve or run a job.
"""
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..contracts import ROOT, digest

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$", max_length=64)]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Text = Annotated[str, StringConstraints(pattern=r"^[^\s\x00-\x1f<>]([^\x00-\x1f<>]*[^\s\x00-\x1f<>])?$")]
Palette = dict[str, Annotated[str, StringConstraints(pattern=r"^#[A-F0-9]{6}$")]]
Positive = Annotated[int, Field(gt=0)]
Pages = Annotated[int, Field(ge=1, le=6)]
Task = Literal["crossings", "woodland", "reproduction"]


class _Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class _Frame(_Record):
    frame_pt: list[Positive] = Field(min_length=2, max_length=2)
    max_pages: Pages


class _Source(_Record):
    group: Literal["standard", "pilot", "practice"]
    file: str
    sha256: Sha256
    title: Text
    scale: Positive
    sheets: Pages


class _Profile(_Record):
    title: Text
    purpose: Task
    palette: Palette
    palette_sha256: Sha256
    alternative: Palette


class _Trial(_Record):
    source: Slug
    task: Task
    sheet: Pages | None
    audience: Text
    purpose: Text
    pages: Pages
    min_width_m: int = Field(ge=0)
    scale: Positive
    reason: Text


class _Catalog(_Record):
    version: Literal["atlas-catalog-1"]
    crs: Literal["EPSG:4326"]
    projected_crs: Literal["EPSG:32626"]
    scales: list[Positive] = Field(min_length=1)
    render_scales: list[Positive] = Field(min_length=1)
    frames: dict[str, _Frame]
    sources: dict[Slug, _Source] = Field(min_length=1)
    profiles: dict[Slug, _Profile]
    trials: dict[str, _Trial]

    def check_references(self):
        if (self.scales != sorted(set(self.scales))
                or self.render_scales != sorted(set(self.render_scales))
                or not set(self.render_scales) <= set(self.scales)):
            raise ValueError("Expected ordered atlas scales and a renderable subset")
        if set(self.frames) != {"series", "overview"} or self.frames["overview"].max_pages != 1:
            raise ValueError("Expected series and single-sheet overview frames")
        limit = self.frames["series"].max_pages
        for key, source in self.sources.items():
            if (key == "fictional" or key.startswith(("trial-", "planned-"))
                    or source.file != key + ".geojson" or source.scale not in self.render_scales
                    or source.sheets > limit):
                raise ValueError(f"Invalid atlas registration for {key}")
        purposes = {"atlas-survey-v1": "crossings", "atlas-heath-v1": "woodland",
                    "atlas-ink-v1": "reproduction"}
        if {key: p.purpose for key, p in self.profiles.items()} != purposes:
            raise ValueError("Unknown or missing atlas profile")
        roles = {"paper", "ink", "water", "land", "route", "road", "stream", "contour", "woodland"}
        for key, profile in self.profiles.items():
            if (set(profile.palette) != roles or set(profile.alternative) != roles
                    or digest(profile.palette) != profile.palette_sha256):
                raise ValueError(f"Invalid atlas palette for {key}")
        for key, trial in self.trials.items():
            source = self.sources.get(trial.source)
            if (not source or source.group != "standard" or key != f"{trial.source}-{trial.task}"
                    or trial.scale not in self.render_scales or trial.pages > limit
                    or trial.sheet is not None and trial.sheet > source.sheets):
                raise ValueError(f"Invalid atlas trial for {key}")


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate atlas catalog key")
    return result


def load_catalog(path: Path = ROOT / "spec/atlas-catalog.json") -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    catalog = _Catalog.model_validate(raw)
    catalog.check_references()
    return catalog.model_dump()


_catalog = load_catalog()
CRS = _catalog["crs"]
PROJECTED_CRS = _catalog["projected_crs"]
SCALES = tuple(_catalog["scales"])
RENDER_SCALES = tuple(_catalog["render_scales"])
FRAMES = _catalog["frames"]
SOURCES = _catalog["sources"]
TREATMENTS = _catalog["profiles"]
TRIALS = _catalog["trials"]
FILENAMES = frozenset(item["file"] for item in SOURCES.values())
SOURCE_BY_URI = {"fixtures/" + item["file"]: slug for slug, item in SOURCES.items()}
