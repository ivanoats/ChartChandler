"""Physical atlas print conventions, independent of the reader's palette."""
from dataclasses import dataclass
from pathlib import Path


# These optional local print styles are never distributed in the factory.
FONT_DIR = Path("/System/Library/Fonts/Supplemental")


def local_font(name):
    path = FONT_DIR / f"{name}.ttf"
    if not path.is_file():
        raise ValueError(f"Missing local print typeface {name}. This edition requires macOS Supplemental fonts.")
    return path


@dataclass(frozen=True)
class Edition:
    title: str
    label: str
    key: str
    casing: float
    aperture: float
    border: float


EDITIONS = {
    "field": Edition("Trebuchet MS Bold", "Trebuchet MS Bold", "Trebuchet MS", 4.5, 0, .5),
    "classic": Edition("Georgia Italic", "Times New Roman Bold", "Georgia", 5.5, 1.6, .4),
    "transit": Edition("Arial Black", "Arial Bold", "Arial", 6, 2.4, 1.5),
    "alpine": Edition("DIN Condensed Bold", "DIN Alternate Bold", "Arial Narrow", 5, 1.2, .75),
}


def font_names(edition=None):
    """File stems shared by font measurement, rendering and candidate records."""
    if edition is None:
        return dict(Title="Georgia", Sans="Arial", Strong="Arial Bold")
    if not isinstance(edition, str) or edition not in EDITIONS:
        raise ValueError("Unsupported print edition")
    style = EDITIONS[edition]
    return dict(Title=style.title, Sans=style.key, Strong=style.label)
