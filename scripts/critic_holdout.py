"""Prepare blinded synthetic print questions and score saved answers. No model transport."""
import argparse
from html import escape
from io import BytesIO
import json
from pathlib import Path
from random import Random
from secrets import token_hex
from tempfile import TemporaryDirectory

from chart_chandler.agents.local_vision import _positions
from chart_chandler.contracts import digest, digest_bytes, save
from chart_chandler.evaluate import holdout_ink, holdout_score
from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.challenge import render_pair

VERSION = "critic-holdout-1"
KINDS = holdout_score.KINDS
PRACTICE = digest([VERSION, "practice"])
TASK = ("Follow the walking route between named stops and trace nearby streams, roads and shores. "
        "Do any stop names or their backgrounds cover a stream, road or open water? "
        "Report one concern with the exact printed stop name and affected kind, clear if none, "
        "or abstain if uncertain. Ignore crossings between lines. The coordinates locate text only.")


def schedule(secret, practice):
    """Balance each fault class between two sessions without putting twins together."""
    for kind in KINDS:
        sides = ["A", "B"] * 2
        Random(digest([secret, kind])).shuffle(sides)
        for index, altered_side in enumerate(sides[:1] if practice else sides):
            seed = digest([secret, kind, index])
            yield seed, kind, altered_side


def question(pdf, names):
    centers = _positions(pdf, 1, names, clearance="5")
    if set(centers) != set(names) or not all(centers.values()):
        raise ValueError("Every printed name must have a unique center")
    image = raster(pdf, 0, 144)
    if max(image.size) > 1280:
        raise ValueError("The verified image would need resampling")
    buf = BytesIO()
    image.save(buf, "PNG")
    png = buf.getvalue()
    prompt = dict(task=TASK, sheet=1, label_centers_percent=centers,
                  coordinates="Percent right and down from top left",
                  answer=dict(verdict=["clear", "abstain", "concern"], kind=list(KINDS),
                              feature=sorted(names), rule="Set kind and feature to null unless reporting a concern."))
    return prompt, png


def _cases(secret, practice):
    for seed, kind, altered_side in schedule(secret, practice):
        with TemporaryDirectory() as tmp:
            render_pair(Path(tmp), int(seed, 16), kind)
            clean, changed = [(Path(tmp) / f"{name}.pdf").read_bytes() for name in ("clean", "altered")]
        target = holdout_ink.verify(clean, changed, kind)
        names = sorted(holdout_ink.names(clean))
        for side in ("A", "B"):
            altered = side == altered_side
            pdf = changed if altered else clean
            prompt, png = question(pdf, names)
            case_id = digest([seed, side])[:24]
            packet = dict(id=case_id, request=prompt, image_sha256=digest_bytes(png))
            row = dict(id=case_id, sha256=digest(packet), pair=digest([seed, "pair"])[:24], names=names,
                       target=target if altered else None, kind=kind if altered else None)
            yield side, row, packet, png, pdf


def _automatic(row, pdf):
    # One document at a time. No second copy or target is passed to the detector.
    findings = holdout_ink.detect(pdf)
    if len(findings) > 1:
        raise ValueError("Ambiguous single-fault comparison")
    feature, kind = findings[0] if findings else (None, None)
    return dict(id=row["id"], sha256=row["sha256"], verdict="concern" if findings else "clear",
                feature=feature, kind=kind)


def _inventory(root):
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Links are not part of a sealed set")
        if path.is_file() and path != root / "manifest.json":
            files[path.relative_to(root).as_posix()] = digest_bytes(path.read_bytes())
    return files


