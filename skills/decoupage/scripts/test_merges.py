"""Port des cas de src/domain/merge.test.ts, plus comparaison cellule à cellule avec la sortie TS.

rav3_expected.json est produit par le code de l'application (sequenceMerges sur le seed RAV3) :
les fusions et les textes calculés ici doivent être identiques.
Lancer : python3 -m unittest skills/decoupage/scripts/test_merges.py  (ou python3 test_merges.py)
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cut_model import Cut, compute_merges, paginate, format_shot_code, load  # noqa: E402


def blocks(spans):
    return ",".join(f"{s + 1}" if n == 1 else f"{s + 1}-{s + n}" for s, n, _ in spans)


def singles(n):
    return ",".join(str(i + 1) for i in range(n))


EXPECTED = [
    ("1, CHAMBRE ADMIRATRICE", 6, dict(subject="1-4,5,6", value=singles(6), angle="1,2-3,4,5,6", movement="1,2-3,4,5,6", focal="1-6", action="1-3,4,5,6", tc="1-6")),
    ("2, PARC DES COQUELICOTS", 8, dict(subject="1,2-8", value=singles(8), angle="1,2-3,4-5,6-8", movement="1,2-5,6-7,8", focal="1-8", action="1-3,4-5,6-8", tc="1-3,4-8")),
    ("3, JARDIN SQY", 4, dict(subject="1-4", value=singles(4), angle="1-3,4", movement="1-4", focal="1-4", action="1-4", tc="1-4")),
    ("4, LOGE", 6, dict(subject="1-6", value="1-6", angle="1-6", movement="1-6", focal="1-6", action=singles(6), tc="1-6")),
    ("5, ROND POINT SQY", 4, dict(subject="1-4", value=singles(4), angle="1-3,4", movement="1-4", focal="1-4", action="1-4", tc="1-4")),
    ("6, ESCALIERS SQY", 10, dict(subject="1-10", value=singles(10), angle="1-4,5-10", movement="1-4,5-8,9-10", focal="1-10", action="1-8,9-10", tc="1-10")),
    ("7, SALLE DE CONCERT", 15, dict(subject="1-9,10-15", value="1,2,3,4,5,6,7,8,9,10-11,12-13,14,15", angle="1-2,3,4-6,7,8,9,10-11,12-15",
                                     movement="1,2,3,4-6,7-10,11,12-15", focal="1-2,3,4-6,7,8-9,10-15", action="1-3,4-7,8,9,10-15", tc="1-15")),
]

RAV3 = os.path.join(HERE, "..", "examples", "rav3.json")


class Rav3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cut = load(RAV3)
        with open(os.path.join(HERE, "rav3_expected.json"), encoding="utf-8") as f:
            cls.golden = json.load(f)

    def test_columns_by_sequence(self):
        for seq, (label, n, cols) in zip(self.cut.sequences, EXPECTED):
            m = self.cut.merges(seq)
            self.assertEqual(len(seq.shots), n)
            self.assertEqual(m["sequence"][0], (0, n, label))
            self.assertEqual(blocks(m["number"]), singles(n))
            for col, want in cols.items():
                self.assertEqual(blocks(m[col]), want, f"{label} / {col}")

    def test_reference_values(self):
        s = self.cut.sequences
        m1 = self.cut.merges(s[0])
        self.assertEqual([v for _, _, v in m1["angle"]], ["Face, Hauteur regard", "3/4 Face, Hauteur regard", "3/4 Dos", "Plongé", "Profil, Hauteur regard"])
        self.assertEqual(m1["movement"][0][2], "Tilt haut, trav avant")
        self.assertEqual(m1["focal"][0][2], "16mm")
        self.assertEqual(m1["tc"][0][2], "0:00 - 0:35")
        m2 = self.cut.merges(s[1])
        self.assertEqual([v for _, _, v in m2["tc"]], ["0:00 - 0:51", "TOUT"])
        self.assertEqual(m2["angle"][0][2], "-")
        self.assertEqual(self.cut.merges(s[4])["movement"][0][2], "Trav circulaire + suivi")
        m7 = self.cut.merges(s[6])
        self.assertEqual(m7["angle"][0][2], "Dos, contre plongée")
        self.assertEqual(m7["movement"][1][2], "Trav. avant, Trav. circulaire")
        self.assertEqual(m7["action"][3][2], 'Dernière parole "ma vedette"')
        self.assertEqual(m7["tc"][0][2], "2:00 - 3:01")

    def test_identical_to_app_output(self):
        """Textes et fusions identiques à ceux calculés par l'application (TypeScript)."""
        for seq, gold in zip(self.cut.sequences, self.golden):
            self.assertEqual([sh.cells for sh in seq.shots], gold["rows"])
            m = self.cut.merges(seq)
            for col, spans in gold["merges"].items():
                self.assertEqual(m[col], [(x["startRow"], x["span"], x["value"]) for x in spans], col)


def row(block, cells, brk=None):
    return {"block": block, "cells": cells, "mergeBreak": brk or []}


