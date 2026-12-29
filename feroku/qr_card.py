import io
import math

import qrcode
from PIL import Image, ImageDraw, ImageFont


def render_qr(value: str) -> bytes:
    qr = qrcode.QRCode(border=4)
    qr.add_data(value)
    qr.make(fit=True)
    qr.box_size = max(1, 600 // (qr.modules_count + 8))
    code = qr.make_image(fill_color="#111322", back_color="#f1f2ff").convert("RGB")
    width = max(720, code.width + 120)
    card = Image.new("RGB", (width, width + 132), "#11121b")
    draw = ImageDraw.Draw(card)
    accent = "#bdc2ff"
    draw.rounded_rectangle((14, 14, width - 15, width + 117), 46, "#20202b", "#43455e", 2)
    draw.text((54, 38), "Feroku", "#f0efff", font=ImageFont.load_default(size=48))
    draw.text((56, 103), "TELEGRAM   /   SIGN IN", accent, font=ImageFont.load_default(size=18))
    for cx, cy, r, teeth, color in (
        (width - 99, 76, 35, 12, accent),
        (width - 154, 98, 19, 7, "#8d94e0"),
    ):
        points = []
        for i in range(teeth):
            for phase, scale in ((0, 0.79), (0.12, 1), (0.47, 1), (0.59, 0.79)):
                a = math.tau * (i + phase) / teeth
                points.append((cx + r * scale * math.cos(a), cy + r * scale * math.sin(a)))
        draw.polygon(points, fill=color)
        draw.circle((cx, cy), r * 0.37, "#20202b")
    draw.line((55, 144, width - 55, 144), "#484963", 2)
    draw.line((55, 144, 136, 144), accent, 4)
    draw.rounded_rectangle((48, 174, width - 48, width + 78), 30, "#f1f2ff")
    pad = (width - code.width) // 2
    card.paste(code, (pad, pad + 126))
    buffer = io.BytesIO()
    card.save(buffer, format="PNG")
    return buffer.getvalue()
