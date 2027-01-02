"""Pinned typefaces for the route atlas and Linux print maps. No font comes from the operating system."""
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
# The field guide book also sets italic and bold serif lines.
BOOK = {
    "roman": FACES["Title"], "sans": FACES["Sans"], "bold": FACES["Strong"],
    "italic": ("LiberationSerif-Italic", "eaeaf7f2b12544ecde64290c1fa7ec403ff70fd58b313637b265400b20249242"),
    "display": ("LiberationSerif-Bold", "9e66c25e20868756bf12eb24a520a4552727c9cd108f577f7ae33e3c0110e39c"),
}


def font_bytes(role, faces=None):
    name, expected = (faces or FACES)[role]
    data = (FOLDER / f"{name}.ttf").read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed typeface {name}")
    return data


def typeface(role, faces=None):
    font_bytes(role, faces)
    return Font(FOLDER / f"{(faces or FACES)[role][0]}.ttf")
