"""Pinned typefaces for the route atlas. No font comes from the operating system."""
from hashlib import sha256

from ..contracts import ROOT
from .print.vector import Font

FONT_SET = "liberation-2.1.5"
LABEL = "Liberation Sans Bold"
FOLDER = ROOT / "assets/fonts/liberation"
# Role in the drawing, file and exact bytes.
FACES = {
    "Title": ("LiberationSerif-Regular", "705903ae1382f0150f115d6f10a30f5b2f3d6ade649c474afe6366c39174fb65"),
    "Sans": ("LiberationSans-Regular", "4659bc0c58c5028dd488ec928d41d9265db43d9b669fc14ca8b0832daca7b144"),
    "Strong": ("LiberationSans-Bold", "3973aa5054fb467dd5627245d3dc82e37bf16fe075756156a570455871351582"),
}


def font_bytes(role):
    name, expected = FACES[role]
    data = (FOLDER / f"{name}.ttf").read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed typeface {name}")
    return data


def typeface(role):
    font_bytes(role)
    return Font(FOLDER / f"{FACES[role][0]}.ttf")
