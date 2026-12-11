"""Izgled prozora: traka osvetljenja, stanje, poruke, uputstvo.

Oblici se crtaju preko OpenCV-a, a tekst preko Pillow-a (zbog slova č, ć, š, ž, đ).
"""
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from hand_tracker import CONNECTIONS, INDEX_TIP, THUMB_TIP

# Boje (BGR za OpenCV)
WHITE = (255, 255, 255)
MUTED = (200, 200, 200)
PANEL = (28, 24, 22)
STATE_STYLE = {
    "AKTIVNO": ("Aktivno", (120, 205, 90)),
    "ZAKLJUCANO": ("Zaključano", (235, 160, 70)),
    "BUFFER": ("Otključavam…", (40, 185, 255)),
    "PAUZA": ("Pauza", (150, 150, 150)),
}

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


def _rounded_rect(img, x0, y0, x1, y1, r, color):
    r = int(max(0, min(r, (x1 - x0) // 2, (y1 - y0) // 2)))
    cv2.rectangle(img, (x0 + r, y0), (x1 - r, y1), color, -1, cv2.LINE_AA)
    cv2.rectangle(img, (x0, y0 + r), (x1, y1 - r), color, -1, cv2.LINE_AA)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(img, (cx, cy), r, color, -1, cv2.LINE_AA)


def _panel(img, x0, y0, x1, y1, r=14, alpha=0.55, color=PANEL):
    """Poluprovidan zaobljen panel."""
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, img.shape[1]), min(y1, img.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    layer = roi.copy()
    _rounded_rect(layer, 0, 0, x1 - x0 - 1, y1 - y0 - 1, r, color)
    mask = np.zeros(roi.shape[:2], np.uint8)
    _rounded_rect(mask, 0, 0, x1 - x0 - 1, y1 - y0 - 1, r, 255)
    blended = cv2.addWeighted(layer, alpha, roi, 1 - alpha, 0)
    roi[mask > 0] = blended[mask > 0]


def _mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


class Ui:
    def __init__(self):
        self.shown_level = None   # animirana vrednost trake
        self.toast_text = None
        self.toast_until = 0.0
        self._texts = []

    # ---------- tekst ----------
    def _text(self, text, xy, size, color=WHITE, bold=False, anchor="la"):
        self._texts.append((text, xy, size, color, bold, anchor))

    def _text_width(self, text, size, bold=False):
        return _font(size, bold).getlength(text)

    def _flush_text(self, img):
        if not self._texts:
            return img
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pil)
        for text, xy, size, color, bold, anchor in self._texts:
            b, g, r = color
            draw.text(xy, text, font=_font(size, bold), fill=(r, g, b), anchor=anchor)
        self._texts = []
        return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)

    # ---------- javno ----------
    def toast(self, text, now, seconds=1.8):
        self.toast_text = text
        self.toast_until = now + seconds

    def render(self, frame, *, now, hand, hand_active, level, state, hint,
               lock_progress, buffer_progress, show_help, debug_lines):
        img = cv2.resize(frame, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_LINEAR)
        h, w = img.shape[:2]
        label, color = STATE_STYLE[state]

        # Blago zatamnjenje gore i dole, da se tekst lepo cita
        top = np.linspace(0.55, 0.0, 90)[:, None, None]
        bottom = np.linspace(0.0, 0.6, 120)[:, None, None]
        img[:90] = (img[:90] * (1 - top)).astype(np.uint8)
        img[-120:] = (img[-120:] * (1 - bottom)).astype(np.uint8)

        if hand is not None:
            self._draw_hand(img, hand, 1.5, color if hand_active else MUTED, hand_active)

        # Animirana traka
        if self.shown_level is None:
            self.shown_level = level
        self.shown_level += 0.35 * (level - self.shown_level)
        self._draw_level(img, self.shown_level, color)

        # Gore levo: naziv
        self._text("Osvetljenje", (28, 22), 22, WHITE, bold=True)

        # Gore desno: stanje + progres zakljucavanja
        pill_w = int(self._text_width(label, 20, True)) + 52
        px1, py0 = w - 24, 18
        px0 = px1 - pill_w
        _panel(img, px0, py0, px1, py0 + 40, r=20, alpha=0.7)
        cv2.circle(img, (px0 + 22, py0 + 20), 7, color, -1, cv2.LINE_AA)
        self._text(label, (px0 + 38, py0 + 20), 20, WHITE, bold=True, anchor="lm")
        progress = buffer_progress if state == "BUFFER" else lock_progress
        if state in ("AKTIVNO", "BUFFER") and progress > 0.05:
            bx0, bx1, by = px0 + 14, px1 - 14, py0 + 48
            cv2.line(img, (bx0, by), (bx1, by), (90, 90, 90), 4, cv2.LINE_AA)
            cv2.line(img, (bx0, by), (int(bx0 + (bx1 - bx0) * progress), by), color, 4, cv2.LINE_AA)

        # Dole: poruka i tasteri
        if hint:
            tw = self._text_width(hint, 22)
            _panel(img, int(w / 2 - tw / 2 - 24), h - 104, int(w / 2 + tw / 2 + 24), h - 56,
                   r=24, alpha=0.65)
            self._text(hint, (w // 2, h - 80), 22, WHITE, anchor="mm")
        self._text("P  pauza     H  pomoć     D  detalji     Q  izlaz",
                   (w // 2, h - 24), 15, MUTED, anchor="mm")

        # Kratka obavestenja (npr. "Zakljucano na 60%")
        if self.toast_text and now < self.toast_until:
            tw = self._text_width(self.toast_text, 26, True)
            cx, cy = (w - 120) // 2, h // 2 - 120
            _panel(img, int(cx - tw / 2 - 30), cy - 32, int(cx + tw / 2 + 30), cy + 32,
                   r=30, alpha=0.75)
            self._text(self.toast_text, (cx, cy), 26, WHITE, bold=True, anchor="mm")

        if debug_lines:
            _panel(img, 18, 62, 300, 72 + 24 * len(debug_lines), r=10, alpha=0.6)
            for i, line in enumerate(debug_lines):
                self._text(line, (30, 70 + 24 * i), 15, MUTED)

        if show_help:
            self._draw_help(img)

        return self._flush_text(img)

    # ---------- delovi ----------
    def _draw_level(self, img, level, color):
        h, w = img.shape[:2]
        x0, x1 = w - 86, w - 46
        y0, y1 = 110, h - 150
        _panel(img, x0 - 22, y0 - 20, x1 + 22, y1 + 92, r=26, alpha=0.55)
        _rounded_rect(img, x0, y0, x1, y1, 20, (70, 70, 70))
        fill_y = int(y1 - (y1 - y0) * max(0.0, min(level, 100.0)) / 100.0)
        if y1 - fill_y > 2:
            # Toplija i svetlija boja sto je osvetljenje vece
            dark, bright = (90, 120, 160), (120, 230, 255)
            bar = np.zeros_like(img[y0:y1 + 1, x0:x1 + 1])
            for i in range(bar.shape[0]):
                t = 1 - i / max(bar.shape[0] - 1, 1)
                bar[i, :] = _mix(dark, bright, t)
            mask = np.zeros(bar.shape[:2], np.uint8)
            _rounded_rect(mask, 0, fill_y - y0, x1 - x0, y1 - y0, 20, 255)
            roi = img[y0:y1 + 1, x0:x1 + 1]
            roi[mask > 0] = bar[mask > 0]
        # Ikonica sunca
        sx, sy = (x0 + x1) // 2, y1 + 34
        cv2.circle(img, (sx, sy), 8, (120, 230, 255), -1, cv2.LINE_AA)
        for k in range(8):
            a = k * np.pi / 4
            p0 = (int(sx + 12 * np.cos(a)), int(sy + 12 * np.sin(a)))
            p1 = (int(sx + 17 * np.cos(a)), int(sy + 17 * np.sin(a)))
            cv2.line(img, p0, p1, (120, 230, 255), 2, cv2.LINE_AA)
        self._text(f"{int(round(level))}%", (sx, y1 + 70), 22, WHITE, bold=True, anchor="mm")

    def _draw_hand(self, img, hand, scale, color, active):
        pts = [(int(x * scale), int(y * scale)) for x, y in hand.points]
        layer = img.copy()
        for a, b in CONNECTIONS:
            cv2.line(layer, pts[a], pts[b], (235, 235, 235), 2, cv2.LINE_AA)
        cv2.addWeighted(layer, 0.35, img, 0.65, 0, dst=img)
        t, i = pts[THUMB_TIP], pts[INDEX_TIP]
        cv2.line(img, t, i, color, 4 if active else 2, cv2.LINE_AA)
        for p in (t, i):
            cv2.circle(img, p, 11, color, -1, cv2.LINE_AA)
            cv2.circle(img, p, 11, WHITE, 2, cv2.LINE_AA)

    def _draw_help(self, img):
        h, w = img.shape[:2]
        x0, y0, x1, y1 = 70, 110, w - 170, 110 + 360
        _panel(img, x0, y0, x1, y1, r=22, alpha=0.82)
        self._text("Kako se koristi", (x0 + 36, y0 + 32), 28, WHITE, bold=True)
        steps = [
            ("1", "Podigni ruku ispred kamere, prsti okrenuti ka kameri."),
            ("2", "Raširi palac i kažiprst za svetlije, spoji ih za tamnije."),
            ("3", "Drži prste mirno pola sekunde i osvetljenje se zaključa."),
            ("4", "Spusti ruku. Kad poželiš promenu, samo pomeri prste."),
        ]
        for n, (num, text) in enumerate(steps):
            yy = y0 + 100 + n * 56
            cv2.circle(img, (x0 + 52, yy), 17, (120, 205, 90), -1, cv2.LINE_AA)
            self._text(num, (x0 + 52, yy), 18, (20, 20, 20), bold=True, anchor="mm")
            self._text(text, (x0 + 84, yy), 19, WHITE, anchor="lm")
        self._text("Uputstvo nestaje kad podigneš ruku. H ga ponovo prikazuje.", (x0 + 36, y1 - 40), 16, MUTED)
