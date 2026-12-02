"""Modèle du découpage (port fidèle de src/domain de Découpage Studio).

Lecture du JSON commun aux skills « decoupage-technique » et « storyboard », textes des cellules,
numérotation, minutage et fusions verticales. Aucune dépendance hors bibliothèque standard.
Ce fichier est identique dans skills/decoupage/scripts et skills/storyboard/scripts.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------------------------
# Texte (src/domain/text.ts)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if not ("̀" <= c <= "ͯ"))
    return re.sub(r"\s+", " ", s.lower()).strip()


def canon(s: str) -> str:
    s = fold(s)
    s = re.sub(r"\btrav(?:e)?l(?:l)?ing\b", "trav", s)
    s = s.replace(".", " ")
    s = re.sub(r"[-–]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def merge_key(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def capitalize_first(s: str) -> str:
    if s and s[0].isalpha():
        return s[0].upper() + s[1:]
    return s


def count_words(s: str | None) -> int:
    if not s:
        return 0
    s = re.sub(r"\[Rép[^\]]*\]\.?", " ", s)
    return len([w for w in s.split() if any(c.isalnum() for c in w)])


# ---------------------------------------------------------------------------------------------
# Vocabulaire (src/domain/vocabulary.ts) : libellés longs des valeurs, ordre des angles.

def _e(key, short, long, abbr=None, aliases=()):
    return {"key": key, "short": short, "long": long, "abbr": abbr, "aliases": list(aliases)}


SHOT_VALUES = [
    _e("general", "Général", "Plan général", "PG", ["large", "grand ensemble"]),
    _e("ensemble", "Ensemble", "Plan d'ensemble", "PE"),
    _e("moyen", "Moyen", "Plan moyen (en pied)", "PM", ["pied", "plein pied"]),
    _e("italien", "Italien", "Plan italien", "PI", ["genoux"]),
    _e("americain", "Américain", "Plan américain", "PA", ["mi-cuisse"]),
    _e("taille", "Taille", "Plan taille", "PT", ["mi-corps"]),
    _e("rapproche", "Rapproché", "Plan rapproché poitrine", "PRP", ["poitrine", "épaules"]),
    _e("gros_plan", "Gros plan", "Gros plan", "GP", ["visage"]),
    _e("tres_gros_plan", "Très GP", "Très gros plan", "TGP", ["détail visage", "yeux"]),
    _e("insert", "Insert", "Insert", "INS", ["détail", "objet"]),
]
AXES = [
    _e("face", "Face", "Face", None, ["de face"]),
    _e("trois_quarts_face", "3/4 Face", "Trois-quarts face", "3/4F", ["trois quarts face", "3/4"]),
    _e("trois_quarts_face_gauche", "3/4 Face gauche", "Trois-quarts face gauche", "3/4FG", ["trois quarts face gauche"]),
    _e("trois_quarts_face_droit", "3/4 Face droit", "Trois-quarts face droit", "3/4FD", ["trois quarts face droit", "3/4 face droite"]),
    _e("profil", "Profil", "Profil (côté à préciser)"),
    _e("profil_gauche", "Profil gauche", "Profil gauche"),
    _e("profil_droit", "Profil droit", "Profil droit"),
    _e("trois_quarts_dos", "3/4 Dos", "Trois-quarts dos", "3/4D", ["trois quarts dos"]),
    _e("trois_quarts_dos_gauche", "3/4 Dos gauche", "Trois-quarts dos gauche", "3/4DG", ["trois quarts dos gauche"]),
    _e("trois_quarts_dos_droit", "3/4 Dos droit", "Trois-quarts dos droit", "3/4DD", ["trois quarts dos droit", "3/4 dos droite"]),
    _e("dos", "Dos", "Dos", None, ["de dos"]),
]
HEIGHTS = [
    _e("hauteur_regard", "Hauteur regard", "Hauteur regard", "HR", ["hauteur yeux", "neutre"]),
    _e("plongee", "Plongée", "Plongée", None, ["plonge", "plongé"]),
    _e("contre_plongee", "Contre-plongée", "Contre-plongée", "CP", ["contre plongee", "contre plongé"]),
    _e("top_shot", "Top shot", "Top shot (plongée totale)", None, ["plongee totale", "vue du dessus", "zenithal"]),
    _e("low_angle", "Low angle", "Low angle (caméra au sol)", None, ["camera au sol", "ras du sol"]),
]


def _terms(entry):
    return [t for t in [entry["short"], entry["long"], entry["abbr"] or "", *entry["aliases"]] if t]


def match_vocab(token: str, entries):
    t = canon(token)
    if not t:
        return None
    for entry in entries:
        if any(canon(x) == t for x in _terms(entry)):
            return entry
    return None


def value_label(value: str, style: str) -> str:
    if style != "long":
        return value or ""
    m = match_vocab(value or "", SHOT_VALUES)
    return (m and m["long"]) or (value or "")


def angle_kind(token: str):
    m = match_vocab(token, AXES + HEIGHTS)
    if not m:
        return None
    return "axis" if m in AXES else "height"


def order_angles(tokens):
    def rank(t):
        if "→" in t:
            return 0
        k = angle_kind(t)
        return 0 if k == "axis" else 1 if k == "height" else 3
    return [t for _, _, t in sorted((rank(t), i, t) for i, t in enumerate(tokens))]


def render_tokens(tokens, sep=", ") -> str:
    clean = [t.strip() for t in tokens if t and t.strip()]
    return capitalize_first(sep.join(clean)) if clean else ""


def as_tokens(v) -> list[str]:
    """Liste de jetons ; une chaîne « a, b » ou « a + b » est découpée comme à la saisie."""
    if v is None:
        return []
    if isinstance(v, list):
        return [re.sub(r"\s+", " ", str(t)).strip() for t in v if str(t).strip()]
    return [re.sub(r"\s+", " ", t).strip() for t in re.split(r"[,+]", str(v)) if t.strip()]


def token_sep(v) -> str:
    if isinstance(v, str) and "+" in v and "," not in v:
        return " + "
    return ", "


def is_zoom(movement) -> bool:
    return any("zoom" in fold(m) for m in movement)


# ---------------------------------------------------------------------------------------------
# Focale, ouverture, TC (focal.ts, timecode.ts)


def parse_focal(f):
    """50 · "50" · "50mm" · "24-70" · "24 → 70" · {"from":24,"to":70} → (from, to)."""
    if f is None or f == "":
        return (None, None)
    if isinstance(f, dict):
        return (f.get("from"), f.get("to"))
    if isinstance(f, (int, float)):
        return (f, None)
    nums = re.findall(r"\d+(?:[.,]\d+)?", str(f))
    nums = [float(n.replace(",", ".")) for n in nums]
    nums = [int(n) if n == int(n) else n for n in nums]
    if len(nums) >= 2:
        return (nums[0], nums[1])
    return (nums[0], None) if nums else (None, None)


def format_focal(frm, to, zoom: bool) -> str:
    if zoom and frm is not None and to is not None:
        return f"{frm} → {to}mm"
    if frm is not None:
        return f"{frm}mm"
    if zoom and to is not None:
        return f"→ {to}mm"
    return ""


def format_aperture(n) -> str:
    if not n:
        return ""
    if isinstance(n, str):
        m = re.search(r"\d+(?:[.,]\d+)?", n)
        if not m:
            return n
        n = float(m.group(0).replace(",", "."))
    s = str(int(n)) if float(n) == int(n) else str(n)
    return f"f/{s.replace('.', ',')}"


def format_tc(total_sec) -> str:
    sec = max(0, int(math.floor(float(total_sec) + 0.5)))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def parse_tc(inp):
    """Saisie tolérante (timecode.ts) : 30, 130, 1:30, 90s, 1m30, 1h2m, tout. → secondes | 'all' | None."""
    if isinstance(inp, (int, float)):
        return float(inp)
    raw = re.sub(r"\s+", "", str(inp or "").strip().lower())
    if not raw:
        return None
    if raw in ("tout", "all"):
        return "all"
    m = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", raw)
    if m:
        a, b, c = int(m[1]), int(m[2]), m[3]
        if c is not None:
            return a * 3600 + b * 60 + int(c) if b < 60 and int(c) < 60 else None
        return a * 60 + b if b < 60 else None
    m = re.fullmatch(r"(\d+)h(\d{1,2})", raw)
    if m and int(m[2]) < 60:
        return int(m[1]) * 3600 + int(m[2]) * 60
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)(?:m|min|'))?(?:(\d+)(?:s|\"|''|sec)?)?", raw)
    if m and (m[1] or m[2]) and re.search(r"[hm']", raw):
        return int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0)
    m = re.fullmatch(r"(\d+)(?:s|sec|\"|'')", raw)
    if m:
        return int(m[1])
    m = re.fullmatch(r"(\d+)", raw)
    if m:
        d = m[1]
        if len(d) <= 2:
            return int(d)
        s = int(d[-2:])
        return int(d[:-2]) * 60 + s if s < 60 else None
    return None


def parse_range(inp):
    raw = str(inp or "").strip()
    if not raw:
        return {}
    single = parse_tc(raw)
    if single == "all":
        return {"all": True}
    parts = [p for p in re.split(r"\s*(?:-|–|—|→|>|à)\s*", raw) if p]
    if len(parts) == 2:
        a, b = parse_tc(parts[0]), parse_tc(parts[1])
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return {"in": min(a, b), "out": max(a, b)}
        return None
    if isinstance(single, (int, float)):
        return {"in": single}
    return None


def format_range(r) -> str:
    if not r:
        return ""
    if r.get("all"):
        return "TOUT"
    if r.get("in") is not None and r.get("out") is not None:
        return f"{format_tc(r['in'])} - {format_tc(r['out'])}"
    if r.get("in") is not None:
        return format_tc(r["in"])
    return ""


# ---------------------------------------------------------------------------------------------
# Colonnes (columns.ts)

COLUMN_DEFS = {
    "sequence": ("SÉQUENCE", 16, False),
    "number": ("N°", 2.5, False),
    "subject": ("Sujet", 8, False),
    "value": ("Valeur", 7, False),
    "angle": ("Angle", 14.5, False),
    "movement": ("Mouvement de caméra", 14, False),
    "focal": ("Focale", 7.5, False),
    "action": ("Action", 23.5, False),
    "tc": ("TC MIN", 7, False),
    "aperture": ("Ouverture", 5, True),
    "dialogue": ("Dialogue", 16, True),
    "sound": ("Son", 11, True),
    "shootingDay": ("Jour", 4, True),
    "status": ("Statut", 6, True),
    "notes": ("Image", 12, True),
}
DEFAULT_COLUMNS = ["sequence", "number", "subject", "value", "angle", "movement", "focal", "action", "tc"]
# Ordre canonique : l'ouverture juste après la focale, la TC toujours en dernier.
ALL_COLUMNS = ["sequence", "number", "subject", "value", "angle", "movement", "focal", "aperture", "action",
               "dialogue", "sound", "shootingDay", "status", "notes", "tc"]
COLUMN_ALIASES = {"image": "notes", "jour": "shootingDay", "day": "shootingDay", "ouverture": "aperture",
                  "son": "sound", "statut": "status", "dialogues": "dialogue", "duree": "tc", "durée": "tc"}


def column_label(c: str) -> str:
    return COLUMN_DEFS[c][0]


def column_widths(columns) -> dict:
    total = sum(COLUMN_DEFS[c][1] for c in columns) or 1
    return {c: COLUMN_DEFS[c][1] / total * 100 for c in columns}


def normalize_columns(cols) -> list[str]:
    if not cols:
        return list(DEFAULT_COLUMNS)
    out = []
    for c in cols:
        k = COLUMN_ALIASES.get(str(c).strip().lower(), str(c).strip())
        if k not in COLUMN_DEFS:
            raise ValueError(f"Colonne inconnue : {c!r} (connues : {', '.join(ALL_COLUMNS)})")
        if k not in out:
            out.append(k)
    for must in ("sequence", "number"):
        if must not in out:
            out.insert(0 if must == "sequence" else 1, must)
    return [c for c in out if c != "tc"] + (["tc"] if "tc" in out else [])


# ---------------------------------------------------------------------------------------------
# Numérotation (numbering.ts)

CODE_FORMATS = {"3.4": "{seq}.{shot}", "3-4": "{seq}-{shot}", "3D": "{seq}{letter}",
                "{seq}.{shot}": "{seq}.{shot}", "{seq}-{shot}": "{seq}-{shot}", "{seq}{letter}": "{seq}{letter}"}


def letter_code(n: int) -> str:
    s = ""
    while n > 0:
        r = (n - 1) % 26
        s = chr(65 + r) + s
        n = (n - 1) // 26
    return s


def format_shot_code(seq_no, shot_no, fmt: str) -> str:
    fmt = CODE_FORMATS.get(fmt, "{seq}.{shot}")
    if isinstance(shot_no, str):
        return f"{seq_no}.{shot_no}" if fmt == "{seq}.{shot}" else f"{seq_no}-{shot_no}"
    if fmt == "{seq}-{shot}":
        return f"{seq_no}-{shot_no}"
    if fmt == "{seq}{letter}":
        return f"{seq_no}{letter_code(shot_no)}"
    return f"{seq_no}.{shot_no}"


# ---------------------------------------------------------------------------------------------
# Document


@dataclass
class Shot:
    raw: dict
    index: int  # position dans la séquence (0-based)
    block: str
    number: object = None  # int (dérivé) ou str (bis figé « 2A »)
    code: str = ""
    cells: dict = field(default_factory=dict)
    duration_sec: float = 0.0
    images: list = field(default_factory=list)
    merge_break: list = field(default_factory=list)


@dataclass
class Sequence:
    raw: dict
    number: object
    label: str
    shots: list
    blocks: dict  # id -> {"text","dialogue","tc","duration"}
    block_order: list


SETTINGS_DEFAULTS = {
    "tcMode": "piste", "tcGranularity": "action", "labelStyle": "court", "shotCodeFormat": "3.4",
    "actionWordsPerSecond": 2, "dialogueWordsPerSecond": 2.5, "minActionSeconds": 2,
}


class Cut:
    def __init__(self, data: dict, base_dir: str = "."):
        self.data = data
        p = dict(data.get("project") or {})
        self.project = p
        self.settings = {k: p.get(k, v) for k, v in SETTINGS_DEFAULTS.items()}
        wps = p.get("wordsPerSecond") or {}
        for k_in, k_out in (("action", "actionWordsPerSecond"), ("dialogue", "dialogueWordsPerSecond"), ("min", "minActionSeconds")):
            if k_in in wps:
                self.settings[k_out] = wps[k_in]
        self.columns = normalize_columns(data.get("columns") or p.get("columns"))
        self.never_merge = list(p.get("neverMerge") or [])
        self.no_merge = bool(p.get("noMerge"))
        self.frozen = bool(p.get("frozenNumbering") or p.get("frozen"))
        self.base_dir = base_dir
        self.sequences: list[Sequence] = []
        self._build()

    # -- construction -------------------------------------------------------------------------
    def _build(self):
        bis_base, bis_extra = 0, 0
        for si, sq in enumerate(self.data.get("sequences") or []):
            number = sq.get("number")
            if number in (None, ""):
                # Sans numéro imposé : la position ; après un numéro donné, la suite logique.
                prev = self.sequences[-1].number if self.sequences else 0
                m = re.match(r"\d+", str(prev))
                number = int(m.group(0)) + 1 if m else si + 1
            elif isinstance(number, str) and re.fullmatch(r"\d+", number.strip()):
                number = int(number)
            shots, blocks, order = [], {}, []
            prev_block = None
            for i, rs in enumerate(sq.get("shots") or []):
                bid = rs.get("actionId")
                if bid in (None, ""):
                    bid = f"__shot{i}"
                bid = str(bid)
                if bid in blocks and prev_block != bid:
                    # Un même bloc ne se reprend pas après un autre : nouvelle occurrence distincte.
                    bid = f"{bid}__{i}"
                b = blocks.setdefault(bid, {"text": None, "dialogue": None, "tc": None, "duration": None})
                if bid not in order:
                    order.append(bid)
                for k_src, k_dst in (("action", "text"), ("dialogue", "dialogue"), ("tc", "tc")):
                    if b[k_dst] in (None, "") and rs.get(k_src) not in (None, ""):
                        b[k_dst] = rs.get(k_src)
                if b["duration"] is None and rs.get("actionDuration") not in (None, ""):
                    b["duration"] = rs.get("actionDuration")
                prev_block = bid
                imgs = rs.get("images") or ([rs["image"]] if rs.get("image") else [])
                shots.append(Shot(raw=rs, index=i, block=bid, images=list(imgs), merge_break=list(rs.get("mergeBreak") or [])))
            self.sequences.append(Sequence(raw=sq, number=number, label=str(sq.get("label") or ""), shots=shots, blocks=blocks, block_order=order))
        self._number()
        self._timing()
        for seq in self.sequences:
            for sh in seq.shots:
                sh.cells = {c: self.cell_text(seq, sh, c) for c in self.columns}

    def _number(self):
        fmt = self.settings["shotCodeFormat"]
        for seq in self.sequences:
            base, extra = 0, 0
            for sh in seq.shots:
                if self.frozen:
                    n = sh.raw.get("number")
                    if n not in (None, "") and re.fullmatch(r"\d+", str(n)):
                        base, extra = int(n), 0
                        sh.number = str(base)
                    else:
                        extra += 1
                        sh.number = f"{base}{letter_code(extra)}"
                else:
                    sh.number = sh.index + 1
                sh.code = format_shot_code(seq.number, sh.number, fmt)

    # -- minutage (timing.ts) -------------------------------------------------------------------
    def _block_duration(self, b) -> float:
        if b.get("duration") not in (None, ""):
            v = parse_tc(b["duration"])
            if isinstance(v, (int, float)):
                return max(0, round(v))
        s = self.settings
        words = count_words(b.get("text")) + count_words(b.get("dialogue"))
        if words == 0:
            return 0
        raw = count_words(b.get("text")) / s["actionWordsPerSecond"] + count_words(b.get("dialogue")) / s["dialogueWordsPerSecond"]
        return round(max(s["minActionSeconds"], raw))

    def _timing(self):
        mode, gran = self.settings["tcMode"], self.settings["tcGranularity"]
        self.block_label, self.block_sec, self.seq_label = {}, {}, {}
        if mode == "piste":
            track = parse_tc(self.project.get("trackDuration")) if self.project.get("trackDuration") else None
            outs = []
            for seq in self.sequences:
                for bid in seq.block_order:
                    r = parse_range(seq.blocks[bid]["tc"]) or {}
                    seq.blocks[bid]["range"] = r
                    if r.get("out") is not None:
                        outs.append(r["out"])
            track = track if isinstance(track, (int, float)) and track else (max(outs) if outs else 0)
            for seq in self.sequences:
                for bid in seq.block_order:
                    r = seq.blocks[bid]["range"]
                    d = track if r.get("all") else (r["out"] - r["in"] if r.get("in") is not None and r.get("out") is not None else 0)
                    self.block_label[(id(seq), bid)] = format_range(r)
                    self.block_sec[(id(seq), bid)] = d
            return
        cursor = 0
        for seq in self.sequences:
            start, bc, total = cursor, cursor, 0
            for bid in seq.block_order:
                b = seq.blocks[bid]
                own = [sh for sh in seq.shots if sh.block == bid] if mode == "duree" else []
                per_shot = any(sh.raw.get("duration") not in (None, "") for sh in own)
                base = self._block_duration(b)
                if per_shot:
                    d = round(sum((_sec(sh.raw.get("duration")) if sh.raw.get("duration") not in (None, "") else base / len(own)) for sh in own))
                else:
                    d = base
                self.block_label[(id(seq), bid)] = format_range({"in": bc, "out": bc + d})
                self.block_sec[(id(seq), bid)] = d
                bc += d
                total += d
            manual = mode == "cumulatif" and gran == "sequence" and seq.raw.get("duration") not in (None, "")
            dur = round(_sec(seq.raw.get("duration"))) if manual else total
            self.seq_label[id(seq)] = format_range({"in": start, "out": start + dur})
            cursor += dur

    def shot_own_sec(self, seq: Sequence, sh: Shot) -> float:
        sharing = max(1, sum(1 for x in seq.shots if x.block == sh.block))
        if self.settings["tcMode"] == "duree":
            if sh.raw.get("duration") not in (None, ""):
                return _sec(sh.raw.get("duration"))
            return self._block_duration(seq.blocks[sh.block]) / sharing
        return self.block_sec.get((id(seq), sh.block), 0) / sharing

    def shot_tc_label(self, seq: Sequence, sh: Shot) -> str:
        mode, gran = self.settings["tcMode"], self.settings["tcGranularity"]
        if mode == "duree":
            sec = self.shot_own_sec(seq, sh)
            return format_tc(round(sec)) if sec > 0 else ""
        if mode == "cumulatif" and gran == "sequence":
            return self.seq_label.get(id(seq), "")
        return self.block_label.get((id(seq), sh.block), "")

    # -- cellules (rows.ts : cellText + exportCellText) ---------------------------------------
    def heading(self, seq: Sequence) -> str:
        return f"{seq.number}, {seq.label.upper()}"

    def movement_text(self, sh: Shot) -> str:
        mv = sh.raw.get("movement")
        return render_tokens(as_tokens(mv), sh.raw.get("movementSep") or token_sep(mv))

    def cell_text(self, seq: Sequence, sh: Shot, col: str, export: bool = True) -> str:
        r = sh.raw
        b = seq.blocks[sh.block]
        if col == "sequence":
            return self.heading(seq)
        if col == "number":
            return str(sh.number)
        if col == "subject":
            return str(r.get("subject") or "")
        if col == "value":
            return value_label(str(r.get("value") or ""), self.settings["labelStyle"])
        if col == "angle":
            return render_tokens(order_angles(as_tokens(r.get("angle"))))
        if col == "movement":
            t = self.movement_text(sh)
            return "Fixe" if export and not t.strip() else t
        if col == "focal":
            frm, to = parse_focal(r.get("focal"))
            return format_focal(frm, to, is_zoom(as_tokens(r.get("movement"))) or (to is not None and frm is not None))
        if col == "action":
            return str(b.get("text") or "")
        if col == "dialogue":
            return str(b.get("dialogue") or "")
        if col == "tc":
            return self.shot_tc_label(seq, sh)
        if col == "aperture":
            return format_aperture(r.get("aperture"))
        if col == "sound":
            return str(r.get("sound") or "")
        if col == "notes":
            return str(r.get("notes") or "")
        if col == "status":
            return str(r.get("status") or "")
        if col == "shootingDay":
            d = r.get("day", r.get("shootingDay"))
            return f"J{d}" if d not in (None, "") and str(d).isdigit() else str(d or "")
        return ""

    def caption_parts(self, seq: Sequence, sh: Shot):
        """Légende de planche (StoryboardPage) : sujet (gras) · valeur · angle · mouvement · focale · action · durée."""
        r = sh.raw
        frm, to = parse_focal(r.get("focal"))
        parts = [
            (str(r.get("subject") or ""), True),
            (value_label(str(r.get("value") or ""), self.settings["labelStyle"]), False),
            (render_tokens(order_angles(as_tokens(r.get("angle")))), False),
            (self.movement_text(sh), False),
            (format_focal(frm, to, is_zoom(as_tokens(r.get("movement"))) or (to is not None and frm is not None)), False),
            (str(seq.blocks[sh.block].get("text") or ""), False),
            (format_tc(self.shot_own_sec(seq, sh)), False),
        ]
        return [(t, bold) for t, bold in parts if t]

    # -- fusions (merge.ts) ---------------------------------------------------------------------
    def merges(self, seq: Sequence, columns=None):
        cols = columns or self.columns
        rows = [{"block": sh.block, "cells": sh.cells, "mergeBreak": sh.merge_break} for sh in seq.shots]
        return compute_merges(rows, cols, {"tcMode": self.settings["tcMode"], "tcGranularity": self.settings["tcGranularity"],
                                           "neverMerge": self.never_merge, "noMerge": self.no_merge})


def _sec(v) -> float:
    t = parse_tc(v)
    return float(t) if isinstance(t, (int, float)) else 0.0


def compute_merges(rows, columns, opts):
    """Fusion verticale des cellules d'UNE séquence (merge.ts, computeMerges). → {col: [(start, span, value)]}"""
    out = {}
    for col in columns:
        out[col] = _merge_column(rows, col, opts)
    return out


