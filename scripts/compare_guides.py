"""Bind a local review viewer to independently verified field guide proofs."""
import argparse
from html import escape
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_STORED

from io import BytesIO
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.pdfgen.canvas import Canvas

from chart_chandler.pdf_support import raster

from chart_chandler.contracts import ROOT, save
from chart_chandler.evaluate.guide_pair import compare_editions
from chart_chandler.workflow import hashes


def print_pairs(folder):
    """Import PDF pages at the original physical scale with bleed cropped for inspection."""
    guides = []
    for volume in ("first", "second"):
        raw = (folder / volume / "proof/print/guide.pdf").read_bytes()
        guides.append(PdfReader(BytesIO(raw)))
        for name, number, box in [("turn", 3, (36, 380, 250, 567)), ("ascent", 4, (177, 78, 411, 285))]:
            raster(raw, number, 300, clip=box).save(folder/volume/(name+".png"), dpi=(300, 300))
    first, second = guides
    writer = PdfWriter()
    for i, pages in enumerate(zip(first.pages, second.pages, strict=True)):
        header = BytesIO()
        canvas = Canvas(header, pagesize=(900, 705), invariant=True)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.setFillColorRGB(.09, .23, .19)
        for x, edition in [(12, "Original"), (456, "Revised")]:
            canvas.drawString(x, 677, f"{i+1:02d}    /    {edition}")
        canvas.save()
        sheet = writer.add_page(PdfReader(header).pages[0])
        for x, source in zip((12, 456), pages, strict=True):
            source.cropbox = source.trimbox
            offset = Transformation().translate(x-float(source.trimbox.left), 15-float(source.trimbox.bottom))
            sheet.merge_transformed_page(source, offset)
    for item in first.outline:
        writer.add_outline_item(title=item.title, page_number=first.get_destination_page_number(item))
    writer.write(folder / "side-by-side.pdf")


def compare(first,second,report):
    evidence = compare_editions(first,second)
    folder = Path(tempfile.mkdtemp(prefix="editions-",dir=ROOT/"runs"))
    save(folder/"evidence.json",evidence)
    title = json.loads((first/"proof/print/guide.json").read_bytes())["title"]
    for name, root in (("first",first),("second",second)):
        dest = folder/name
        dest.mkdir()
        shutil.copyfile(root/"joined.png",dest/"joined.png")
        for part in ("print","web"):
            (dest/"proof"/part).mkdir(parents=True)
            files = ["guide.pdf",*(f"page-{i:02}.png" for i in range(1,9))] if part=="print" else [
                p.name for p in (root/"proof/web").iterdir() if p.suffix in (".html",".png")]
            for file in files:
                shutil.copyfile(root/"proof"/part/file,dest/"proof"/part/file)
    subprocess.run(["node", ROOT/"scripts/edition-screens.mjs",folder/"first",folder/"second"],check=True)
    template = (ROOT/"apps/map-export/compare.html").read_text()
    (folder/"index.html").write_text(template.replace("__TITLE__",escape(title)).replace("__WEB_PREVIEWS__","true"))
    shutil.copyfile(report,folder/"critique.html")
    print_pairs(folder)
    save(folder/"manifest.json",dict(accepted=False,sha256=hashes(folder)))
    archive = folder.with_suffix(".zip")
    with ZipFile(archive,"x",compression=ZIP_STORED) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                z.write(path,path.relative_to(folder))
    with ZipFile(archive) as z:
        if z.testzip() is not None:
            raise RuntimeError("Review archive failed integrity check")
    print(folder)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("first",type=Path)
    parser.add_argument("second",type=Path)
    parser.add_argument("report",type=Path)
    args=parser.parse_args()
    compare(args.first.resolve(),args.second.resolve(),args.report)
