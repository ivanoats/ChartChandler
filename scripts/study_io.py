"""Local packet inputs shared by the print comparison and the blind skill study."""
from io import BytesIO
import json

from PIL import Image

from chart_chandler.hashing import canonical


def normalized_sheet(raw):
    """Re-encode only the unmodified RGB pixels. No text chunks, profiles or sidecars."""
    with Image.open(BytesIO(raw), formats=("PNG",)) as image:
        if image.mode != "RGB" or "transparency" in image.info or image.is_animated:
            raise ValueError("Expected opaque RGB proof")
        output = BytesIO()
        Image.frombytes("RGB", image.size, image.tobytes()).save(output, format="PNG")
        return image.size, output.getvalue()


def read_file(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a local file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("File exceeds size limit")
    return data


def _distinct(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON field")
    return result


def decode_json(data):
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_distinct)
    canonical(value)  # Reject non-finite numbers and unpaired surrogates before scoring.
    return value
