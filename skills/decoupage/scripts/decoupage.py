#!/usr/bin/env python3
"""Découpage technique : JSON → PDF (A4 paysage), PNG (une image par page) et XLSX.

Règles techniques fixes, reprises de Découpage Studio (ExportTable, xlsx.ts, merge.ts, pagination.ts).
La direction artistique (polices, couleurs, fonds, titre) se règle avec --da da.json.

  python3 decoupage.py projet.json --pdf out.pdf --xlsx out.xlsx [--png 'page-{n}.png'] [--da da.json]
  python3 decoupage.py --blank --pdf modele.pdf --xlsx modele.xlsx        # modèle vierge, sans espacement
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from cut_model import (Cut, DEFAULT_COLUMNS, clean_cuts, column_label, column_widths, date_fr,  # noqa: E402
                       normalize_columns, paginate, slice_merges)
from render import PT, PX, Fonts, PdfSurface, PngSurface, wrap  # noqa: E402

# --- Règles fixes (ExportTable.module.css, ExportTable.tsx, PrintPage.tsx) -------------------
PAPER = {"A4": (297.0, 210.0), "A3": (420.0, 297.0)}
PAD_X = 12.0          # marges latérales
PAD_Y = 9.0           # marge haute et basse de chaque page
SAFETY = 12.0         # marge de sécurité en bas de page (impression de l'application)
FOOTER_H = 10.0       # bande du pied de page
BODY_PT, LINE = 8.5, 1.2
CELL_PAD_Y, CELL_PAD_X = 1.6, 1.2
HEAD_PT = 9.0
HEAD_PAD_Y, HEAD_PAD_X = 1.8, 1.0
SPACER = 4.2          # ligne d'espacement après chaque séquence
SPACER_INK = 2.5      # variante économie d'encre
TITLE_PT, TITLE_GAP, TITLE_TRACK = 8.0, 2.5, 0.12
FOOT_PT = 8.0
LONG_TEXT = 30        # cleanCuts : une fusion plus longue empêche de couper dans la séquence

# Graisses par colonne (rendu de l'application) : 600 par défaut, 400 pour valeur/angle/mouvement/action,
# 700 pour focale et ouverture, 700 italique pour la TC.
BODY_WEIGHT = {"value": "regular", "angle": "regular", "movement": "regular", "action": "regular",
               "focal": "bold", "aperture": "bold", "tc": "bolditalic"}

# --- Direction artistique par défaut : sobre, noir / gris / blanc -----------------------------
DEFAULT_DA = {
    "title": "Découpage technique",
    "fonts": {},
    "colors": {"background": "#ffffff", "ink": "#111111", "title": "#111111", "border": "#1a1a1a",
               "headerBackground": "#f2f2f2", "spacerBackground": None, "footer": "#000000", "columns": {}},
    "inkSaver": False,
    "excelFont": "Inter",
}


def load_da(path: str | None) -> dict:
    da = json.loads(json.dumps(DEFAULT_DA))
    if path:
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(da.get(k), dict):
                da[k].update(v)
            else:
                da[k] = v
    c = da["colors"]
    c["spacerBackground"] = c.get("spacerBackground") or c["headerBackground"]
    return da


class Layout:
    def __init__(self, fonts: Fonts, columns, table_w: float):
        self.fonts = fonts
        self.columns = columns
        widths = column_widths(columns)
        self.col_w = {c: widths[c] / 100 * table_w for c in columns}
        self.col_x = {}
        x = 0.0
        for c in columns:
            self.col_x[c] = x
            x += self.col_w[c]
        self.body_line = BODY_PT * PT * LINE
        self.min_row = self.body_line + 2 * CELL_PAD_Y

    def lines(self, col: str, text: str):
        if not text:
            return []
        weight = BODY_WEIGHT.get(col, "semibold")
        if col == "number":  # N° : une seule ligne (white-space: nowrap)
            return [text]
        return wrap(self.fonts, text, weight, BODY_PT, self.col_w[col] - 2 * CELL_PAD_X)

    def need(self, col: str, text: str) -> float:
        return max(1, len(self.lines(col, text))) * self.body_line + 2 * CELL_PAD_Y

    def head(self):
        """Intitulés : coupure entre les mots seulement ; un mot qui ne tient pas fait rétrécir l'intitulé."""
        out, h = {}, 0.0
        for c in self.columns:
            label = column_label(c)
            weight = "bolditalic" if c == "tc" else "semibold"
            room = self.col_w[c] - 2 * HEAD_PAD_X
            size = HEAD_PT
            for _ in range(12):
                if max(self.fonts.width(w, weight, size) for w in label.split()) <= room + 0.1 or size <= 5:
                    break
                size *= 0.92
            lines = wrap(self.fonts, label, weight, size, room, hyphen=False)
            out[c] = (lines, weight, size)
            h = max(h, len(lines) * size * PT * LINE + 2 * HEAD_PAD_Y)
        return out, h

    def row_heights(self, n_rows: int, merges) -> list[float]:
        """Hauteurs de lignes : chaque ligne tient ses cellules simples ; une cellule fusionnée trop
        haute pour ses lignes répartit le manque également sur elles (comme le moteur de tableau)."""
        hs = [self.min_row] * n_rows
        multi = []
        for c in self.columns:
            for start, span, value in merges.get(c, []):
                need = self.need(c, value)
                if span == 1:
                    hs[start] = max(hs[start], need)
                else:
                    multi.append((span, start, need))
        for span, start, need in sorted(multi):
            have = sum(hs[start:start + span])
            if need > have:
                for i in range(start, start + span):
                    hs[i] += (need - have) / span
        return hs