ROWS = [
    row("a", {"subject": "Léa", "action": "X", "tc": "0:10", "sound": "IN"}),
    row("b", {"subject": " léa ", "action": "X", "tc": "0:10", "sound": "IN"}),
    row("b", {"subject": "Léa", "action": "X", "tc": "0:20", "sound": "IN"}, ["subject"]),
]


class General(unittest.TestCase):
    def test_action_by_block_not_text(self):
        m = compute_merges(ROWS, ["action"], {"tcMode": "cumulatif", "tcGranularity": "sequence"})
        self.assertEqual(blocks(m["action"]), "1,2-3")

    def test_forced_break_and_normalisation(self):
        m = compute_merges(ROWS, ["subject"], {"tcMode": "cumulatif", "tcGranularity": "sequence"})
        self.assertEqual(blocks(m["subject"]), "1-2,3")

    def test_tc_by_granularity_or_value(self):
        o = {"tcMode": "cumulatif", "tcGranularity": "sequence"}
        self.assertEqual(blocks(compute_merges(ROWS, ["tc"], o)["tc"]), "1-3")
        self.assertEqual(blocks(compute_merges(ROWS, ["tc"], {**o, "tcGranularity": "action"})["tc"]), "1,2-3")
        self.assertEqual(blocks(compute_merges(ROWS, ["tc"], {**o, "tcMode": "piste"})["tc"]), "1-2,3")

    def test_never_merge_except_sequence(self):
        m = compute_merges(ROWS, ["sound", "sequence"], {"tcMode": "piste", "tcGranularity": "action", "neverMerge": ["sound", "sequence"]})
        self.assertEqual(blocks(m["sound"]), "1,2,3")
        self.assertEqual(blocks(m["sequence"]), "1-3")

    def test_duree_never_merges_tc(self):
        m = compute_merges(ROWS[:2], ["tc"], {"tcMode": "duree", "tcGranularity": "sequence"})
        self.assertEqual(blocks(m["tc"]), "1,2")


class Numbering(unittest.TestCase):
    def test_code_formats(self):
        self.assertEqual(format_shot_code(3, 4, "3.4"), "3.4")
        self.assertEqual(format_shot_code(3, 4, "3-4"), "3-4")
        self.assertEqual(format_shot_code(3, 4, "3D"), "3D")
        self.assertEqual(format_shot_code(3, 27, "3D"), "3AA")
        self.assertEqual(format_shot_code(3, "2A", "3.4"), "3.2A")

    def test_frozen_bis(self):
        cut = Cut({"project": {"frozenNumbering": True}, "sequences": [{"label": "x", "shots": [
            {"number": 1}, {"number": 2}, {}, {}, {"number": 3}]}]})
        self.assertEqual([sh.number for sh in cut.sequences[0].shots], ["1", "2", "2A", "2B", "3"])

    def test_sequence_numbers(self):
        cut = Cut({"sequences": [{"label": "a", "shots": [{}]}, {"label": "b", "number": "4A", "shots": [{}]}, {"label": "c", "number": 8, "shots": [{}]}, {"label": "d", "shots": [{}]}, {"label": "e", "number": "9A", "shots": [{}]}, {"label": "f", "shots": [{}]}]})
        self.assertEqual([s.number for s in cut.sequences], [1, "4A", 8, 9, "9A", 10])


class Timing(unittest.TestCase):
    def test_cumulatif_action(self):
        cut = Cut({"project": {"tcMode": "cumulatif", "tcGranularity": "action"}, "sequences": [
            {"label": "a", "shots": [{"actionId": "x", "action": "un deux trois quatre cinq six"}, {"actionId": "x"}, {"action": "sept", "actionDuration": "0:10"}]},
            {"label": "b", "shots": [{"action": "un deux"}]}]})
        s1, s2 = cut.sequences
        self.assertEqual([sh.cells["tc"] for sh in s1.shots], ["0:00 - 0:03", "0:00 - 0:03", "0:03 - 0:13"])
        self.assertEqual(s2.shots[0].cells["tc"], "0:13 - 0:15")
        self.assertEqual(blocks(cut.merges(s1)["tc"]), "1-2,3")

    def test_duree(self):
        cut = Cut({"project": {"tcMode": "duree"}, "sequences": [{"label": "a", "shots": [{"duration": 12}, {"duration": "1:05"}, {}]}]})
        self.assertEqual([sh.cells["tc"] for sh in cut.sequences[0].shots], ["0:12", "1:05", ""])


class Pagination(unittest.TestCase):
    def test_sequence_kept_whole(self):
        pages = paginate([[10, 10], [10, 10, 10]], 45, gap=2)
        self.assertEqual(pages, [[(0, 0, 2)], [(1, 0, 3)]])

    def test_long_sequence_split_at_clean_cut(self):
        pages = paginate([[10] * 6], 35, gap=0, cuttable=[[True, True, False, False, True, True, True]])
        self.assertEqual(pages[0], [(0, 0, 1)])


if __name__ == "__main__":
    unittest.main()
