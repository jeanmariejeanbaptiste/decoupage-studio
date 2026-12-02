"""Dessin en millimètres, origine en haut à gauche, vers PDF (reportlab) ou PNG (Pillow).

Les mesures de texte passent toujours par reportlab : le PDF et les images ont la même mise en page.
Ce fichier est identique dans skills/decoupage/scripts et skills/storyboard/scripts.
"""
from __future__ import annotations

import os
import re

from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas

PT = 25.4 / 72  # 1 pt en mm
PX = 25.4 / 96  # 1 px CSS en mm
ARROW, ARROW_EM = "\u2192", 0.9

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts")
# Graisses de l'application (Inter) : 400, 500, 600, 700, 700 italique.
DEFAULT_FONTS = {
    "regular": "Inter-Regular.ttf",
    "medium": "Inter-Medium.ttf",
    "semibold": "Inter-SemiBold.ttf",
    "bold": "Inter-Bold.ttf",
    "bolditalic": "Inter-BoldItalic.ttf",
}
HELVETICA = {"regular": "Helvetica", "medium": "Helvetica", "semibold": "Helvetica-Bold", "bold": "Helvetica-Bold", "bolditalic": "Helvetica-BoldOblique"}


class Fonts:
    """Polices par graisse. `overrides` : {graisse: chemin .ttf | nom de police PDF standard}."""

    def __init__(self, overrides: dict | None = None, base_dir: str = "."):
        self.names, self.paths = {}, {}
        self.fallback = False
        for weight, file in DEFAULT_FONTS.items():
            spec = (overrides or {}).get(weight) or (overrides or {}).get("all")
            if spec and not str(spec).lower().endswith((".ttf", ".otf")):
                self.names[weight] = str(spec)  # police standard PDF (Helvetica, Times-Roman…)
                # Les images (PNG) ont besoin d'un fichier .ttf : Inter y tient lieu de police standard.
                self.paths[weight] = os.path.join(FONT_DIR, file)
                continue
            path = spec if spec else os.path.join(FONT_DIR, file)
            if spec and not os.path.isabs(path):
                path = os.path.join(base_dir, path)
            if not os.path.exists(path):
                self.names[weight] = HELVETICA[weight]
                self.fallback = True
                continue
            name = "F_" + re.sub(r"\W", "_", os.path.splitext(os.path.basename(path))[0])
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, path))
            self.names[weight] = name
            self.paths[weight] = path

    def name(self, weight: str) -> str:
        return self.names[weight]

    def width(self, text: str, weight: str, size_pt: float) -> float:
        """Largeur en mm. La flèche « → », absente d'Inter latin, est tracée (ARROW_EM de large)."""
        parts = text.split(ARROW)
        w = sum(pdfmetrics.stringWidth(t, self.names[weight], size_pt) for t in parts) * PT
        return w + (len(parts) - 1) * ARROW_EM * size_pt * PT

    def pil(self, weight: str, size_pt: float, scale: float):
        from PIL import ImageFont
        path = self.paths.get(weight) or self.paths.get("regular")
        if not path:
            return ImageFont.load_default()
        return ImageFont.truetype(path, max(1.0, size_pt * PT * scale))


def hex_rgb(c: str):
    c = (c or "#000000").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


