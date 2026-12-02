#!/usr/bin/env python3
"""
Mise en page d'un scénario au modèle KIT Scenarist « Lorem ipsum » (A4, Courier Prime 12 pt,
58 lignes par page), portée fidèlement de Découpage Studio :
  src/domain/fountain.ts      (parseFountain, HEADING_RE, TRANSITION_RE)
  src/domain/screenplay.ts    (blocksFromSource, headingNumbers, parseTitlePage, isEmptyBlock, serialize)
  src/domain/fdx.ts           (lecture Final Draft -> Fountain)
  src/domain/scriptLayout.ts  (géométrie, coupe des lignes, emphase, pagination, page de garde)
  src/features/scenario/scriptExport.ts (PDF, images, Word)

Usage :
  python scenario.py entree.fountain|entree.fdx [--pdf out.pdf] [--png dossier] [--docx out.docx]
                     [--lines out.lines.txt] [--fountain out.fountain]

Dépendances : reportlab (PDF), Pillow (PNG). Le .docx est écrit directement (zip + XML), comme l'application.
"""
from __future__ import annotations

import argparse
import math
import os
import re
import sys
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(os.path.dirname(HERE), "fonts")
FONT_FILES = {
    "regular": "CourierPrime-Regular.ttf",
    "bold": "CourierPrime-Bold.ttf",
    "italic": "CourierPrime-Italic.ttf",
    "boldItalic": "CourierPrime-BoldItalic.ttf",
}

# --------------------------------------------------------------------------------------------
# Outils JS -> Python

def js_round(x: float) -> int:
    """Math.round de JavaScript (demi vers +infini)."""
    return math.floor(x + 0.5)


def to_fixed1(x: float) -> str:
    """Number.prototype.toFixed(1) (valeur binaire exacte, égalité vers le haut)."""
    d = Decimal(x)
    if d < 0:
        return "-" + to_fixed1(-x) if -x != 0 else "0.0"
    return str(d.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def upper(s: str) -> str:
    return s.upper()


def has_letter(s: str) -> bool:
    return any(c.isalpha() for c in s)


def is_upper(s: str) -> bool:
    return has_letter(s) and s == upper(s)


def js_trim(s: str) -> str:
    return s.strip()


# --------------------------------------------------------------------------------------------
# fountain.ts

HEADING_RE = re.compile(r"^(?:\d+[A-Z]?[.)-]?\s+)?(int\.?\s*/\s*ext|ext\.?\s*/\s*int|i/e|int|ext|est)(?:[.\s\-–—]|$)", re.I)
TRANSITION_RE = re.compile(r"(TO\s?:|FONDU (AU NOIR|ENCHAÎNÉ|AU BLANC)|CUT TO|COUPE FRANCHE|ENCHAÎNÉ)\s?:?\.?$")
NOTE_LINE = re.compile(r"^\s*\[\[([^\]]*)\]\]\s*$")
TITLE_START = re.compile(r"^[A-Za-zÀ-ÿ ]+:\s?")


def heading_test(t: str) -> bool:
    return HEADING_RE.search(t) is not None


def transition_test(t: str) -> bool:
    return TRANSITION_RE.search(t) is not None


def blank_boneyard(src: str) -> str:
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))
    src = re.sub(r"/\*[\s\S]*?\*/", blank, src)
    return re.sub(r"\[\[[\s\S]*?\]\]", blank, src)


@dataclass
class Element:
    type: str
    text: str
    line: int


def split_lines(src: str) -> list[str]:
    return [re.sub(r"\r$", "", raw) for raw in src.split("\n")]


def parse_fountain(source: str) -> list[Element]:
    lines = split_lines(blank_boneyard(source))
    original = split_lines(source)
    els: list[Element] = []
    i = 0
    if lines and TITLE_START.search(lines[0]) and not heading_test(lines[0]):
        while i < len(lines) and lines[i].strip() != "":
            els.append(Element("title", lines[i].strip(), i))
            i += 1
    in_dialogue = False
    while i < len(lines):
        t = lines[i].strip()
        prev_blank = i == 0 or lines[i - 1].strip() == ""
        next_line = lines[i + 1].strip() if i + 1 < len(lines) else ""
        li = i
        i += 1

        def push(type_: str, text: str):
            els.append(Element(type_, text, li))

        if t == "":
            m = NOTE_LINE.search(original[li] if li < len(original) else "")
            if m:
                push("note", m.group(1))
            in_dialogue = False
            continue
        if in_dialogue:
            push("parenthetical" if re.search(r"^\(.*\)$", t) else "dialogue", t)
            continue
        if re.search(r"^={3,}$", t):
            push("pagebreak", t)
            continue
        if t.startswith("#"):
            m = re.match(r"^#+\s*", t)
            push("section", t[len(m.group(0)):])
            continue
        if t.startswith("="):
            push("synopsis", re.sub(r"^=\s*", "", t))
            continue
        if t.startswith(">") and t.endswith("<"):
            push("centered", t[1:-1].strip())
            continue
        if (t.startswith(".") and not t.startswith("..")) or (prev_blank and heading_test(t)):
            forced = 1 if t.startswith(".") else 0
            push("heading", re.sub(r"\s*#[^#]+#\s*$", "", t[forced:]))
            continue
        if t.startswith(">") or (prev_blank and is_upper(t) and transition_test(t) and next_line == ""):
            forced = 1 if t.startswith(">") else 0
            push("transition", t[forced:].strip())
            continue
        if t.startswith("@") or (prev_blank and next_line != "" and is_upper(re.sub(r"\^$", "", re.sub(r"\(.*\)", "", t))) and not t.startswith("!")):
            forced = 1 if t.startswith("@") else 0
            name = t[forced:].strip()
            in_dialogue = True
            if name:
                push("character", name)
            continue
        forced = 1 if t.startswith("!") else 0
        push("action", t[forced:])
    return els


