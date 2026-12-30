import io
import math

import qrcode
from PIL import Image, ImageDraw, ImageFont


def render_qr(value: str) -> bytes:
    qr = qrcode.QRCode(border=4)
    qr.add_data(value)
    qr.make(fit=True)
    qr.box_size = max(1, 600 // (qr.modules_count + 8))
    paper = "#d2dbf8"
    ink = "#14285e"
    code = qr.make_image(fill_color=ink, back_color=paper).convert("RGB")
    markers = ImageDraw.Draw(code)
    unit = qr.box_size
    edge = qr.modules_count - 7
    for col, row in ((0, 0), (edge, 0), (0, edge)):
        x = (col + qr.border) * unit
        y = (row + qr.border) * unit
        markers.rectangle((x, y, x + 7 * unit - 1, y + 7 * unit - 1), paper)
        for inset, color in enumerate(("#314079", paper, ink)):
            offset = inset * unit
            end = 7 * unit - offset - 1
            markers.rounded_rectangle(
                (x + offset, y + offset, x + end, y + end),
                radius=unit * (1.2 - inset * 0.4),
                fill=color,
            )
    width = max(720, code.width + 120)
    card = Image.new("RGB", (width, width + 132), "#080f22")
    draw = ImageDraw.Draw(card)
    accent = "#a5b6e1"
    draw.rounded_rectangle((14, 14, width - 15, width + 117), 46, "#101b37", "#314572", 2)
    draw.text((54, 38), "Feroku", "#e5edff", font=ImageFont.load_default(size=48))
    draw.text((56, 103), "TELEGRAM   /   SIGN IN", accent, font=ImageFont.load_default(size=18))
    for cx, cy, r, teeth, color in (
        (width - 99, 76, 35, 12, "#7d8ecc"),
        (width - 154, 98, 19, 7, "#d2dbf8"),
    ):
        points = []
        for i in range(teeth):
            for phase, scale in ((0, 0.79), (0.12, 1), (0.47, 1), (0.59, 0.79)):
                a = math.tau * (i + phase) / teeth
                points.append((cx + r * scale * math.cos(a), cy + r * scale * math.sin(a)))
        draw.polygon(points, fill=color)
        draw.circle((cx, cy), r * 0.37, "#101b37")
    draw.line((55, 144, width - 55, 144), "#314572", 2)
    draw.line((55, 144, 136, 144), accent, 4)
    draw.rounded_rectangle((48, 174, width - 48, width + 78), 30, paper)
    pad = (width - code.width) // 2
    card.paste(code, (pad, pad + 126))
    buffer = io.BytesIO()
    card.save(buffer, format="PNG")
    return buffer.getvalue()
