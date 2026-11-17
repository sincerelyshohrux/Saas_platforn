"""Renders the 6 carousel slides of post 01 (1080x1350) into marketing/posts/01/.

Run from the repo root:  backend/.venv/bin/python marketing/posts/render_01.py
All numbers and names on the slides are demo data, not real customers.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "marketing" / "posts" / "01"
LOGO = ROOT / "marketing" / "brand" / "karvon-logo-1024.png"
FONT = "/System/Library/Fonts/Avenir Next.ttc"
HEAVY, BOLD, DEMI, MEDIUM, REGULAR = 8, 0, 2, 5, 7

X = 2  # draw at 2x, downscale at the end for smooth edges
W, H = 1080, 1350
BG = (5, 8, 15)
CARD = (17, 24, 39)
LINE = (38, 48, 68)
WHITE = (255, 255, 255)
MUTED = (148, 163, 184)
BLUE = (59, 130, 246)
BLUE_DARK = (29, 78, 216)
ORANGE = (245, 158, 11)
RED = (239, 68, 68)
GREEN = (34, 197, 94)
TOTAL = 6


def font(size, face=BOLD):
    return ImageFont.truetype(FONT, size * X, index=face)


def s(*values):
    return tuple(v * X for v in values)


class Slide:
    def __init__(self, number):
        self.number = number
        self.img = Image.new("RGB", s(W, H), BG)
        self._glow()
        self.d = ImageDraw.Draw(self.img)
        self._chrome()

    def _glow(self):
        glow = Image.new("RGB", s(W, H), BG)
        g = ImageDraw.Draw(glow)
        g.ellipse(s(560, -360, 1440, 520), fill=(22, 52, 120))
        g.ellipse(s(-420, 980, 380, 1720), fill=(14, 30, 70))
        self.img = glow.filter(ImageFilter.GaussianBlur(160 * X))

    def _chrome(self):
        logo = Image.open(LOGO).convert("RGBA").resize(s(56, 56), Image.LANCZOS)
        self.img.paste(logo, s(72, 64), logo)
        self.d.text(s(144, 70), "Karvon", font=font(34, DEMI), fill=WHITE)
        self.d.text(s(72, 1262), "@karvon.app", font=font(26, MEDIUM), fill=MUTED)
        dots_x = W - 72 - (TOTAL - 1) * 22 - 12
        for i in range(TOTAL):
            x = dots_x + i * 22
            color = WHITE if i + 1 == self.number else LINE
            w = 28 if i + 1 == self.number else 12
            self.d.rounded_rectangle(s(x, 1272, x + w, 1284), radius=6 * X, fill=color)
            dots_x += w - 12

    def text(self, xy, value, size, face=BOLD, fill=WHITE, spacing=10, anchor="la"):
        self.d.multiline_text(
            s(*xy), value, font=font(size, face), fill=fill, spacing=spacing * X, anchor=anchor
        )

    def rich_lines(self, x, y, lines, size, face=HEAVY, gap=14):
        """Lines of (text, color) runs, left aligned."""
        f = font(size, face)
        for runs in lines:
            cx = x * X
            for value, color in runs:
                self.d.text((cx, y * X), value, font=f, fill=color)
                cx += self.d.textlength(value, font=f)
            y += size + gap
        return y

    def card(self, box, fill=CARD, radius=28, outline=LINE):
        self.d.rounded_rectangle(s(*box), radius=radius * X, fill=fill, outline=outline, width=2 * X)

    def badge(self, cx, cy, r, color, kind):
        self.d.ellipse(s(cx - r, cy - r, cx + r, cy + r), fill=color)
        w = max(4, r // 4) * X
        if kind == "x":
            k = r * 0.38
            for a, b in (((cx - k, cy - k), (cx + k, cy + k)), ((cx - k, cy + k), (cx + k, cy - k))):
                self.d.line([s(*a), s(*b)], fill=WHITE, width=w)
        else:
            pts = [(cx - r * 0.42, cy + r * 0.02), (cx - r * 0.1, cy + r * 0.34), (cx + r * 0.45, cy - r * 0.3)]
            self.d.line([s(*p) for p in pts], fill=WHITE, width=w, joint="curve")

    def save(self):
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / f"slide-{self.number}.png"
        self.img.resize((W, H), Image.LANCZOS).save(path, optimize=True)
        return path


def slide_1():
    sl = Slide(1)
    # The old paper notebook, crossed out.
    note = Image.new("RGBA", s(520, 420), (0, 0, 0, 0))
    n = ImageDraw.Draw(note)
    n.rounded_rectangle(s(0, 0, 520, 420), radius=18 * X, fill=(244, 236, 214))
    n.rectangle(s(0, 0, 36, 420), fill=(214, 196, 160))
    hand = font(30, MEDIUM)
    rows = [("Akmal aka", "1 200 000"), ("Do'kon \"Baraka\"", "850 000"), ("Sardor", "??"), ("Nilufar opa", "2 1?0 000")]
    for i, (who, amount) in enumerate(rows):
        y = 50 + i * 86
        n.line(s(56, y + 58, 500, y + 58), fill=(196, 206, 222), width=2 * X)
        n.text(s(64, y + 10), who, font=hand, fill=(60, 64, 80))
        n.text(s(490, y + 10), amount, font=hand, fill=(60, 64, 80), anchor="ra")
    n.line(s(70, 230, 480, 190), fill=RED, width=6 * X)
    n.line(s(80, 330, 470, 300), fill=RED, width=6 * X)
    note = note.rotate(-7, resample=Image.BICUBIC, expand=True)
    sl.img.paste(note, s(470, 210), note)

    y = sl.rich_lines(
        72,
        700,
        [
            [("Nasiya daftaringiz", WHITE)],
            [("yo'qolsa, kim sizga", WHITE)],
            [("qancha ", WHITE), ("qarz", ORANGE), (" —", WHITE)],
            [("eslay olasizmi?", WHITE)],
        ],
        78,
    )
    sl.text((72, y + 30), "Surib ko'ring  »", 32, DEMI, MUTED)
    return sl.save()


def slide_2():
    sl = Slide(2)
    sl.rich_lines(72, 190, [[("Ulgurji do'konning", WHITE)], [("3 ta bosh ", WHITE), ("og'rig'i", ORANGE)]], 66)
    pains = [
        ("Qarzlar daftarda,", "hisob chalkash"),
        ("Agent qancha buyurtma", "olgani noma'lum"),
        ("Kimga nima yetkazilgani", "esdan chiqadi"),
    ]
    for i, (a, b) in enumerate(pains):
        top = 450 + i * 240
        sl.card((72, top, W - 72, top + 200))
        sl.badge(158, top + 100, 46, RED, "x")
        sl.text((240, top + 50), f"{a}\n{b}", 42, DEMI, WHITE, spacing=8)
    return sl.save()


def slide_3():
    sl = Slide(3)
    sl.rich_lines(72, 200, [[("Karvon —", BLUE)]], 110)
    sl.text((72, 360), "ulgurji do'kon uchun\nbitta dastur", 64, HEAVY, WHITE, spacing=12)
    chips = [("Nasiya va qarzlar", 72, 620), ("Buyurtmalar", 72, 760), ("Agentlar", 560, 760), ("Yetkazib berish", 72, 900)]
    for label, x, y in chips:
        width = sl.d.textlength(label, font=font(42, DEMI)) / X + 150
        sl.card((x, y, x + width, y + 110), radius=55)
        sl.badge(x + 58, y + 55, 30, GREEN, "check")
        sl.text((x + 106, y + 28), label, 42, DEMI)
    sl.text((72, 1080), "Hammasi bir joyda — telefonda ham,\nkompyuterda ham.", 36, MEDIUM, MUTED, spacing=8)
    return sl.save()


def slide_4():
    sl = Slide(4)
    sl.rich_lines(72, 170, [[("Buyurtma tushdi —", WHITE)], [("chek ", WHITE), ("Telegram'da", BLUE)]], 64)
    # Telegram-style message bubble with the receipt.
    top, left, right = 400, 120, W - 120
    sl.card((left, top, right, top + 540), fill=(24, 37, 58), radius=34, outline=(24, 37, 58))
    rows = [
        ("Chek · buyurtma #128", None, DEMI, WHITE),
        ("", None, REGULAR, WHITE),
        ("Shakar · 2 qop × 600 000", "1 200 000", MEDIUM, WHITE),
        ("Un 1-sort · 3 qop × 280 000", "840 000", MEDIUM, WHITE),
        ("Yog' · 1 quti × 360 000", "360 000", MEDIUM, WHITE),
        ("", None, REGULAR, WHITE),
        ("Jami", "2 400 000", DEMI, WHITE),
        ("To'landi", "1 000 000", MEDIUM, MUTED),
        ("Nasiyaga", "1 400 000", MEDIUM, ORANGE),
    ]
    y = top + 44
    for label, amount, face, color in rows:
        if label:
            sl.text((left + 44, y), label, 32, face, color)
            if amount:
                sl.text((right - 44, y), amount, 32, face, color, anchor="ra")
        y += 50 if label else 22
    sl.d.line(s(left + 44, y + 6, right - 44, y + 6), fill=LINE, width=2 * X)
    sl.text((left + 44, y + 26), "Umumiy qarzingiz: 3 150 000 so'm", 32, DEMI, ORANGE)
    # PDF attachment chip.
    chip_top = top + 570
    sl.card((left, chip_top, left + 420, chip_top + 100), fill=(24, 37, 58), radius=26, outline=(24, 37, 58))
    sl.d.rounded_rectangle(s(left + 24, chip_top + 20, left + 84, chip_top + 80), radius=14 * X, fill=BLUE)
    sl.text((left + 54, chip_top + 36), "PDF", 22, BOLD, WHITE, anchor="ma")
    sl.text((left + 104, chip_top + 30), "chek-128.pdf", 32, DEMI)
    sl.text((72, 1170), "Sizga ham, mijozga ham. Qarz avtomatik hisoblanadi.", 32, MEDIUM, MUTED)
    return sl.save()


def slide_5():
    sl = Slide(5)
    sl.rich_lines(72, 170, [[("Mijoz ", WHITE), ("o'zi", ORANGE), (" buyurtma", WHITE)], [("beradi", WHITE)]], 64)
    # Phone with the Mini App catalog.
    px, py, pw, ph = 260, 380, 560, 760
    sl.card((px, py, px + pw, py + ph), fill=(12, 16, 26), radius=56, outline=(60, 72, 96))
    sl.d.rounded_rectangle(s(px + 220, py + 22, px + 340, py + 40), radius=9 * X, fill=(40, 48, 64))
    sl.text((px + 40, py + 70), "Baraka Savdo · katalog", 28, DEMI)
    items = [("Shakar, 50 kg", "600 000"), ("Un 1-sort, 50 kg", "280 000"), ("Yog', 5 l × 4", "360 000"), ("Guruch, 25 kg", "410 000")]
    for i, (name, price) in enumerate(items):
        top = py + 130 + i * 128
        sl.card((px + 28, top, px + pw - 28, top + 110), fill=CARD, radius=22)
        sl.d.rounded_rectangle(s(px + 48, top + 18, px + 122, top + 92), radius=16 * X, fill=(30, 41, 59))
        sl.text((px + 85, top + 32), name[0], 34, HEAVY, BLUE, anchor="ma")
        sl.text((px + 142, top + 22), name, 26, DEMI)
        sl.text((px + 142, top + 60), f"{price} so'm", 24, MEDIUM, MUTED)
        sl.d.ellipse(s(px + pw - 96, top + 33, px + pw - 52, top + 77), fill=BLUE)
        sl.text((px + pw - 74, top + 32), "+", 34, BOLD, WHITE, anchor="ma")
    btn = py + ph - 120
    sl.d.rounded_rectangle(s(px + 28, btn, px + pw - 28, btn + 84), radius=22 * X, fill=BLUE)
    sl.text((px + pw / 2, btn + 22), "Buyurtma berish · 3 ta", 30, DEMI, WHITE, anchor="ma")
    sl.text((72, 1180), "Telegram ichida. Siz faqat yetkazasiz — lokatsiya bilan.", 32, MEDIUM, MUTED)
    return sl.save()


def slide_6():
    sl = Slide(6)
    logo = Image.open(LOGO).convert("RGBA").resize(s(200, 200), Image.LANCZOS)
    sl.img.paste(logo, s((W - 200) // 2, 220), logo)
    sl.text((W / 2, 490), "Qanday ishlashini", 72, HEAVY, WHITE, anchor="ma")
    sl.text((W / 2, 580), "bilmoqchimisiz?", 72, HEAVY, WHITE, anchor="ma")
    sl.text((W / 2, 700), "Batafsil tushuntirib beramiz", 38, MEDIUM, MUTED, anchor="ma")
    sl.d.rounded_rectangle(s(200, 800, W - 200, 920), radius=60 * X, fill=BLUE)
    sl.text((W / 2, 832), "Direct'ga yozing", 50, HEAVY, WHITE, anchor="ma")
    sl.text((W / 2, 985), "yoki izohga", 38, MEDIUM, MUTED, anchor="ma")
    sl.text((W / 2, 1035), "MA'LUMOT", 64, HEAVY, ORANGE, anchor="ma")
    sl.text((W / 2, 1115), "deb yozing", 38, MEDIUM, MUTED, anchor="ma")
    return sl.save()


if __name__ == "__main__":
    for make in (slide_1, slide_2, slide_3, slide_4, slide_5, slide_6):
        print(make())