def _key_for(row, col, opts):
    if col == "sequence" and not opts.get("noMerge"):
        return "§"
    if col == "action":
        return f"#{row['block']}"
    if col == "tc" and opts.get("tcMode") == "cumulatif":
        return "§" if opts.get("tcGranularity") == "sequence" else f"#{row['block']}"
    return merge_key(row["cells"].get(col, ""))


def _merge_column(rows, col, opts):
    spans = []
    never = (opts.get("noMerge") or col == "number" or (col == "tc" and opts.get("tcMode") == "duree")
             or (col in (opts.get("neverMerge") or []) and col != "sequence"))
    prev_key = None
    for i, row in enumerate(rows):
        key = _key_for(row, col, opts)
        forced = col in (row.get("mergeBreak") or [])
        if not never and spans and key == prev_key and not forced:
            spans[-1][1] += 1
        else:
            spans.append([i, 1, row["cells"].get(col, "")])
        prev_key = key
    return [tuple(s) for s in spans]


def clean_cuts(merges, columns, n_rows, long_text=30):
    """pagination.ts cleanCuts : lignes avant lesquelles on peut couper sans traverser une fusion longue."""
    ok = [True] * (n_rows + 1)
    for c in columns:
        if c in ("sequence", "number"):
            continue
        for start, span, value in merges.get(c, []):
            if len(value.strip()) <= long_text:
                continue
            for i in range(start + 1, start + span):
                ok[i] = False
    return ok


