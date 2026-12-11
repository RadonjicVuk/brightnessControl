"""Izgled prozora: traka osvetljenja, stanje, poruke, uputstvo.

Brzina: svaki panel sa tekstom (Pillow, zbog slova č, ć, š, ž, đ) se iscrta JEDNOM
kao "sprite" (slika + providnost) i cuva u kesu. U svakom frejmu se samo utapa
u mali deo slike preko cv2.blendLinear, pa crtanje traje par milisekundi.
"""
import os
from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from hand_tracker import CONNECTIONS, INDEX_TIP, THUMB_TIP

SCALE = 1.5  # kadar 640x480 se prikazuje kao 960x720

# Boje (RGB za Pillow, BGR za OpenCV)
WHITE = (255, 255, 255)
MUTED = (205, 205, 205)
PANEL_RGB = (22, 24, 28)
STATE_STYLE = {  # naziv, boja RGB
    "AKTIVNO": ("Aktivno", (90, 205, 120)),
    "ZAKLJUCANO": ("Zaključano", (70, 160, 235)),
    "BUFFER": ("Otključavam…", (255, 185, 40)),
    "PAUZA": ("Pauza", (150, 150, 150)),
}
SUN_RGB = (255, 230, 120)


def bgr(rgb):
    return rgb[2], rgb[1], rgb[0]


_FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_font_cache = {}


def _font(size, bold=False):
    key = (size, bold)
    if key not in _font_cache:
        names = ["seguisb.ttf", "segoeuib.ttf"] if bold else ["segoeui.ttf"]
        font = None
        for name in names:
            try:
                font = ImageFont.truetype(os.path.join(_FONT_DIR, name), size)
                break
            except OSError:
                continue
        _font_cache[key] = font or ImageFont.load_default()
    return _font_cache[key]


class Sprite:
    """Slika (BGR) + providnost (0..1), spremna za brzo utapanje u kadar."""

    def __init__(self, rgba: Image.Image):
        arr = np.asarray(rgba.convert("RGBA"))
        self.bgr = np.ascontiguousarray(arr[:, :, 2::-1])
        self.alpha = np.ascontiguousarray(arr[:, :, 3].astype(np.float32) / 255.0)
        self.h, self.w = self.alpha.shape

    def blit(self, img, x, y):
        x, y = int(x), int(y)
        H, W = img.shape[:2]
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + self.w, W), min(y + self.h, H)
        if x1 <= x0 or y1 <= y0:
            return
        sx, sy = x0 - x, y0 - y
        src = self.bgr[sy:sy + y1 - y0, sx:sx + x1 - x0]
        a = self.alpha[sy:sy + y1 - y0, sx:sx + x1 - x0]
        roi = img[y0:y1, x0:x1]
        roi[:] = cv2.blendLinear(src, roi, a, 1.0 - a)


class SpriteCache:
    def __init__(self, limit=300):
        self._d = OrderedDict()
        self._limit = limit

    def get(self, key, make):
        if key in self._d:
            self._d.move_to_end(key)
            return self._d[key]
        sprite = make()
        self._d[key] = sprite
        if len(self._d) > self._limit:
            self._d.popitem(last=False)
        return sprite


def _pill(text, size, bold=True, dot=None, pad_x=22, height=None, alpha=0.7):
    """Zaobljen poluprovidan panel sa tekstom (i opciono obojenom tackom)."""
    font = _font(size, bold)
    tw = int(font.getlength(text))
    height = height or int(size * 2.1)
    dot_w = 22 if dot else 0
    w = tw + 2 * pad_x + dot_w
    im = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, height - 1), radius=height // 2,
                        fill=PANEL_RGB + (int(255 * alpha),))
    x = pad_x
    if dot:
        d.ellipse((x - 4, height / 2 - 7, x + 10, height / 2 + 7), fill=dot + (255,))
        x += dot_w
    d.text((x, height / 2), text, font=font, fill=WHITE + (255,), anchor="lm")
    return Sprite(im)


