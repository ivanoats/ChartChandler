"""Run one review and write its record, marked-up pictures and local page."""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import shutil

from PIL import Image, ImageDraw, ImageFont

from ..contracts import save
from ..workspace import ROOT, WORKSPACE
from . import document, page
from .color import VISION, simulate

VERSION = "outside-map-review-1"
LEVELS = ("serious", "moderate", "minor")
MAX_BYTES = 200 * 1024 ** 2
PAPER = {"letter": (8.5, 11), "legal": (8.5, 14), "tabloid": (11, 17), "a5": (5.827, 8.268), "a4": (8.268, 11.693),
         "a3": (11.693, 16.535), "a2": (16.535, 23.386), "a1": (23.386, 33.11), "a0": (33.11, 46.81)}
GEOGRAPHY = ("Whether places, names, routes or coordinates are right. That needs the source data, "
             "which this review did not have")


def paper_size(text):
    """Inches from a paper name or a size such as 11x17in, 420x594mm or 30x40cm."""
    if text.lower() in PAPER:
        return PAPER[text.lower()]
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(in|mm|cm)", text.strip().lower())
    if not match:
        raise ValueError("Give the print size as a paper name or like 11x17in, 420x594mm or 30x40cm")
    size = tuple(float(v) / {"in": 1, "mm": 25.4, "cm": 2.54}[match[3]] for v in match.groups()[:2])
    if not all(.5 <= edge <= 240 for edge in size):
        raise ValueError("The print size must be between half an inch and 20 feet on each side")
    return size


