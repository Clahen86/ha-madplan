"""Bygger Madplans egne madpakker og snacks (custom_components/madplan/madpakker.json) - madpakker uden AI.

Mængder er til én voksen (et barn får ca. 70 %). Mærkerne regnes ud fra ingredienserne med samme regler som
retterne (maerker.py). Pakkede snacks, der "kan indeholde spor af nødder" (müslibarer, figenstænger, kiks, tørret
frugt), er IKKE nøddefri.

Kør:  python3 tools/lav_madpakker.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "madplan"))
from maerker import maerker  # noqa: E402

UD = Path(__file__).resolve().parents[1] / "custom_components" / "madplan" / "madpakker.json"


def I(navn, m, e="g"):  # noqa: E743
    return (navn, m, e, False)


RB = I("rugbrød", 3, "stk")
TORT = I("tortillas", 2, "stk")
TOAST = I("toastbrød", 3, "stk")
PITA = I("pitabrød", 1, "stk")

# (navn, stil, kort, ingredienser, børnevenlig)
MADPAKKER = [
    # rugbrød
    ("Rugbrød med leverpostej og agurk", "rugbroed", "Klassisk – leverpostej og agurkeskiver", [RB, I("leverpostej", 50), I("agurk", 0.2, "stk")], True),
    ("Rugbrød med æg og tomat", "rugbroed", "Kogt æg i skiver og tomat", [RB, I("æg", 1, "stk"), I("tomat", 0.5, "stk")], True),
    ("Rugbrød med frikadeller og rødbeder", "rugbroed", "Kolde frikadeller i skiver med rødbeder", [RB, I("frikadeller", 2, "stk"), I("syltede rødbeder", 30)], True),
    ("Rugbrød med skinke og ost", "rugbroed", "Pålægsskinke og skiveost", [RB, I("pålægsskinke", 40), I("skiveost", 30)], True),
    ("Rugbrød med kyllingepålæg og agurk", "rugbroed", "Kyllingepålæg, agurk og lidt smør", [RB, I("kyllingepålæg", 50), I("agurk", 0.2, "stk")], True),
    ("Rugbrød med makrel i tomat", "rugbroed", "Makrel i tomat og lidt purløg", [RB, I("makrel i tomat", 60)], False),
    ("Rugbrød med hummus og gulerod", "rugbroed", "Hummus med revet gulerod", [RB, I("hummus", 50), I("gulerødder", 0.5, "stk")], True),
    ("Rugbrød med ost og peberfrugt", "rugbroed", "Skiveost og strimler af peberfrugt", [RB, I("skiveost", 40), I("peberfrugt", 0.3, "stk")], True),
    ("Rugbrød med fiskefrikadeller og remoulade", "rugbroed", "Fiskefrikadeller med remoulade", [RB, I("fiskefrikadeller", 2, "stk"), I("remoulade", 20)], True),
    ("Rugbrød med tun og creme fraiche", "rugbroed", "Tun rørt med creme fraiche", [RB, I("tun i vand", 50), I("creme fraiche", 20)], False),
    ("Rugbrød med avocado og æg", "rugbroed", "Avocadomos og æg", [RB, I("avocado", 0.5, "stk"), I("æg", 1, "stk")], False),
    ("Rugbrød med hytteost og tomat", "rugbroed", "Hytteost, tomat og peber", [RB, I("hytteost", 60), I("tomat", 0.5, "stk")], False),
    ("Rugbrød med spegepølse og agurk", "rugbroed", "Spegepølse og agurk", [RB, I("spegepølse", 30), I("agurk", 0.2, "stk")], True),
    ("Rugbrød med kalkunpålæg og salat", "rugbroed", "Kalkunpålæg og et salatblad", [RB, I("kalkunpålæg", 50), I("salat", 15)], True),
    ("Rugbrød med kartoffel og purløg", "rugbroed", "Kogte kartofler i skiver, mayonnaise og purløg", [RB, I("kartofler", 100), I("mayonnaise", 15), I("purløg", 3)], False),
    ("Rugbrød med rullepølse og rødløg", "rugbroed", "Rullepølse med lidt rødløg", [RB, I("rullepølse", 30), I("rødløg", 0.1, "stk")], False),
    # wraps og sandwich
    ("Wrap med kylling og salat", "wraps", "Kyllingepålæg, salat og creme fraiche", [TORT, I("kyllingepålæg", 50), I("salat", 20), I("creme fraiche", 20)], True),
    ("Wrap med hummus og grønt", "wraps", "Hummus, gulerod og agurk", [TORT, I("hummus", 50), I("gulerødder", 0.5, "stk"), I("agurk", 0.2, "stk")], True),
    ("Wrap med skinke og ost", "wraps", "Skinke, ost og salat", [TORT, I("pålægsskinke", 40), I("skiveost", 30), I("salat", 15)], True),
    ("Wrap med tun og majs", "wraps", "Tun, majs og creme fraiche", [TORT, I("tun i vand", 50), I("majs", 40), I("creme fraiche", 20)], True),
    ("Wrap med falafel og tzatziki", "wraps", "Falafel, tzatziki og agurk", [TORT, I("falafel", 4, "stk"), I("tzatziki", 30), I("agurk", 0.2, "stk")], True),
    ("Wrap med æg og bacon", "wraps", "Røræg, sprød bacon og salat", [TORT, I("æg", 1, "stk"), I("bacon i skiver", 30), I("salat", 15)], True),
    ("Sandwich med æg og karse", "wraps", "Æggesalat med karse", [TOAST, I("æg", 1, "stk"), I("mayonnaise", 15), I("karse", 5)], True),
    ("Sandwich med skinke og ost", "wraps", "Toast med skinke, ost og tomat", [TOAST, I("pålægsskinke", 40), I("skiveost", 30), I("tomat", 0.5, "stk")], True),
    ("Pitabrød med kylling og tzatziki", "wraps", "Kyllingepålæg, tzatziki og agurk", [PITA, I("kyllingepålæg", 50), I("tzatziki", 30), I("agurk", 0.2, "stk")], True),
    ("Pitabrød med falafel og salat", "wraps", "Falafel, salat og hummus", [PITA, I("falafel", 4, "stk"), I("salat", 20), I("hummus", 30)], True),
    ("Sandwich med kalkun og avocado", "wraps", "Kalkunpålæg, avocado og salat", [TOAST, I("kalkunpålæg", 50), I("avocado", 0.5, "stk"), I("salat", 15)], False),
    ("Bagel med flødeost og laks", "wraps", "Bagel med flødeost og røget laks", [I("bagels", 1, "stk"), I("flødeost", 30), I("røget laks", 40)], False),
    ("Grov bolle med ost og agurk", "wraps", "Grov bolle med skiveost og agurk", [I("grove boller", 2, "stk"), I("skiveost", 40), I("agurk", 0.2, "stk")], True),
    ("Pizzasnegle og grøntsagsstænger", "wraps", "Pizzasnegle med gulerod og agurk ved siden af", [I("pizzasnegle", 2, "stk"), I("gulerødder", 0.5, "stk"), I("agurk", 0.2, "stk")], True),
    # salater og bokse
    ("Pastasalat med kylling og pesto", "salat", "Pasta, kylling, pesto og cherrytomater", [I("pastaskruer", 60), I("kyllingepålæg", 50), I("pesto", 15), I("cherrytomater", 60)], True),
    ("Pastasalat med tun og majs", "salat", "Pasta, tun, majs og creme fraiche", [I("pastaskruer", 60), I("tun i vand", 50), I("majs", 40), I("creme fraiche", 25)], True),
    ("Couscoussalat med kylling", "salat", "Couscous, kylling, agurk og peberfrugt", [I("couscous", 50), I("kyllingepålæg", 50), I("agurk", 0.2, "stk"), I("peberfrugt", 0.3, "stk")], True),
    ("Bulgursalat med feta og agurk", "salat", "Bulgur, feta, agurk og tomat", [I("bulgur", 50), I("feta", 40), I("agurk", 0.2, "stk"), I("tomat", 0.5, "stk")], False),
    ("Kikærtesalat med feta", "salat", "Kikærter, feta, agurk og tomat", [I("kikærter", 100), I("feta", 30), I("agurk", 0.2, "stk"), I("tomat", 0.5, "stk")], False),
    ("Kartoffelsalat med æg", "salat", "Kartofler, æg, creme fraiche og purløg", [I("kartofler", 150), I("æg", 1, "stk"), I("creme fraiche", 30), I("purløg", 3)], True),
    ("Risboks med kylling og grønt", "salat", "Ris, kylling, majs og ærter", [I("jasminris", 50), I("kyllingepålæg", 50), I("majs", 30), I("frosne ærter", 30)], True),
    ("Nudelsalat med kylling", "salat", "Nudler, kylling, gulerod og sojasauce", [I("ægnudler", 50), I("kyllingepålæg", 50), I("gulerødder", 0.5, "stk"), I("sojasauce", 10, "ml")], True),
    ("Græsk salat med pitabrød", "salat", "Tomat, agurk, feta og oliven med pitabrød", [PITA, I("tomat", 1, "stk"), I("agurk", 0.25, "stk"), I("feta", 40), I("oliven", 20)], False),
    ("Hummusboks med pitabrød og grønt", "salat", "Hummus, pitabrød, gulerod og peberfrugt", [PITA, I("hummus", 60), I("gulerødder", 0.5, "stk"), I("peberfrugt", 0.3, "stk")], True),
    ("Pastasalat med kødboller", "salat", "Pasta, små kødboller og tomatsauce", [I("pastaskruer", 60), I("kødboller", 80), I("tomatsauce", 50)], True),
    ("Snackboks med ost og knækbrød", "salat", "Knækbrød, skiveost, pålæg og grøntsagsstænger", [I("knækbrød", 3, "stk"), I("skiveost", 30), I("pålægsskinke", 30), I("agurk", 0.2, "stk"), I("gulerødder", 0.5, "stk")], True),
    ("Quinoasalat med kylling", "salat", "Quinoa, kylling, spinat og tomat", [I("quinoa", 50), I("kyllingepålæg", 50), I("spinat", 20), I("tomat", 0.5, "stk")], False),
    ("Linsesalat med feta", "salat", "Røde linser, feta, gulerod og citron", [I("røde linser", 50), I("feta", 30), I("gulerødder", 0.5, "stk"), I("citron", 0.25, "stk")], False),
    ("Tortillaboks med kylling og majs", "salat", "Tortillas i stykker, kylling, majs og salsa", [TORT, I("kyllingepålæg", 50), I("majs", 40), I("salsa", 30)], True),
    ("Æggemadder og grøntsagsstænger", "rugbroed", "To halve æggemadder med gulerod og agurk", [RB, I("æg", 1, "stk"), I("gulerødder", 0.5, "stk"), I("agurk", 0.2, "stk")], True),
    ("Rugbrød med kyllingesalat", "rugbroed", "Kyllingesalat (færdig) og agurk", [RB, I("kyllingesalat", 50), I("agurk", 0.2, "stk")], True),
    ("Rugbrød med hønsesalat og tomat", "rugbroed", "Hønsesalat og tomat", [RB, I("hønsesalat", 50), I("tomat", 0.5, "stk")], True),
]

# (navn, slags, ingredienser, sød, kan indeholde spor af nødder)
SNACKS = [
    ("Æble", "frisk", [I("æble", 1, "stk")], False, False),
    ("Banan", "frisk", [I("banan", 1, "stk")], False, False),
    ("Pære", "frisk", [I("pære", 1, "stk")], False, False),
    ("Mandariner", "frisk", [I("mandariner", 2, "stk")], False, False),
    ("Vindruer", "frisk", [I("vindruer", 100)], False, False),
    ("Gulerodsstave med hummus", "frisk", [I("gulerødder", 1, "stk"), I("hummus", 30)], False, False),
    ("Agurkestave", "frisk", [I("agurk", 0.3, "stk")], False, False),
    ("Peberfrugtstave med dip", "frisk", [I("peberfrugt", 0.5, "stk"), I("creme fraiche", 20)], False, False),
    ("Cherrytomater", "frisk", [I("cherrytomater", 80)], False, False),
    ("Yoghurt naturel", "frisk", [I("naturel yoghurt", 150)], False, False),
    ("Frugtyoghurt", "frisk", [I("frugtyoghurt", 150)], True, False),
    ("Figenstænger", "pakket", [I("figenstænger", 1, "stk")], True, True),
    ("Müslibar", "pakket", [I("müslibarer", 1, "stk")], True, True),
    ("Riskiks", "pakket", [I("riskiks", 2, "stk")], False, False),
    ("Rosiner", "pakket", [I("rosiner", 1, "stk")], True, False),
    ("Frugtmos", "pakket", [I("frugtmos", 1, "stk")], True, False),
    ("Smoothie", "pakket", [I("smoothie", 1, "stk")], True, False),
    ("Knækbrød", "pakket", [I("knækbrød", 2, "stk")], False, False),
    ("Mini-ost", "pakket", [I("mini-ost", 1, "stk")], False, False),
    ("Popcorn", "pakket", [I("popcorn", 15)], False, False),
    ("Kiks", "pakket", [I("kiks", 3, "stk")], True, True),
    ("Tørret frugt", "pakket", [I("tørrede abrikoser", 30)], True, True),
]


def rid(navn):
    n = navn.lower().replace("æ", "ae").replace("ø", "oe").replace("å", "aa")
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")


def ing(liste):
    return [{"navn": n, "pr_person": m, "enhed": e, "basis": b} for n, m, e, b in liste]


SVIN_EKSTRA = re.compile(r"leverpostej|rullepølse|spegepølse|frikadeller|pizzasnegle|kødboller", re.I)
KOED_EKSTRA = re.compile(r"leverpostej|rullepølse|spegepølse|frikadeller|kyllingepålæg|kalkunpålæg|pizzasnegle|kødboller|kyllingesalat|hønsesalat", re.I)
GLUTEN_EKSTRA = re.compile(r"bagels|grove boller|pizzasnegle|knækbrød|kiks|müslibar|frikadeller|fiskefrikadeller|leverpostej|kødboller", re.I)
LAKTOSE_EKSTRA = re.compile(r"skiveost|hytteost|flødeost|mini-ost|frugtyoghurt|pizzasnegle|kyllingesalat|hønsesalat", re.I)


def maerk(navn, liste, spor=False):
    m = maerker(navn, liste)
    tekst = " ".join([navn] + [x[0] for x in liste])
    if KOED_EKSTRA.search(tekst):
        m["vegetar"] = m["vegansk"] = False
    if SVIN_EKSTRA.search(tekst):
        m["svin"] = True
    if GLUTEN_EKSTRA.search(tekst):
        m["glutenfri"] = False
    if LAKTOSE_EKSTRA.search(tekst):
        m["laktosefri"] = False
        m["vegansk"] = False
    if spor:
        m["noeddefri"] = False  # "kan indeholde spor af nødder"
    return m


if __name__ == "__main__":
    mp = [{"id": rid(n), "navn": n, "stil": stil, "kort": kort, "boern": boern, "ingredienser": ing(liste), **maerk(n, liste)}
          for n, stil, kort, liste, boern in MADPAKKER]
    sn = [{"id": rid(n), "navn": n, "slags": slags, "sod": sod, "boern": True, "ingredienser": ing(liste),
           **maerk(n, liste, spor)} for n, slags, liste, sod, spor in SNACKS]
    UD.write_text(json.dumps({"version": 1, "madpakker": mp, "snacks": sn}, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(len(mp), "madpakker,", len(sn), "snacks;", sum(1 for x in mp if x["vegetar"]), "vegetar,",
          sum(1 for x in mp if not x["svin"]), "uden svin,", sum(1 for x in mp if x["glutenfri"]), "glutenfri,",
          sum(1 for x in sn if not x["noeddefri"]), "snacks ikke nøddefri")
