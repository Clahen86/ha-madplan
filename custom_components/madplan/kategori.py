"""Indkøbslisten i butikkens rækkefølge: frugt og grønt, brød, kød og fisk, mejeri, kolonial og til sidst frost -
den rækkefølge, næsten alle danske supermarkeder har. Ud fra varens navn, uden AI."""

from __future__ import annotations

import re

RAEKKE = ("frugt", "broed", "koed", "mejeri", "kolonial", "frost")

# Første ord, der passer, vinder - frost og dåse før selve varen ("frosne ærter", "tun i dåse", "hakkede tomater").
_REGLER: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("frost", ("frost", "frossen", "frosne", "frosset", "dybfrost", " is ", "isvafler", "pommes frites")),
    ("kolonial", ("dåse", "hakkede tomater", "flåede", "tomatpuré", "passata", "ketchup", "pesto", "kokosmælk",
                  "bouillon", "pasta", "spaghetti", "lasagneplader", "nudler", "ris", "couscous", "bulgur", "mel",
                  "sukker", "olie", "eddike", "sauce", "sovs", "krydderi", "paprika", "karry", "kanel", "oregano",
                  "tørret", "nødder", "mandler", "rosiner", "havregryn", "müsli", "cornflakes", "honning", "marmelade",
                  "syltetøj", "chips", "kiks", "chokolade", "kaffe", "te ", "bønner", "kikærter", "linser", "majs",
                  "tortillachips", "sennep", "mayonnaise", "remoulade", "soja", "tacokrydderi", "bagepulver",
                  "gær", "vanilje", "kakao", "juice", "saft", "vand", "sodavand", "salt", "peber,")),
    ("broed", ("rugbrød", "brød", "boller", "bolle", "wraps", "wrap", "tortilla", "pita", "baguette", "toast",
               "flûte", "fladbrød", "knækbrød", "naan", "burgerboller", "pølsebrød", "croissant")),
    ("mejeri", ("mælk", "fløde", "smør", "ost", "yoghurt", "skyr", "creme fraiche", "crème fraîche", "cremefraiche",
                "æg", "kvark", "mascarpone", "mozzarella", "feta", "parmesan", "hytteost", "philadelphia",
                "smørbar", "margarine", "kærnemælk", "piskefløde", "madlavningsfløde")),
    ("koed", ("kød", "kylling", "okse", "svine", "svin", "hakket", "bacon", "pølse", "skinke", "frikadelle",
              "laks", "torsk", "fisk", "rejer", "tun", "pålæg", "leverpostej", "salami", "kalkun", "lam", "medister",
              "mørbrad", "filet", "bryst", "lår", "kotelet", "flæsk", "spegepølse", "rullepølse", "makrel", "sild",
              "kebab", "chorizo", "culotte", "entrecote", "roastbeef", "postej")),
    ("frugt", ("æble", "banan", "citron", "lime", "appelsin", "pære", "bær", "druer", "avocado", "tomat", "agurk",
               "salat", "spinat", "kål", "broccoli", "blomkål", "gulerod", "gulerødder", "kartof", "løg", "porre",
               "peberfrugt", "squash", "aubergine", "champignon", "svampe", "ingefær", "chili", "persille",
               "basilikum", "koriander", "dild", "purløg", "krydderurt", "rødbede", "selleri", "pastinak", "ruccola",
               "melon", "mango", "ananas", "kiwi", "blommer", "nektarin", "fersken", "radiser", "majroe", "asparges",
               "bønnespirer", "sukkerærter", "rosenkål", "græskar", "frugt", "grønt", "mynte", "timian", "rosmarin")),
)


def kategori(navn: str) -> str:
    """Varens afdeling i butikken (en af RAEKKE). Frost vinder altid ("frosne ærter"); ellers det længste ord, der
    passer ("melon" er frugt, ikke mel; "hakkede tomater" er kolonial, ikke tomat). Ukendt: kolonial."""
    tekst = " " + re.sub(r"[^\wæøåéè, ]+", " ", str(navn or "").lower()) + " "
    bedst, laengde = "kolonial", 0
    for kat, ord_ in _REGLER:
        for o in ord_:
            if o in tekst:
                if kat == "frost":
                    return kat
                if len(o) > laengde:
                    bedst, laengde = kat, len(o)
    return bedst


def raekkefoelge(navn: str) -> int:
    return RAEKKE.index(kategori(navn))