# --------------------------------------------------------------------------------------------
# screenplay.ts

@dataclass
class Block:
    id: str
    type: str
    text: str
    meta: Optional[str] = None


OUTLINE_TAG_RE = re.compile(r"\s*\[\[ds:([^\]]*)\]\]\s*$")
DIALOGUE_GROUP = {"character", "parenthetical", "dialogue"}
MARKER = re.compile(r"^(!|@|\.(?!\.)|>|#|=|~|\[\[|/\*)")


def is_empty_block(b: Block) -> bool:
    if b.type == "pagebreak" or (b.type == "synopsis" and b.meta):
        return False
    if b.type == "parenthetical":
        return re.sub(r"[()\s]", "", b.text) == ""
    return b.text.strip() == ""


def blocks_from_source(source: str) -> list[Block]:
    raw_lines = source.split("\n")
    groups: list[dict] = []
    for el in parse_fountain(source):
        g = groups[-1] if groups else None
        if g and el.line == g["last"] + 1 and g["type"] == el.type and el.type in ("action", "dialogue", "title"):
            g["texts"].append(el.text)
            g["last"] = el.line
            continue
        groups.append({"type": el.type, "texts": [el.text], "first": el.line, "last": el.line})
    blocks: list[Block] = []
    for k, g in enumerate(groups):
        meta = None
        if g["type"] == "synopsis":
            last = re.sub(r"\r$", "", raw_lines[g["last"]])
            m = OUTLINE_TAG_RE.search(last)
            meta = m.group(0).strip() if m else None
            text = re.sub(r"^\s*=\s*", "", OUTLINE_TAG_RE.sub("", last, count=1)).strip()
        else:
            text = "\n".join(g["texts"])
        blocks.append(Block(f"b{k}", g["type"], text, meta))
    return blocks


def heading_numbers(blocks: list[Block]) -> dict[str, int]:
    out: dict[str, int] = {}
    n = 0
    for b in blocks:
        if b.type == "heading" and not is_empty_block(b):
            n += 1
            out[b.id] = n
    return out


TITLE_ALIASES = {"titre": "Title", "title": "Title", "credit": "Credit", "crédit": "Credit", "author": "Author", "authors": "Author",
                 "auteur": "Author", "auteurs": "Author", "source": "Source", "draft date": "Draft date", "date": "Draft date", "contact": "Contact"}