def build_pages(cut: Cut, lay: Layout, avail: float, first_offset: float):
    seqs = [s for s in cut.sequences if s.shots]
    merges = [cut.merges(s) for s in seqs]
    heights = [lay.row_heights(len(s.shots), m) for s, m in zip(seqs, merges)]
    cuts = [clean_cuts(m, lay.columns, len(s.shots), LONG_TEXT) for s, m in zip(seqs, merges)]
    # Texte d'une fusion répété seul en haut de page : la première ligne de la page peut grandir.
    extra = []
    for s, m, hs in zip(seqs, merges, heights):
        e = [0.0] * len(hs)
        for c in lay.columns:
            for start, span, value in m.get(c, []):
                if span < 2:
                    continue
                need = lay.need(c, value)
                for i in range(start + 1, start + span):
                    e[i] = max(e[i], need - hs[i])
        extra.append(e)
    gap = SPACER_INK if lay.ink_saver else SPACER
    pages = paginate(heights, avail, gap=gap, first_offset=first_offset, cuttable=cuts, start_extra=extra)
    return seqs, merges, pages


def draw_table_page(surf, cut, lay: Layout, da, x0, y0, head, head_h, slices, seqs, merges, show_title, title_h):
    col = da["colors"]
    ink_saver = lay.ink_saver
    y = y0
    if show_title and da.get("title"):
        title = str(da["title"]).upper()
        size = float(da.get("titleSize", TITLE_PT))
        surf.text(x0, y + size * PT * 0.8, title, "semibold", size, col["title"], char_space=TITLE_TRACK * size * PT)
        y += title_h
    border = col["border"]
    # En-tête de colonnes (répété sur chaque page).
    labels, _ = head
    for c in lay.columns:
        x, w = x0 + lay.col_x[c], lay.col_w[c]
        if not ink_saver:
            surf.rect(x, y, w, head_h, fill=col["headerBackground"])
        surf.rect(x, y, w, head_h, stroke=border)
        lines, weight, size = labels[c]
        lh = size * PT * LINE
        ty = y + (head_h - len(lines) * lh) / 2
        color = col["columns"].get(c, col["ink"])
        for k, ln in enumerate(lines):
            tw = lay.fonts.width(ln, weight, size)
            surf.text(x + (w - tw) / 2, ty + k * lh + lh / 2 + size * PT * 0.36, ln, weight, size, color)
    if ink_saver:
        surf.line(x0, y + head_h, x0 + sum(lay.col_w.values()), y + head_h, border, width=2 * PX)
    y += head_h
    table_w = sum(lay.col_w.values())
    for si, frm, to in slices:
        seq, m = seqs[si], merges[si]
        sm = slice_merges(m, lay.columns, frm, to)
        hs = lay.row_heights(to - frm, sm)
        tops = [y]
        for h in hs:
            tops.append(tops[-1] + h)
        for c in lay.columns:
            weight = BODY_WEIGHT.get(c, "semibold")
            color = col["columns"].get(c, col["ink"])
            for start, span, value in sm.get(c, []):
                cy, ch = tops[start], tops[start + span] - tops[start]
                x, w = x0 + lay.col_x[c], lay.col_w[c]
                surf.rect(x, cy, w, ch, stroke=border)
                lines = lay.lines(c, value)
                ty = cy + (ch - len(lines) * lay.body_line) / 2
                for k, ln in enumerate(lines):
                    tw = lay.fonts.width(ln, weight, BODY_PT)
                    surf.text(x + (w - tw) / 2, ty + k * lay.body_line + lay.body_line / 2 + BODY_PT * PT * 0.36, ln, weight, BODY_PT, color)
        y = tops[-1]
        if to == len(seq.shots):
            gap = SPACER_INK if ink_saver else SPACER
            if ink_saver:
                surf.line(x0, y + gap, x0 + table_w, y + gap, border)
            else:
                surf.rect(x0, y, table_w, gap, fill=col["spacerBackground"], stroke=border)
            y += gap
    return y


