"""Stamps a visible 'viewed by' mark on shared files, on the server, every time they are opened."""
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas


def _stamp_pdf(path, text):
    safe = text.encode("latin-1", "replace").decode("latin-1")
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise ValueError("encrypted PDF")
    writer = PdfWriter()
    for page in reader.pages:
        w, h = float(page.mediabox.width), float(page.mediabox.height)
        buf = BytesIO()
        c = canvas.Canvas(buf, pagesize=(w, h))
        c.setFillColorRGB(0.45, 0.45, 0.45)
        c.setFillAlpha(0.30)
        c.setFont("Helvetica-Bold", max(12, w / 38))
        c.translate(w / 2, h / 2)
        c.rotate(35)
        for i in range(-3, 4):
            c.drawCentredString(0, i * h * 0.15, safe)
        c.save()
        buf.seek(0)
        page.merge_page(PdfReader(buf).pages[0])
        writer.add_page(page)
    out = BytesIO()
    writer.write(out)
    out.seek(0)
    return out


def _stamp_image(path, text, mime):
    img = Image.open(path)
    img.load()
    base = img.convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    size = max(16, base.width // 28)
    font = ImageFont.load_default(size=size)
    step = max(size * 3, base.height // 6)
    for y in range(size, base.height, step):
        draw.text((size, y), text, font=font, fill=(255, 255, 255, 120),
                  stroke_width=1, stroke_fill=(0, 0, 0, 120))
    merged = Image.alpha_composite(base, layer)
    out = BytesIO()
    if mime == "image/png":
        merged.save(out, "PNG")
    else:
        merged.convert("RGB").save(out, "JPEG", quality=88)
    out.seek(0)
    return out


def stamp(path, mime, text):
    return _stamp_pdf(path, text) if mime == "application/pdf" else _stamp_image(path, text, mime)