class PdfSurface:
    def __init__(self, path: str, w_mm: float, h_mm: float, fonts: Fonts, title: str = ""):
        self.c = rl_canvas.Canvas(path, pagesize=(w_mm * mm, h_mm * mm))
        if title:
            self.c.setTitle(title)
        self.w, self.h, self.fonts = w_mm, h_mm, fonts
        self.started = False

    def page(self, bg: str | None = None):
        if self.started:
            self.c.showPage()
        self.started = True
        if bg and bg.lower() not in ("#fff", "#ffffff"):
            self.rect(0, 0, self.w, self.h, fill=bg)

    def _y(self, y):
        return (self.h - y) * mm

    def rect(self, x, y, w, h, fill=None, stroke=None, width=PX, radius=0):
        c = self.c
        if fill:
            c.setFillColorRGB(*[v / 255 for v in hex_rgb(fill)])
        if stroke:
            c.setStrokeColorRGB(*[v / 255 for v in hex_rgb(stroke)])
            c.setLineWidth(width * mm)
        if radius:
            c.roundRect(x * mm, self._y(y + h), w * mm, h * mm, radius * mm, stroke=1 if stroke else 0, fill=1 if fill else 0)
        else:
            c.rect(x * mm, self._y(y + h), w * mm, h * mm, stroke=1 if stroke else 0, fill=1 if fill else 0)

    def line(self, x1, y1, x2, y2, color, width=PX):
        c = self.c
        c.setStrokeColorRGB(*[v / 255 for v in hex_rgb(color)])
        c.setLineWidth(width * mm)
        c.setLineCap(2)
        c.line(x1 * mm, self._y(y1), x2 * mm, self._y(y2))

    def text(self, x, baseline, s, weight, size_pt, color, char_space=0.0):
        if ARROW in s:
            return draw_with_arrows(self, x, baseline, s, weight, size_pt, color)
        c = self.c
        c.setFillColorRGB(*[v / 255 for v in hex_rgb(color)])
        t = c.beginText(x * mm, self._y(baseline))
        t.setFont(self.fonts.name(weight), size_pt)
        t.setCharSpace(char_space / PT)  # toujours réglé : l'espacement persiste sinon d'un texte à l'autre
        t.textOut(s)
        c.drawText(t)

    def image(self, path, x, y, w, h, ratio):
        from PIL import Image
        img = cover_crop(Image.open(path), ratio)
        from reportlab.lib.utils import ImageReader
        self.c.drawImage(ImageReader(img), x * mm, self._y(y + h), w * mm, h * mm)

    def clip(self, x, y, w, h, radius=0):
        self.c.saveState()
        p = self.c.beginPath()
        if radius:
            p.roundRect(x * mm, self._y(y + h), w * mm, h * mm, radius * mm)
        else:
            p.rect(x * mm, self._y(y + h), w * mm, h * mm)
        self.c.clipPath(p, stroke=0, fill=0)

    def unclip(self):
        self.c.restoreState()

    def finish(self):
        self.c.save()


class PngSurface:
    """Une image par page ; `scale` en pixels par mm (150 dpi ≈ 5.9)."""

    def __init__(self, pattern: str, w_mm: float, h_mm: float, fonts: Fonts, dpi: int = 150):
        self.pattern, self.w, self.h, self.fonts = pattern, w_mm, h_mm, fonts
        self.scale = dpi / 25.4
        self.img = None
        self.n = 0
        self.files = []
        self._clip = None

    def _flush(self):
        if self.img is not None:
            self.n += 1
            path = self.pattern.format(n=self.n)
            self.img.save(path)
            self.files.append(path)

    def page(self, bg: str | None = None):
        from PIL import Image, ImageDraw
        self._flush()
        self.img = Image.new("RGB", (round(self.w * self.scale), round(self.h * self.scale)), hex_rgb(bg or "#ffffff"))
        self.d = ImageDraw.Draw(self.img)

    def _p(self, v):
        return v * self.scale

    def rect(self, x, y, w, h, fill=None, stroke=None, width=PX, radius=0):
        box = [self._p(x), self._p(y), self._p(x + w), self._p(y + h)]
        lw = max(1, round(width * self.scale)) if stroke else 0
        kw = dict(fill=hex_rgb(fill) if fill else None, outline=hex_rgb(stroke) if stroke else None, width=lw)
        if radius:
            self.d.rounded_rectangle(box, radius=self._p(radius), **kw)
        else:
            self.d.rectangle(box, **kw)

    def line(self, x1, y1, x2, y2, color, width=PX):
        self.d.line([self._p(x1), self._p(y1), self._p(x2), self._p(y2)], fill=hex_rgb(color), width=max(1, round(width * self.scale)))

    def text(self, x, baseline, s, weight, size_pt, color, char_space=0.0):
        if ARROW in s:
            return draw_with_arrows(self, x, baseline, s, weight, size_pt, color)
        f = self.fonts.pil(weight, size_pt, self.scale)
        if not char_space:
            self.d.text((self._p(x), self._p(baseline)), s, font=f, fill=hex_rgb(color), anchor="ls")
            return
        cx = x
        for ch in s:
            self.d.text((self._p(cx), self._p(baseline)), ch, font=f, fill=hex_rgb(color), anchor="ls")
            cx += self.fonts.width(ch, weight, size_pt) + char_space

    def image(self, path, x, y, w, h, ratio):
        from PIL import Image
        img = cover_crop(Image.open(path), ratio).convert("RGB")
        img = img.resize((max(1, round(self._p(w))), max(1, round(self._p(h)))))
        self.img.paste(img, (round(self._p(x)), round(self._p(y))))

    def clip(self, *a, **k):
        pass

    def unclip(self):
        pass

    def finish(self):
        self._flush()