def parse_title_page(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    key = ""
    for raw in text.split("\n"):
        m = re.match(r"^\s*([^:\n]{1,30}):\s*(.*)$", raw)
        if m:
            key = TITLE_ALIASES.get(m.group(1).strip().lower(), m.group(1).strip())
            out[key] = m.group(2).strip()
        elif key and raw.strip():
            out[key] = f"{out[key]}\n{raw.strip()}" if out.get(key) else raw.strip()
    return out


# Sérialisation (blocs sans texte source d'origine : cas de l'import Final Draft)

def one_line(s: str) -> str:
    return re.sub(r"\s*\n\s*", " ", s).strip()


def rule_sep(prev: str, nxt: str) -> str:
    return "\n" if prev in DIALOGUE_GROUP and nxt in ("dialogue", "parenthetical") else "\n\n"


def action_needs_force(line: str, first: bool, next_line: str) -> bool:
    t = line.strip()
    if MARKER.search(t) or re.search(r"^={3,}$", t):
        return True
    if not first:
        return False
    if heading_test(t):
        return True
    if next_line.strip() != "" and is_upper(re.sub(r"\^$", "", re.sub(r"\(.*\)", "", t))):
        return True
    return next_line.strip() == "" and is_upper(t) and transition_test(t)


def needs_cue(b: Block, prev: Optional[Block]) -> bool:
    return b.type in ("dialogue", "parenthetical") and not (prev and prev.type in DIALOGUE_GROUP)


def raw_own(b: Block, nxt: Optional[Block]) -> str:
    if b.type == "heading":
        t = upper(one_line(b.text))
        return t if heading_test(t) else "." + t
    if b.type == "character":
        t = upper(one_line(b.text))
        plain = (nxt is not None and nxt.type in ("dialogue", "parenthetical") and not is_empty_block(nxt)
                 and is_upper(re.sub(r"\^$", "", re.sub(r"\(.*\)", "", t))) and not MARKER.search(t) and not heading_test(t) and not transition_test(t))
        return t if plain else "@" + t
    if b.type == "parenthetical":
        inner = re.sub(r"^\(+|\)+$", "", one_line(b.text)).strip()
        return f"({inner})"
    if b.type == "transition":
        t = upper(one_line(b.text))
        return t if is_upper(t) and transition_test(t) and not MARKER.search(t) else "> " + t
    if b.type == "centered":
        return "> " + one_line(b.text) + " <"
    if b.type == "note":
        return "[[" + one_line(b.text) + "]]"
    if b.type == "section":
        return "# " + one_line(b.text)
    if b.type == "synopsis":
        t = one_line(b.text)
        return "= " + t + ((" " if t else "") + b.meta if b.meta else "")
    if b.type == "pagebreak":
        return "==="
    all_lines = b.text.split("\n")
    lines = [l for l in all_lines if l.strip() != "" or len(all_lines) == 1]
    raw = ""
    for i, l in enumerate(lines):
        if i:
            raw += "\n"
        if b.type == "action" and action_needs_force(l, i == 0, lines[i + 1] if i + 1 < len(lines) else ""):
            raw += "!"
        if b.type == "title":
            raw += l.strip() if (i == 0 or re.search(r"^\s*[^:\s][^:]{0,29}:", l)) else "    " + l.strip()
        else:
            raw += l
    return raw


def serialize(blocks: list[Block], trail: str = "\n") -> str:
    emitted = [b for b in blocks if not is_empty_block(b)]
    out = ""
    prev: Optional[Block] = None
    for i, b in enumerate(emitted):
        out += "" if prev is None else rule_sep(prev.type, b.type)
        own = raw_own(b, emitted[i + 1] if i + 1 < len(emitted) else None)
        out += ("@\n" + own) if needs_cue(b, prev) else own
        prev = b
    return out + trail


# --------------------------------------------------------------------------------------------
# fdx.ts (lecture)

FDX_TYPES = {"scene heading": "heading", "action": "action", "general": "action", "shot": "action", "cast list": "action",
             "character": "character", "parenthetical": "parenthetical", "dialogue": "dialogue", "lyrics": "dialogue",
             "transition": "transition", "new act": "centered", "end of act": "centered", "outline body": "synopsis"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(el, name: str):
    return [c for c in list(el) if _local(c.tag) == name]


def fdx_type(t: Optional[str]) -> str:
    k = (t or "").strip().lower()
    if re.match(r"^outline \d", k):
        return "section"
    return FDX_TYPES.get(k, "action")


def paragraph_text(p) -> str:
    runs: list[list[str]] = []
    for t in _children(p, "Text"):
        text = "".join(t.itertext()).replace("\t", " ")
        text = re.sub(r"\r\n?", "\n", text)
        if not text:
            continue
        style = (t.get("Style") or "").lower().split("+")
        marks = ("**" if "bold" in style else "") + ("*" if "italic" in style else "") + ("_" if "underline" in style else "")
        if runs and runs[-1][1] == marks:
            runs[-1][0] += text
        else:
            runs.append([text, marks])
    out = ""
    for text, marks in runs:
        if not marks or not text.strip():
            out += text
            continue
        lead = re.match(r"^\s*", text).group(0)
        trail = re.search(r"\s*$", text).group(0)
        core = text[len(lead):len(text) - len(trail)]
        out += f"{lead}{marks}{core}{marks[::-1]}{trail}"
    return out


def read_title_page(tp) -> dict[str, str]:
    out: dict[str, str] = {}
    if tp is None:
        return out
    c = _children(tp, "Content")
    content = c[0] if c else tp
    paras = [{"text": re.sub(r"[*_]", "", paragraph_text(p)).strip(), "align": (p.get("Alignment") or "Left").lower()}
             for p in content.iter() if _local(p.tag) == "Paragraph"]
    centered = [p for p in paras if p["text"] and p["align"] == "center"]
    others = [p for p in paras if p["text"] and p["align"] != "center"]
    i = 0
    if i < len(centered):
        out["Title"] = centered[i]["text"]
        i += 1
    credit = re.compile(r"^(written|screenplay|teleplay|story|by\b|écrit|ecrit|scénario|scenario|un film|d['’]après|adapt)", re.I)
    if i < len(centered) and credit.search(centered[i]["text"]) and not re.search(r"^d['’]après", centered[i]["text"], re.I):
        out["Credit"] = centered[i]["text"]
        i += 1
    authors = []
    while i < len(centered) and not re.search(r"^(d['’]après|based on|from)\b", centered[i]["text"], re.I):
        authors.append(centered[i]["text"])
        i += 1
    if authors:
        out["Author"] = "\n".join(authors)
    source = [p["text"] for p in centered[i:]]
    if source:
        out["Source"] = "\n".join(source)
    date = re.compile(r"\b(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}|janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre|january|february|march|april|may|june|july|august|september|october|november|december|draft|version|révision|revision)\b", re.I)
    dates = [p for p in others if date.search(p["text"]) and len(p["text"]) < 40]
    contact = [p for p in others if p not in dates]
    if dates:
        out["Draft date"] = "\n".join(p["text"] for p in dates)
    if contact:
        out["Contact"] = "\n".join(p["text"] for p in contact)
    return out


def fdx_to_fountain(xml: str) -> str:
    try:
        root = ET.fromstring(xml.lstrip("﻿").encode("utf-8"))
    except ET.ParseError as e:
        raise ValueError("Fichier Final Draft illisible.") from e
    if _local(root.tag) != "FinalDraft":
        raise ValueError("Fichier Final Draft illisible.")
    cs = _children(root, "Content")
    paragraphs: list[tuple[str, str]] = []

    def add(p):
        type_ = fdx_type(p.get("Type"))
        if p.get("StartsNewPage") == "Yes" and paragraphs:
            paragraphs.append(("pagebreak", ""))
        text = paragraph_text(p)
        if type_ not in ("action", "dialogue"):
            text = re.sub(r"\s*\n\s*", " ", text)
        text = re.sub(r"[^\S\n]+$", "", text, flags=re.M)
        text = re.sub(r"^\n+|\n+$", "", text)
        if not text.strip():
            return
        paragraphs.append((type_, text))
        if type_ == "heading":
            summary = " ".join(
                s for s in (re.sub(r"\s+", " ", paragraph_text(sp)).strip()
                            for prop in _children(p, "SceneProperties") for sm in _children(prop, "Summary") for sp in _children(sm, "Paragraph"))
                if s)
            if summary:
                paragraphs.append(("synopsis", summary))

    for el in (list(cs[0]) if cs else []):
        if _local(el.tag) == "Paragraph":
            add(el)
        elif _local(el.tag) == "DualDialogue":
            for p in _children(el, "Paragraph"):
                add(p)
    tps = _children(root, "TitlePage")
    title = read_title_page(tps[0] if tps else None)
    blocks = [Block(f"fdx{i}", t, x) for i, (t, x) in enumerate(paragraphs)]
    if title:
        lines = []
        for k, v in title.items():
            parts = [l.strip() for l in v.split("\n") if l.strip()]
            if parts:
                lines += [f"{k}: {parts[0]}"] + [f"    {l}" for l in parts[1:]]
        if lines:
            blocks.insert(0, Block("title", "title", "\n".join(lines)))
    return serialize(blocks, "\n")


# --------------------------------------------------------------------------------------------
# scriptLayout.ts

CW = (1228 / 2048) * 12


class P:  # SCRIPT_PAGE
    w = 595.28
    h = 841.89
    firstBaseline = 77.7
    lineH = 12.1
    lines = 58
    fontSize = 12
    cw = CW
    pageNumberBaseline = 46.2
    right = 547.2
    sceneNumberRight = 98


COLUMNS = {
    "heading": {"x": 108, "chars": 61, "upper": True},
    "action": {"x": 108, "chars": 61},
    "character": {"x": 252.4, "chars": 38, "upper": True},
    "parenthetical": {"x": 210, "chars": 26},
    "dialogue": {"x": 181.6, "chars": 35},
    "transition": {"x": 108, "chars": 61, "align": "right", "upper": True},
    "centered": {"x": 108, "chars": 61, "align": "center"},
    "note": {"x": 108, "chars": 61},
    "section": {"x": 108, "chars": 61},
    "synopsis": {"x": 108, "chars": 61},
    "pagebreak": {"x": 108, "chars": 61},
    "title": {"x": 298.2 - 26 * CW, "chars": 52, "align": "center"},
}
NOT_PRINTED = {"note", "section", "synopsis"}
DIALOGUE_PART = {"parenthetical", "dialogue"}


def blank_lines_before(prev: Optional[str], cur: str) -> int:
    if not prev:
        return 0
    if cur in DIALOGUE_PART and (prev == "character" or prev in DIALOGUE_PART):
        return 0
    return 2 if cur == "heading" else 1


def wrap_text(text: str, chars: int) -> list[str]:
    out: list[str] = []
    for para in text.split("\n"):
        rest = re.sub(r"\s+$", "", para)
        if not rest:
            out.append("")
            continue
        while len(rest) > chars:
            cut = -1
            for i in range(chars, 0, -1):
                c = rest[i]
                p = rest[i - 1]
                if c == " ":
                    cut = i
                    break
                if p in ("-", "–", "—", "/") and i < len(rest):
                    cut = i
                    break
            if cut <= 0:
                cut = chars
            out.append(re.sub(r"\s+$", "", rest[:cut]))
            rest = re.sub(r"^ +", "", rest[cut:])
        out.append(rest)
    return out


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False


def parse_emphasis(line: str) -> list[Run]:
    runs: list[Run] = []
    st = {"bold": False, "italic": False, "underline": False}
    buf = [""]

    def flush():
        if buf[0]:
            runs.append(Run(buf[0], st["bold"], st["italic"], st["underline"]))
        buf[0] = ""

    def closes(mark: str, frm: int) -> bool:
        return line.find(mark, frm) > frm

    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if line.startswith("[[", i) and line.find("]]", i + 2) > 0:
            i = line.find("]]", i + 2) + 2
            continue
        if c == "\\" and i + 1 < n:
            buf[0] += line[i + 1]
            i += 2
            continue
        if line.startswith("***", i) and (True if (st["bold"] and st["italic"]) else closes("***", i + 3)):
            flush()
            v = not (st["bold"] and st["italic"])
            st["bold"] = st["italic"] = v
            i += 3
            continue
        if line.startswith("**", i) and (st["bold"] or closes("**", i + 2)):
            flush()
            st["bold"] = not st["bold"]
            i += 2
            continue
        if c == "*" and (st["italic"] or closes("*", i + 1)):
            flush()
            st["italic"] = not st["italic"]
            i += 1
            continue
        if c == "_" and (st["underline"] or closes("_", i + 1)):
            flush()
            st["underline"] = not st["underline"]
            i += 1
            continue
        buf[0] += c
        i += 1
    flush()
    return runs


def plain_text(line: str) -> str:
    return "".join(r.text for r in parse_emphasis(line))


def printable(text: str) -> str:
    return re.sub(r"[   ]", " ", text).replace("\t", " ")


def wrap_with_marks(text: str, chars: int) -> list[str]:
    if not re.search(r"[*_\\]", text):
        return wrap_text(text, chars)
    out: list[str] = []
    for para in text.split("\n"):
        lines = wrap_text(plain_text(para), chars)
        pos = 0
        for l in lines:
            seen = 0
            end = pos
            while end < len(para) and seen < len(l):
                c = para[end]
                if c == "\\":
                    end += 2
                    seen += 1
                    continue
                if c in ("*", "_"):
                    end += 1
                    continue
                end += 1
                seen += 1
            while end < len(para) and para[end] in ("*", "_"):
                end += 1
            out.append(para[pos:end].strip())
            pos = end
            while pos < len(para) and para[pos] == " ":
                pos += 1
    return out


def block_lines(b: Block) -> list[str]:
    col = COLUMNS[b.type]
    text = printable(upper(b.text) if col.get("upper") else b.text)
    return wrap_with_marks(text, col["chars"])


def paginate_items(items: list[tuple[str, str, int]]):
    """items : (id, type, nombre de lignes). Renvoie ({id: (page, row)}, nombre de pages)."""
    LPP = P.lines
    at: dict[str, tuple[int, int]] = {}
    s = {"page": 0, "row": 0, "prev": None}

    def new_page():
        s["page"] += 1
        s["row"] = 0
        s["prev"] = None

    def place(it):
        iid, typ, nl = it
        start = 0 if s["row"] == 0 else s["row"] + blank_lines_before(s["prev"], typ)
        if start >= LPP:
            new_page()
            start = 0
        at[iid] = (s["page"], start)
        left = nl
        r = start
        while left > LPP - r:
            left -= LPP - r
            s["page"] += 1
            r = 0
        s["row"] = r + left
        s["prev"] = typ

    def need(group, first_gap):
        n = 0
        for i, it in enumerate(group):
            n += (first_gap if i == 0 else blank_lines_before(group[i - 1][1], it[1])) + it[2]
        return n

    i = 0
    while i < len(items):
        it = items[i]
        if it[1] == "pagebreak":
            at[it[0]] = (s["page"], s["row"])
            if s["row"] > 0:
                new_page()
            i += 1
            continue
        group = [it]
        if it[1] == "character" or it[1] in DIALOGUE_PART:
            while i + 1 < len(items) and items[i + 1][1] in DIALOGUE_PART:
                i += 1
                group.append(items[i])
        needed = need(group, 0 if s["row"] == 0 else blank_lines_before(s["prev"], it[1]))
        nxt = items[i + 1] if i + 1 < len(items) else None
        if nxt and nxt[1] != "pagebreak":
            if it[1] == "heading":
                needed += blank_lines_before("heading", nxt[1]) + min(2, nxt[2])
            elif it[1] == "character" and len(group) == 1:
                needed += blank_lines_before("character", nxt[1]) + min(1, nxt[2])
        if s["row"] > 0 and s["row"] + needed > LPP and need(group, 0) <= LPP:
            new_page()
        for g in group:
            place(g)
        i += 1
    pages = s["page"] if (s["row"] == 0 and s["page"] > 0) else s["page"] + 1
    return at, pages


@dataclass
class LaidLine:
    block_id: str
    type: str
    text: str
    x: float
    row: int
    align: Optional[str] = None
    scene_number: Optional[str] = None


@dataclass
class LaidPage:
    number: int
    lines: list = field(default_factory=list)


def compute_layout(blocks: list[Block]):
    numbers = heading_numbers(blocks)
    printed = [b for b in blocks if b.type != "title" and b.type not in NOT_PRINTED and (b.type == "pagebreak" or not is_empty_block(b))]
    title_block = next((b for b in blocks if b.type == "title" and b.text.strip()), None)
    items = [(b, [] if b.type == "pagebreak" else block_lines(b)) for b in printed]
    at, count = paginate_items([(b.id, b.type, len(ls)) for b, ls in items])
    pages = [LaidPage(i + 1) for i in range(count)]
    for b, lines in items:
        if b.type == "pagebreak":
            continue
        col = COLUMNS[b.type]
        page, row = at[b.id]
        for k, text in enumerate(lines):
            if row >= P.lines:
                page += 1
                row = 0
            pages[page].lines.append(LaidLine(b.id, b.type, text, col["x"], row, col.get("align"),
                                              str(numbers[b.id]) if (b.type == "heading" and k == 0 and b.id in numbers) else None))
            row += 1
    return pages, (parse_title_page(title_block.text) if title_block else None)


def line_x(l: LaidLine) -> float:
    width = len(plain_text(l.text)) * P.cw
    if l.align == "right":
        return P.right - width
    if l.align == "center":
        col = COLUMNS[l.type]
        return col["x"] + (col["chars"] * P.cw - width) / 2
    return l.x


def baseline_of(row: int) -> float:
    return P.firstBaseline + row * P.lineH


TITLE_ROW = 16
CONTACT_ROW = 42


def title_page_layout(title: dict[str, str], up: bool = True) -> list[list[LaidLine]]:
    last = P.lines - 1
    pages: list[list[LaidLine]] = [[]]
    st = {"row": TITLE_ROW}
    col_x, chars = COLUMNS["title"]["x"], COLUMNS["title"]["chars"]

    def put(block_id, type_, text, x, align=None):
        if st["row"] >= last:
            pages.append([])
            st["row"] = 0
        pages[-1].append(LaidLine(block_id, type_, text, x, st["row"], align))
        st["row"] += 1

    def split(v):
        return [l.strip() for l in (v or "").split("\n") if l.strip()]

    def centered(f, lines, mark=lambda t: t):
        for l in lines:
            for w in wrap_text(printable(l), chars):
                put(f"title:{f}", "title", mark(w), col_x, "center")

    def blank(n):
        if st["row"] != 0:
            st["row"] = min(st["row"] + n, last)

    t = [upper(l) if up else l for l in split(title.get("Title"))]
    centered("Title", t, lambda w: f"_{w}_")
    blocks = [(f, split(title.get(f))) for f in ("Credit", "Author", "Source")]
    blocks = [(f, v) for f, v in blocks if v]
    for i, (f, v) in enumerate(blocks):
        if t or i:
            blank(3 if i == 0 else 1)
        centered(f, v)
    contact = [w for l in split(title.get("Contact")) for w in wrap_text(printable(l), COLUMNS["action"]["chars"])]
    if contact:
        page = pages[-1]
        start = max(CONTACT_ROW, st["row"] + 1 if page else 0)
        if start + len(contact) > last - 1 and start > 0 and len(contact) <= last - 1:
            pages.append([])
            st["row"] = 0
        else:
            st["row"] = start
        for l in contact:
            put("title:Contact", "action", l, COLUMNS["action"]["x"])
    foot = [w for l in split(title.get("Draft date")) + split(title.get("Copyright")) for w in wrap_text(printable(l), chars)]
    if foot:
        if st["row"] > last - len(foot):
            pages.append([])
            st["row"] = 0
        for k, l in enumerate(foot):
            pages[-1].append(LaidLine("title:foot", "title", l, col_x, last - len(foot) + 1 + k, "center"))
    return pages


@dataclass
class PrintLine:
    x: float
    y: float
    runs: list


def print_lines(page: LaidPage) -> list[PrintLine]:
    out: list[PrintLine] = []
    if page.number > 1:
        t = f"{page.number}."
        out.append(PrintLine(P.right - len(t) * P.cw, P.pageNumberBaseline, [Run(t)]))
    for l in page.lines:
        y = baseline_of(l.row)
        if l.scene_number:
            t = f"{l.scene_number}."
            out.append(PrintLine(P.sceneNumberRight - len(t) * P.cw, y, [Run(t)]))
        out.append(PrintLine(line_x(l), y, parse_emphasis(l.text)))
    return out


def title_print_pages(title: dict[str, str]) -> list[list[PrintLine]]:
    return [[PrintLine(line_x(l), baseline_of(l.row), parse_emphasis(l.text)) for l in page] for page in title_page_layout(title)]


# --------------------------------------------------------------------------------------------
# Relevé des lignes (format des fichiers src/domain/__fixtures__/kit/*.lines.txt)

def rendered_lines(source: str) -> str:
    pages, _ = compute_layout(blocks_from_source(source))
    out: list[str] = []
    for i, p in enumerate(pages):
        by_y: dict[float, list] = {}
        for l in print_lines(p):
            y = js_round(l.y * 10) / 10
            by_y.setdefault(y, []).append((l.x, "".join(r.text for r in l.runs)))
        for y in sorted(by_y):
            parts = sorted(by_y[y], key=lambda a: a[0])
            text = ""
            cursor = parts[0][0]
            for x, t in parts:
                gap = js_round((x - cursor) / P.cw)
                if text and gap > 0:
                    text += " " * gap
                text += t
                cursor = x + len(t) * P.cw
            out.append(f"{i + 1}\t{js_round((y - P.firstBaseline) / P.lineH)}\t{to_fixed1(parts[0][0])}\t{text}")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------------------------
# scriptExport.ts

def printed_pages(source: str):
    blocks = blocks_from_source(source)
    pages, title = compute_layout(blocks)
    if not (title and any(v.strip() for v in title.values())):
        title = None
    body = [print_lines(p) for p in pages if p.lines]
    out = (title_print_pages(title) if title else []) + (body if body else ([] if title else [[]]))
    return out, title


UNDERLINE_OFFSET = 1.9
UNDERLINE_THICKNESS = 0.6


def face_of(r: Run) -> str:
    return "boldItalic" if (r.bold and r.italic) else "bold" if r.bold else "italic" if r.italic else "regular"


def write_pdf(source: str, path: str, meta_title: str = "", meta_author: str = "") -> None:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    names = {}
    for k, f in FONT_FILES.items():
        name = f"CourierPrime-{k}"
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, f)))
        names[k] = name
    pages, title = printed_pages(source)
    c = canvas.Canvas(path, pagesize=(P.w, P.h), pageCompression=1)
    c.setTitle(meta_title or (title or {}).get("Title") or "Scénario")
    author = meta_author or (title or {}).get("Author") or ""
    if author:
        c.setAuthor(author.replace("\n", ", "))
    c.setCreator("Découpage Studio")
    c.setProducer("Découpage Studio")
    if hasattr(c, "setLang"):
        try:
            c.setLang("fr-FR")
        except Exception:
            pass
    for lines in pages:
        c.setFillColorRGB(0, 0, 0)
        c.setStrokeColorRGB(0, 0, 0)
        for line in lines:
            x = line.x
            for r in line.runs:
                if r.text.strip():
                    c.setFont(names[face_of(r)], P.fontSize)
                    c.drawString(x, P.h - line.y, r.text)
                if r.underline and r.text:
                    c.setLineWidth(UNDERLINE_THICKNESS)
                    yy = P.h - line.y - UNDERLINE_OFFSET
                    c.line(x, yy, x + len(r.text) * P.cw, yy)
                x += len(r.text) * P.cw
        c.showPage()
    c.save()


