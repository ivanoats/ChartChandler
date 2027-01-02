"""Prepare a blind local comparison, verify the operator receipt or score one response file."""
import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
import secrets

from PIL import Image

from chart_chandler.contracts import canonical, digest, digest_bytes
from chart_chandler.evaluate.preference import score

if __package__:
    from scripts import preference_proofs, preference_reader
else:
    import preference_proofs
    import preference_reader

_VERSION = "preference-1"
_KEY = "private/key.json"
_READER = "reader/Reader.html"
_JSON_LIMIT = 1_000_000
_HTML_LIMIT = 128_000_000


def _sheet(raw):
    """Re-encode only the unmodified RGB pixels. No text chunks, profiles or sidecars."""
    with Image.open(BytesIO(raw), formats=("PNG",)) as image:
        if image.mode != "RGB" or "transparency" in image.info or image.is_animated:
            raise ValueError("Expected opaque RGB proof")
        output = BytesIO()
        Image.frombytes("RGB", image.size, image.tobytes()).save(output, format="PNG")
        return image.size, output.getvalue()


def _arm(value):
    sheets = [_sheet(raw) for raw in value["pages"]]
    private = dict(candidate=value["candidate"], metrics=value["metrics"],
                   pages=[digest_bytes(raw) for _, raw in sheets])
    return private, [size for size, _ in sheets], [base64.b64encode(raw).decode() for _, raw in sheets]


def _deck(pairs, mode):
    rng = secrets.SystemRandom()
    rng.shuffle(pairs)
    sides = ["left", "right"] * (len(pairs) // 2)
    if len(pairs) % 2:
        sides.append(rng.choice(["left", "right"]))
    rng.shuffle(sides)
    public, private, shown = [], [], []
    for pair, side in zip(pairs, sides, strict=True):
        if pair["baseline"]["metrics"]["labels"] != pair["alternative"]["metrics"]["labels"]:
            raise ValueError("Cannot pair proofs with different label counts")
        opposite = "right" if side == "left" else "left"
        views = {side: pair["alternative"]["views"], opposite: pair["baseline"]["views"]}
        common = dict(id=secrets.token_hex(12), task=pair["task"],
                      audience=pair["audience"], views=views)
        base, sizes, first = _arm(pair["baseline"])
        alt, other, second = _arm(pair["alternative"])
        if sizes != other:
            raise ValueError("Sheet dimensions must match")
        private.append(dict(**common, challenger=side, baseline=base, alternative=alt))
        left, right = (alt, base) if side == "left" else (base, alt)
        shown.append(dict(**common, left=left["pages"], right=right["pages"]))
        a, b = (second, first) if side == "left" else (first, second)
        public.append(dict(**common, left=a, right=b))
    study = digest(dict(version=_VERSION, pairs=shown))
    key = dict(version=_VERSION, study=study, mode=mode, pairs=private)
    return key, dict(version=_VERSION, study=study, pairs=public)


def _pin(key_bytes, reader_bytes):
    return digest(dict(key_sha256=digest_bytes(key_bytes), reader_sha256=digest_bytes(reader_bytes)))


def _check_pages(pages):
    if not isinstance(pages, list) or not all(isinstance(page, str) for page in pages):
        raise ValueError("Expected a list of encoded proof sheets")
    return [digest_bytes(base64.b64decode(page, validate=True)) for page in pages]


def _audit(key, reader):
    # Check what the HTML actually carries, independently of the private assignment.
    start = b'<script id="packet" type="application/json">'
    if reader.count(start) != 1:
        raise ValueError("Expected one embedded packet")
    data, end, _ = reader.partition(start)[2].partition(b"</script>")
    packet = _decode(data)
    if not end or not isinstance(packet, dict) or not isinstance(packet.get("pairs"), list):
        raise ValueError("Invalid embedded packet")
    for pair in packet["pairs"]:
        if not isinstance(pair, dict):
            raise ValueError("Invalid embedded pair")
        for side in ("left", "right"):
            pair[side] = _check_pages(pair.get(side))
    if packet.pop("study", None) != key["study"] or digest(packet) != key["study"]:
        raise ValueError("Reader contents do not match the private study")


def _receipt(key, pin, reader):
    _audit(key, reader)
    blank = [dict(id=p["id"], choice=None, note="", pages=[], active_ms=0) for p in key["pairs"]]
    score(key, dict(version=_VERSION, study=key["study"], responses=blank))
    return dict(study=key["study"], assigned=len(blank), sha256=pin)


def prepare(root, mode, output):
    key, packet = _deck(list(preference_proofs.pairs(root, mode)), mode)
    reader = preference_reader.html(packet).encode()
    data = canonical(key) + b"\n"
    if len(data) > _JSON_LIMIT or len(reader) > _HTML_LIMIT:
        raise ValueError("Packet exceeds verification limits")
    receipt = _receipt(key, _pin(data, reader), reader)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "private").mkdir()
    (output / _KEY).write_bytes(data)
    (output / "reader").mkdir()
    temp = output / ".partial"
    temp.write_bytes(reader)
    temp.rename(output / _READER)
    return receipt


def _read(path, limit):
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


def _decode(data):
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_distinct)
    canonical(value)  # Reject non-finite numbers and unpaired surrogates before scoring.
    return value


def inspect_packet(folder, sha256, responses=None):
    data = _read(folder / _KEY, _JSON_LIMIT)
    reader = _read(folder / _READER, _HTML_LIMIT)
    if _pin(data, reader) != sha256:
        raise ValueError("Packet does not match the saved receipt")
    key = _decode(data)
    if responses is None:
        return _receipt(key, sha256, reader)
    _audit(key, reader)
    return score(key, _decode(_read(responses, _JSON_LIMIT)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    create = commands.add_parser("prepare")
    create.add_argument("run", type=Path)
    create.add_argument("--mode", choices=("clearance", "design", "repair"), required=True)
    create.add_argument("--output", type=Path, required=True)
    for command in ("verify", "score"):
        sub = commands.add_parser(command)
        sub.add_argument("folder", type=Path)
        sub.add_argument("--sha256", required=True)
        if command == "score":
            sub.add_argument("responses", type=Path)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        result = prepare(args.run, args.mode, args.output)
    else:
        result = inspect_packet(args.folder, args.sha256, getattr(args, "responses", None))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