def _gallery(root, key):
    """Only the fixed practice plates have a side-by-side answer view."""
    template = Path(__file__).with_name("critic_practice.html").read_text(encoding="utf8")
    sections = []

    def image(row):
        side = "A" if (root / "A" / row["id"]).is_dir() else "B"
        return f'{side}/{row["id"]}/map.png'

    for number, row in enumerate((r for r in key if r["target"]), 1):
        control = next(r for r in key if r["pair"] == row["pair"] and r["target"] is None)
        feature = {"water": "open water", "road": "a road", "stream": "a stream"}[row["kind"]]
        sections.append(f"""
        <section>
          <h2>Practice {number} <span>Which stop name hides a feature?</span></h2>
          <div class="pair">
            <a href="{image(row)}"><img src="{image(row)}" alt="Enlarge practice map {number}"></a>
            <details>
              <summary>Reveal the answer and clean map</summary>
              <p><strong>{escape(row['target'])}</strong> covers {feature}. Follow the same feature here.</p>
              <a href="{image(control)}"><img src="{image(control)}" alt="Enlarge clean map {number}"></a>
            </details>
          </div>
        </section>""")
    (root / "index.html").write_text(template.replace("<!-- examples -->", "".join(sections)), encoding="utf8")


def build(root, *, practice=False):
    return _generate(root, PRACTICE if practice else token_hex(32))


def _generate(root, secret):
    practice = secret == PRACTICE
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    private = root / "private"
    private.mkdir(mode=0o700)
    key, baseline = [], []
    # Shuffle before writing any packet, so creation order does not reveal pairs.
    cases = sorted(_cases(secret, practice), key=lambda case: case[1]["id"])
    if len({case[2]["image_sha256"] for case in cases}) != len(cases):
        raise ValueError("Repeated critic image")
    for side, row, packet, png, pdf in cases:
        key.append(row)
        baseline.append(_automatic(row, pdf))
        folder = root / side / row["id"]
        folder.mkdir(parents=True)
        save(folder / "question.json", dict(packet, sha256=row["sha256"]))
        (folder / "map.png").write_bytes(png)
        (private / (row["id"] + ".pdf")).write_bytes(pdf)
    save(private / "key.json", key)
    save(private / "automatic.json", baseline)
    report = holdout_score.score(key, baseline)
    save(private / "baseline.json", report)
    if practice:
        _gallery(root, key)
    manifest = dict(version=VERSION, scorer_sha256=digest_bytes(Path(holdout_score.__file__).read_bytes()),
                    mode="practice" if practice else "withheld",
                    seed=secret, files=_inventory(root))
    save(root / "manifest.json", manifest)
    return digest(manifest), report


def _distinct(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON field")
    return result


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_distinct)


def check(root, pin):
    if root.is_symlink() or (root / "manifest.json").is_symlink():
        raise ValueError("Use the original set folder")
    manifest = read(root / "manifest.json")
    if digest(manifest) != pin or manifest["version"] != VERSION or _inventory(root) != manifest["files"]:
        raise ValueError("Set changed or wrong pin")
    return manifest


def reproduce(root, pin):
    manifest = check(root, pin)
    with TemporaryDirectory() as tmp:
        rebuilt, _ = _generate(Path(tmp) / "replay", manifest["seed"])
    if rebuilt != pin:
        raise ValueError("Rebuilt questions, evidence or scoring rules differ")
    return manifest


def grade(root, pin, answers):
    manifest = reproduce(root, pin)
    report = holdout_score.score(read(root / "private/key.json"), answers)
    return dict(version=VERSION, mode=manifest["mode"], pin=pin, answers_sha256=digest(answers), report=report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("build")
    create.add_argument("directory", type=Path)
    create.add_argument("--practice", action="store_true", help="Three public pairs for rehearsal only")
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--pin", required=True)
    evaluate = actions.add_parser("score")
    evaluate.add_argument("directory", type=Path)
    evaluate.add_argument("--pin", required=True)
    evaluate.add_argument("answers", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        pin, baseline = build(args.directory, practice=args.practice)
        print(json.dumps(dict(pin=pin, automatic=baseline["pairs"]), indent=2))
    elif args.action == "verify":
        reproduce(args.directory, args.pin)
        print("Reproduced the sealed set.")
    else:
        print(json.dumps(grade(args.directory, args.pin, read(args.answers)), indent=2))


if __name__ == "__main__":
    main()
