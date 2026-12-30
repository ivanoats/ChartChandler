# Replacing PyMuPDF in ChartChandler

2026-12-30 · [ADR-023](adr/023-apache-core-gpl-adapter.md) · Local synthetic probe against `138a175`

## What needs replacing

The [atlas renderer](../services/factory/chart_chandler/renderers/atlas.py) uses PyMuPDF font widths before choosing PDF or SVG. A changed width can move a web label or trigger a repair. The [guide compositor](../services/factory/chart_chandler/renderers/print/guidebook.py) also places raster plates. Previews and review scripts crop, join and re-render pages.

The [atlas evaluator](../services/factory/chart_chandler/evaluate/atlas.py) recovers geometry from printed strokes, colors, text and symbols. The [guide checks](../services/factory/chart_chandler/evaluate/guide.py) locate images, measure scale bars and inspect trail pixels. The [blind suite](../services/factory/chart_chandler/evaluate/registry.py) deliberately changes a scale label, obscures features and damages page boxes. Reading text alone cannot replace these checks.

## Candidates for the next trial

| Component and tested version | Role | Remaining risk |
|---|---|---|
| [ReportLab](https://pypi.org/project/reportlab/) 5.1.0, BSD | Draw vector paths, place images, measure TrueType text and compose pages | Compare embedded subsets, spacing, line breaks, coordinate origins and stable output across processes. |
| [pypdf](https://pypi.org/project/pypdf/) 7.4.2, BSD-3-Clause | Retain existing page box work. Try transformations and overlays for spreads and fault fixtures. | An overlay can leave the old scale extractable. Prove actual text replacement for the false-scale case. |
| [pypdfium2](https://pypi.org/project/pypdfium2/) 5.16.1, Apache-2.0 or BSD-3-Clause | Render pages and crops, inspect path alpha with PDFium 161.0.8216.0. Use Pillow 13.0.0 for image assembly and DPI metadata. | Ship PDFium's BSD-style license and applicable third-party licenses with binaries. Audit the specific wheel's build notices. |
| [pdfplumber](https://pypi.org/project/pdfplumber/) 0.11.11 and [pdfminer.six](https://pypi.org/project/pdfminer.six/) 20260107, MIT | Independently inspect words, characters, paths, colors and image placement. | Verify visibility, text rendering modes, clipping, nested transforms and order against painted pixels. |

A single pypdf installation cannot rasterize the proof. PDFium alone would put composition and all independent checks on the same engine. Keep A6's extraction separate from producer layout data. Even a correct opacity value cannot prove that a later object did not cover a feature.

## Observations

On macOS arm64 with Python 3.12.14, the probe below generated identical PDF bytes twice in one process. pypdf read the trim box as `[9, 9, 441, 657]` on all four first pages. The counts below describe page one only.

| Input | Pages | Words | Lines | Curves | Images |
|---|---:|---:|---:|---:|---:|
| ReportLab control | 1 | 2 | 2 | 1 | 0 |
| Native map | 1 | 36 | 0 | 12 | 0 |
| Copper Vale survey atlas | 2 | 43 | 15 | 75 | 0 |
| Larchwater guide | 8 | 28 | 1 | 7 | 1 |

- pdfplumber marked both control lines as stroked. PDFium reported stroke alpha 255, 0 and 255 for the two lines and circle. Checking the stroke flag alone would count an invisible line. The native map also shows why an evaluator must inspect paths beyond the lines collection.
- At 300 dpi the high-level PDFium call returned 1876 × 2775 pixels for every 450 × 666 pt page. Floating-point multiplication followed by rounding up adds a column. Passing the intended integer dimensions directly to PDFium returned 1875 × 2775. Derive dimensions from validated page boxes and DPI for each layout. Never stretch an incorrectly sized page to pass a check.
- At the correct size, 158,352 of 5,203,125 RGB pixels differed from the existing atlas PNG. That comparison measures cross-engine differences, not cartographic error. Keep exact comparison between each new PNG and an independent re-render of its own PDF with the pinned engine. Recheck visibility, scale, label repair, clipping and seams independently. Keep earlier proofs tied to the original toolchain.

This tests feasibility only. The probe did not port the renderer, validate the full atlas or guide, exercise the landscape overview, or reproduce the adversarial suite.

## Reproduction

Use a disposable environment with the versions above. Save the block as `probe.py` and run `python probe.py map.pdf atlas.pdf guide.pdf` with paths to synthetic portrait proofs. The atlas needs its sibling `page-01.png`. Without arguments the control runs alone. The probe reads local files and writes no artifacts.

```python
import ctypes
import hashlib
import io
import sys
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
import pypdfium2.raw as raw_pdf
import reportlab
from PIL import Image, ImageChops
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

def sample():
    out = io.BytesIO()
    font = Path(reportlab.__file__).parent / "fonts/Vera.ttf"
    pdfmetrics.registerFont(TTFont("Vera", str(font)))
    page = Canvas(out, pagesize=(450, 666), invariant=1,
                  trimBox=(9, 9, 441, 657), bleedBox=(0, 0, 450, 666))
    page.setFont("Vera", 12)
    page.drawString(63, 590, "Copper Vale")
    page.setLineWidth(2.5)
    page.line(63, 560, 405, 560)
    page.setStrokeAlpha(0)
    page.line(63, 520, 405, 520)
    page.setStrokeAlpha(1)
    page.circle(70, 560, 4, fill=1)
    page.save()
    return out.getvalue()

def inspect(raw, png=None, *, control=False):
    doc = PdfReader(io.BytesIO(raw))
    print(hashlib.sha256(raw).hexdigest(), len(doc.pages), list(doc.pages[0].trimbox))
    with pdfplumber.open(io.BytesIO(raw)) as source:
        p = source.pages[0]
        print(len(p.extract_words()), len(p.lines), len(p.curves), len(p.images))
        if control:
            print("Reported strokes", [line["stroke"] for line in p.lines])
    with pdfium.PdfDocument(raw) as pdf:
        page = pdf[0]
        print("Default", page.render(scale=300/72).to_pil().size)
        if control:
            for obj in page.get_objects(filter=[raw_pdf.FPDF_PAGEOBJ_PATH]):
                rgba = [ctypes.c_uint() for _ in range(4)]
                assert raw_pdf.FPDFPageObj_GetStrokeColor(obj, *rgba)
                print("Stroke alpha", rgba[3].value)
        assert page.get_size() == (450, 666)
        bitmap = pdfium.PdfBitmap.new_native(1875, 2775, raw_pdf.FPDFBitmap_BGR)
        bitmap.fill_rect((255, 255, 255, 255), 0, 0, 1875, 2775)
        raw_pdf.FPDF_RenderPageBitmap(bitmap, page, 0, 0, 1875, 2775, 0, 0)
        image = bitmap.to_pil().convert("RGB")
        print("Explicit", image.size)
        if png:
            prior = Image.open(png).convert("RGB")
            assert image.size == prior.size
            diff = ImageChops.difference(image, prior)
            print("Changed pixels", sum(pixel != (0, 0, 0) for pixel in diff.get_flattened_data()))

control_pdf = sample()
assert control_pdf == sample()
inspect(control_pdf, control=True)
for path in map(Path, sys.argv[1:]):
    inspect(path.read_bytes(), path.with_name("page-01.png") if path.name == "atlas.pdf" else None)
```

Local input SHA-256 digests for comparison, in command order, followed by the reference PNG.

```text
c74ba116d2247fd8e34ec22544286b9014b36055f6528795cca9935106313093  map.pdf
edd3e89f4c54141cb439455df18bc559c769b24061ebe425bf2214c7c01b46f7  atlas.pdf
c4409551c4834f6a2642115065d2b502ab706e89581b23f297ba8fa2db4f23af  guide.pdf
e9a4e4db331c23119c622497f64d2b60d7660164efa3b8e18f95f508b5b8c0ff  page-01.png
```
