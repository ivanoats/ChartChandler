"""Optional local conversion of a factory PDF via the standalone Poppler CLI."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired, run

from PIL import Image


_BINARY = Path("/opt/homebrew/bin/pdftoppm")
_VERSION = "26.12.0"
_SHA256 = "faacb4df3736f97600b412286695cabb211f3efcdb19991e6c710883606e9cf9"


def executable():
    """Resolve only the reviewed local build. Never install or substitute a program."""
    try:
        path = _BINARY.resolve(strict=True)
        if sha256(path.read_bytes()).hexdigest() == _SHA256:
            return path
    except OSError:
        pass
    raise ValueError(f"Independent rasterization requires the pinned pdftoppm {_VERSION} build")


def identity():
    executable()
    return {"pdftoppm": _VERSION, "pdftoppm_sha256": _SHA256}


def raster(pdf, index, dpi):
    if dpi != 300 or type(index) is not int or not 0 <= index < 6:
        raise ValueError("Invalid atlas page or resolution")
    page = str(index + 1)
    try:
        result = run([executable(), "-r", "300", "-f", page, "-l", page, "-singlefile", "-"],
                     input=pdf, capture_output=True, timeout=30, check=True)
    except (TimeoutExpired, CalledProcessError, OSError) as exc:
        raise ValueError("Independent page rasterization failed") from exc
    with Image.open(BytesIO(result.stdout), formats=["PPM"]) as image:
        if image.mode != "RGB" or image.size not in {(1875, 2775), (2775, 2250)}:
            raise ValueError("Unexpected Poppler page format")
        return image.copy()