def render_cut(cut: Cut, da: dict, surfaces, paper="A4", orientation="landscape", footer=None):
    pw, ph = PAPER[paper]
    if orientation == "portrait":
        pw, ph = ph, pw
    footer = cut.project.get("footer", True) if footer is None else footer
    fonts = surfaces[0].fonts
    lay = Layout(fonts, cut.columns, pw - 2 * PAD_X)
    lay.ink_saver = bool(da.get("inkSaver"))
    head = lay.head()
    head_h = head[1]
    page_h = ph - (FOOTER_H if footer else 0) - SAFETY
    avail = page_h - 2 * PAD_Y - head_h - 4 * PX
    title_h = (float(da.get("titleSize", TITLE_PT)) * PT + TITLE_GAP) if da.get("title") else 0
    seqs, merges, pages = build_pages(cut, lay, avail, title_h)
    pages = pages or [[]]
    p = cut.project
    foot_text = " · ".join(x for x in [str(p.get("title") or "").strip(), str(p.get("version") or "").strip(), date_fr(p.get("date"))] if x)
    for surf in surfaces:
        for i, slices in enumerate(pages):
            surf.page(da["colors"]["background"])
            draw_table_page(surf, cut, lay, da, PAD_X, PAD_Y, head, head_h, slices, seqs, merges, i == 0, title_h)
            if footer:
                t = f"{foot_text} · page {i + 1} / {len(pages)}" if foot_text else f"page {i + 1} / {len(pages)}"
                tw = fonts.width(t, "semibold", FOOT_PT)
                surf.text((pw - tw) / 2, ph - FOOTER_H / 2 + FOOT_PT * PT * 0.36, t, "semibold", FOOT_PT, da["colors"]["footer"])
        surf.finish()
    return len(pages)


def render_blank(da: dict, surfaces, columns, paper="A4", orientation="landscape", pages=1, row_mm=None, footer=False, project=None):
    """Modèle vierge : en-tête et lignes vides jusqu'en bas de chaque page, sans numéro ni espacement."""
    pw, ph = PAPER[paper]
    if orientation == "portrait":
        pw, ph = ph, pw
    fonts = surfaces[0].fonts
    lay = Layout(fonts, columns, pw - 2 * PAD_X)
    lay.ink_saver = bool(da.get("inkSaver"))
    head, head_h = lay.head()
    row_h = row_mm or lay.min_row * 2
    col = da["colors"]
    title_h = (float(da.get("titleSize", TITLE_PT)) * PT + TITLE_GAP) if da.get("title") else 0
    bottom = ph - PAD_Y - (FOOTER_H if footer else 0)
    for surf in surfaces:
        for i in range(pages):
            surf.page(col["background"])
            y = draw_table_page(surf, None, lay, da, PAD_X, PAD_Y, (head, head_h), head_h, [], [], [], i == 0, title_h)
            while y + row_h <= bottom + 1e-6:
                for c in columns:
                    surf.rect(PAD_X + lay.col_x[c], y, lay.col_w[c], row_h, stroke=col["border"])
                y += row_h
            if footer:
                t = f"page {i + 1} / {pages}"
                tw = fonts.width(t, "semibold", FOOT_PT)
                surf.text((pw - tw) / 2, ph - FOOTER_H / 2 + FOOT_PT * PT * 0.36, t, "semibold", FOOT_PT, col["footer"])
        surf.finish()


# --- Excel (features/export/xlsx.ts) ------------------------------------------------------------
XL_TOTAL_WIDTH = 190  # largeur totale en caractères Excel (A4 paysage)


def _argb(c):
    return "FF" + (c or "#000000").lstrip("#").upper()


