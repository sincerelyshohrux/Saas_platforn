"""Renders post 02, a 33-second animated video (1080x1350, 30 fps), into marketing/posts/02/.

Format: a hook, 5 "checks" a wholesale shop owner runs on his own shop, and a call to action.
Every check has a short animated mock of the Karvon screen that answers it.

Needs ffmpeg: either on PATH, in $FFMPEG, or from the imageio-ffmpeg package.
Run from the repo root:  <python with pillow + imageio-ffmpeg> marketing/posts/render_02.py
All names and numbers in the video are demo data, not real customers.
"""

import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "marketing" / "posts" / "02"
LOGO = ROOT / "marketing" / "brand" / "karvon-logo-1024.png"
FONT = "/System/Library/Fonts/Avenir Next.ttc"
MONO = "/System/Library/Fonts/Menlo.ttc"
HEAVY, BOLD, DEMI, MEDIUM, REGULAR = 8, 0, 2, 5, 7

SS = 2  # supersampling for every pre-rendered layer
W, H = 1080, 1350
FPS = 30
BG = (5, 8, 15)
CARD = (17, 24, 39)
FIELD = (10, 15, 27)
LINE = (38, 48, 68)
DIM = (71, 85, 105)
WHITE = (255, 255, 255)
MUTED = (148, 163, 184)
BLUE = (59, 130, 246)
BLUE_DARK = (29, 78, 216)
ORANGE = (245, 158, 11)
RED = (239, 68, 68)
GREEN = (34, 197, 94)
CHECKS = 5
PAD = 72


# ---------- drawing helpers ----------

def font(size, face=BOLD, mono=False):
    if mono:
        return ImageFont.truetype(MONO, size * SS, index=1)
    return ImageFont.truetype(FONT, size * SS, index=face)


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def ease(p):
    return 1 - (1 - p) ** 3


def money(n):
    return f"{int(n):,}".replace(",", " ")


_measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))


def wrap(text, f, max_w):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            test = f"{line} {word}".strip()
            if line and _measure.textlength(test, font=f) > max_w * SS:
                lines.append(line)
                line = word
            else:
                line = test
        lines.append(line)
    return lines