def _text(text, size, color=WHITE, bold=False):
    font = _font(size, bold)
    l, t, r, b = font.getbbox(text)
    im = Image.new("RGBA", (r - l + 4, b - t + 4), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((2 - l, 2 - t), text, font=font, fill=color + (255,))
    return Sprite(im)


class Ui:
    W, H = int(640 * SCALE), int(480 * SCALE)

    def __init__(self):
        self.shown_level = None
        self.toast_text = None
        self.toast_until = 0.0
        self._cache = SpriteCache()
        W, H = self.W, self.H
        # Statični delovi, napravljeni jednom
        self._shade_top = self._make_shade(W, 90, top=True)
        self._shade_bottom = self._make_shade(W, 120, top=False)
        self._title = _text("Osvetljenje", 22, WHITE, bold=True)
        self._keys = _text("P  pauza     H  pomoć     D  detalji     Q  izlaz", 15, MUTED)
        self._bar_x0, self._bar_x1 = W - 86, W - 46
        self._bar_y0, self._bar_y1 = 110, H - 150
        self._bar_panel = self._make_bar_panel()
        self._bar_fill = self._make_bar_fill()
        self._help = self._make_help()

    # ---------- staticni sprite-ovi ----------
    @staticmethod
    def _make_shade(w, h, top):
        a = np.linspace(0.55, 0.0, h) if top else np.linspace(0.0, 0.6, h)
        im = np.zeros((h, w, 4), np.uint8)
        im[:, :, 3] = (a[:, None] * 255).astype(np.uint8)
        return Sprite(Image.fromarray(im, "RGBA"))

    def _make_bar_panel(self):
        x0, x1, y0, y1 = self._bar_x0, self._bar_x1, self._bar_y0, self._bar_y1
        px0, py0 = x0 - 22, y0 - 20
        w, h = (x1 + 22) - px0, (y1 + 92) - py0
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=26, fill=PANEL_RGB + (140,))
        d.rounded_rectangle((22, 20, 22 + x1 - x0, 20 + y1 - y0), radius=20, fill=(70, 70, 70, 255))
        sx, sy = w // 2, 20 + (y1 - y0) + 34
        d.ellipse((sx - 8, sy - 8, sx + 8, sy + 8), fill=SUN_RGB + (255,))
        for k in range(8):
            a = k * np.pi / 4
            d.line((sx + 12 * np.cos(a), sy + 12 * np.sin(a),
                    sx + 17 * np.cos(a), sy + 17 * np.sin(a)), fill=SUN_RGB + (255,), width=2)
        self._bar_panel_xy = (px0, py0)
        self._pct_center = (px0 + sx, py0 + sy + 36)
        return Sprite(im)

    def _make_bar_fill(self):
        """Gradijent trake (pun), iz njega se za svaki nivo isece deo."""
        w = self._bar_x1 - self._bar_x0 + 1
        h = self._bar_y1 - self._bar_y0 + 1
        t = np.linspace(1.0, 0.0, h)[:, None]
        dark, bright = np.array((160, 120, 90)), np.array((255, 230, 120))
        rgb = (dark + (bright - dark) * t[..., None]).astype(np.uint8)
        rgb = np.repeat(rgb, w, axis=1)
        return rgb

    def _fill_sprite(self, level_int):
        def make():
            w = self._bar_x1 - self._bar_x0 + 1
            h = self._bar_y1 - self._bar_y0 + 1
            top = int(round(h * (1 - level_int / 100.0)))
            mask = Image.new("L", (w, h), 0)
            if h - top > 2:
                ImageDraw.Draw(mask).rounded_rectangle((0, top, w - 1, h - 1),
                                                       radius=min(20, (h - top) // 2), fill=255)
            rgba = np.dstack([self._bar_fill, np.asarray(mask)])
            return Sprite(Image.fromarray(rgba, "RGBA"))
        return self._cache.get(("fill", level_int), make)

    def _make_help(self):
        w, h = self.W - 240, 360
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=22, fill=PANEL_RGB + (210,))
        d.text((36, 32), "Kako se koristi", font=_font(28, True), fill=WHITE + (255,))
        steps = [
            "Podigni ruku ispred kamere, prsti okrenuti ka kameri.",
            "Raširi palac i kažiprst za svetlije, spoji ih za tamnije.",
            "Drži prste mirno pola sekunde i osvetljenje se zaključa.",
            "Spusti ruku. Kad poželiš promenu, samo pomeri prste.",
        ]
        green = STATE_STYLE["AKTIVNO"][1]
        for n, text in enumerate(steps):
            yy = 100 + n * 56
            d.ellipse((52 - 17, yy - 17, 52 + 17, yy + 17), fill=green + (255,))
            d.text((52, yy), str(n + 1), font=_font(18, True), fill=(20, 20, 20, 255), anchor="mm")
            d.text((84, yy), text, font=_font(19), fill=WHITE + (255,), anchor="lm")
        d.text((36, h - 40), "Uputstvo nestaje kad podigneš ruku. H ga ponovo prikazuje.",
               font=_font(16), fill=MUTED + (255,))
        return Sprite(im)

    # ---------- javno ----------
    def toast(self, text, now, seconds=1.8):
        self.toast_text = text
        self.toast_until = now + seconds

    def render(self, frame, *, now, hand, hand_active, level, state, hint,
               lock_progress, buffer_progress, show_help, debug_lines):
        img = cv2.resize(frame, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        W, H = self.W, self.H
        label, color_rgb = STATE_STYLE[state]
        color = bgr(color_rgb)

        self._shade_top.blit(img, 0, 0)
        self._shade_bottom.blit(img, 0, H - 120)

        if hand is not None:
            self._draw_hand(img, hand, color if hand_active else bgr(MUTED), hand_active)

        # Animirana traka
        if self.shown_level is None:
            self.shown_level = level
        self.shown_level += 0.35 * (level - self.shown_level)
        lvl = int(round(max(0.0, min(self.shown_level, 100.0))))
        self._bar_panel.blit(img, *self._bar_panel_xy)
        self._fill_sprite(lvl).blit(img, self._bar_x0, self._bar_y0)
        pct = self._cache.get(("pct", lvl), lambda: _text(f"{lvl}%", 22, WHITE, True))
        cx, cy = self._pct_center
        pct.blit(img, cx - pct.w // 2, cy - pct.h // 2)

        self._title.blit(img, 26, 22)

        # Stanje gore desno + progres zakljucavanja
        pill = self._cache.get(("pill", label), lambda: _pill(label, 20, dot=color_rgb))
        px0, py0 = W - 24 - pill.w, 18
        pill.blit(img, px0, py0)
        progress = buffer_progress if state == "BUFFER" else lock_progress
        if state in ("AKTIVNO", "BUFFER") and progress > 0.05:
            bx0, bx1, by = px0 + 14, px0 + pill.w - 14, py0 + pill.h + 8
            cv2.line(img, (bx0, by), (bx1, by), (90, 90, 90), 4, cv2.LINE_AA)
            cv2.line(img, (bx0, by), (int(bx0 + (bx1 - bx0) * progress), by), color, 4, cv2.LINE_AA)

        # Dole: poruka i tasteri
        if hint:
            sp = self._cache.get(("hint", hint), lambda: _pill(hint, 22, bold=False, height=48, alpha=0.7))
            sp.blit(img, (W - sp.w) // 2, H - 104)
        self._keys.blit(img, (W - self._keys.w) // 2, H - 34)

        if self.toast_text and now < self.toast_until:
            sp = self._cache.get(("toast", self.toast_text),
                                 lambda: _pill(self.toast_text, 26, height=64, pad_x=30, alpha=0.8))
            sp.blit(img, (W - 120 - sp.w) // 2, H // 2 - 152)

        if debug_lines:
            y = 66
            for line in debug_lines:
                sp = self._cache.get(("dbg", line), lambda: _pill(line, 14, bold=False, height=24,
                                                                   pad_x=10, alpha=0.7))
                sp.blit(img, 20, y)
                y += 27

        if show_help:
            self._help.blit(img, 70, 110)

        return img

    def _draw_hand(self, img, hand, color, active):
        pts = [(int(x * SCALE), int(y * SCALE)) for x, y in hand.points]
        H, W = img.shape[:2]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, y0 = max(min(xs) - 16, 0), max(min(ys) - 16, 0)
        x1, y1 = min(max(xs) + 16, W), min(max(ys) + 16, H)
        if x1 > x0 and y1 > y0:
            # Skelet poluprovidno, ali samo u okviru sake (brze nego ceo kadar)
            roi = img[y0:y1, x0:x1]
            layer = roi.copy()
            for a, b in CONNECTIONS:
                cv2.line(layer, (pts[a][0] - x0, pts[a][1] - y0), (pts[b][0] - x0, pts[b][1] - y0),
                         (235, 235, 235), 2, cv2.LINE_AA)
            cv2.addWeighted(layer, 0.35, roi, 0.65, 0, dst=roi)
        t, i = pts[THUMB_TIP], pts[INDEX_TIP]
        cv2.line(img, t, i, color, 4 if active else 2, cv2.LINE_AA)
        for p in (t, i):
            cv2.circle(img, p, 11, color, -1, cv2.LINE_AA)
            cv2.circle(img, p, 11, (255, 255, 255), 2, cv2.LINE_AA)