def paginate(row_heights, page_h, gap=0.0, first_offset=0.0, cuttable=None, start_extra=None):
    """pagination.ts paginate : séquences entières si possible, coupures propres sinon. → [[(seq, from, to)]]"""
    pages = [[]]
    used = first_offset

    def new_page():
        nonlocal used
        pages.append([])
        used = 0

    for seq, rows in enumerate(row_heights):
        total = sum(rows) + gap
        if used > 0 and used + total > page_h and total <= page_h:
            new_page()
        frm = 0
        while frm < len(rows) or (len(rows) == 0 and frm == 0):
            if not rows:
                if used > 0 and used + gap > page_h:
                    new_page()
                pages[-1].append((seq, 0, 0))
                used += gap
                break
            start = frm

            def row_h(i):
                extra = (start_extra[seq][i] if start_extra else 0) if (i == start and start > 0) else 0
                return rows[i] + extra
            h, to = 0.0, frm
            while to < len(rows) and used + h + row_h(to) + (gap if to == len(rows) - 1 else 0) <= page_h + 1e-9:
                h += row_h(to)
                to += 1
            if to == frm:
                if used > 0:
                    new_page()
                    continue
                to = frm + 1
            elif to < len(rows):
                cut = cuttable[seq] if cuttable else None
                k = to
                while cut and k > frm + 1 and not cut[k]:
                    k -= 1
                if cut and cut[k]:
                    to = k
            pages[-1].append((seq, frm, to))
            used += sum(row_h(i) for i in range(frm, to)) + (gap if to == len(rows) else 0)
            frm = to
            if frm < len(rows):
                new_page()
    return [p for p in pages if p]


def slice_merges(merges, columns, frm, to):
    out = {}
    for c in columns:
        lst = []
        for start, span, value in merges.get(c, []):
            a, b = max(start, frm), min(start + span, to)
            if a < b:
                lst.append((a - frm, b - a, value))
        out[c] = lst
    return out


def load(path: str) -> Cut:
    import os
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return Cut(data, os.path.dirname(os.path.abspath(path)))


def aspect_ratio(fmt) -> float:
    if isinstance(fmt, (int, float)) and fmt > 0:
        return float(fmt)
    s = str(fmt or "16:9").strip().replace(",", ".")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[:/x×]\s*(\d+(?:\.\d+)?)", s)
    if m:
        return float(m[1]) / float(m[2])
    try:
        v = float(s)
        return v if v > 0 else 16 / 9
    except ValueError:
        return 16 / 9


MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def date_fr(s) -> str:
    """« 2026-12-02 » → « 2 décembre 2026 » ; tout autre texte est gardé tel quel ; vide → aujourd'hui."""
    import datetime
    if not s:
        d = datetime.date.today()
    else:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(s).strip())
        if not m:
            return str(s)
        d = datetime.date(int(m[1]), int(m[2]), int(m[3]))
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"
