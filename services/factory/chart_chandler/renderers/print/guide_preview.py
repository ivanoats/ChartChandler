"""Build review images from the final PDF. Preserve original resolution at the seam."""
from pathlib import Path

from PIL import Image, ImageDraw
from pypdf import PdfReader

from ...pdf_support import raster


def previews(folder: Path):
    path = folder / "proof/print/guide.pdf"
    source = PdfReader(path)
    raw = path.read_bytes()

    def spread(indices, dpi):
        def pixels(pt):
            return round(pt * dpi / 72)

        margin = 18
        width = sum(float(source.pages[i].trimbox.width) for i in indices) + 2 * margin
        width += margin if len(indices) == 3 else 0
        height = float(source.pages[0].trimbox.height) + 2 * margin
        sheet = Image.new("RGB", (pixels(width), pixels(height)), (217, 221, 212))
        x = margin
        for pos, index in enumerate(indices):
            if pos == 1 and len(indices) == 3:
                x += margin
            page = source.pages[index]
            trim = page.trimbox
            h = float(page.mediabox.height)
            clip = (float(trim.left), h-float(trim.top), float(trim.right), h-float(trim.bottom))
            image = raster(raw, index, dpi, clip=clip)
            left, top = pixels(x), pixels(margin)
            sheet.paste(image, (left, top))
            ImageDraw.Draw(sheet).rectangle((left, top, left+image.width-1, top+image.height-1),
                                            outline=(166, 171, 158))
            x += float(trim.width)
        return sheet

    for indices, name in [([0, 3, 4], "preview"), ([3, 4], "spread"), ([5, 6], "profile"), ([1, 2], "notes")]:
        dpi = 78 if len(indices) == 3 else 110
        spread(indices, dpi).save(folder / (name + ".jpg"), quality=94, dpi=(dpi, dpi))
    spread([3, 4], 88).convert("L").save(folder / "gray.jpg", quality=92, dpi=(88, 88))

    frames = []
    for index in (3, 4):
        image, = source.pages[index].images
        frames.append(image.image)
    if any(im.mode != "RGB" or im.size != (1440, 2040) for im in frames):
        raise ValueError("Expected two matching RGB sheets")
    joined = Image.new("RGB", (2880, 2040))
    for i, image in enumerate(frames):
        joined.paste(image, (i*1440, 0))
    joined.save(folder / "joined.png", dpi=(300, 300))
