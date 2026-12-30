"""Assemble an offline inspection copy from verified synthetic atlas jobs."""
import argparse
import json
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from chart_chandler.evaluate import pdf

from chart_chandler.contracts import ROOT, canonical, save
from chart_chandler.data.atlas import draft
from chart_chandler.evaluate.atlas_pair import compare_pair
from chart_chandler.runner import Runner
from chart_chandler.workflow import hashes


def focus(documents, index):
    """Choose the same crop around moved type in every attempt, in page points."""
    x = 36 if index % 2 else 63
    frame = pdf.Rect(x, 92, x+342, 560)
    def positions(page):
        return {s["text"]:pdf.Rect(s["bbox"]) for block in
                page.get_text("dict", flags=pdf.TEXT_PRESERVE_SPANS)["blocks"]
                for line in block["lines"] for s in line["spans"] if s["text"].strip() and 92 < s["origin"][1] < 560}
    attempts = [positions(doc[index]) for doc in documents]
    first, last = attempts[0], attempts[-1]
    bounds = pdf.Rect()
    moved = []
    for name, rect in first.items():
        if rect != last[name]:
            moved.append(name)
            bounds |= rect
            bounds |= last[name]
    if bounds.is_empty:
        return frame, moved
    width = min(frame.width, max(196, bounds.width+48, (bounds.height+40)*1.65))
    height = max(width/1.65, bounds.height+40)
    def origin(lo,hi,start,stop,size):
        return max(lo, min(hi-size, (start+stop-size)/2))
    a = origin(frame.x0,frame.x1,bounds.x0,bounds.x1,width)
    b = origin(frame.y0,frame.y1,bounds.y0,bounds.y1,height)
    crop = pdf.Rect(a,b,a+width,b+height) & frame
    # Expand to whole names, including neighbors exposed by an earlier expansion.
    names = [(rect + (-5,-5,5,5)) & frame for page in attempts for rect in page.values()]
    while True:
        previous = pdf.Rect(crop)
        for rect in names:
            if crop.intersects(rect):
                crop |= rect
        if crop == previous:
            return crop, moved


def collect(root, record, folder):
    evidence = compare_pair(root, record["jobs"])
    spec = draft(record["source"], "print", record["profile"])
    job = record["jobs"]["print"][-1]
    if json.loads((root/job/"spec.json").read_bytes()) != spec:
        raise ValueError("Review index differs from verified print draft")
    folder.mkdir()
    save(folder/"evidence.json", evidence)
    runner = Runner(root)
    stages, documents = [], []
    try:
        for i, placement in enumerate(evidence["placements"]):
            suffix = "" if i == evidence["repairs_per_job"] else f"-{i}"
            dest = folder/placement
            dest.mkdir()
            observations = {}
            for medium, filename in (("print","atlas.pdf"), ("web","index.html")):
                job = record["jobs"][medium][-1]
                (dest/filename).write_bytes(runner.artifact(job,"render"+suffix,filename))
                qa = runner.artifact(job,"evaluate"+suffix,"evaluation.json")
                (dest/f"{medium}.json").write_bytes(qa)
                check, = [c for c in json.loads(qa)["checks"] if c["id"] == "LBL-01"]
                observations[medium] = check["observation"]
            documents.append(pdf.open(dest/"atlas.pdf"))
            stages.append(dict(name=placement, observations=observations))
        (folder/"data.geojson").write_bytes(runner.artifact(job,"render","data.geojson"))
        pages = []
        for index in range(evidence["pages"]):
            crop, moved = focus(documents, index)
            pages.append(moved)
            for doc, stage in zip(documents, stages):
                page = doc[index]
                dest = folder/stage["name"]
                page.get_pixmap(clip=crop, dpi=288).save(dest/f"detail-{index}.png")
                page.get_pixmap(dpi=144).save(dest/f"sheet-{index}.png")
    finally:
        for doc in documents:
            doc.close()
    return dict(folder=folder.name, title=spec["title"], profile=record["profile"], pages=pages, stages=stages)


def review(root):
    records = json.loads((root/"pairs.json").read_bytes())
    folder = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="atlas-review-"))
    views = [collect(root, record, folder/str(i)) for i,record in enumerate(records)]
    template = (ROOT/"apps/map-export/atlas-review.html").read_text()
    data = canonical(views).decode().replace("<", r"\u003c")
    (folder/"index.html").write_text(template.replace("__VIEWS__",data))
    save(folder/"manifest.json", dict(accepted=False, sha256=hashes(folder)))
    archive = folder.with_suffix(".zip")
    with ZipFile(archive, "x", compression=ZIP_DEFLATED, compresslevel=2) as out:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                out.write(path, path.relative_to(folder))
    with ZipFile(archive) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("Damaged review archive")
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(review(parser.parse_args().root.resolve()))
