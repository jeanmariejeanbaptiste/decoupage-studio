#!/usr/bin/env python3
"""Storyboard : JSON + images → planches PDF et PNG (A4), règles des planches de Découpage Studio.

Mise en page reprise de src/domain/storyboardSheet.ts et de StoryboardPage.module.css (.print).

  python3 storyboard.py projet.json --pdf planches.pdf [--png 'planche-{n}.png'] [--per-sheet 4] [--da da.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from cut_model import Cut, aspect_ratio, date_fr  # noqa: E402
from render import PT, PX, Fonts, PdfSurface, PngSurface, wrap_runs  # noqa: E402

# --- storyboardSheet.ts ------------------------------------------------------------------------
PER_SHEET = [1, 2, 3, 4, 6, 9]
A4 = {"long": 297.0, "short": 210.0}
PAD_X, PAD_Y = 10.0, 6.0
FOOT = 3.5       # bande du pied de page, réservée même vide
HEAD = 0.0
GAP = 5.0        # espace entre deux cases
CAPTION = 13.0   # légende (trois lignes)
FRAME_ROOM = 4.2
BORDER = 0.6
MIN_USE_V, MIN_USE_H = 0.73, 0.8

# --- StoryboardPage.module.css (.print) --------------------------------------------------------
CAP_PT, CAP_LINE = 7.5, 1.3
CAP_PAD_Y, CAP_PAD_X = 1.2, 2.2
CODE_PT = 8.0
CODE_OFF = 4 * PX       # étiquette du code à 4 px du bord
CODE_PAD_X = 4 * PX
RADIUS = 3 * PX
FOOT_PT = 6.5

DEFAULT_DA = {
    "fonts": {},
    "colors": {"background": "#ffffff", "card": "#ffffff", "rule": "#999999", "ink": "#111111", "code": "#111111",
               "codeBackground": "#ffffff", "empty": "#ffffff", "footer": "#555555"},
    "radius": True,
    "footer": True,
}


def sheet_area(o):
    w, h = (A4["short"], A4["long"]) if o == "portrait" else (A4["long"], A4["short"])
    return w - 2 * PAD_X, h - 2 * PAD_Y - HEAD - FOOT


def shape(n, cols, ratio, o):
    rows = -(-n // cols)
    w, h = sheet_area(o)
    box_w = (w - (cols - 1) * GAP) / cols - BORDER
    box_h = (h - (rows - 1) * GAP) / rows - CAPTION - FRAME_ROOM - BORDER
    frame_w = max(0.0, min(box_w, box_h * ratio))
    frame_h = frame_w / ratio
    cell_w = frame_w + BORDER
    cell_h = frame_h + CAPTION + FRAME_ROOM + BORDER
    grid_w = cols * cell_w + (cols - 1) * GAP
    grid_h = rows * cell_h + (rows - 1) * GAP
    rest_h = max(0.0, h - grid_h)
    between = rest_h * 0.3 if rows > 1 else 0.0
    top = (rest_h - between) * (0.25 / 0.7 if rows > 1 else 0.4)
    row_gap = GAP + (between / (rows - 1) if rows > 1 else 0)
    return dict(perPage=n, cols=cols, rows=rows, frameW=frame_w, frameH=frame_h, cellW=cell_w, cellH=cell_h,
                useW=grid_w / w, useH=grid_h / h, rowGap=row_gap, top=top, bottom=rest_h - between - top, side=max(0.0, w - grid_w) / 2)


def sheet_layout(n, ratio, o):
    r = ratio if ratio and ratio > 0 else 16 / 9
    best = None
    for cols in range(1, n + 1):
        if n % cols:
            continue
        l = shape(n, cols, r, o)
        if best is None or l["frameW"] * l["frameH"] > best["frameW"] * best["frameH"] + 1e-6:
            best = l
    return best


def fits(l):
    return l["useH"] >= MIN_USE_V if l["useW"] >= l["useH"] else l["useW"] >= MIN_USE_H


def sheet_choices(ratio, o):
    alls = [sheet_layout(n, ratio, o) for n in PER_SHEET]
    ok = [l["perPage"] for l in alls if fits(l)]
    if ok:
        return ok
    score = lambda l: min(l["useW"], l["useH"])  # noqa: E731
    return sorted(l["perPage"] for l in sorted(alls, key=score, reverse=True)[:2])


def sheet_per_page(wanted, choices):
    if wanted is not None and wanted in choices:
        return wanted
    target = wanted if wanted is not None else 4
    best = choices[0]
    for n in choices:
        if abs(n - target) < abs(best - target) or (abs(n - target) == abs(best - target) and n > best):
            best = n
    return best


def paginate_shots(items, cols, rows):
    """Un plan à plusieurs images occupe autant de colonnes (dans la limite de la rangée)."""
    pages, row, col = [[]], 0, 0
    for it in items:
        span = min(cols, max(1, len(it["frames"])))
        if col + span > cols:
            row, col = row + 1, 0
        if row >= rows:
            pages.append([])
            row, col = 0, 0
        pages[-1].append((it, row, col, span))
        col += span
    return [p for p in pages if p]


def load_da(path):
    da = json.loads(json.dumps(DEFAULT_DA))
    if path:
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(da.get(k), dict):
                da[k].update(v)
            else:
                da[k] = v
    return da


def draw_caption(surf, fonts, runs, x, y, w, color):
    """Une ligne justifiée, trois lignes au plus (le surplus est coupé), 7,5 pt, interligne 1,3."""
    lines = wrap_runs(fonts, runs, CAP_PT, w)
    clipped = len(lines) > 3
    lines = lines[:3]
    lh = CAP_PT * PT * CAP_LINE
    space = fonts.width(" ", "regular", CAP_PT)
    for k, line in enumerate(lines):
        words = [(t, "semibold" if wt == "semibold" else "regular") for t, wt in line]
        if clipped and k == 2:
            # Dernière ligne tronquée : comme -webkit-line-clamp, elle reste justifiée et finit par « … ».
            last_t, last_w = words[-1]
            words[-1] = (last_t + "…", last_w)
            while len(words) > 1 and sum(fonts.width(t, wt, CAP_PT) for t, wt in words) + space * (len(words) - 1) > w:
                words.pop()
                words[-1] = (words[-1][0] + "…", words[-1][1])
        total = sum(fonts.width(t, wt, CAP_PT) for t, wt in words)
        justify = (k < len(lines) - 1 or (clipped and k == 2)) and len(words) > 1
        gap = (w - total) / (len(words) - 1) if justify else space
        cx = x
        base = y + k * lh + lh / 2 + CAP_PT * PT * 0.36
        for t, wt in words:
            surf.text(cx, base, t, wt, CAP_PT, color)
            cx += fonts.width(t, wt, CAP_PT) + gap


def render(cut: Cut, da, surfaces, per_sheet=None, orientation=None, only=None):
    ratio = aspect_ratio(cut.project.get("format") or cut.project.get("aspect"))
    o = orientation or cut.project.get("orientation") or ("portrait" if ratio < 1 else "landscape")
    choices = sheet_choices(ratio, o)
    wanted = per_sheet if per_sheet is not None else cut.project.get("perSheet")
    n = sheet_per_page(wanted, choices)
    if wanted is not None and n != wanted:
        print(f"{wanted} cases par feuille ne remplit pas la feuille en {o} pour ce format ; {n} retenu (choix possibles : {choices}).", file=sys.stderr)
    L = sheet_layout(n, ratio, o)
    pw, ph = (A4["short"], A4["long"]) if o == "portrait" else (A4["long"], A4["short"])
    items = []
    for seq in cut.sequences:
        if only and str(seq.number) not in only:
            continue
        for sh in seq.shots:
            frames = [p if os.path.isabs(p) else os.path.join(cut.base_dir, p) for p in sh.images] or [None]
            items.append({"seq": seq, "shot": sh, "frames": frames})
    pages = paginate_shots(items, L["cols"], L["rows"])
    c = da["colors"]
    fonts = surfaces[0].fonts
    p = cut.project
    foot = " · ".join(x for x in [str(p.get("title") or "").strip(), str(p.get("version") or "").strip(), date_fr(p.get("date"))] if x)
    radius = RADIUS if da.get("radius", True) else 0
    for surf in surfaces:
        for pi, page in enumerate(pages):
            surf.page(c["background"])
            x0 = PAD_X + L["side"]
            y0 = PAD_Y + HEAD + L["top"]
            for it, row, col, span in page:
                seq, sh, frames = it["seq"], it["shot"], it["frames"]
                cx = x0 + col * (L["cellW"] + GAP)
                cy = y0 + row * (L["cellH"] + L["rowGap"])
                slot_w = span * L["cellW"] + (span - 1) * GAP
                # Carte : l'image en pleine largeur, la légende dessous ; elle tient dans sa case.
                card_w = min(slot_w, (L["cellH"] - CAPTION) * ratio * len(frames))
                frame_w = card_w / len(frames)
                frame_h = frame_w / ratio
                card_h = frame_h + CAPTION
                cx += (slot_w - card_w) / 2
                cy += (L["cellH"] - card_h) / 2
                surf.rect(cx, cy, card_w, card_h, fill=c["card"])
                for k, img in enumerate(frames):
                    fx = cx + k * frame_w
                    if img and os.path.exists(img):
                        surf.clip(cx, cy, card_w, card_h, radius)
                        surf.image(img, fx, cy, frame_w, frame_h, ratio)
                        surf.unclip()
                    else:
                        if img:
                            print(f"Image introuvable : {img}", file=sys.stderr)
                        surf.rect(fx, cy, frame_w, frame_h, fill=c["empty"])
                    if k:
                        surf.line(fx, cy, fx, cy + frame_h, c["rule"])
                surf.line(cx, cy + frame_h, cx + card_w, cy + frame_h, c["rule"])
                surf.rect(cx, cy, card_w, card_h, stroke=c["rule"], radius=radius)
                # Code du plan, en haut à gauche de l'image.
                code = sh.code
                tw = fonts.width(code, "semibold", CODE_PT)
                lh = CODE_PT * PT * 1.25
                surf.rect(cx + CODE_OFF, cy + CODE_OFF, tw + 2 * CODE_PAD_X, lh, fill=c["codeBackground"], stroke=c["rule"], radius=radius)
                surf.text(cx + CODE_OFF + CODE_PAD_X, cy + CODE_OFF + lh / 2 + CODE_PT * PT * 0.36, code, "semibold", CODE_PT, c["code"])
                runs = [(t, "semibold" if bold else "regular") for t, bold in cut.caption_parts(seq, sh)]
                draw_caption(surf, fonts, runs, cx + CAP_PAD_X, cy + frame_h + CAP_PAD_Y, card_w - 2 * CAP_PAD_X, c["ink"])
            if da.get("footer", True) and p.get("footer", True) is not False and foot:
                tw = fonts.width(foot, "regular", FOOT_PT)
                surf.text((pw - tw) / 2, ph - PAD_Y - FOOT / 2 + FOOT_PT * PT * 0.36, foot, "regular", FOOT_PT, c["footer"])
        surf.finish()
    return len(pages), n, L, o


def main(argv=None):
    ap = argparse.ArgumentParser(description="Storyboard : JSON → planches PDF / PNG")
    ap.add_argument("json")
    ap.add_argument("--pdf")
    ap.add_argument("--png", help="motif des images, ex. 'planche-{n}.png'")
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--per-sheet", type=int, choices=PER_SHEET)
    ap.add_argument("--orientation", choices=["landscape", "portrait"])
    ap.add_argument("--sequences", help="numéros des séquences à garder, séparés par des virgules")
    ap.add_argument("--da", help="direction artistique (JSON)")
    ap.add_argument("--choices", action="store_true", help="affiche les nombres de cases possibles et quitte")
    a = ap.parse_args(argv)
    with open(a.json, encoding="utf-8") as f:
        cut = Cut(json.load(f), os.path.dirname(os.path.abspath(a.json)))
    ratio = aspect_ratio(cut.project.get("format"))
    if a.choices:
        for o in ("landscape", "portrait"):
            print(o, sheet_choices(ratio, o))
        return
    if not (a.pdf or a.png):
        ap.error("indiquer --pdf ou --png")
    da = load_da(a.da)
    fonts = Fonts(da.get("fonts"), os.path.dirname(os.path.abspath(a.da)) if a.da else ".")
    if fonts.fallback:
        print("Avertissement : police introuvable, Helvetica utilisée à la place.", file=sys.stderr)
    o = a.orientation or cut.project.get("orientation") or ("portrait" if ratio < 1 else "landscape")
    pw, ph = (A4["short"], A4["long"]) if o == "portrait" else (A4["long"], A4["short"])
    surfaces = []
    if a.pdf:
        surfaces.append(PdfSurface(a.pdf, pw, ph, fonts, f"{cut.project.get('title', '')} — storyboard"))
    if a.png:
        surfaces.append(PngSurface(a.png, pw, ph, fonts, a.dpi))
    only = set(s.strip() for s in a.sequences.split(",")) if a.sequences else None
    pages, n, L, o = render(cut, da, surfaces, a.per_sheet, o, only)
    print(f"{pages} planche(s), {n} cases par feuille ({L['cols']}×{L['rows']}, {o})")
    if a.pdf:
        print(a.pdf)
    for s in surfaces:
        for fpath in getattr(s, "files", []):
            print(fpath)


if __name__ == "__main__":
    main()
