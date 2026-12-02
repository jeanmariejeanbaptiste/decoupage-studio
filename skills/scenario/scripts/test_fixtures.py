#!/usr/bin/env python3
"""
Vérifie la mise en page contre les relevés du modèle KIT (src/domain/__fixtures__/kit/*.lines.txt).

Les relevés ont été faits sur les PDF de KIT Scenarist : l'application les compare avec les mêmes
lignes, mêmes textes (espaces réduits) et abscisses à un demi-point près (src/domain/scriptLayout.test.ts).
Ce script applique exactement cette règle, et compte aussi les fichiers identiques à l'octet.

Option : --app-ref DOSSIER contenant <fixture>.app.lines.txt produits par l'application elle-même
(fonction `rendered` du test) ; la comparaison est alors exigée à l'octet près.

Usage : python test_fixtures.py [--fixtures DOSSIER] [--app-ref DOSSIER]
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as sc  # noqa: E402

DEFAULT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "src", "domain", "__fixtures__", "kit"))


def parse(s):
    out = []
    for l in s.strip().split("\n"):
        p, r, x, *t = l.split("\t")
        out.append((f"{p}\t{r}\t{re.sub(r'\s+', ' ', chr(9).join(t)).strip()}", float(x)))
    return out


def same_lines(got, want):
    g, w = parse(got), parse(want)
    if len(g) != len(w):
        return False, f"{len(g)} lignes au lieu de {len(w)}"
    for i, ((gk, gx), (wk, wx)) in enumerate(zip(g, w)):
        if gk != wk or abs(gx - wx) > 0.5:
            return False, f"ligne {i + 1} : obtenu « {gk} @{gx} », attendu « {wk} @{wx} »"
    return True, ""


def title_checks():
    """Les deux tests de page de garde de scriptLayout.test.ts."""
    errs = []
    pages = sc.title_page_layout({"Title": "Consectetur", "Credit": "Écrit par", "Author": "Léa Martin", "Source": "D’après une idée",
                                  "Contact": "lea@exemple.fr\n06 00 00 00 00", "Draft date": "2026"})
    if len(pages) != 1:
        errs.append("page de garde : une page attendue")
    at = {sc.plain_text(l.text): l for l in pages[0]}
    exp = {"CONSECTETUR": 16, "Écrit par": 20, "Léa Martin": 22, "D’après une idée": 24, "lea@exemple.fr": 42, "2026": 57}
    for k, r in exp.items():
        if k not in at or at[k].row != r:
            errs.append(f"page de garde : « {k} » au rang {at[k].row if k in at else '?'} au lieu de {r}")
    if at.get("CONSECTETUR") and at["CONSECTETUR"].text != "_CONSECTETUR_":
        errs.append("page de garde : titre non souligné")
    if at.get("lea@exemple.fr") and at["lea@exemple.fr"].x != 108:
        errs.append("page de garde : contact hors de x 108")
    if at.get("2026") and abs(sc.line_x(at["2026"]) + 4 * sc.P.cw / 2 - 298.2) >= 0.5:
        errs.append("page de garde : date non centrée sur la feuille")
    long = " ".join(f"mot{i}" for i in range(120))
    pages = sc.title_page_layout({"Title": long, "Source": long * 4, "Contact": long, "Draft date": "2026"})
    if len(pages) < 2 or any(l.row >= sc.P.lines for p in pages for l in p):
        errs.append("page de garde longue : débordement mal réparti")
    if "mot119" not in " ".join(sc.plain_text(l.text) for p in pages for l in p):
        errs.append("page de garde longue : texte perdu")
    last = pages[-1][-1]
    if last.text != "2026" or last.row != sc.P.lines - 1:
        errs.append("page de garde longue : date pas en dernière ligne")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default=DEFAULT)
    ap.add_argument("--app-ref")
    a = ap.parse_args()
    names = sorted(f for f in os.listdir(a.fixtures) if f.endswith((".fountain", ".fdx")))
    passed = exact = app_ok = 0
    total = 0
    for f in names:
        want_path = os.path.join(a.fixtures, re.sub(r"\.(fountain|fdx)$", ".lines.txt", f))
        if not os.path.exists(want_path):
            continue
        total += 1
        got = sc.rendered_lines(sc.load_source(os.path.join(a.fixtures, f)))
        with open(want_path, encoding="utf-8") as fh:
            want = fh.read()
        ok, why = same_lines(got, want)
        passed += ok
        exact += got == want
        line = f"{'OK   ' if ok else 'ECHEC'}  {f}"
        if a.app_ref:
            ref = os.path.join(a.app_ref, f + ".app.lines.txt")
            if os.path.exists(ref):
                with open(ref, encoding="utf-8") as fh:
                    same = fh.read() == got
                app_ok += same
                line += "  (identique à l'application)" if same else "  (DIFFÈRE de l'application)"
        print(line + (f"  — {why}" if why else ""))
    terrs = title_checks()
    for e in terrs:
        print("ECHEC  " + e)
    print(f"\nRelevés KIT : {passed}/{total} conformes (règle de l'application) ; {exact}/{total} identiques à l'octet "
          "(les relevés PDF arrondissent certaines abscisses : 83.7 / 532.7 au lieu de 83.6 / 532.8).")
    if a.app_ref:
        print(f"Sortie de l'application : {app_ok}/{total} identiques à l'octet.")
    print(f"Page de garde : {'conforme' if not terrs else f'{len(terrs)} écart(s)'}.")
    bad = passed != total or terrs or (a.app_ref and app_ok != total)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