def text_layer(text, size, face=BOLD, color=WHITE, max_w=W - 2 * PAD, leading=1.18,
               align="left", mono=False, tracking=0):
    """Text rendered at 2x and scaled down. Returns an RGBA image cropped to the text box."""
    f = font(size, face, mono)
    lines = wrap(text, f, max_w)
    step = int(size * leading * SS)
    widths = [_measure.textlength(l, font=f) + tracking * SS * max(0, len(l) - 1) for l in lines]
    w = int(max(widths)) + 4 * SS
    h = step * (len(lines) - 1) + int(size * 1.35 * SS)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, (line, lw) in enumerate(zip(lines, widths)):
        x = {"left": 0, "center": (w - lw) / 2, "right": w - lw}[align]
        y = i * step
        if tracking:
            for ch in line:
                d.text((x, y), ch, font=f, fill=color)
                x += d.textlength(ch, font=f) + tracking * SS
        else:
            d.text((x, y), line, font=f, fill=color)
    return im.resize((max(1, w // SS), max(1, h // SS)), Image.LANCZOS)


def runs_layer(runs, size, face=HEAVY):
    """One line made of (text, color) runs."""
    f = font(size, face)
    w = int(sum(_measure.textlength(t, font=f) for t, _ in runs)) + 4 * SS
    h = int(size * 1.35 * SS)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 0
    for t, c in runs:
        d.text((x, 0), t, font=f, fill=c)
        x += d.textlength(t, font=f)
    return im.resize((w // SS, h // SS), Image.LANCZOS)


def shape(w, h, fn):
    """Vector drawing at 2x, scaled down. fn(draw, k) where k scales 1x coordinates."""
    im = Image.new("RGBA", (int(w) * SS, int(h) * SS), (0, 0, 0, 0))
    fn(ImageDraw.Draw(im), lambda *v: tuple(int(round(x * SS)) for x in v))
    return im.resize((int(w), int(h)), Image.LANCZOS)


def card(w, h, fill=CARD, outline=LINE, r=28, width=2):
    return shape(w, h, lambda d, k: d.rounded_rectangle(
        k(1, 1, w - 1, h - 1), radius=r * SS, fill=fill, outline=outline, width=width * SS))


def pill(text, size, fg, bg, outline=None, pad_x=24, pad_y=12, face=DEMI):
    t = text_layer(text, size, face, fg)
    w, h = t.width + 2 * pad_x, int(size * 1.35) + 2 * pad_y - int(size * 0.3)
    im = card(w, h, fill=bg, outline=outline or bg, r=h // 2)
    im.alpha_composite(t, (pad_x, pad_y - int(size * 0.12)))
    return im


def put(frame, img, x, y, o=1.0):
    if o <= 0.01:
        return
    if o < 0.99:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(lambda a: int(a * o)))
    x, y = int(round(x)), int(round(y))
    if x < 0 or y < 0:
        img = img.crop((max(0, -x), max(0, -y), img.width, img.height))
        x, y = max(0, x), max(0, y)
    frame.alpha_composite(img, (x, y))


# ---------- background ----------

def make_base():
    glow = Image.new("RGB", (W, H), BG)
    g = ImageDraw.Draw(glow)
    g.ellipse((560, -360, 1440, 520), fill=(22, 52, 120))
    g.ellipse((-420, 980, 380, 1720), fill=(14, 30, 70))
    base = glow.filter(ImageFilter.GaussianBlur(160)).convert("RGBA")
    # faint dot grid
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 36):
        for y in range(0, H, 36):
            gd.point((x, y), fill=(255, 255, 255, 18))
    base.alpha_composite(grid)
    logo = Image.open(LOGO).convert("RGBA").resize((48, 48), Image.LANCZOS)
    base.alpha_composite(logo, (PAD, 84))
    base.alpha_composite(text_layer("Karvon", 30, DEMI), (PAD + 62, 88))
    base.alpha_composite(text_layer("@karvon.app", 26, MEDIUM, MUTED), (PAD, 1262))
    return base


SEG_GAP = 10
SEG_W = (W - 2 * PAD - SEG_GAP * (CHECKS - 1)) / CHECKS


def progress(d, done, partial):
    for i in range(CHECKS):
        x0 = PAD + i * (SEG_W + SEG_GAP)
        d.rounded_rectangle((x0, 48, x0 + SEG_W, 54), radius=3, fill=(255, 255, 255, 50))
        fill = 1.0 if i < done else (partial if i == done else 0.0)
        if fill > 0:
            d.rounded_rectangle((x0, 48, x0 + max(6, SEG_W * fill), 54), radius=3, fill=WHITE)


# ---------- scenes ----------

class Scene:
    dur = 5.0
    fade_out = True

    def frame_setup(self, t, ov):
        # ImageDraw does not blend onto RGBA images, so shapes go on an overlay composited last.
        self.ov = ImageDraw.Draw(ov)
        self.k = clamp((self.dur - t) / 0.3) if self.fade_out else 1.0

    def anim(self, frame, img, x, y, t, start, d=0.45, rise=30, o=1.0):
        e = ease(clamp((t - start) / d))
        put(frame, img, x, y + (1 - e) * rise, e * self.k * o)
        return e


class Hook(Scene):
    dur = 3.6

    def __init__(self):
        self.label = text_layer("ULGURJI DO'KON EGASI UCHUN", 28, mono=True, color=ORANGE, tracking=4)
        self.l1 = text_layer("Do'koningiz", 104, HEAVY)
        self.l2 = text_layer("nazoratdami?", 104, HEAVY, ORANGE)
        self.sub = text_layer("5 ta tekshiruv. Nechtasiga «ha» deysiz?", 42, MEDIUM, MUTED)
        self.more = text_layer("OXIRIGACHA KO'RING", 26, mono=True, color=MUTED, tracking=6)
        self.boxes = []
        for i in range(CHECKS):
            def draw(d, k):
                d.rounded_rectangle(k(2, 2, 138, 138), radius=30 * SS, fill=CARD, outline=LINE, width=3 * SS)
            b = shape(140, 140, draw)
            n = text_layer(str(i + 1), 52, mono=True, color=MUTED)
            b.alpha_composite(n, ((140 - n.width) // 2, (140 - n.height) // 2 + 4))
            self.boxes.append(b)

    def draw(self, frame, t):
        progress(self.ov, 0, 0)
        self.anim(frame, self.label, PAD, 330, t, 0.0)
        self.anim(frame, self.l1, PAD, 390, t, 0.1, rise=40)
        self.anim(frame, self.l2, PAD, 512, t, 0.25, rise=40)
        self.anim(frame, self.sub, PAD, 680, t, 0.5)
        gap = (W - 2 * PAD - 5 * 140) / 4
        for i, b in enumerate(self.boxes):
            self.anim(frame, b, PAD + i * (140 + gap), 880, t, 0.9 + i * 0.12, d=0.35, rise=40)
        self.anim(frame, self.more, (W - self.more.width) / 2, 1090, t, 1.8)


class Check(Scene):
    """Header shared by the five checks: number badge, mono label, headline, subline."""
    VIS = 730  # top of the animated mock

    def __init__(self, n, title, sub):
        self.n = n

        def badge(d, k):
            d.rounded_rectangle(k(2, 2, 118, 118), radius=28 * SS, fill=BLUE_DARK)
            d.rounded_rectangle(k(2, 2, 118, 108), radius=28 * SS, fill=BLUE)
        self.badge = shape(120, 120, badge)
        num = text_layer(str(n), 60, HEAVY)
        self.badge.alpha_composite(num, ((120 - num.width) // 2, (110 - num.height) // 2 + 6))
        self.label = text_layer(f"TEKSHIRUV {n}/{CHECKS}", 30, mono=True, color=MUTED, tracking=6)
        self.title = text_layer(title, 74, HEAVY, leading=1.08)
        self.sub = text_layer(sub, 38, MEDIUM, MUTED, leading=1.25)
        self.sub_y = 370 + self.title.height + 20

    def draw(self, frame, t):
        progress(self.ov, self.n - 1, clamp(t / self.dur))
        self.anim(frame, self.badge, PAD, 190, t, 0.0, d=0.35)
        self.anim(frame, self.label, PAD + 150, 232, t, 0.1)
        self.anim(frame, self.title, PAD, 370, t, 0.2, rise=36)
        self.anim(frame, self.sub, PAD, self.sub_y, t, 0.4)
        self.visual(frame, t)


class Debts(Check):
    def __init__(self):
        super().__init__(1, "Qarzlarni 10 soniyada topa olasizmi?",
                         "Daftar varaqlamasdan: kim, qancha, qachondan beri.")
        V = self.VIS
        self.card = card(W - 2 * PAD, 330)

        def field(d, k):
            d.rounded_rectangle(k(1, 1, 871, 79), radius=20 * SS, fill=FIELD, outline=LINE, width=2 * SS)
            d.ellipse(k(26, 20, 56, 50), outline=MUTED, width=4 * SS)
            d.line(k(52, 46, 64, 58), fill=MUTED, width=5 * SS)
        self.field = shape(872, 80, field)
        self.typed = [text_layer("Aziz"[:i], 36, MEDIUM) for i in range(5)]
        self.hint = text_layer("Mijoz ismi...", 36, MEDIUM, DIM)

        def avatar(d, k):
            d.ellipse(k(0, 0, 88, 88), fill=BLUE)
        self.avatar = shape(88, 88, avatar)
        a = text_layer("A", 40, HEAVY)
        self.avatar.alpha_composite(a, ((88 - a.width) // 2, (88 - a.height) // 2 + 4))
        self.name = text_layer("Aziz aka", 38, DEMI)
        self.meta = text_layer("Chilonzor · 3 ta buyurtma", 28, MEDIUM, MUTED)
        self.amount = text_layer("4 250 000 so'm", 40, HEAVY, ORANGE)
        self.since = text_layer("12 kundan beri", 28, MEDIUM, MUTED)
        self.old = pill("Daftarda: ~15 daqiqa", 30, MUTED, CARD, LINE)
        self.new = pill("Karvon'da: 2 soniya", 30, WHITE, (21, 128, 61))
        self.V = V

    def visual(self, frame, t):
        V = self.V
        self.anim(frame, self.card, PAD, V, t, 0.7)
        self.anim(frame, self.field, PAD + 32, V + 32, t, 0.8)
        chars = int(clamp((t - 1.2) / 0.6) * 4)
        cursor_on = int(t * 2.5) % 2 == 0 and t < 2.0
        if chars == 0:
            self.anim(frame, self.hint, PAD + 120, V + 51, t, 0.8)
        else:
            put(frame, self.typed[chars], PAD + 120, V + 51, self.k)
        if cursor_on and t > 0.9:
            x = PAD + 122 + self.typed[chars].width if chars else PAD + 120
            self.ov.rectangle((x, V + 54, x + 3, V + 96), fill=BLUE)
        R = V + 150
        self.anim(frame, self.avatar, PAD + 32, R, t, 2.0)
        self.anim(frame, self.name, PAD + 140, R, t, 2.05)
        self.anim(frame, self.meta, PAD + 140, R + 52, t, 2.1)
        right = W - PAD - 32
        self.anim(frame, self.amount, right - self.amount.width, R - 2, t, 2.2)
        self.anim(frame, self.since, right - self.since.width, R + 52, t, 2.25)
        C = V + 365
        self.anim(frame, self.old, PAD, C, t, 2.8)
        s = ease(clamp((t - 3.2) / 0.4))
        if s > 0 and self.k > 0.05:
            self.ov.line(
                (PAD + 16, C + 28, PAD + 16 + (self.old.width - 32) * s, C + 28), fill=RED, width=5)
        self.anim(frame, self.new, PAD + self.old.width + 24, C, t, 3.5)


class Receipt(Check):
    def __init__(self):
        super().__init__(2, "Mijoz qarzini o'zi bilib turadimi?",
                         "Har buyurtmadan keyin Telegram'da chek boradi.")
        BW = 820
        self.BW = BW
        self.bubble = card(BW, 476, fill=(28, 39, 58), outline=(28, 39, 58), r=30)
        inner = BW - 64
        self.rows = [
            (text_layer("Karvon bot", 28, DEMI, BLUE), None),
            (text_layer("Buyurtma #1048 qabul qilindi", 34, DEMI), None),
            (text_layer("Un 1-nav × 5 qop", 30, REGULAR, MUTED), text_layer("1 250 000", 30, MEDIUM)),
            (text_layer("Shakar × 10 kg", 30, REGULAR, MUTED), text_layer("145 000", 30, MEDIUM)),
            (text_layer("Jami", 32, DEMI), text_layer("1 395 000 so'm", 32, DEMI)),
        ]
        self.row_y = [24, 62, 120, 162, 222]
        self.debt_box = card(inner, 92, fill=(66, 44, 10), outline=ORANGE, r=18)
        self.debt_l = text_layer("Umumiy qarzingiz", 30, DEMI, (253, 230, 180))
        self.debt_r = text_layer("4 250 000 so'm", 36, HEAVY, ORANGE)

        def pdf(d, k):
            d.rounded_rectangle(k(0, 0, 320, 64), radius=16 * SS, fill=(19, 28, 44))
            d.rounded_rectangle(k(10, 10, 54, 54), radius=10 * SS, fill=RED)
        self.pdf = shape(320, 64, pdf)
        p = text_layer("PDF", 15, HEAVY)
        self.pdf.alpha_composite(p, (32 - p.width // 2, 24))
        self.pdf.alpha_composite(text_layer("chek-1048.pdf", 26, MEDIUM), (70, 14))
        self.time = text_layer("18:42", 24, MEDIUM, MUTED)
        self.divider = shape(inner, 4, lambda d, k: d.line(k(0, 2, inner, 2), fill=LINE, width=2 * SS))

    def visual(self, frame, t):
        V = self.VIS
        x0 = PAD
        e = ease(clamp((t - 0.7) / 0.45))
        put(frame, self.bubble, x0 - (1 - e) * 60, V, e * self.k)
        inner_r = x0 + self.BW - 32
        for i, ((left, right), dy) in enumerate(zip(self.rows, self.row_y)):
            st = 1.0 + i * 0.18
            self.anim(frame, left, x0 + 32, V + dy, t, st, rise=14)
            if right is not None:
                self.anim(frame, right, inner_r - right.width, V + dy, t, st, rise=14)
            if i == 3:
                self.anim(frame, self.divider, x0 + 32, V + 208, t, st + 0.1, rise=0)
        D = V + 282
        e = self.anim(frame, self.debt_box, x0 + 32, D, t, 2.2, rise=14)
        pulse = 0.5 + 0.5 * abs(((t - 2.6) * 1.2) % 2 - 1) if t > 2.6 else 1
        self.anim(frame, self.debt_l, x0 + 56, D + 26, t, 2.3, rise=14)
        self.anim(frame, self.debt_r, inner_r - 24 - self.debt_r.width, D + 22, t, 2.3, rise=14,
                  o=0.6 + 0.4 * pulse)
        self.anim(frame, self.pdf, x0 + 32, V + 392, t, 3.0)
        self.anim(frame, self.time, x0 + self.BW - self.time.width - 24, V + 430, t, 2.4, rise=0)


class Agents(Check):
    AGENTS = [("Jasur", 8_450_000), ("Bekzod", 5_120_000), ("Sardor", 2_300_000)]

    def __init__(self):
        super().__init__(3, "Agent qancha sotganini hozir bilasizmi?",
                         "Kechqurun hisobotni kutmasdan.")
        self.card = card(W - 2 * PAD, 470)
        self.head = text_layer("Bugungi savdo", 34, DEMI)
        label = text_layer("hozir yangilandi", 24, DEMI, GREEN)
        self.live = card(label.width + 70, 46, fill=(12, 40, 25), outline=(12, 40, 25), r=23)
        self.live.alpha_composite(shape(14, 14, lambda d, k: d.ellipse(k(0, 0, 14, 14), fill=GREEN)), (20, 16))
        self.live.alpha_composite(label, (46, 7))
        self.names = [text_layer(n, 34, DEMI) for n, _ in self.AGENTS]
        self.cache = {}

    def num(self, v, top):
        key = (v, top)
        if key not in self.cache:
            self.cache[key] = text_layer(f"{money(v)} so'm", 32, HEAVY if top else DEMI,
                                         ORANGE if top else WHITE)
        return self.cache[key]

    def visual(self, frame, t):
        V = self.VIS
        self.anim(frame, self.card, PAD, V, t, 0.7)
        self.anim(frame, self.head, PAD + 32, V + 30, t, 0.8)
        self.anim(frame, self.live, W - PAD - 32 - self.live.width, V + 32, t, 0.9)
        track_w = W - 2 * PAD - 64
        best = self.AGENTS[0][1]
        d = self.ov
        for i, (name, value) in enumerate(self.AGENTS):
            R = V + 120 + i * 112
            st = 1.1 + i * 0.25
            self.anim(frame, self.names[i], PAD + 32, R, t, st)
            g = ease(clamp((t - st - 0.2) / 1.4))
            label = self.num(round(value * g / 10_000) * 10_000, i == 0)
            put(frame, label, W - PAD - 32 - label.width, R, clamp((t - st) / 0.3) * self.k)
            o = clamp((t - st) / 0.3) * self.k
            if o > 0.02:
                a = int(255 * o)
                y = R + 56
                d.rounded_rectangle((PAD + 32, y, PAD + 32 + track_w, y + 16), radius=8, fill=LINE + (a,))
                fw = track_w * value / best * g
                if fw > 16:
                    color = ORANGE if i == 0 else BLUE
                    d.rounded_rectangle((PAD + 32, y, PAD + 32 + fw, y + 16), radius=8, fill=color + (a,))


class Delivery(Check):
    STEPS = [("Qabul qilindi", "14:05"), ("Yo'lda · haydovchi Akmal", "15:10"),
             ("Yetkazildi", "15:42"), ("Pul olindi · 1 395 000 so'm", "15:43")]
    ON = [1.0, 1.8, 2.6, 3.4]

    def __init__(self):
        super().__init__(4, "Yetkazishni ko'rib turasizmi?",
                         "Haydovchiga qo'ng'iroq qilib so'ramasdan.")
        self.card = card(W - 2 * PAD, 470)
        self.head = text_layer("Buyurtma #1048 · Aziz aka", 30, DEMI, MUTED)
        self.dim = [text_layer(s, 34, DEMI, DIM) for s, _ in self.STEPS]
        self.lit = [text_layer(s, 34, DEMI, WHITE) for s, _ in self.STEPS]
        self.times = [text_layer(tm, 28, MEDIUM, MUTED) for _, tm in self.STEPS]

        def empty(d, k):
            d.ellipse(k(2, 2, 46, 46), outline=DIM, width=4 * SS)

        def done(d, k):
            d.ellipse(k(0, 0, 48, 48), fill=GREEN)
            d.line(k(13, 25, 21, 33) + k(21, 33, 36, 16), fill=WHITE, width=5 * SS, joint="curve")
        self.c_empty, self.c_done = shape(48, 48, empty), shape(48, 48, done)

    def visual(self, frame, t):
        V = self.VIS
        self.anim(frame, self.card, PAD, V, t, 0.7)
        self.anim(frame, self.head, PAD + 32, V + 30, t, 0.75)
        base_o = clamp((t - 0.8) / 0.4) * self.k
        cx = PAD + 32 + 24
        top = V + 110
        step = 96
        d = self.ov
        for i in range(len(self.STEPS) - 1):
            y0, y1 = top + i * step + 52, top + (i + 1) * step - 4
            d.line((cx, y0, cx, y1), fill=DIM + (int(255 * base_o),), width=4)
            g = clamp((t - self.ON[i]) / (self.ON[i + 1] - self.ON[i]))
            if g > 0:
                d.line((cx, y0, cx, y0 + (y1 - y0) * g), fill=GREEN + (int(255 * self.k),), width=4)
        for i in range(len(self.STEPS)):
            y = top + i * step
            on = clamp((t - self.ON[i]) / 0.25)
            put(frame, self.c_empty, PAD + 32, y, base_o * (1 - on))
            put(frame, self.dim[i], PAD + 112, y + 2, base_o * (1 - on))
            if on > 0:
                put(frame, self.c_done, PAD + 32, y, on * self.k)
                put(frame, self.lit[i], PAD + 112, y + 2, on * self.k)
                put(frame, self.times[i], W - PAD - 32 - self.times[i].width, y + 8, on * self.k)
            last = i == len(self.STEPS) - 1 or t < self.ON[i + 1]
            if on >= 1 and last:
                r = 24 + 14 * ((t - self.ON[i]) % 1.0)
                a = int(160 * (1 - (t - self.ON[i]) % 1.0) * self.k)
                d.ellipse((cx - r, y + 24 - r, cx + r, y + 24 + r), outline=GREEN + (a,), width=3)


class Stock(Check):
    SALES = [("Aziz aka", 5, 1.7), ("Bahrom", 12, 2.3), ("Dilshod", 8, 2.9)]

    def __init__(self):
        super().__init__(5, "Ombordagi qoldiq o'zi kamayadimi?",
                         "Har sotuvdan keyin qayta sanamasdan.")
        self.card = card(W - 2 * PAD, 190)

        def thumb(d, k):
            d.rounded_rectangle(k(0, 0, 120, 120), radius=24 * SS, fill=(30, 41, 59))
        self.thumb = shape(120, 120, thumb)
        u = text_layer("Un", 40, HEAVY, MUTED)
        self.thumb.alpha_composite(u, ((120 - u.width) // 2, (120 - u.height) // 2 + 4))
        self.name = text_layer("Un 1-nav, 50 kg", 36, DEMI)
        self.cap = text_layer("Ombordagi qoldiq", 28, MEDIUM, MUTED)
        self.unit = text_layer("qop", 28, MEDIUM, MUTED)
        self.counts = {}
        self.rows = []
        for who, q, _ in self.SALES:
            r = card(W - 2 * PAD, 62, fill=(12, 18, 32), r=18)
            r.alpha_composite(text_layer(f"Sotuv · {who}", 28, MEDIUM, MUTED), (28, 13))
            m = text_layer(f"−{q} qop", 30, DEMI, RED)
            r.alpha_composite(m, (r.width - 28 - m.width, 12))
            self.rows.append(r)
        self.ok = pill("Minusga tushmaydi · qoldiq o'zi yangilanadi", 28, WHITE, (21, 128, 61))

    def count(self, v):
        if v not in self.counts:
            self.counts[v] = text_layer(str(v), 72, HEAVY)
        return self.counts[v]

    def visual(self, frame, t):
        V = self.VIS
        self.anim(frame, self.card, PAD, V, t, 0.7)
        self.anim(frame, self.thumb, PAD + 35, V + 35, t, 0.8)
        self.anim(frame, self.name, PAD + 180, V + 48, t, 0.85)
        self.anim(frame, self.cap, PAD + 180, V + 100, t, 0.9)
        value = 120
        for _, q, at in self.SALES:
            value -= round(q * ease(clamp((t - at - 0.15) / 0.35)))
        n = self.count(value)
        right = W - PAD - 36 - self.unit.width
        self.anim(frame, n, right - 12 - n.width, V + 44, t, 0.9)
        self.anim(frame, self.unit, right, V + 82, t, 0.9)
        for i, (_, _, at) in enumerate(self.SALES):
            self.anim(frame, self.rows[i], PAD, V + 214 + i * 76, t, at, rise=-24)
        self.anim(frame, self.ok, PAD, V + 444, t, 3.6)


class Cta(Scene):
    dur = 5.4
    fade_out = False

    def __init__(self):
        self.logo = Image.open(LOGO).convert("RGBA").resize((170, 170), Image.LANCZOS)
        self.l1 = text_layer("Nechtasiga", 84, HEAVY)
        self.l2 = runs_layer([("«yo'q» ", ORANGE), ("dedingiz?", WHITE)], 84)
        self.sub = text_layer("Karvon beshalasini bitta dasturda hal qiladi.", 40, MEDIUM, MUTED,
                              max_w=W - 2 * PAD, align="center")

        def btn(d, k):
            d.rounded_rectangle(k(0, 0, 680, 116), radius=58 * SS, fill=BLUE)
        self.btn = shape(680, 116, btn)
        b = text_layer("Direct'ga yozing", 48, HEAVY)
        self.btn.alpha_composite(b, ((680 - b.width) // 2, (116 - b.height) // 2 + 6))
        self.or_ = runs_layer([("yoki izohga ", MUTED), ("MA'LUMOT", ORANGE), (" deb yozing", MUTED)], 38, DEMI)

    def draw(self, frame, t):
        self.k = 1.0
        progress(self.ov, CHECKS, 0)
        c = lambda im: (W - im.width) / 2
        self.anim(frame, self.logo, c(self.logo), 220, t, 0.0)
        self.anim(frame, self.l1, c(self.l1), 440, t, 0.15, rise=36)
        self.anim(frame, self.l2, c(self.l2), 546, t, 0.3, rise=36)
        self.anim(frame, self.sub, c(self.sub), 700, t, 0.55)
        if t > 1.6:
            p = 1 + 0.025 * (1 - abs(((t - 1.6) * 1.1) % 2 - 1))
            im = self.btn.resize((int(680 * p), int(116 * p)), Image.LANCZOS)
            put(frame, im, (W - im.width) / 2, 880 - (im.height - 116) / 2)
        else:
            self.anim(frame, self.btn, c(self.btn), 880, t, 0.9)
        self.anim(frame, self.or_, c(self.or_), 1050, t, 1.1)


# ---------- render ----------

def ffmpeg_exe():
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    base = make_base()
    scenes = [Hook(), Debts(), Receipt(), Agents(), Delivery(), Stock(), Cta()]
    total = sum(s.dur for s in scenes)
    stills = {(0, 2.6): "cover.png"}
    stills.update({(i, s.dur - 0.5): f"scene-{i}.png" for i, s in enumerate(scenes) if i})

    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
           "-shortest", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(OUT / "karvon-5-tekshiruv.mp4")]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    frames = int(round(total * FPS))
    starts = []
    acc = 0.0
    for s in scenes:
        starts.append(acc)
        acc += s.dur
    for f in range(frames):
        gt = f / FPS
        i = max(j for j, st in enumerate(starts) if st <= gt + 1e-9)
        scene, t = scenes[i], gt - starts[i]
        frame = base.copy()
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        scene.frame_setup(t, ov)
        scene.draw(frame, t)
        frame.alpha_composite(ov)
        rgb = frame.convert("RGB")
        proc.stdin.write(rgb.tobytes())
        for (si, st), name in stills.items():
            if si == i and abs(t - st) < 0.5 / FPS:
                rgb.save(OUT / name)
    proc.stdin.close()
    proc.wait()
    print(f"{frames} frames, {total:.1f}s ->", OUT / "karvon-5-tekshiruv.mp4")


if __name__ == "__main__":
    main()
