"""A6 checks on declared processing choices and exact proof pixels.

Keep the executable pin independent of the renderer. Use Poppler's PNG
encoder for the reference output, without consuming the producer's PPM.
"""
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
import re
import subprocess

from PIL import Image

from . import digest
from .atlas import require

# Each generation retains the inspection requirements of its predecessors.
SHORELINE_VERSIONS = ("3", "4", "5")
ASSOCIATION_VERSIONS = ("2", *SHORELINE_VERSIONS)
ROAD_VERSIONS = ("1", *ASSOCIATION_VERSIONS)

CHOICES = {"preparation": ("atlas", "survey"), "lettering": ("classic", "compositor"),
           "rasterizer": ("pdfium", "poppler")}
POPPLER = Path("/opt/homebrew/bin/pdftoppm")
BINARY = "faacb4df3736f97600b412286695cabb211f3efcdb19991e6c710883606e9cf9"


def check_request(answers):
    if answers.get("stream_clearance") and {"imprint", "pipeline", *CHOICES}.intersection(answers):
        require(answers.get("imprint") == "neutral" and answers.get("pipeline") == "press"
                and answers.get("preparation") == "atlas" and answers.get("lettering") == "classic"
                and answers.get("rasterizer") == "pdfium"
                and answers.get("geography") in ({"source": "juniper-wash"}, {"source": "copper-vale"}),
                "Stream clearance does not support this print treatment")
    if "road_clearance" in answers:
        require(answers["road_clearance"] is True and answers.get("stream_clearance") is True,
                "Road clearance requires stream clearance")
    if CHOICES.keys() & answers.keys():
        require({"composition", "edition", "pipeline", "inks", "symbols"} <= answers.keys()
                and all(answers.get(k) in v for k, v in CHOICES.items()), "Incomplete print stages")


def check_road_version(answers, road):
    allowed = ("5",) if answers.get("pipeline") == "press" else ROAD_VERSIONS
    require(road in allowed, "Missing or different road clearance version")


def check_versions(answers, versions):
    check_request(answers)
    if answers.get("stream_clearance"):
        require(versions.get("stream_clearance") == "1", "Missing or different stream clearance version")
    else:
        require("stream_clearance" not in versions, "Unrequested stream clearance")
    if answers.get("road_clearance"):
        check_road_version(answers, versions.get("road_clearance"))
    else:
        require("road_clearance" not in versions, "Unrequested road clearance")
    if "stream_clearance_fallback" in versions:
        require(answers.get("stream_clearance") is True, "Unrequested stream clearance fallback")
        for note in versions["stream_clearance_fallback"].split(","):
            match = re.fullmatch(r"([1-6]):(preferred|alternates|leaders):"
                                 r"((?:limited|no-clear-fit):relaxed|(?:limited|no-fit|no-target-fit):retained"
                                 r"|limited:best)", note)
            require(match and int(match[1]) <= answers["page_budget"]
                    and (match[3] != "limited:best" or answers.get("road_clearance") is True)
                    and not (match[2] == "preferred" and match[3] == "no-target-fit:retained"),
                    "Invalid stream clearance fallback")
    if "rasterizer" not in answers:
        require(not (CHOICES.keys() & versions.keys()) and not {"pdftoppm", "pdftoppm_sha256"} & versions.keys(),
                "Unrequested print stages")
        return
    require(all(answers[k] == versions.get(k) for k in CHOICES), "Different print stages")
    if answers["preparation"] == "atlas":
        require(versions.get("pyproj") == version("pyproj"), "Expected pinned atlas projection")
    else:
        require("pyproj" not in versions, "Unexpected projection engine for survey")
    if answers["rasterizer"] == "poppler":
        require(versions.get("pdftoppm") == "26.12.0" and versions.get("pdftoppm_sha256") == BINARY
                and "pypdfium2" not in versions,
                "Expected only pinned Poppler rasterization")
    else:
        require(versions.get("pypdfium2") == version("pypdfium2") and not {"pdftoppm", "pdftoppm_sha256"} & versions.keys(),
                "Expected only pinned PDFium rasterization")


def poppler_samples(page, dpi, size):
    require(dpi == 300 and (page.mediabox.width, page.mediabox.height) in {(450, 666), (666, 540)}
            and page.mediabox == page.cropbox and 0 <= page.number < 6, "Unsupported Poppler page")
    require(digest(POPPLER) == BINARY, "Unexpected Poppler executable")
    number = str(page.number + 1)
    output = subprocess.run([str(POPPLER), "-png", "-r", "300", "-f", number, "-l", number,
                             "-singlefile", "-"], input=page.raw, capture_output=True, check=True, timeout=30)
    with Image.open(BytesIO(output.stdout), formats=["PNG"]) as proof:
        require(proof.mode == "RGB" and proof.size == size, "Unexpected Poppler proof dimensions")
        return proof.tobytes()