def write_png(source: str, outdir: str, prefix: str = "page") -> list[str]:
    """Une image par page A4 à 240 points par pouce, mêmes positions que le PDF."""
    from PIL import Image, ImageDraw, ImageFont

    k = (2.5 * 96) / 72
    fonts = {name: ImageFont.truetype(os.path.join(FONT_DIR, f), P.fontSize * k) for name, f in FONT_FILES.items()}
    os.makedirs(outdir, exist_ok=True)
    pages, _ = printed_pages(source)
    paths = []
    for n, lines in enumerate(pages, 1):
        img = Image.new("RGB", (round(P.w * k), round(P.h * k)), "#ffffff")
        d = ImageDraw.Draw(img)
        for line in lines:
            x = line.x
            for r in line.runs:
                font = fonts[face_of(r)]
                for i, ch in enumerate(r.text):
                    if ch != " ":
                        d.text(((x + i * P.cw) * k, line.y * k), ch, font=font, fill="#000000", anchor="ls")
                if r.underline and r.text:
                    yy = (line.y + UNDERLINE_OFFSET) * k
                    d.line([(x * k, yy), ((x + len(r.text) * P.cw) * k, yy)], fill="#000000", width=max(1, round(UNDERLINE_THICKNESS * k)))
                x += len(r.text) * P.cw
        p = os.path.join(outdir, f"{prefix}-{n:03d}.png")
        img.save(p, dpi=(240, 240))
        paths.append(p)
    return paths


