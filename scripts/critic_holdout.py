"""Prepare blinded synthetic print questions and score saved answers. No model transport."""
import argparse
from collections.abc import Callable
from dataclasses import dataclass
from contextlib import contextmanager
from html import escape
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import Path
from platform import python_version
from secrets import token_hex
from shutil import copyfile
from tempfile import TemporaryDirectory
from types import ModuleType

from chart_chandler.agents.local_vision import _positions
from chart_chandler.contracts import digest, digest_bytes, save
from chart_chandler.evaluate import holdout_ink, holdout_score
from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.challenge import render_pair
from chart_chandler.renderers.print.vector import pdf_versions
from chart_chandler.renderers.typefaces import FONT_SET

VERSION = "critic-holdout-1"
KINDS = holdout_score.KINDS
TASK = ("Follow the walking route between named stops and trace nearby streams, roads and shores. "
        "Do any stop names or their backgrounds cover a stream, road or open water? "
        "Report one concern with the exact printed stop name and affected kind, clear if none, "
        "or abstain if uncertain. Ignore crossings between lines. The coordinates locate text only.")


@dataclass(frozen=True)
class Screen:
    version: str
    printer: Callable
    inspector: ModuleType
    scorer: ModuleType
    question: Callable
    gallery: Callable
    protocol_dependencies: tuple[ModuleType, ...] = ()
    plan: Callable | None = None
    verify_set: Callable | None = None

    def __post_init__(self):
        if type(self.pairs) is not int or self.pairs < 2 or self.pairs % 2:
            raise ValueError("Each kind needs a positive even number of pairs")

    @property
    def pairs(self):
        return self.scorer.MIN_PAIRS

    @property
    def practice_seed(self):
        return digest([self.version, "practice"])

    @property
    def scorer_digest(self):
        modules = (self.scorer, *self.protocol_dependencies)
        pins = [digest_bytes(Path(m.__file__).read_bytes()) for m in modules]
        return digest(pins) if self.protocol_dependencies else pins[0]