def draw_with_arrows(surf, x, baseline, s, weight, size_pt, color):
    """Texte contenant « → » : la flèche est un trait et une pointe, à mi-hauteur des minuscules."""
    em = size_pt * PT
    parts = s.split(ARROW)
    for i, part in enumerate(parts):
        if part:
            surf.text(x, baseline, part, weight, size_pt, color)
            x += surf.fonts.width(part, weight, size_pt)
        if i < len(parts) - 1:
            y = baseline - em * 0.3
            lw = em * (0.09 if weight in ("bold", "bolditalic") else 0.07)
            x1, x2 = x + em * 0.12, x + em * (ARROW_EM - 0.12)
            surf.line(x1, y, x2, y, color, lw)
            surf.line(x2 - em * 0.22, y - em * 0.2, x2, y, color, lw)
            surf.line(x2 - em * 0.22, y + em * 0.2, x2, y, color, lw)
            x += em * ARROW_EM


def cover_crop(img, ratio):
    """Recadrage centré au format (comme object-fit: cover)."""
    w, h = img.size
    if not w or not h:
        return img
    if w / h > ratio:
        nw = round(h * ratio)
        x = (w - nw) // 2
        img = img.crop((x, 0, x + nw, h))
    else:
        nh = round(w / ratio)
        y = (h - nh) // 2
        img = img.crop((0, y, w, y + nh))
    if img.mode not in ("RGB", "RGBA", "L"):
        img = img.convert("RGB")
    return img


# ---------------------------------------------------------------------------------------------
# Composition du texte

def wrap(fonts: Fonts, text: str, weight: str, size_pt: float, max_w: float, hyphen=True) -> list[str]:
    """Retour à la ligne entre les mots ; un mot trop long se coupe (avec un trait d'union), jamais
    en laissant moins de 3 lettres d'un côté (hyphenate-limit-chars: 6 3 3)."""
    lines = []
    for para in str(text).split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = ""
        for w in words:
            cand = f"{cur} {w}" if cur else w
            if fonts.width(cand, weight, size_pt) <= max_w + 1e-6:
                cur = cand
                continue
            if cur:
                lines.append(cur)
                cur = ""
            while fonts.width(w, weight, size_pt) > max_w + 1e-6 and len(w) > 1:
                k = len(w) - 1
                mark = "-" if hyphen and len(w) >= 6 else ""
                while k > 1 and fonts.width(w[:k] + mark, weight, size_pt) > max_w:
                    k -= 1
                if mark and (k < 3 or len(w) - k < 3):
                    k = max(1, min(k, len(w) - 3)) if len(w) - 3 >= 3 else k
                    if fonts.width(w[:k] + mark, weight, size_pt) > max_w:
                        mark = ""
                lines.append(w[:k] + mark)
                w = w[k:]
            cur = w
        lines.append(cur)
    return lines


def wrap_runs(fonts: Fonts, runs, size_pt: float, max_w: float, sep=" · "):
    """Texte riche (liste de (texte, graisse)) joint par `sep`, en lignes de mots stylés.
    → [[(mot, graisse, espace_avant)]] ; les espaces suivent la graisse du texte courant."""
    tokens = []  # (mot, graisse, colle_au_precedent)
    for i, (t, weight) in enumerate(runs):
        if i:
            tokens.append(("·", "regular", False))
        for j, w in enumerate(str(t).split()):
            tokens.append((w, weight, False))
    lines, cur, cur_w = [], [], 0.0
    space = fonts.width(" ", "regular", size_pt)
    for w, weight in [(t[0], t[1]) for t in tokens]:
        ww = fonts.width(w, weight, size_pt)
        add = ww + (space if cur else 0)
        if cur and cur_w + add > max_w:
            lines.append(cur)
            cur, cur_w = [], 0.0
            add = ww
        if not cur and ww > max_w:
            # mot plus long que la ligne : on le coupe
            for part in wrap(fonts, w, weight, size_pt, max_w):
                lines.append([(part, weight)])
            continue
        cur.append((w, weight))
        cur_w += add
    if cur:
        lines.append(cur)
    return lines