# --- Word ------------------------------------------------------------------------------------

def tw(pt: float) -> int:
    return js_round(pt * 20)


def xml_esc(s: str) -> str:
    s = re.sub(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f]", "", s)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
STYLE_ID = {"heading": "Sequence", "action": "Action", "character": "Personnage", "parenthetical": "Didascalie",
            "dialogue": "Replique", "transition": "Transition", "centered": "Centre"}
STYLE_NAME = {"Sequence": "Séquence", "Action": "Action", "Personnage": "Personnage", "Didascalie": "Didascalie",
              "Replique": "Réplique", "Transition": "Transition", "Centre": "Centré", "Titre": "Page de garde"}


def style_xml(sid: str, t: str) -> str:
    col = COLUMNS["title"] if t == "titre" else COLUMNS[t]
    left = col["x"] - COLUMNS["action"]["x"]
    width = col["chars"] * P.cw + 0.5
    right_ind = max(0, P.right - col["x"] - width)
    jc = {"right": "right", "center": "center"}.get(col.get("align"), "left")
    keep_next = t in ("heading", "character", "parenthetical", "transition")
    return (f'<w:style w:type="paragraph" w:customStyle="1" w:styleId="{sid}"><w:name w:val="{STYLE_NAME[sid]}"/><w:basedOn w:val="Normal"/><w:qFormat/>'
            f'<w:pPr>{"<w:keepNext/>" if keep_next else ""}<w:keepLines/><w:spacing w:before="0" w:after="0" w:line="{tw(P.lineH)}" w:lineRule="exact"/>'
            f'<w:ind w:left="{tw(left)}" w:right="{tw(right_ind)}"/><w:jc w:val="{jc}"/></w:pPr>{"<w:rPr><w:caps/></w:rPr>" if col.get("upper") else ""}</w:style>')