def schedule(secret, practice, *, screen=None):
    """Use the screen’s assignment plan or split each fault class evenly across lists."""
    screen = screen or OBSTRUCTION
    if screen.plan is not None:
        yield from screen.plan(secret, practice)
        return
    for kind in screen.scorer.KINDS:
        # Rank independently of both map content and packet display order.
        order = sorted(range(screen.pairs), key=lambda i, group=kind: digest([secret, "assignment", group, i]))
        for index in range(1 if practice else screen.pairs):
            seed = digest([secret, kind, index])
            yield seed, kind, "A" if index in order[:screen.pairs // 2] else "B"


def question(pdf, names, _case_id):
    centers = _positions(pdf, 1, names, clearance="5")
    if set(centers) != set(names) or not all(centers.values()):
        raise ValueError("Every printed name must have a unique center")
    png = map_png(pdf)
    prompt = dict(task=TASK, sheet=1, label_centers_percent=centers,
                  coordinates="Percent right and down from top left",
                  answer=dict(verdict=["clear", "abstain", "concern"], kind=list(KINDS),
                              feature=sorted(names), rule="Set kind and feature to null unless reporting a concern."))
    return prompt, png


def map_png(pdf):
    image = raster(pdf, 0, 144)
    if max(image.size) > 1280:
        raise ValueError("The verified image would need resampling")
    buf = BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def _cases(secret, practice, screen):
    for seed, kind, altered_side in schedule(secret, practice, screen=screen):
        with TemporaryDirectory() as tmp:
            screen.printer(Path(tmp), int(seed, 16), kind)
            clean, changed = [(Path(tmp) / f"{name}.pdf").read_bytes() for name in ("clean", "altered")]
        target = screen.inspector.verify(clean, changed, kind)
        names = sorted(screen.inspector.names(clean))
        for side in ("A", "B"):
            altered = side == altered_side
            pdf = changed if altered else clean
            case_id = digest([seed, side])[:24]
            prompt, png = screen.question(pdf, names, case_id)
            packet = dict(id=case_id, request=prompt, image_sha256=digest_bytes(png))
            row = dict(id=case_id, sha256=digest(packet), pair=digest([seed, "pair"])[:24], names=names,
                       target=target if altered else None, kind=kind if altered else None)
            yield side, row, packet, png, pdf


def _automatic(row, pdf, screen):
    # One document at a time. No second copy or target is passed to the detector.
    findings = screen.inspector.detect(pdf)
    if any(kind not in screen.scorer.KINDS for _, kind in findings):
        raise ValueError("Unexpected finding outside the task")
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
    def explain(row):
        feature = {"water": "open water", "road": "a road", "stream": "a stream"}[row["kind"]]
        return f"<strong>{escape(row['target'])}</strong> covers {feature}. Follow the same feature here."

    practice_gallery(root, key, title="Trace the hidden feature",
                     intro=("On each trail, one stop name hides part of a road, stream or lake. "
                            "Find it before revealing the clean map. Only the name and its white background move. "
                            "Select a map to see it at full size."),
                     question_text="Which stop name hides a feature?", explain=explain)


def practice_gallery(root, key, *, title, intro, question_text, explain):
    """Only the fixed practice plates have a side-by-side answer view."""
    template = Path(__file__).with_name("critic_practice.html").read_text(encoding="utf8")
    template = template.replace("Walking map practice", escape(title)).replace("<!-- intro -->", escape(intro))
    sections = []
    controls = {row["pair"]: row for row in key if row["target"] is None}

    def image(row):
        side = "A" if (root / "A" / row["id"]).is_dir() else "B"
        return f'{side}/{row["id"]}/map.png'

    for number, row in enumerate((r for r in key if r["target"]), 1):
        control = controls[row["pair"]]
        sections.append(f"""
        <section>
          <h2>Practice {number} <span>{escape(question_text)}</span></h2>
          <div class="pair">
            <a href="{image(row)}"><img src="{image(row)}" alt="Enlarge practice map {number}"></a>
            <details>
              <summary>Reveal the answer and clean map</summary>
              <p>{explain(row)}</p>
              <a href="{image(control)}"><img src="{image(control)}" alt="Enlarge clean map {number}"></a>
            </details>
          </div>
        </section>""")
    (root / "index.html").write_text(template.replace("<!-- examples -->", "".join(sections)), encoding="utf8")


@contextmanager
def fresh_folder(destination):
    """Publish only complete directories. Never reuse a prior assignment."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "staged"
        staged.mkdir(mode=0o700)
        yield staged
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        staged.rename(destination)


OBSTRUCTION = Screen(VERSION, render_pair, holdout_ink, holdout_score, question, _gallery)
PRACTICE = OBSTRUCTION.practice_seed


def build(root, *, practice=False, screen=OBSTRUCTION):
    with fresh_folder(root) as staged:
        return _generate(staged, screen.practice_seed if practice else token_hex(32), screen)


def _versions():
    return dict(pdf_versions(), python=python_version(), fonts=FONT_SET,
                pdfplumber=version("pdfplumber"), shapely=version("shapely"))


def _generate(root, secret, screen):
    practice = secret == screen.practice_seed
    private = root / "private"
    private.mkdir(mode=0o700)
    key, baseline = [], []
    # Shuffle before writing any packet, so creation order does not reveal pairs.
    cases = sorted(_cases(secret, practice, screen), key=lambda case: case[1]["id"])
    if len({case[2]["image_sha256"] for case in cases}) != len(cases):
        raise ValueError("Repeated critic image")
    details = screen.verify_set(cases, practice, secret) if screen.verify_set else None
    for side, row, packet, png, pdf in cases:
        # Optional strata belong to the private key only. Never rewrite a packet binding.
        extra = details[row["pair"]] if details is not None else {}
        if row.keys() & extra.keys():
            raise ValueError("Set details cannot replace a key field")
        key.append({**row, **extra})
        baseline.append(_automatic(row, pdf, screen))
        folder = root / side / row["id"]
        folder.mkdir(parents=True)
        save(folder / "question.json", dict(packet, sha256=row["sha256"]))
        (folder / "map.png").write_bytes(png)
        (private / (row["id"] + ".pdf")).write_bytes(pdf)
    save(private / "seed.json", secret)
    save(private / "key.json", key)
    save(private / "automatic.json", baseline)
    report = screen.scorer.score(key, baseline)
    save(private / "baseline.json", report)
    if practice:
        screen.gallery(root, key)
    manifest = dict(version=screen.version, scorer_sha256=screen.scorer_digest,
                    mode="practice" if practice else "withheld",
                    tools=_versions(), files=_inventory(root))
    save(root / "manifest.json", manifest)
    return digest(manifest), report


def _distinct(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON field")
    return result


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_distinct)


def check(root, pin, *, screen=OBSTRUCTION):
    if root.is_symlink() or (root / "manifest.json").is_symlink():
        raise ValueError("Use the original set folder")
    manifest = read(root / "manifest.json")
    if digest(manifest) != pin or manifest["version"] != screen.version:
        raise ValueError("Wrong set pin or protocol")
    recorded = manifest["files"]
    actual = _inventory(root)
    if recorded != actual:
        raise ValueError("Set changed at " + _first_difference(recorded, actual))
    if manifest["tools"] != _versions():
        raise ValueError("Toolchain differs from the recorded build")
    if manifest["scorer_sha256"] != screen.scorer_digest:
        raise ValueError("Scorer or protocol source changed since the assignment was built")
    return manifest


def _first_difference(a, b):
    return min((k for k in a.keys() | b.keys() if a.get(k) != b.get(k)), default="manifest")


@contextmanager
def replay_assignment(root, pin, *, screen=OBSTRUCTION):
    """Yield a verified temporary rebuild and its pinned assignment manifest."""
    manifest = check(root, pin, screen=screen)
    with TemporaryDirectory() as tmp:
        replay = Path(tmp)
        rebuilt, _ = _generate(replay, read(root / "private/seed.json"), screen)
        if rebuilt != pin:
            files = read(replay / "manifest.json")["files"]
            raise ValueError("Replay differs at " + _first_difference(manifest["files"], files))
        yield replay, manifest


def reproduce(root, pin, *, screen=OBSTRUCTION):
    with replay_assignment(root, pin, screen=screen) as (_, manifest):
        return manifest["mode"]


def export(root, pin, side, destination, *, screen=OBSTRUCTION):
    """Only release a single list of PNG and request pairs to a local recorder."""
    if side not in ("A", "B") or destination.resolve().is_relative_to(root.resolve()):
        raise ValueError("Choose one list and a separate destination")
    with replay_assignment(root, pin, screen=screen) as (replay, _), fresh_folder(destination) as staged:
        for packet in sorted((replay / side).iterdir()):
            target = staged / packet.name
            target.mkdir()
            for filename in ("map.png", "question.json"):
                copyfile(packet / filename, target / filename)


def grade(root, pin, answers, *, screen=OBSTRUCTION):
    with replay_assignment(root, pin, screen=screen) as (replay, manifest):
        report = screen.scorer.score(read(replay / "private/key.json"), answers)
    return dict(version=screen.version, mode=manifest["mode"], pin=pin, answers_sha256=digest(answers), report=report)


def main(screen=OBSTRUCTION):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("build")
    create.add_argument("directory", type=Path)
    create.add_argument("--practice", action="store_true", help="Public pairs for rehearsal only")
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("directory", type=Path)
    shared.add_argument("--pin", required=True)
    actions.add_parser("verify", parents=[shared])
    release = actions.add_parser("export", parents=[shared])
    release.add_argument("side", choices=["A", "B"])
    release.add_argument("destination", type=Path)
    evaluate = actions.add_parser("score", parents=[shared])
    evaluate.add_argument("answers", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        pin, baseline = build(args.directory, practice=args.practice, screen=screen)
        print(json.dumps(dict(pin=pin, automatic=baseline["pairs"]), indent=2))
    elif args.action == "verify":
        reproduce(args.directory, args.pin, screen=screen)
        print("Reproduced the sealed set.")
    elif args.action == "export":
        export(args.directory, args.pin, args.side, args.destination, screen=screen)
    else:
        raw = args.answers.read_bytes()
        report = grade(args.directory, args.pin, json.loads(raw, object_pairs_hook=_distinct), screen=screen)
        print(json.dumps(dict(report, file_sha256=digest_bytes(raw)), indent=2))


if __name__ == "__main__":
    main()
