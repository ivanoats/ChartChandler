"""Exercise the PDF compositor without a native GIS install or system typefaces."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image
from pypdf import PdfReader
import reportlab

from chart_chandler.renderers.print.vector import Font, Sheets


class VectorSheetsTests(TestCase):
    def test_portable_repeatable_book(self):
        face = Font(Path(reportlab.__file__).parent / "fonts/Vera.ttf")

        def render(folder):
            folder.mkdir()
            image = folder / "plate.png"
            Image.new("RGB", (20, 20), (25, 155, 94)).save(image)
            doc = Sheets(folder / "proof.pdf", "Proof", face)
            for heading in ("West", "East"):
                doc.start(heading)
                doc.text(64, 48, heading, face, 12, (0, 0, 0))
                doc.image(image, 64, 75, 120, 120)
            doc.save()
            return {p.name: p.read_bytes() for p in folder.iterdir() if p != image}

        with TemporaryDirectory() as tmp:
            first = Path(tmp) / "first"
            self.assertEqual(render(first), render(Path(tmp) / "second"))
            doc = PdfReader(first / "proof.pdf")
            self.assertEqual(len(doc.pages), 2)
            self.assertEqual([(entry.title, doc.get_destination_page_number(entry))
                              for entry in doc.outline], [("West", 0), ("East", 1)])
            for i, page in enumerate(doc.pages, 1):
                self.assertEqual(tuple(page.trimbox), (9, 9, 441, 657))
                self.assertEqual(tuple(page.bleedbox), (0, 0, 450, 666))
                self.assertEqual(page.extract_text().strip(), doc.outline[i-1].title)
                fonts = page["/Resources"]["/Font"]
                self.assertTrue(fonts)
                for ref in fonts.values():
                    self.assertTrue(ref["/FontDescriptor"]["/FontFile2"].get_data())
                with Image.open(first / f"page-{i:02}.png") as png:
                    self.assertEqual(png.size, (1875, 2775))
                    self.assertEqual(png.mode, "RGB")
                    self.assertEqual(png.getpixel((500, 500)), (25, 155, 94))
                    for dpi in png.info["dpi"]:
                        self.assertAlmostEqual(dpi, 300, delta=.1)