def runs_xml(text: str) -> str:
    out = []
    for i, line in enumerate(text.split("\n")):
        s = "<w:r><w:br/></w:r>" if i else ""
        for r in parse_emphasis(printable(line)):
            rpr = ""
            if r.bold or r.italic or r.underline:
                rpr = "<w:rPr>" + ("<w:b/>" if r.bold else "") + ("<w:i/>" if r.italic else "") + ('<w:u w:val="single"/>' if r.underline else "") + "</w:rPr>"
            s += f'<w:r>{rpr}<w:t xml:space="preserve">{xml_esc(r.text)}</w:t></w:r>'
        out.append(s)
    return "".join(out)


def obfuscate(font: bytes, guid: str) -> bytes:
    pos = [35, 33, 31, 29, 27, 25, 22, 20, 17, 15, 12, 10, 7, 5, 3, 1]
    key = [int(guid[p:p + 2], 16) for p in pos]
    out = bytearray(font)
    for i in range(32):
        out[i] ^= key[i % 16]
    return bytes(out)


def new_guid() -> str:
    h = uuid.uuid4().hex.upper()
    return f"{{{h[0:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}}}"


def spacing(before: float) -> str:
    return f'<w:spacing w:before="{tw(before)}"/>' if before else ""


def write_docx(source: str, path: str, meta_title: str = "", meta_author: str = "") -> None:
    blocks = blocks_from_source(source)
    numbers = heading_numbers(blocks)
    lineH = P.lineH
    printed = [b for b in blocks if b.type != "title" and b.type not in NOT_PRINTED and (b.type == "pagebreak" or not is_empty_block(b))]
    paras: list[str] = []
    prev = None
    break_before = False
    for i, b in enumerate(printed):
        if b.type == "pagebreak":
            break_before = len(paras) > 0
            prev = None
            continue
        sid = STYLE_ID.get(b.type, "Action")
        before = blank_lines_before(prev, b.type) * lineH
        nxt = printed[i + 1] if i + 1 < len(printed) else None
        in_group = b.type in ("dialogue", "parenthetical") and nxt is not None and nxt.type in ("dialogue", "parenthetical")
        numbered = b.type == "heading" and b.id in numbers
        ppr = (f'<w:pPr><w:pStyle w:val="{sid}"/>{"<w:keepNext/>" if in_group else ""}{"<w:pageBreakBefore/>" if break_before else ""}'
               + spacing(before)
               + (f'<w:tabs><w:tab w:val="right" w:pos="{tw(P.sceneNumberRight - COLUMNS["action"]["x"])}"/><w:tab w:val="left" w:pos="0"/></w:tabs><w:ind w:left="0" w:hanging="{tw(72)}"/>' if numbered else "")
               + "</w:pPr>")
        num = f"<w:r><w:tab/><w:t>{numbers[b.id]}.</w:t></w:r><w:r><w:tab/></w:r>" if numbered else ""
        paras.append(f"<w:p>{ppr}{num}{runs_xml(b.text)}</w:p>")
        break_before = False
        prev = b.type
    if not paras:
        paras.append('<w:p><w:pPr><w:pStyle w:val="Action"/></w:pPr></w:p>')

    tb = next((b for b in blocks if b.type == "title"), None)
    title = parse_title_page(tb.text) if tb else {}
    has_title = any(v.strip() for v in title.values())
    top = P.firstBaseline - lineH * 0.8
    bottom = P.h - top - lineH * 58.2

    def page_setup(first: bool) -> str:
        return (f'<w:pgSz w:w="{tw(P.w)}" w:h="{tw(P.h)}"/><w:pgMar w:top="{tw(top)}" w:right="{tw(P.w - P.right)}" w:bottom="{tw(bottom)}" '
                f'w:left="{tw(COLUMNS["action"]["x"])}" w:header="{tw(P.pageNumberBaseline - lineH * 0.8)}" w:footer="{tw(28)}" w:gutter="0"/>'
                + ("" if first else '<w:pgNumType w:start="1"/><w:titlePg/>'))

    title_paras: list[str] = []
    if has_title:
        tpages = title_page_layout(title)
        for p, lines in enumerate(tpages):
            row = -1
            for j, l in enumerate(lines):
                before = (l.row - row - 1) * lineH
                row = l.row
                last = p == len(tpages) - 1 and j == len(lines) - 1
                brk = p > 0 and j == 0
                title_paras.append(
                    f'<w:p><w:pPr><w:pStyle w:val="{"Titre" if l.align == "center" else "Action"}"/>{"<w:pageBreakBefore/>" if brk else ""}'
                    f'{spacing(before)}{f"<w:sectPr>{page_setup(True)}</w:sectPr>" if last else ""}</w:pPr>{runs_xml(l.text)}</w:p>')
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W_NS}><w:body>{"".join(title_paras)}{"".join(paras)}'
                f'<w:sectPr><w:headerReference w:type="default" r:id="rIdHeader"/><w:headerReference w:type="first" r:id="rIdHeaderFirst"/>{page_setup(False)}</w:sectPr></w:body></w:document>')
    header = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {W_NS}><w:p><w:pPr><w:pStyle w:val="Action"/><w:jc w:val="right"/></w:pPr>'
              '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
              '<w:r><w:t>2</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r><w:r><w:t>.</w:t></w:r></w:p></w:hdr>')
    header_first = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {W_NS}><w:p><w:pPr><w:pStyle w:val="Action"/></w:pPr></w:p></w:hdr>'
    font = 'w:ascii="Courier Prime" w:hAnsi="Courier Prime" w:cs="Courier Prime" w:eastAsia="Courier Prime"'
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {W_NS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts {font}/><w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="fr-FR"/></w:rPr></w:rPrDefault>'
              f'<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="{tw(lineH)}" w:lineRule="exact"/></w:pPr></w:pPrDefault></w:docDefaults>'
              f'<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:pPr><w:widowControl w:val="0"/></w:pPr><w:rPr><w:rFonts {font}/><w:sz w:val="24"/></w:rPr></w:style>'
              + "".join(style_xml(sid, t) for t, sid in STYLE_ID.items()) + style_xml("Titre", "titre") + "</w:styles>")

    faces = []
    for tag, k in (("embedRegular", "regular"), ("embedBold", "bold"), ("embedItalic", "italic"), ("embedBoldItalic", "boldItalic")):
        with open(os.path.join(FONT_DIR, FONT_FILES[k]), "rb") as f:
            faces.append((tag, f.read()))
    keys = [new_guid() for _ in faces]
    doc_title = meta_title or title.get("Title") or "Scénario"
    doc_author = (meta_author or title.get("Author") or "").replace("\n", ", ")
    headers = [("rIdHeader", header), ("rIdHeaderFirst", header_first)]
    font_table = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:fonts {W_NS}><w:font w:name="Courier Prime"><w:altName w:val="Courier New"/><w:family w:val="modern"/><w:pitch w:val="fixed"/>'
                  + "".join(f'<w:{tag} r:id="rIdFont{i + 1}" w:fontKey="{keys[i]}"/>' for i, (tag, _) in enumerate(faces)) + "</w:font></w:fonts>")
    settings = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings {W_NS}><w:embedTrueTypeFonts/><w:defaultTabStop w:val="720"/><w:characterSpacingControl w:val="doNotCompress"/>'
                '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>')
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Default Extension="odttf" ContentType="application/vnd.openxmlformats-officedocument.obfuscatedFont"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
          '<Override PartName="/word/fontTable.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.fontTable+xml"/>'
          + "".join(f'<Override PartName="/word/header{i + 1}.xml" ContentType="{header_type}"/>' for i in range(len(headers)))
          + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{xml_esc(doc_title)}</dc:title><dc:creator>{xml_esc(doc_author)}</dc:creator><dc:language>fr-FR</dc:language>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
                '<Relationship Id="rIdFonts" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/fontTable" Target="fontTable.xml"/>'
                + "".join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header{i + 1}.xml"/>' for i, (rid, _) in enumerate(headers))
                + "</Relationships>")
    font_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 + "".join(f'<Relationship Id="rIdFont{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font" Target="fonts/font{i + 1}.odttf"/>' for i in range(len(faces)))
                 + "</Relationships>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/settings.xml", settings)
        z.writestr("word/fontTable.xml", font_table)
        for i, (_, xml) in enumerate(headers):
            z.writestr(f"word/header{i + 1}.xml", xml)
        z.writestr("word/_rels/document.xml.rels", doc_rels)
        z.writestr("word/_rels/fontTable.xml.rels", font_rels)
        for i, (_, data) in enumerate(faces):
            z.writestr(f"word/fonts/font{i + 1}.odttf", obfuscate(data, keys[i]))