def write_xlsx(cut: Cut | None, da: dict, path: str, columns=None, blank_rows=0, paper="A4"):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.properties import PageSetupProperties

    columns = columns or cut.columns
    col = da["colors"]
    font_name = da.get("excelFont") or "Inter"
    bg, head_bg, ink, title_c = col["background"], col["headerBackground"], col["ink"], col["title"]
    side = Side(style="thin", color=_argb(col["border"] if col["border"] else "#000000"))
    border = Border(top=side, left=side, bottom=side, right=side)
    fill = lambda c: PatternFill("solid", fgColor=_argb(c))  # noqa: E731
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Découpage"
    p = (cut.project if cut else {}) or {}
    wb.properties.title = f"{p.get('title', '')} — découpage technique".strip(" —")
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = 8 if paper == "A3" else 9
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = ws.page_margins.right = ws.page_margins.top = ws.page_margins.bottom = 0.47
    ws.page_margins.header = ws.page_margins.footer = 0.2
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = _argb(head_bg)[2:]
    if cut and p.get("footer", True) is not False:
        amp = lambda t: str(t or "").replace("&", "&&")  # noqa: E731
        ws.oddFooter.left.text = f"{amp(p.get('title'))} · {amp(p.get('version'))}"
        ws.oddFooter.right.text = "page &P / &N"
    widths = column_widths(columns)
    for i, c in enumerate(columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(4, widths[c] / 100 * XL_TOTAL_WIDTH)

    # Ligne 1 : titre (film et version), fusionné sur toute la largeur.
    film = " · ".join(x for x in [str(p.get("title") or "").strip(), str(p.get("version") or "").strip()] if x)
    base_title = da.get("title") or "Découpage technique"
    ws.append([f"{base_title} — {film}" if film else base_title])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(columns))
    ws.row_dimensions[1].height = 42
    ws.cell(1, 1).font = Font(name=font_name, size=26, bold=True, color=_argb(title_c))
    ws.cell(1, 1).alignment = Alignment(horizontal="left", vertical="center")
    for c in range(1, len(columns) + 1):
        ws.cell(1, c).fill = fill(bg)
    # Ligne 2 : intitulés, répétés à l'impression.
    ws.append([column_label(c) for c in columns])
    ws.row_dimensions[2].height = 22
    for i, c in enumerate(columns, 1):
        cell = ws.cell(2, i)
        cell.fill = fill(head_bg)
        cell.border = border
        cell.alignment = center
        cell.font = Font(name=font_name, size=10, bold=True, italic=c == "tc", color=_argb(col["columns"].get(c, ink)))
    ws.print_title_rows = "2:2"
    ws.freeze_panes = "A3"

    def style_row(r, values=None):
        for i, c in enumerate(columns, 1):
            cell = ws.cell(r, i)
            if values is not None:
                v = values[i - 1]
                cell.value = int(v) if c == "number" and v.isdigit() else v
            cell.fill = fill(bg)
            cell.border = border
            cell.alignment = center
            cell.font = Font(name=font_name, size=9, bold=True, italic=c == "tc", color=_argb(col["columns"].get(c, ink)))

    if blank_rows:
        for _ in range(blank_rows):
            r = ws.max_row + 1
            ws.append([""] * len(columns))
            ws.row_dimensions[r].height = 30
            style_row(r)
        wb.save(path)
        return

    chars_per_line = lambda c: max(4, widths[c] / 100 * XL_TOTAL_WIDTH * 1.1)  # noqa: E731

    def needed(c, text):
        import math
        n = sum(max(1, math.ceil(len(line) / chars_per_line(c))) for line in str(text).split("\n"))
        return n * 12.5 + 8

    for seq in cut.sequences:
        if not seq.shots:
            continue
        merges = cut.merges(seq, columns)
        starts = []
        for sh in seq.shots:
            r = ws.max_row + 1
            starts.append(r)
            ws.append([""] * len(columns))
            style_row(r, [sh.cells.get(c, "") for c in columns])
        # Hauteur : assez pour le texte le plus long, réparti sur les lignes qu'il couvre.
        for i, sh in enumerate(seq.shots):
            need = 30
            for c in columns:
                span = None if cut.no_merge else next((s for s in merges[c] if s[0] <= i < s[0] + s[1]), None)
                text = span[2] if span else sh.cells.get(c, "")
                n = span[1] if span else 1
                need = max(need, needed(c, text) / n)
            ws.row_dimensions[starts[i]].height = min(400, round(need))
        if not cut.no_merge:
            for ci, c in enumerate(columns, 1):
                for start, span, _ in merges[c]:
                    if span > 1:
                        ws.merge_cells(start_row=starts[start], start_column=ci, end_row=starts[start + span - 1], end_column=ci)
        # Ligne d'espacement après chaque séquence.
        r = ws.max_row + 1
        ws.append([""] * len(columns))
        ws.row_dimensions[r].height = 12
        for i in range(1, len(columns) + 1):
            ws.cell(r, i).fill = fill(col["spacerBackground"])
            ws.cell(r, i).border = border

    reg = wb.create_sheet("Registre")
    reg.append(["N°", "Séquence", "Plans", "Durée"])
    for c, w in zip("ABCD", (6, 30, 7, 13)):
        reg.column_dimensions[c].width = w
    for c in range(1, 5):
        reg.cell(1, c).font = Font(name=font_name, bold=True)
    for seq in cut.sequences:
        tc = seq.shots[0].cells.get("tc", "") if seq.shots and cut.settings["tcMode"] == "cumulatif" and cut.settings["tcGranularity"] == "sequence" else ""
        reg.append([seq.number, seq.label, len(seq.shots), tc])
    wb.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Découpage technique : JSON → PDF / PNG / XLSX")
    ap.add_argument("json", nargs="?", help="découpage au format commun (voir SKILL.md)")
    ap.add_argument("--pdf")
    ap.add_argument("--xlsx")
    ap.add_argument("--png", help="motif des images, ex. 'page-{n}.png'")
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--da", help="direction artistique (JSON)")
    ap.add_argument("--paper", choices=["A4", "A3"], default=None)
    ap.add_argument("--portrait", action="store_true")
    ap.add_argument("--no-footer", action="store_true")
    ap.add_argument("--blank", action="store_true", help="modèle vierge sans numéro ni espacement")
    ap.add_argument("--pages", type=int, default=1, help="modèle vierge : nombre de pages PDF")
    ap.add_argument("--rows", type=int, default=500, help="modèle vierge : lignes Excel")
    ap.add_argument("--row-mm", type=float, default=None, help="modèle vierge : hauteur de ligne (mm)")
    ap.add_argument("--columns", help="modèle vierge : colonnes, séparées par des virgules")
    a = ap.parse_args(argv)
    if not (a.pdf or a.xlsx or a.png):
        ap.error("indiquer au moins --pdf, --xlsx ou --png")
    da = load_da(a.da)
    base = os.path.dirname(os.path.abspath(a.da)) if a.da else "."
    fonts = Fonts(da.get("fonts"), base)
    if fonts.fallback:
        print("Avertissement : police introuvable, Helvetica utilisée à la place.", file=sys.stderr)
    orient = "portrait" if a.portrait else "landscape"

    if a.blank:
        cut = Cut(json.load(open(a.json, encoding="utf-8"))) if a.json else None
        columns = normalize_columns(a.columns.split(",")) if a.columns else (cut.columns if cut else list(DEFAULT_COLUMNS))
        paper = a.paper or "A4"
        pw, ph = PAPER[paper] if orient == "landscape" else PAPER[paper][::-1]
        surfaces = []
        if a.pdf:
            surfaces.append(PdfSurface(a.pdf, pw, ph, fonts, "Découpage technique — modèle"))
        if a.png:
            surfaces.append(PngSurface(a.png, pw, ph, fonts, a.dpi))
        if surfaces:
            render_blank(da, surfaces, columns, paper, orient, a.pages, a.row_mm, footer=False)
        if a.xlsx:
            write_xlsx(None, da, a.xlsx, columns=columns, blank_rows=a.rows, paper=paper)
        for s in surfaces:
            print(getattr(s, "files", None) or a.pdf)
        if a.xlsx:
            print(a.xlsx)
        return

    if not a.json:
        ap.error("fichier JSON requis (ou --blank)")
    with open(a.json, encoding="utf-8") as f:
        cut = Cut(json.load(f), os.path.dirname(os.path.abspath(a.json)))
    paper = a.paper or cut.project.get("paper") or "A4"
    pw, ph = PAPER[paper] if orient == "landscape" else PAPER[paper][::-1]
    footer = False if a.no_footer else None
    surfaces = []
    title = f"{cut.project.get('title', '')} — découpage technique"
    if a.pdf:
        surfaces.append(PdfSurface(a.pdf, pw, ph, fonts, title))
    if a.png:
        surfaces.append(PngSurface(a.png, pw, ph, fonts, a.dpi))
    if surfaces:
        n = render_cut(cut, da, surfaces, paper, orient, footer)
        print(f"{n} page(s)")
        if a.pdf:
            print(a.pdf)
        for s in surfaces:
            for fpath in getattr(s, "files", []):
                print(fpath)
    if a.xlsx:
        if a.no_footer:
            cut.project["footer"] = False
        write_xlsx(cut, da, a.xlsx, paper=paper)
        print(a.xlsx)


if __name__ == "__main__":
    main()