class Report:
    """Collects measured findings. It cannot record an observation, a score or an approval."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.findings, self.unchecked, self.pictures, self.simulations = [], [], [], []

    def adopt(self, filename, label):
        self.pictures.append(dict(image=filename, label=label))
        return dict(image=filename, label=label)

    def picture(self, name, image, *, simulate=False):
        image.save(self.folder / f"{name}.png")
        if simulate:
            self.simulate(name, image)
        return self.adopt(f"{name}.png", name.replace("-", " ").capitalize())

    def simulate(self, name, image):
        small = image.copy()
        small.thumbnail((1400, 1400))
        for kind, label in (*VISION.items(), ("gray", "no color")):
            filename = f"{name}-{kind}.png"
            simulate(small, kind).save(self.folder / filename)
            self.simulations.append(dict(image=filename, label=label))

    def skip(self, text):
        if text not in self.unchecked:
            self.unchecked.append(text)

    def finding(self, check, severity, dimension, where, problem, evidence, remedy, boxes):
        self.findings.append(dict(
            basis="measured", check=check, severity=severity, dimension=dimension,
            location=dict(where, boxes=[[round(v) for v in box] for box in boxes[:60]], marks=len(boxes)),
            problem=problem, evidence=evidence, remedy=remedy))

    def finish(self):
        self.findings.sort(key=lambda f: LEVELS.index(f["severity"]))
        for number, row in enumerate(self.findings, 1):
            row["id"] = f"F{number}"
        font_path = ROOT / "assets/fonts/liberation/LiberationSans-Bold.ttf"
        for name in {f["location"]["image"] for f in self.findings}:
            with Image.open(self.folder / name) as source:
                image = source.convert("RGB")
            draw, edge = ImageDraw.Draw(image), max(image.size)
            line, font = max(2, edge // 700), ImageFont.truetype(str(font_path), max(14, edge // 70))
            target = f"marked-{name}"
            for row in self.findings:
                if row["location"]["image"] != name:
                    continue
                color = {"serious": "#b00020", "moderate": "#8a4b00", "minor": "#1f4e8c"}[row["severity"]]
                for i, (left, top, right, bottom) in enumerate(row["location"]["boxes"]):
                    pad = line * 2
                    box = [max(0, left-pad), max(0, top-pad), min(image.width-1, right+pad), min(image.height-1, bottom+pad)]
                    if box[0] >= box[2] or box[1] >= box[3]:
                        continue
                    draw.rectangle(box, outline=color, width=line)
                    if i < 12:
                        spot = draw.textbbox((box[0], max(0, box[1] - font.size * 1.2)), row["id"], font=font)
                        draw.rectangle((spot[0]-3, spot[1]-3, spot[2]+3, spot[3]+3), fill=color)
                        draw.text((box[0], max(0, box[1] - font.size * 1.2)), row["id"], font=font, fill="white")
                row["location"]["marked"] = target
            image.save(self.folder / target)


def _rubric(informed):
    source = json.loads((ROOT / "spec/rubric/rubric-1.json").read_bytes())
    names = source["dimensions"] if informed else ["legibility_and_label_placement"]
    return dict(version=source["version"], scale=source["scale"], reviewer=None, decision=None,
                scores={name: dict(label=source["dimensions"][name]["label"], score=None, note=None) for name in names})


def _html(record, report):
    def text(value):
        return escape(str(value))

    labels = {k: v["label"] for k, v in json.loads((ROOT / "spec/rubric/rubric-1.json").read_bytes())["dimensions"].items()}
    counts = {level: sum(f["severity"] == level for f in record["findings"]) for level in LEVELS}
    rows = "".join(
        f'<li id="{f["id"]}" class="{f["severity"]}"><h3>{f["id"]} · {text(f["problem"])}</h3>'
        f'<p class="tag">{f["severity"].capitalize()} · measured · {text(labels[f["dimension"]])} · '
        f'<a href="#{text(f["location"]["image"])}">{text(f["location"]["label"])}</a></p>'
        f'<p>{text(f["evidence"])}</p><p><strong>Fix.</strong> {text(f["remedy"])}</p></li>' for f in record["findings"])
    marked = {f["location"]["image"]: f["location"]["marked"] for f in record["findings"]}
    pictures = "".join(
        f'<figure id="{text(p["image"])}"><a href="{text(marked.get(p["image"], p["image"]))}">'
        f'<img loading="lazy" src="{text(marked.get(p["image"], p["image"]))}" alt="{text(p["label"])}"></a>'
        f'<figcaption>{text(p["label"])}</figcaption></figure>' for p in report.pictures)
    vision = "".join(f'<figure><a href="{text(p["image"])}"><img loading="lazy" src="{text(p["image"])}" '
                     f'alt="Simulation of {text(p["label"])}"></a><figcaption>{text(p["label"]).capitalize()}</figcaption></figure>'
                     for p in report.simulations)
    scores = "".join(f"<tr><th scope=row>{text(s['label'])}</th><td></td><td></td></tr>" for s in record["rubric"]["scores"].values())
    who = (f'<dt>Reader</dt><dd>{text(record["reader"])}</dd><dt>Task</dt><dd>{text(record["task"])}</dd>'
           if record["scope"] == "reader task" else
           "<dt>Scope</dt><dd>Legibility only. Name the reader and their task to review the rest.</dd>")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'">
<meta name="color-scheme" content="light dark"><title>Map review · {text(record["input"]["name"])}</title><style>
:root{{color-scheme:light dark}}body{{font:17px/1.5 system-ui,sans-serif;max-width:60rem;margin:auto;padding:1.5rem;overflow-wrap:anywhere}}
h1{{line-height:1.2}}.note{{border:2px solid;padding:.75rem 1rem}}ol{{list-style:none;padding:0}}
li.serious,li.moderate,li.minor{{border-top:1px solid;padding:.5rem 0}}h3{{margin:.25rem 0}}.tag{{margin:0;font-size:.9rem}}
.serious h3{{color:light-dark(#b00020,#ff9aa5)}}img{{max-width:100%;border:1px solid}}figure{{margin:1.5rem 0}}
.pair{{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:1rem}}.pair figure{{margin:0}}
table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid;padding:.5rem;text-align:left}}td{{min-width:5rem}}
dt{{font-weight:600}}dd{{margin:0 0 .5rem}}</style></head><body>
<h1>Map review</h1>
<p class="note"><strong>This review did not check the geography.</strong> It cannot confirm that places, names or
coordinates are right without the source data. It approves nothing.</p>
<p>{counts["serious"]} serious, {counts["moderate"]} moderate and {counts["minor"]} minor findings. All were measured by code.
A short list does not mean the map is good.</p>
<dl><dt>Map</dt><dd>{text(record["input"]["name"])}</dd>{who}
<dt>Permission</dt><dd>{text(record["permission"])}</dd><dt>Reviewed</dt><dd>{text(record["created_at"])}</dd></dl>
<h2>Findings</h2><ol>{rows or "<li>No measured faults.</li>"}</ol>
<h2>What this review could not check</h2><ul>{"".join(f"<li>{text(u)}.</li>" for u in record["unchecked"])}</ul>
<h2>Your review</h2><p>Score 0 (fails), 1 (needs revision) or 2 (meets purpose). Code never fills this in.</p>
<table><tr><th scope=col>Dimension</th><th scope=col>Score</th><th scope=col>Notes</th></tr>{scores}</table>
<h2>Pictures</h2>{pictures}
<h2>Color vision and grayscale</h2><p>Approximate simulations for you to look at.</p><div class="pair">{vision}</div>
</body></html>
"""