# --------------------------------------------------------------------------------------------

def load_source(path: str) -> str:
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    if path.lower().endswith(".fdx") or text.lstrip().startswith("<?xml") or "<FinalDraft" in text[:500]:
        return fdx_to_fountain(text)
    # Fins de ligne Windows / anciens Mac (normalizeScenario).
    return text.replace("\r\n", "\n").replace("\r", "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Scénario au modèle KIT (Découpage Studio) : PDF, PNG, Word.")
    ap.add_argument("input", help="fichier .fountain (ou texte Fountain) ou .fdx (Final Draft) ; « - » pour l'entrée standard")
    ap.add_argument("--pdf")
    ap.add_argument("--png", help="dossier des images (page-001.png…)")
    ap.add_argument("--docx")
    ap.add_argument("--lines", help="relevé des lignes imprimées (format des fixtures)")
    ap.add_argument("--fountain", help="écrit la source Fountain lue (utile pour un .fdx)")
    ap.add_argument("--title", default="", help="titre des métadonnées (sinon celui de la page de garde)")
    ap.add_argument("--author", default="")
    a = ap.parse_args(argv)
    if a.input == "-":
        source = sys.stdin.read().replace("\r\n", "\n").replace("\r", "\n")
    else:
        source = load_source(a.input)
    if not any([a.pdf, a.png, a.docx, a.lines, a.fountain]):
        ap.error("indiquer au moins une sortie : --pdf, --png, --docx, --lines ou --fountain")
    for p in (a.pdf, a.docx, a.lines, a.fountain):
        if p and os.path.dirname(os.path.abspath(p)):
            os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    if a.fountain:
        with open(a.fountain, "w", encoding="utf-8", newline="\n") as f:
            f.write(source)
    if a.lines:
        with open(a.lines, "w", encoding="utf-8", newline="\n") as f:
            f.write(rendered_lines(source))
    if a.pdf:
        write_pdf(source, a.pdf, a.title, a.author)
    if a.png:
        paths = write_png(source, a.png)
        print(f"{len(paths)} image(s) dans {a.png}")
    if a.docx:
        write_docx(source, a.docx, a.title, a.author)
    for p in (a.pdf, a.docx, a.lines, a.fountain):
        if p:
            print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