def review(source, folder: Path, *, permission, size=None, reader=None, task=None):
    """Review one named file or address in a new folder. Returns the saved record."""
    source = str(source)
    permission, reader, task = (" ".join((v or "").split()) for v in (permission, reader, task))
    if not permission:
        raise ValueError("Say why you may use this map, for example --permission 'I made it'")
    if bool(reader) != bool(task):
        raise ValueError("Name both the reader and their task, or neither")
    size = paper_size(size) if size else None
    web = re.match(r"[a-z][a-z0-9+.-]*://", source, re.I)
    if web:
        page.address(source)
        if size:
            raise ValueError("A print size applies to files only")
    else:
        path = Path(source)
        if not path.is_file():
            raise ValueError("No file at that path")
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("The file is larger than 200 MB")
        raw = path.read_bytes()
    folder.mkdir(parents=True)
    try:
        report = Report(folder)
        report.skip(GEOGRAPHY)
        if web:
            kind, limits = "web", page.LIMITS
            entry = dict(name=source)
            facts = page.review_page(report, source, folder)
        else:
            entry = dict(name=path.name, sha256=sha256(raw).hexdigest(), bytes=len(raw))
            kind, limits = "print", document.LIMITS
            inspect = document.review_pdf if raw[:1024].lstrip().startswith(b"%PDF") else document.review_image
            facts = inspect(report, raw, size)
        if not reader:
            report.skip("Whether the map suits its reader. Nobody named the reader and their task")
        report.skip("Hierarchy, symbols, selection, layout and every other matter of judgment. Those rows are yours to fill in")
        report.finish()
        record = dict(
            version=VERSION, kind=kind, created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            input=entry, permission=permission, print_size_in=size and [round(v, 3) for v in size],
            reader=reader or None, task=task or None, scope="reader task" if reader else "legibility",
            acceptance_evidence=False, geography_checked=False, limits=limits, facts=facts,
            findings=report.findings, observed=[], unchecked=report.unchecked, rubric=_rubric(bool(reader)),
            files={p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())})
        json.dumps(record, allow_nan=False)
        save(folder / "review.json", record)
        (folder / "report.html").write_text(_html(record, report), encoding="utf-8")
    except BaseException:
        shutil.rmtree(folder)
        raise
    return record


def output_folder(path):
    """Reviews of outside maps stay under the ignored runs directory."""
    runs = (WORKSPACE / "runs").resolve()
    if path is None:
        return runs / f"map-review-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%f}"
    path = Path(path).resolve()
    if runs not in path.parents:
        raise ValueError("Keep the review in a new folder under runs/, which Git ignores")
    if path.exists():
        raise ValueError("That folder already exists")
    return path
