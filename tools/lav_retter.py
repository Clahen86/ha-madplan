"""Bygger Madplans egen retsamling (custom_components/madplan/retter.json) - retter, der virker uden AI.

Alle tekster er skrevet til Madplan. Hver familie af retter har en grundopskrift og et antal proteiner, der passer
til den (kylling, laks, kikærter …); navn og trin følger proteinet. Mærkerne (vegetar, glutenfri, laktosefri …)
regnes ud fra ingredienserne, så de ikke kan være forkerte.

Kør:  python3 tools/lav_retter.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "madplan"))
from maerker import maerker  # noqa: E402 - samme mærker som de lærte retter

UD = Path(__file__).resolve().parents[1] / "custom_components" / "madplan" / "retter.json"

# ---------------------------------------------------------------- proteiner
# t: titel-form, l: i en sætning, vare: hvad der købes, m: mængde pr. person, e: enhed, steg: hvordan det steges
P = {
    "kylling": dict(t="Kylling", l="kylling", vare="kyllingebryst", m=130, e="g", steg="skåret i strimler, til den er gennemstegt (6-8 min)"),
    "kyllingelaar": dict(t="Kyllingelår", l="kyllingelår", vare="kyllingeoverlår", m=170, e="g", steg="i stykker, til de er gennemstegte (10-12 min)"),
    "kalkun": dict(t="Kalkun", l="kalkun", vare="kalkunbryst", m=130, e="g", steg="i strimler, til den er gennemstegt (6-8 min)"),
    "svin": dict(t="Svinekød", l="svinekød", vare="svinekød i strimler", m=125, e="g", steg="i strimler, til det er gennemstegt (5-6 min)"),
    "okse": dict(t="Oksekød", l="oksekød", vare="oksekød i strimler", m=120, e="g", steg="i strimler ved høj varme (3-4 min)"),
    "hakket_okse": dict(t="Hakket oksekød", l="hakket oksekød", vare="hakket oksekød", m=125, e="g", steg="smuldret, til det er brunet (5 min)"),
    "hakket_svin": dict(t="Hakket svinekød", l="hakket svinekød", vare="hakket svinekød", m=125, e="g", steg="smuldret, til det er brunet (5 min)"),
    "hakket_kylling": dict(t="Hakket kylling", l="hakket kylling", vare="hakket kylling", m=125, e="g", steg="smuldret, til det er gennemstegt (5 min)"),
    "hakket_blanding": dict(t="Hakket grise- og kalvekød", l="hakket grise- og kalvekød", vare="hakket grise- og kalvekød", m=125, e="g", steg="smuldret, til det er brunet (5 min)"),
    "plantefars": dict(t="Plantefars", l="plantefars", vare="plantefars", m=110, e="g", steg="smuldret, til den er brunet (4-5 min)"),
    "laks": dict(t="Laks", l="laks", vare="laksefilet", m=130, e="g", steg="i stykker, 2-3 min på hver side"),
    "torsk": dict(t="Torsk", l="torsk", vare="torskefilet", m=150, e="g", steg="i stykker, 2-3 min på hver side"),
    "sej": dict(t="Sej", l="sej", vare="sejfilet", m=150, e="g", steg="i stykker, 2-3 min på hver side"),
    "rejer": dict(t="Rejer", l="rejer", vare="rejer", m=100, e="g", steg="kun til de er varme (1-2 min)"),
    "tofu": dict(t="Tofu", l="tofu", vare="tofu", m=125, e="g", steg="i tern, til den er gylden (8 min)"),
    "kikaerter": dict(t="Kikærter", l="kikærter", vare="kikærter", m=120, e="g", steg="i 3-4 min - drænet og skyllet"),
    "kidneybonner": dict(t="Kidneybønner", l="kidneybønner", vare="kidneybønner", m=110, e="g", steg="i 3-4 min - drænet og skyllet"),
    "sorte_bonner": dict(t="Sorte bønner", l="sorte bønner", vare="sorte bønner", m=110, e="g", steg="i 3-4 min - drænet og skyllet"),
    "linser": dict(t="Røde linser", l="røde linser", vare="røde linser", m=70, e="g", steg="kort - de koger med i retten"),
    "halloumi": dict(t="Halloumi", l="halloumi", vare="halloumi", m=80, e="g", steg="i skiver, til den er gylden (2 min på hver side)"),
    "aeg": dict(t="Æg", l="æg", vare="æg", m=2, e="stk", steg="som røræg i lidt olie (2 min)"),
    "moerbrad": dict(t="Svinemørbrad", l="svinemørbrad", vare="svinemørbrad", m=150, e="g", steg="brunet hele vejen rundt og færdig i ovnen (15 min)"),
    "nakke": dict(t="Nakkekoteletter", l="nakkekoteletter", vare="nakkekoteletter", m=170, e="g", steg="4-5 min på hver side"),
    "medister": dict(t="Medister", l="medister", vare="medisterpølse", m=150, e="g", steg="ved jævn varme, til den er gennemstegt (15 min)"),
    "blomkaal": dict(t="Blomkål", l="blomkål", vare="blomkål", m=200, e="g", steg="i små buketter, til den er gylden (8-10 min)"),
    "svampe": dict(t="Svampe", l="svampe", vare="champignon", m=150, e="g", steg="i skiver, til de er gyldne (6 min)"),
    "tun": dict(t="Tun", l="tun", vare="tun i vand", m=80, e="g", steg="drænet - den skal kun varmes"),
    "hakket_lam": dict(t="Hakket lammekød", l="hakket lammekød", vare="hakket lammekød", m=125, e="g", steg="smuldret, til det er brunet (5 min)"),
    "skinke": dict(t="Skinke", l="skinke", vare="skinketern", m=60, e="g", steg="kun til den er varm (2 min)"),
    "spinat": dict(t="Spinat", l="spinat", vare="spinat", m=80, e="g", steg="kun til den falder sammen (1 min)"),
    "kartoffel": dict(t="Kartofler", l="kartofler", vare="kartofler", m=150, e="g", steg="kogt og skåret i tern"),
}

STEG = ["kylling", "svin", "okse", "rejer", "tofu", "kikaerter", "kalkun"]
HAKKET = ["hakket_okse", "hakket_svin", "hakket_kylling", "hakket_blanding", "plantefars"]
FISK = ["laks", "torsk", "sej"]
VEG = ["tofu", "kikaerter", "kidneybonner", "sorte_bonner", "linser", "halloumi", "aeg", "blomkaal", "svampe"]


def I(navn: str, m: float, e: str = "g", basis: bool = False) -> tuple:
    return (navn, m, e, basis)


B = lambda navn, m=1, e="tsk": I(navn, m, e, True)  # noqa: E731 - basisvarer (krydderier, olie): købes kun, hvis de mangler

# ---------------------------------------------------------------- familier
# navn: formatstreng med {t} (titel) / {l} (lille); koekken, niveau, tid, boern, saeson, proteiner, ingredienser, trin
F: list[dict] = []


def fam(navn, koekken, niveau, tid, boern, proteiner, ing, trin, saeson="hele", kort=""):
    F.append(dict(navn=navn, koekken=koekken, niveau=niveau, tid=tid, boern=boern, proteiner=proteiner, ing=ing,
                  trin=trin, saeson=saeson, kort=kort))


# --- asiatisk
fam("Wok med {l} og grøntsager", "asiatisk", "hverdag", 25, True, STEG + ["svampe", "hakket_svin"],
    [I("jasminris", 75), I("wokgrøntsager", 200), I("hvidløg", 1, "stk"), I("ingefær", 5), I("sojasauce", 20, "ml"), B("olie", 1, "spsk")],
    ["Kog risene efter anvisningen på posen.", "Steg {l} i olie på en varm pande eller wok {steg}.",
     "Tilsæt hakket hvidløg, revet ingefær og grøntsagerne, og steg 3-4 min, så de stadig er sprøde.",
     "Rør sojasaucen i, smag til og server med risene."], kort="Hurtig wok med sprøde grøntsager og ris.")
fam("Teriyaki-{l} med ris og broccoli", "asiatisk", "hverdag", 25, True, ["kylling", "laks", "tofu", "svin", "kalkun", "okse"],
    [I("jasminris", 75), I("broccoli", 150), I("teriyakisauce", 30, "ml"), I("forårsløg", 1, "stk"), B("sesamfrø", 1), B("olie", 1, "spsk")],
    ["Kog risene.", "Steg {l} {steg}.", "Hæld teriyakisaucen over og lad det simre 2 min, så saucen bliver blank.",
     "Damp broccolien i 4 min.", "Server med ris, forårsløg og sesamfrø."], kort="Sød, blank teriyaki med ris og broccoli.")
fam("Rød karry med {l}", "asiatisk", "hverdag", 30, False, ["kylling", "rejer", "tofu", "kikaerter", "svin", "blomkaal", "laks", "okse"],
    [I("jasminris", 75), I("kokosmælk", 100, "ml"), I("rød karrypasta", 15), I("peberfrugt", 0.5, "stk"), I("sukkerærter", 60), I("lime", 0.25, "stk"), B("fiskesauce", 1, "tsk")],
    ["Kog risene.", "Steg karrypastaen i lidt olie i 1 min, så den dufter.", "Tilsæt {l} og steg {steg}.",
     "Hæld kokosmælken på, tilsæt peberfrugt og sukkerærter, og lad det simre 6-8 min.",
     "Smag til med fiskesauce og limesaft, og server med ris."], kort="Cremet thaikarry med kokos og lime.")
fam("Mild gul karry med {l}", "asiatisk", "hverdag", 30, True, ["kylling", "kikaerter", "tofu", "kalkun", "blomkaal"],
    [I("basmati ris", 75), I("kokosmælk", 100, "ml"), I("løg", 0.5, "stk"), I("gulerødder", 1, "stk"), I("frosne ærter", 50), B("karry", 1), B("olie", 1, "spsk")],
    ["Kog risene.", "Svits hakket løg og karry i olie i 2 min.", "Tilsæt {l} og steg {steg}.",
     "Tilsæt gulerødder i tern og kokosmælk, og lad det simre 10 min.", "Rør ærterne i det sidste minut og server med ris."],
    kort="Mild, børnevenlig karry med kokos og ærter.")
fam("Nudler med {l} og peanutsauce", "asiatisk", "hverdag", 25, True, ["kylling", "tofu", "svin", "rejer"],
    [I("risnudler", 75), I("peanutbutter", 20), I("sojasauce", 15, "ml"), I("gulerødder", 1, "stk"), I("agurk", 0.25, "stk"), I("lime", 0.25, "stk"), B("olie", 1, "spsk")],
    ["Kog nudlerne efter anvisningen.", "Steg {l} {steg}.", "Rør peanutbutter, sojasauce, limesaft og lidt vand sammen til en sauce.",
     "Vend nudler, sauce og {l} sammen, og server med gulerod og agurk i strimler."], kort="Nudler i cremet peanutsauce.")
fam("Stegte ris med {l}", "asiatisk", "hverdag", 20, True, ["kylling", "rejer", "svin", "tofu", "aeg", "skinke"],
    [I("jasminris", 70), I("æg", 1, "stk"), I("frosne ærter", 50), I("gulerødder", 1, "stk"), I("forårsløg", 1, "stk"), I("sojasauce", 15, "ml"), B("olie", 1, "spsk")],
    ["Kog risene og lad dem køle lidt af (gerne rester fra i går).", "Steg {l} {steg}, og tag det af panden.",
     "Steg gulerod og ærter 3 min, skub til siden og rør æggene på panden.",
     "Tilsæt risene og {l}, steg 3-4 min og smag til med sojasauce og forårsløg."], kort="Hurtige stegte ris - god til rester.")
fam("Bao-skål med {l}", "asiatisk", "hygge", 35, True, ["kylling", "svin", "tofu", "laks"],
    [I("sushiris", 70), I("agurk", 0.25, "stk"), I("gulerødder", 1, "stk"), I("edamamebønner", 50), I("sojasauce", 15, "ml"), I("sesamolie", 5, "ml"), B("sriracha", 1)],
    ["Kog sushirisene og smag til med lidt eddike og sukker.", "Steg {l} {steg} og pensl med sojasauce.",
     "Skær agurk og gulerod i tynde strimler.", "Saml skålene: ris, {l}, grøntsager, edamame og en klat sriracha."],
    kort="Farverig skål med ris, sprøde grøntsager og {l}.")
fam("Pho-suppe med {l}", "asiatisk", "hygge", 35, False, ["okse", "kylling", "tofu"],
    [I("risnudler", 60), I("bouillon", 400, "ml"), I("ingefær", 10), I("stjerneanis", 0.25, "stk"), I("bønnespirer", 50), I("lime", 0.25, "stk"), I("frisk koriander", 5), B("fiskesauce", 1)],
    ["Kog bouillon med ingefær i skiver og stjerneanis i 15 min.", "Kog nudlerne og fordel dem i skåle.",
     "Steg {l} {steg}, eller læg tynde skiver direkte i den kogende suppe.",
     "Hæld suppen over nudlerne og top med bønnespirer, koriander og lime."], kort="Duftende vietnamesisk nudelsuppe.")
fam("Sweet chili-{l} med nudler", "asiatisk", "hverdag", 20, True, ["kylling", "laks", "tofu", "rejer"],
    [I("ægnudler", 75), I("sweet chili sauce", 30, "ml"), I("broccoli", 100), I("peberfrugt", 0.5, "stk"), B("olie", 1, "spsk")],
    ["Kog nudlerne.", "Steg {l} {steg}.", "Tilsæt broccoli og peberfrugt og steg 3 min.",
     "Vend sweet chili sauce og nudler i, og server med det samme."], kort="Sød-stærk og klar på 20 minutter.")

# --- italiensk
fam("Pasta bolognese med {l}", "italiensk", "hverdag", 35, True, HAKKET + ["linser"],
    [I("spaghetti", 100), I("hakkede tomater", 100), I("løg", 0.5, "stk"), I("gulerødder", 1, "stk"), I("tomatpuré", 15), I("revet parmesan", 10), B("oregano", 1), B("olie", 1, "spsk")],
    ["Svits hakket løg og revet gulerod i olie i 3 min.", "Tilsæt {l} og steg {steg}.",
     "Tilsæt tomatpuré, hakkede tomater og oregano, og lad sovsen simre 15-20 min.",
     "Kog spaghettien, og server med sovsen og parmesan."], kort="Klassisk kødsovs - mild og børnevenlig.")
fam("Lasagne med {l}", "italiensk", "hygge", 75, True, ["hakket_okse", "hakket_blanding", "plantefars", "linser"],
    [I("lasagneplader", 60), I("hakkede tomater", 120), I("løg", 0.5, "stk"), I("mælk", 120, "ml"), I("hvedemel", 12), I("smør", 12), I("revet mozzarella", 30), B("oregano", 1)],
    ["Lav kødsovs: svits løg, tilsæt {l} og steg {steg}, kom tomaterne i og lad det simre 15 min.",
     "Lav bechamel: smelt smør, rør mel i og spæd med mælk, til den tykner.",
     "Læg sovs, plader og bechamel i lag i et fad, og slut med bechamel og ost.",
     "Bag ved 200 °C i 35-40 min, til lasagnen er gylden."], kort="Lag på lag med god sovs og gylden ost.")
fam("Pasta med {l} i flødesauce", "italiensk", "hverdag", 25, True, ["kylling", "laks", "svampe", "rejer", "kalkun", "skinke", "spinat"],
    [I("penne", 100), I("madlavningsfløde", 80, "ml"), I("spinat", 40), I("hvidløg", 1, "stk"), I("revet parmesan", 10), B("olie", 1, "spsk")],
    ["Kog pastaen.", "Steg {l} {steg}.", "Tilsæt hakket hvidløg og fløde, og lad det simre 3 min.",
     "Vend spinat og pasta i, og server med parmesan."], kort="Cremet pasta med spinat.")
fam("Pasta med tomatsauce og {l}", "italiensk", "hverdag", 25, True, ["kylling", "kikaerter", "tofu", "rejer", "aeg"],
    [I("fusilli", 100), I("hakkede tomater", 120), I("hvidløg", 1, "stk"), I("frisk basilikum", 3), I("squash", 0.3, "stk"), B("olie", 1, "spsk")],
    ["Kog pastaen.", "Steg {l} {steg}.", "Tilsæt hvidløg og squash i tern, og steg 2 min.",
     "Hæld tomaterne på og lad det simre 8 min. Vend pasta og basilikum i."], kort="Enkel tomatpasta med grønt.")
fam("Pasta pesto med {l}", "italiensk", "hverdag", 20, True, ["kylling", "laks", "halloumi", "aeg", "rejer", "kikaerter", "svampe"],
    [I("spaghetti", 100), I("pesto", 30), I("cherrytomater", 80), I("revet parmesan", 10)],
    ["Kog pastaen.", "Steg {l} {steg}.", "Vend pasta, pesto og halverede cherrytomater sammen.",
     "Top med {l} og parmesan."], kort="Hurtig pesto-pasta.")
fam("Risotto med {l}", "italiensk", "hygge", 40, False, ["svampe", "rejer", "kylling", "laks", "spinat", "skinke"],
    [I("risottoris", 80), I("bouillon", 300, "ml"), I("løg", 0.5, "stk"), I("revet parmesan", 15), I("smør", 10), I("hvidvin", 30, "ml"), B("olie", 1, "spsk")],
    ["Svits hakket løg og ris i olie i 2 min.", "Hæld hvidvinen på og lad den koge ind.",
     "Tilsæt varm bouillon lidt ad gangen under omrøring i 18-20 min.", "Steg {l} {steg}.",
     "Rør smør og parmesan i risottoen og top med {l}."], kort="Cremet risotto - tid til at røre.")
fam("Pizza med {l}", "italiensk", "hygge", 45, True, ["kylling", "hakket_okse", "svampe", "halloumi", "skinke", "tun", "spinat"],
    [I("pizzadej", 1, "stk"), I("tomatsauce", 50, "ml"), I("revet mozzarella", 50), I("peberfrugt", 0.3, "stk"), I("rødløg", 0.25, "stk"), B("oregano", 1)],
    ["Varm ovnen til 250 °C.", "Steg {l} {steg}.", "Rul dejen ud, smør med tomatsauce og fordel ost, {l} og grøntsager.",
     "Bag pizzaen 10-12 min, til bunden er sprød."], kort="Fredagspizza på den nemme måde.")
fam("Ovnbagt pasta med {l}", "italiensk", "hverdag", 40, True, ["hakket_okse", "kylling", "plantefars", "svampe"],
    [I("penne", 90), I("hakkede tomater", 100), I("madlavningsfløde", 50, "ml"), I("revet mozzarella", 35), I("løg", 0.5, "stk"), B("oregano", 1)],
    ["Kog pastaen 2 min kortere end anvist.", "Steg løg og {l} {steg}.",
     "Bland pasta, tomater, fløde og {l} i et fad og drys med ost.", "Bag ved 200 °C i 20 min."], kort="Pastafad med gylden ost.")
fam("Gnocchi med {l} og spinat", "italiensk", "hverdag", 20, True, ["kylling", "svampe", "halloumi", "rejer", "skinke", "laks"],
    [I("gnocchi", 125), I("madlavningsfløde", 60, "ml"), I("spinat", 50), I("hvidløg", 1, "stk"), I("revet parmesan", 10), B("olie", 1, "spsk")],
    ["Steg gnocchien gylden på panden i 6-8 min.", "Steg {l} {steg}.",
     "Tilsæt hvidløg, fløde og spinat, og lad det simre 2 min.", "Vend gnocchien i og server med parmesan."],
    kort="Sprøde gnocchi i cremet sauce.")

# --- mexicansk
fam("Tacos med {l}", "mexicansk", "hverdag", 25, True, HAKKET + ["kylling", "sorte_bonner", "kidneybonner", "torsk", "rejer", "svampe"],
    [I("tortillas", 2, "stk"), I("tacokrydderi", 8), I("salat", 30), I("tomat", 1, "stk"), I("revet cheddar", 20), I("creme fraiche", 30), I("majs", 40)],
    ["Steg {l} {steg}.", "Tilsæt tacokrydderi og en skvæt vand, og lad det simre 3 min.",
     "Varm tortillas og skær salat og tomat.", "Fyld tortillas med {l}, grønt, majs, ost og creme fraiche."],
    kort="Byg-selv-tacos til hele familien.")
fam("Chili con carne med {l}", "mexicansk", "hverdag", 45, True, ["hakket_okse", "hakket_blanding", "plantefars"],
    [I("kidneybønner", 80), I("hakkede tomater", 120), I("løg", 0.5, "stk"), I("peberfrugt", 0.5, "stk"), I("jasminris", 70), I("creme fraiche", 25), B("chili", 0.5), B("spidskommen", 1)],
    ["Svits løg og peberfrugt i olie.", "Tilsæt {l} og steg {steg}.",
     "Tilsæt krydderier, tomater og bønner, og lad chilien simre 25 min.", "Kog risene og server med en klat creme fraiche."],
    kort="Varm og mættende gryde.")
fam("Chili sin carne med {l}", "mexicansk", "hverdag", 40, True, ["sorte_bonner", "kidneybonner", "linser"],
    [I("hakkede tomater", 120), I("løg", 0.5, "stk"), I("peberfrugt", 0.5, "stk"), I("søde kartofler", 120), I("jasminris", 60), I("avocado", 0.5, "stk"), B("spidskommen", 1), B("røget paprika", 1)],
    ["Svits løg, peberfrugt og søde kartofler i tern i 5 min.", "Tilsæt krydderier, tomater og {l} ({steg}).",
     "Lad det simre 20-25 min, til kartoflerne er møre.", "Server med ris og avocado."], kort="Vegetarchili med søde kartofler.")
fam("Burritos med {l}", "mexicansk", "hverdag", 30, True, ["kylling", "hakket_okse", "sorte_bonner", "plantefars"],
    [I("store tortillas", 1, "stk"), I("jasminris", 50), I("sorte bønner", 50), I("revet cheddar", 25), I("salsa", 30), I("salat", 20)],
    ["Kog risene.", "Steg {l} {steg} og krydr med lidt spidskommen.",
     "Fyld tortillas med ris, bønner, {l}, salsa, salat og ost.", "Rul dem stramt og varm dem på panden 1-2 min på hver side."],
    kort="Fyldte burritos - nemme at spise.")
fam("Enchiladas med {l}", "mexicansk", "hygge", 50, True, ["kylling", "hakket_okse", "sorte_bonner"],
    [I("tortillas", 2, "stk"), I("tomatsauce", 80, "ml"), I("revet cheddar", 35), I("løg", 0.5, "stk"), I("majs", 40), I("creme fraiche", 25), B("spidskommen", 1)],
    ["Steg løg og {l} {steg}, og krydr med spidskommen.", "Fyld tortillas med {l} og majs, rul dem og læg dem i et fad.",
     "Hæld tomatsaucen over og drys med ost.", "Bag ved 200 °C i 20 min og server med creme fraiche."], kort="Ovnbagte tortillas med ost.")
fam("Quesadillas med {l}", "mexicansk", "hverdag", 20, True, ["kylling", "sorte_bonner", "hakket_okse", "svampe", "skinke", "spinat"],
    [I("tortillas", 2, "stk"), I("revet cheddar", 40), I("peberfrugt", 0.3, "stk"), I("salsa", 30), I("salat", 30)],
    ["Steg {l} {steg}.", "Fordel ost, {l} og peberfrugt på halvdelen af hver tortilla og fold den.",
     "Steg quesadillas på en tør pande 2-3 min på hver side, til osten smelter.", "Server med salsa og salat."],
    kort="Sprøde, ostefyldte tortillas.")
fam("Mexicansk risret med {l}", "mexicansk", "hverdag", 30, True, ["kylling", "sorte_bonner", "hakket_okse", "kidneybonner"],
    [I("jasminris", 70), I("hakkede tomater", 80), I("majs", 50), I("peberfrugt", 0.5, "stk"), I("løg", 0.5, "stk"), B("spidskommen", 1), B("røget paprika", 1)],
    ["Svits løg og peberfrugt.", "Tilsæt {l} og steg {steg}.",
     "Tilsæt ris, krydderier, tomater og 2 dl vand pr. person, og lad det koge under låg i 15 min.", "Vend majs i og server."],
    kort="Alt i én gryde.", )

# --- dansk og nordisk
fam("Frikadeller med kartofler og {k}", "dansk", "hverdag", 45, True, ["hakket_blanding"],
    [I("kartofler", 250), I("æg", 0.5, "stk"), I("havregryn", 15), I("løg", 0.25, "stk"), I("mælk", 30, "ml"), I("smør", 10), B("salt", 1)],
    ["Rør farsen sammen af kød, revet løg, æg, havregryn og mælk, og krydr med salt og peber.",
     "Kog kartoflerne.", "Form frikadeller og steg dem i smør 5-6 min på hver side.", "Server med kartofler og {k}."],
    kort="Hjemmelavede frikadeller.")
fam("Stegt flæsk med persillesovs", "dansk", "hygge", 45, True, ["__flaesk"],
    [I("stegeflæsk", 150), I("kartofler", 250), I("mælk", 150, "ml"), I("hvedemel", 12), I("smør", 12), I("frisk persille", 15)],
    ["Kog kartoflerne.", "Steg flæsket sprødt på panden eller i ovnen ved 200 °C i ca. 25 min.",
     "Lav sovsen: smelt smør, rør mel i, spæd med mælk og kog 3 min. Rør hakket persille i.",
     "Server flæsket med kartofler og persillesovs."], kort="Danmarks nationalret.")
fam("Boller i karry", "dansk", "hygge", 60, True, ["hakket_blanding"],
    [I("æg", 0.5, "stk"), I("løg", 0.5, "stk"), I("æble", 0.5, "stk"), I("madlavningsfløde", 50, "ml"), I("hvedemel", 12), I("jasminris", 75), B("karry", 1)],
    ["Rør farsen med æg og salt, og kog små boller i let saltet vand i 8 min. Gem 3 dl af vandet pr. 2 personer.",
     "Svits løg og karry i smør, rør mel i og spæd med kogevandet og fløde.", "Tilsæt æble i tern og bollerne, og lad det simre 5 min.",
     "Server med ris."], kort="Klassiske kødboller i karrysovs.")
fam("Biksemad med spejlæg", "dansk", "hverdag", 30, True, ["__biksemad"],
    [I("kartofler", 250), I("løg", 0.5, "stk"), I("pålægsskinke", 60), I("æg", 1, "stk"), I("rødbeder", 40), B("worcestershiresauce", 1)],
    ["Skær kogte kartofler (gerne rester), løg og skinke i tern.", "Steg kartoflerne sprøde, tilsæt løg og skinke, og steg 5 min.",
     "Steg spejlæg.", "Server biksemaden med spejlæg, rødbeder og worcestershiresauce."], kort="God til rester af kartofler.")
fam("Fiskefrikadeller med kartofler og remoulade", "dansk", "hverdag", 30, True, ["__fiskefrikadeller"],
    [I("fiskefrikadeller", 3, "stk"), I("kartofler", 250), I("remoulade", 30), I("gulerødder", 1, "stk"), I("citron", 0.25, "stk")],
    ["Kog kartoflerne.", "Steg fiskefrikadellerne gyldne 3-4 min på hver side.", "Riv gulerødderne til en hurtig råkost med citron.",
     "Server med kartofler, remoulade og råkost."], kort="Nem fiskeret med remoulade.")
fam("Medister med kartofler og rødkål", "dansk", "hygge", 40, True, ["medister"],
    [I("kartofler", 250), I("rødkål", 80), I("smør", 10), B("salt", 1)],
    ["Kog kartoflerne.", "Steg medisteren {steg}, og vend den undervejs.", "Varm rødkålen.",
     "Server med kartofler, rødkål og lidt af stegefedtet."], kort="Hjemlig vinterret.", saeson="vinter")
fam("Brændende kærlighed", "dansk", "hverdag", 35, True, ["__baconloeg"],
    [I("kartofler", 300), I("bacon i tern", 60), I("løg", 1, "stk"), I("mælk", 50, "ml"), I("smør", 10), I("rødbeder", 40)],
    ["Kog kartoflerne og mos dem med mælk og smør.", "Steg bacon sprødt, og steg løg i skiver gyldne i fedtet.",
     "Top mosen med bacon og løg.", "Server med rødbeder."], kort="Kartoffelmos med sprød bacon og løg.", saeson="vinter")
fam("Ovnbagt {l} med kartofler og grønt", "dansk", "hverdag", 50, True, ["kyllingelaar", "laks", "torsk", "nakke", "blomkaal", "kikaerter", "moerbrad", "sej"],
    [I("kartofler", 250), I("gulerødder", 1, "stk"), I("rødløg", 0.5, "stk"), I("broccoli", 100), B("olie", 1, "spsk"), B("timian", 1)],
    ["Varm ovnen til 200 °C.", "Skær kartofler, gulerødder og løg i både, vend dem i olie og timian, og bag dem 25 min.",
     "Læg {l} på fadet og bag 15-20 min mere, til alt er færdigt. Tilsæt broccolien de sidste 8 min.",
     "Smag til med salt og peber og server."], kort="Alt på én bradepande.")
fam("{t} med kartoffelmos og ærter", "dansk", "hverdag", 40, True, ["nakke", "kyllingelaar", "torsk", "medister"],
    [I("kartofler", 250), I("mælk", 50, "ml"), I("smør", 10), I("frosne ærter", 80), B("salt", 1)],
    ["Kog kartoflerne og mos dem med mælk og smør.", "Steg {l} {steg}.", "Kog ærterne i 2 min.",
     "Server med kartoffelmos og ærter."], kort="Hjemlig ret, som børn kan lide.")
fam("Fiskefilet med kartofler og {s}", "dansk", "hverdag", 30, True, ["torsk", "sej", "laks"],
    [I("kartofler", 250), I("rugmel", 15), I("smør", 10), I("citron", 0.25, "stk"), I("frosne ærter", 60), B("salt", 1)],
    ["Kog kartoflerne.", "Vend fisken i rugmel og salt, og steg den i smør {steg}.", "Kog ærterne.",
     "Server fisken med kartofler, ærter, citron og {s}."], kort="Stegt fisk på dansk.")
fam("Kartoffelsuppe med {l}", "dansk", "hverdag", 35, True, ["__baconsuppe", "svampe", "kikaerter"],
    [I("kartofler", 200), I("porrer", 0.5, "stk"), I("bouillon", 300, "ml"), I("madlavningsfløde", 40, "ml"), I("rugbrød", 1, "stk")],
    ["Svits porrer i ringe i olie.", "Tilsæt kartofler i tern og bouillon, og kog 15 min.", "Blend suppen og rør fløden i.",
     "Steg {l} {steg} og server på toppen med rugbrød."], kort="Varm, cremet suppe.", saeson="vinter")
fam("Hakkebøf med bløde løg og kartofler", "dansk", "hverdag", 35, True, ["hakket_okse"],
    [I("kartofler", 250), I("løg", 1, "stk"), I("smør", 10), I("brun sovs", 50, "ml"), I("agurkesalat", 30)],
    ["Kog kartoflerne.", "Form bøffer og steg dem 3-4 min på hver side.", "Steg løg i skiver bløde og gyldne i smør.",
     "Server med kartofler, løg, sovs og agurkesalat."], kort="Klassisk hakkebøf.")
fam("Gule ærter med {l}", "dansk", "hygge", 90, False, ["__gulearter"], [
    I("gule flækærter", 80), I("gulerødder", 1, "stk"), I("porrer", 0.5, "stk"), I("kartofler", 100), I("røget medisterpølse", 100), B("timian", 1)],
    ["Kog ærterne i vand i 45 min under omrøring.", "Tilsæt gulerod, porre og kartofler i tern, og kog 25 min mere.",
     "Varm pølsen i suppen de sidste 10 min.", "Server med sennep og rugbrød."], kort="Gammeldags vinterret.", saeson="vinter")

# --- mellemøstlig / indisk / middelhav
fam("Dal med {l} og ris", "indisk", "hverdag", 35, True, ["linser", "kikaerter", "blomkaal"],
    [I("røde linser", 50), I("hakkede tomater", 80), I("kokosmælk", 60, "ml"), I("løg", 0.5, "stk"), I("spinat", 30), I("basmati ris", 60), B("garam masala", 1), B("gurkemeje", 0.5)],
    ["Svits løg med krydderierne i 2 min.", "Tilsæt linser, {l}, tomater, kokosmælk og 1 dl vand pr. person.",
     "Lad det simre 20 min, til linserne er bløde. Rør spinaten i.", "Server med ris."], kort="Mild indisk linsegryde.")
fam("Tikka masala med {l}", "indisk", "hverdag", 35, True, ["kylling", "kikaerter", "blomkaal", "tofu", "rejer", "laks"],
    [I("tikka masala sauce", 100, "ml"), I("basmati ris", 75), I("løg", 0.5, "stk"), I("naturel yoghurt", 30), I("frisk koriander", 3), B("olie", 1, "spsk")],
    ["Kog risene.", "Steg løg og {l} {steg}.", "Hæld saucen på og lad det simre 10 min.",
     "Server med ris, en klat yoghurt og koriander."], kort="Cremet indisk favorit.")
fam("Butter chicken-gryde med {l}", "indisk", "hygge", 45, True, ["kylling", "kikaerter", "blomkaal"],
    [I("hakkede tomater", 100), I("madlavningsfløde", 50, "ml"), I("smør", 10), I("løg", 0.5, "stk"), I("ingefær", 5), I("basmati ris", 75), B("garam masala", 1)],
    ["Svits løg, ingefær og garam masala i smør.", "Tilsæt {l} og steg {steg}.",
     "Tilsæt tomater og lad det simre 15 min. Rør fløden i.", "Server med ris."], kort="Mild, smøragtig tomatkarry.")
fam("Shakshuka med {l}", "mellemøstlig", "hverdag", 30, True, ["aeg", "kikaerter", "halloumi"],
    [I("hakkede tomater", 150), I("peberfrugt", 0.5, "stk"), I("løg", 0.5, "stk"), I("æg", 2, "stk"), I("kartofler", 150), B("spidskommen", 1), B("røget paprika", 1)],
    ["Kog eller ovnbag kartoflerne i både.", "Svits løg og peberfrugt i 5 min med krydderierne.",
     "Tilsæt tomater og {l}, og lad det simre 10 min.", "Lav små huller, slå æggene ud i dem og lad dem stivne under låg i 6-8 min."],
    kort="Æg pocheret i krydret tomatsauce.")
fam("Falafel-skål med {l}", "mellemøstlig", "hverdag", 30, True, ["kikaerter", "halloumi", "kylling"],
    [I("falafel", 5, "stk"), I("bulgur", 60), I("agurk", 0.3, "stk"), I("tomat", 1, "stk"), I("hummus", 40), I("naturel yoghurt", 30)],
    ["Kog bulguren.", "Bag falafler i ovnen efter anvisningen.", "Steg {l} {steg}.",
     "Saml skålen med bulgur, falafel, {l}, grønt, hummus og yoghurt."], kort="Skål med falafel og hummus.")
fam("Kebab i pita med {l}", "mellemøstlig", "hverdag", 25, True, ["kylling", "hakket_okse", "halloumi", "kikaerter"],
    [I("pitabrød", 2, "stk"), I("salat", 30), I("tomat", 1, "stk"), I("agurk", 0.25, "stk"), I("hvidløgsdressing", 30, "ml"), B("kebabkrydderi", 1)],
    ["Steg {l} {steg} med kebabkrydderi.", "Varm pitabrødene.", "Skær grøntsagerne.",
     "Fyld pitabrødene med {l}, grønt og dressing."], kort="Hjemmelavet pitakebab.")
fam("Græsk ovnret med {l}", "middelhav", "hverdag", 45, True, ["kyllingelaar", "kikaerter", "laks", "halloumi"],
    [I("kartofler", 200), I("cherrytomater", 80), I("rødløg", 0.5, "stk"), I("feta", 30), I("oliven", 20), I("citron", 0.25, "stk"), B("oregano", 1), B("olie", 1, "spsk")],
    ["Varm ovnen til 200 °C.", "Vend kartofler, tomater og løg i olie og oregano, og bag 20 min.",
     "Læg {l} på og bag 15-20 min mere.", "Drys med feta og oliven, og pres citron over."], kort="Middelhavsfad med feta og oliven.")
fam("Couscous-salat med {l}", "middelhav", "hverdag", 20, True, ["kylling", "halloumi", "kikaerter", "laks", "rejer"],
    [I("couscous", 70), I("agurk", 0.3, "stk"), I("cherrytomater", 80), I("frisk mynte", 3), I("citron", 0.25, "stk"), I("feta", 25), B("olie", 1, "spsk")],
    ["Hæld kogende vand over couscousen og lad den trække 5 min.", "Steg {l} {steg}.",
     "Vend couscous med grøntsager, mynte, citron og olie.", "Top med {l} og feta."], kort="Frisk salat - fin om sommeren.", saeson="sommer")
fam("Marokkansk gryde med {l}", "mellemøstlig", "hygge", 50, False, ["kyllingelaar", "kikaerter", "blomkaal"],
    [I("hakkede tomater", 100), I("søde kartofler", 120), I("løg", 0.5, "stk"), I("rosiner", 10), I("couscous", 60), B("ras el hanout", 1)],
    ["Svits løg og ras el hanout.", "Tilsæt {l} og steg {steg}.", "Tilsæt søde kartofler, tomater, rosiner og 1 dl vand pr. person, og lad det simre 25 min.",
     "Server med couscous."], kort="Krydret gryde med sødme.")

# --- amerikansk / burgere / ovn
fam("Burger med {l}", "amerikansk", "hygge", 35, True, ["hakket_okse", "kylling", "plantefars", "halloumi", "laks", "hakket_lam"],
    [I("burgerboller", 1, "stk"), I("salat", 20), I("tomat", 1, "stk"), I("cheddar i skiver", 20), I("kartofler", 200), I("burgerdressing", 20, "ml"), B("olie", 1, "spsk")],
    ["Skær kartoflerne i både, vend i olie og bag dem ved 220 °C i 25 min.", "Form bøffer eller skær {l} til, og steg {steg}.",
     "Rist bollerne.", "Byg burgerne med dressing, salat, tomat, ost og {l}."], kort="Hjemmelavede burgere med ovnfritter.")
fam("BBQ-{l} med majs og kartofler", "amerikansk", "hverdag", 45, True, ["kyllingelaar", "nakke", "tofu", "moerbrad"],
    [I("bbq-sauce", 30, "ml"), I("majskolber", 1, "stk"), I("kartofler", 200), I("coleslaw", 50), B("olie", 1, "spsk")],
    ["Bag kartofler i både ved 220 °C i 25 min.", "Pensl {l} med bbq-sauce og steg {steg}.", "Kog majskolberne 8 min.",
     "Server med kartofler, majs og coleslaw."], kort="Barbecue - også uden grill.", saeson="sommer")
fam("Wraps med {l}", "amerikansk", "hverdag", 20, True, ["kylling", "falafel_wrap", "laks", "halloumi", "tun", "skinke", "rejer"],
    [I("tortillas", 2, "stk"), I("salat", 30), I("agurk", 0.25, "stk"), I("peberfrugt", 0.3, "stk"), I("hvidløgsdressing", 25, "ml")],
    ["Steg {l} {steg}.", "Skær grøntsagerne i strimler.", "Fyld tortillas med {l}, grønt og dressing, og rul dem."],
    kort="Hurtige wraps.")
fam("Mac and cheese med {l}", "amerikansk", "hygge", 35, True, ["__bacon", "kylling", "broccoli_mac", "skinke"],
    [I("makaroni", 90), I("mælk", 100, "ml"), I("revet cheddar", 40), I("smør", 10), I("hvedemel", 8)],
    ["Kog makaronien.", "Lav ostesauce: smelt smør, rør mel i, spæd med mælk og smelt osten i.", "Steg {l} {steg}.",
     "Vend makaroni, sauce og {l} sammen og drys med lidt ekstra ost."], kort="Cremet ostepasta.")

# --- supper og gryder
fam("Tomatsuppe med {l}", "dansk", "hverdag", 30, True, ["kikaerter", "aeg", "svampe", "__boller"],
    [I("hakkede tomater", 150), I("løg", 0.5, "stk"), I("bouillon", 200, "ml"), I("madlavningsfløde", 30, "ml"), I("flutes", 0.3, "stk"), B("basilikum", 1)],
    ["Svits løg.", "Tilsæt tomater og bouillon, og kog 15 min.", "Blend suppen og rør fløden i.",
     "Tilsæt {l} ({steg}) og server med brød."], kort="Varm tomatsuppe.", saeson="vinter")
fam("Gullaschgryde med {l}", "europæisk", "hygge", 90, True, ["__gullasch", "svampe"],
    [I("løg", 0.5, "stk"), I("peberfrugt", 0.5, "stk"), I("hakkede tomater", 80), I("kartofler", 200), B("paprika", 2), B("kommen", 0.5)],
    ["Brun kødet eller svampene i olie.", "Tilsæt løg, peberfrugt og paprika, og steg 3 min.",
     "Tilsæt tomater og vand, og lad gryden simre 1 time (svampe: 20 min).", "Server med kartofler."],
    kort="Langtidssimret ungarsk gryde.", saeson="vinter")
fam("Kyllingesuppe med {k}", "dansk", "hverdag", 40, True, ["__kyllingesuppe"],
    [I("kyllingebryst", 100), I("gulerødder", 1, "stk"), I("porrer", 0.5, "stk"), I("bouillon", 400, "ml"), I("suppenudler", 30), B("timian", 1)],
    ["Kog bouillon med gulerod og porre i 10 min.", "Tilsæt kyllingen i tern og kog 10 min.",
     "Tilsæt nudlerne og kog 5 min mere.", "Smag til og server med {k}."], kort="Lun suppe til kolde dage.", saeson="vinter")
fam("Grøntsagssuppe med {l}", "dansk", "hverdag", 35, True, ["linser", "kikaerter", "kidneybonner", "sorte_bonner"],
    [I("gulerødder", 1, "stk"), I("knoldselleri", 60), I("løg", 0.5, "stk"), I("hakkede tomater", 80), I("bouillon", 300, "ml"), I("kartofler", 100)],
    ["Svits løg.", "Tilsæt grøntsager i tern, tomater, bouillon og {l}.", "Lad suppen simre 25 min.",
     "Smag til med salt og peber."], kort="Fyldig suppe med masser af grønt.", saeson="vinter")

# --- salater og bowls
fam("Salat med {l}, kartofler og dressing", "dansk", "hverdag", 25, True, ["kylling", "laks", "aeg", "halloumi", "kikaerter", "tun", "rejer"],
    [I("nye kartofler", 200), I("salat", 50), I("agurk", 0.3, "stk"), I("cherrytomater", 80), I("ærter", 40), I("creme fraiche", 30), B("dild", 1)],
    ["Kog kartoflerne.", "Tilbered {l} {steg}.", "Rør creme fraiche med dild, salt og peber til en dressing.",
     "Saml salaten med kartofler, grønt, {l} og dressing."], kort="Let sommersalat.", saeson="sommer")
fam("Poke bowl med {l}", "asiatisk", "hygge", 30, False, ["laks", "tofu", "rejer", "kylling"],
    [I("sushiris", 70), I("avocado", 0.5, "stk"), I("edamamebønner", 50), I("agurk", 0.25, "stk"), I("sojasauce", 15, "ml"), I("mango", 0.25, "stk"), B("sesamfrø", 1)],
    ["Kog risene.", "Tilbered {l} {steg}, eller brug rå laks af sushikvalitet.", "Skær avocado, agurk og mango i tern.",
     "Saml skålene og dryp med sojasauce og sesamfrø."], kort="Frisk hawaiiansk skål.", saeson="sommer")
fam("Ovnbagte grøntsager med {l} og bulgur", "middelhav", "hverdag", 40, True, ["halloumi", "kikaerter", "kylling", "laks"],
    [I("bulgur", 60), I("squash", 0.3, "stk"), I("peberfrugt", 0.5, "stk"), I("rødløg", 0.5, "stk"), I("aubergine", 0.25, "stk"), I("naturel yoghurt", 30), B("olie", 1, "spsk")],
    ["Varm ovnen til 220 °C og bag grøntsagerne i olie i 25 min.", "Kog bulguren.", "Tilbered {l} {steg}.",
     "Server med en klat yoghurt."], kort="Farverigt fad fra ovnen.")
fam("Buddha bowl med {l}", "middelhav", "hverdag", 30, True, ["kikaerter", "tofu", "aeg", "laks", "halloumi", "kylling"],
    [I("quinoa", 60), I("søde kartofler", 120), I("spinat", 30), I("avocado", 0.5, "stk"), I("hummus", 30), B("olie", 1, "spsk")],
    ["Bag søde kartofler i tern ved 220 °C i 20 min.", "Kog quinoaen.", "Tilbered {l} {steg}.",
     "Saml skålene med quinoa, kartofler, spinat, avocado, {l} og hummus."], kort="Mættende skål med quinoa.")

# --- gourmet og hygge
fam("{t} med flødekartofler og sauce", "fransk", "gourmet", 70, False, ["moerbrad", "laks", "__oksefilet", "__andebryst"],
    [I("kartofler", 250), I("piskefløde", 60, "ml"), I("hvidløg", 1, "stk"), I("bønner", 100), I("smør", 15), I("rødvin", 40, "ml"), B("timian", 1)],
    ["Skær kartoflerne i tynde skiver, læg dem i et fad med fløde og hvidløg, og bag ved 180 °C i 50 min.",
     "Tilbered {l} {steg}, og lad kødet hvile 5 min.", "Kog rødvin ind til det halve og pisk smørret i til en blank sauce.",
     "Damp bønnerne og anret det hele."], kort="Festmiddag med flødekartofler.")
fam("Fiskeret med {l}, hollandaise og asparges", "fransk", "gourmet", 45, False, ["laks", "torsk", "__helleflynder"],
    [I("nye kartofler", 200), I("asparges", 100), I("hollandaise", 40, "ml"), I("citron", 0.25, "stk"), I("smør", 10)],
    ["Kog kartoflerne.", "Steg {l} i smør {steg}.", "Kog aspargesene i 3 min.",
     "Anret med hollandaise og citron."], kort="Fin fiskeret med asparges.", saeson="sommer")
fam("Rejer i hvidløg med {k}", "spansk", "gourmet", 25, False, ["rejer"],
    [I("hvidløg", 2, "stk"), I("chili", 0.25, "stk"), I("frisk persille", 5), I("flutes", 0.5, "stk"), I("citron", 0.25, "stk"), B("olivenolie", 2, "spsk")],
    ["Varm olivenolien med hvidløg i skiver og chili.", "Tilsæt rejerne og steg {steg}.", "Drys med persille og citron.",
     "Server med {k} og godt brød."], kort="Tapas-klassiker.")
fam("Moules frites", "belgisk", "gourmet", 35, False, ["__muslinger"],
    [I("blåmuslinger", 400), I("hvidvin", 50, "ml"), I("skalotteløg", 1, "stk"), I("hvidløg", 1, "stk"), I("kartofler", 200), I("frisk persille", 5), B("olie", 1, "spsk")],
    ["Bag kartofler i både ved 220 °C i 25 min.", "Skyl muslingerne og kassér åbne skaller.",
     "Svits skalotteløg og hvidløg, tilsæt vin og muslinger, og damp under låg i 5 min.", "Drys med persille og server med fritter."],
    kort="Muslinger i hvidvin med fritter.")
fam("Kalvecutlets med {k}", "italiensk", "gourmet", 35, False, ["__kalv"],
    [I("kalveschnitzel", 150), I("panko", 20), I("æg", 0.5, "stk"), I("citron", 0.25, "stk"), I("nye kartofler", 200), I("rucola", 25), B("olie", 2, "spsk")],
    ["Kog kartoflerne.", "Vend kødet i æg og panko.", "Steg det gyldent 2-3 min på hver side.", "Server med {k}, citron og rucola."],
    kort="Sprød schnitzel med citron.")

# --- flere asiatiske
fam("Sursød {l} med ris", "asiatisk", "hverdag", 30, True, ["kylling", "svin", "tofu", "rejer"],
    [I("jasminris", 75), I("sursød sauce", 50, "ml"), I("ananas", 50), I("peberfrugt", 0.5, "stk"), I("løg", 0.5, "stk"), B("olie", 1, "spsk")],
    ["Kog risene.", "Steg {l} {steg}.", "Tilsæt løg, peberfrugt og ananas, og steg 3 min.", "Hæld saucen på, varm igennem og server med ris."],
    kort="Sød og syrlig klassiker.")
fam("Pad thai med {l}", "asiatisk", "hygge", 30, False, ["rejer", "kylling", "tofu"],
    [I("risnudler", 75), I("æg", 1, "stk"), I("bønnespirer", 50), I("forårsløg", 1, "stk"), I("peanuts", 10), I("lime", 0.25, "stk"), I("fiskesauce", 10, "ml"), B("olie", 1, "spsk")],
    ["Læg nudlerne i varmt vand i 8 min.", "Steg {l} {steg}.", "Skub til side, rør æggene på panden, og tilsæt nudler og fiskesauce.",
     "Vend bønnespirer og forårsløg i, og top med peanuts og lime."], kort="Thailandsk nudelret med lime.")
fam("Ramen med {l}", "asiatisk", "hygge", 35, True, ["svin", "kylling", "tofu", "aeg"],
    [I("ramennudler", 80), I("bouillon", 400, "ml"), I("misopasta", 15), I("æg", 1, "stk"), I("pak choi", 0.5, "stk"), I("forårsløg", 1, "stk"), B("sojasauce", 1, "spsk")],
    ["Kog æggene i 7 min, køl dem af og halver dem.", "Varm bouillonen og rør misopasta og sojasauce i.",
     "Kog nudlerne og pak choi.", "Steg {l} {steg}.", "Fordel nudler, suppe, {l}, æg og forårsløg i skåle."], kort="Varm japansk nudelsuppe.")
fam("Bibimbap med {l}", "asiatisk", "hygge", 35, False, ["okse", "tofu", "kylling", "hakket_okse"],
    [I("sushiris", 75), I("æg", 1, "stk"), I("spinat", 40), I("gulerødder", 1, "stk"), I("bønnespirer", 40), I("gochujang", 15), B("sesamolie", 1)],
    ["Kog risene.", "Steg {l} {steg}.", "Svits spinat, gulerod og bønnespirer hver for sig i lidt sesamolie.",
     "Steg spejlæg og saml skålene med ris, grønt, {l}, æg og gochujang."], kort="Koreansk risskål med spejlæg.")
fam("Grøn karry med {l}", "asiatisk", "hverdag", 30, False, ["kylling", "rejer", "tofu", "blomkaal"],
    [I("jasminris", 75), I("kokosmælk", 100, "ml"), I("grøn karrypasta", 15), I("bambusskud", 40), I("sukkerærter", 50), I("thai basilikum", 3), B("fiskesauce", 1)],
    ["Kog risene.", "Steg karrypastaen 1 min.", "Tilsæt {l} og steg {steg}.",
     "Hæld kokosmælk på, tilsæt bambusskud og sukkerærter, og lad det simre 6 min.", "Smag til og top med basilikum."],
    kort="Frisk, krydret thaikarry.")
fam("Massaman-karry med {l}", "asiatisk", "hygge", 45, True, ["kylling", "okse", "kikaerter", "tofu"],
    [I("jasminris", 70), I("kokosmælk", 100, "ml"), I("massaman karrypasta", 15), I("kartofler", 120), I("løg", 0.5, "stk"), I("peanuts", 10)],
    ["Kog risene.", "Steg karrypasta og løg.", "Tilsæt {l} og steg {steg}.",
     "Tilsæt kartofler i tern og kokosmælk, og lad det simre 20 min.", "Top med peanuts."], kort="Mild, rund karry med kartofler.")
fam("Katsu med {l} og ris", "asiatisk", "hygge", 40, True, ["kylling", "tofu", "svin"],
    [I("jasminris", 75), I("panko", 25), I("æg", 0.5, "stk"), I("katsusauce", 30, "ml"), I("spidskål", 60), B("olie", 2, "spsk")],
    ["Kog risene.", "Vend {l} i æg og panko.", "Steg til det er gyldent og gennemstegt.",
     "Server med ris, fintsnittet spidskål og katsusauce."], kort="Sprød japansk paneret ret.")
fam("Satayspyd med {l}", "asiatisk", "hygge", 40, True, ["kylling", "tofu", "svin"],
    [I("jasminris", 70), I("peanutbutter", 20), I("kokosmælk", 40, "ml"), I("agurk", 0.3, "stk"), I("lime", 0.25, "stk"), B("karry", 0.5)],
    ["Kog risene.", "Skær {l} i tern, sæt på spyd og steg {steg}.", "Varm peanutbutter, kokosmælk og karry til en sauce.",
     "Server med ris, agurk og lime."], kort="Spyd med cremet peanutsauce.")
fam("Banh mi med {l}", "asiatisk", "hverdag", 25, False, ["svin", "kylling", "tofu"],
    [I("flutes", 0.5, "stk"), I("gulerødder", 1, "stk"), I("agurk", 0.25, "stk"), I("frisk koriander", 3), I("mayonnaise", 15), B("sojasauce", 1, "spsk")],
    ["Lav hurtige pickles: gulerod i strimler i eddike, sukker og salt i 10 min.", "Steg {l} {steg} med lidt sojasauce.",
     "Fyld brødet med mayo, {l}, pickles, agurk og koriander."], kort="Vietnamesisk sandwich.")
fam("Thai kokossuppe med {l}", "asiatisk", "hverdag", 30, False, ["kylling", "rejer", "tofu", "svampe"],
    [I("kokosmælk", 120, "ml"), I("bouillon", 200, "ml"), I("citrongræs", 0.5, "stk"), I("lime", 0.25, "stk"), I("champignon", 50), I("jasminris", 50), B("fiskesauce", 1)],
    ["Kog bouillon og kokosmælk med citrongræs i 10 min.", "Tilsæt {l} og champignon, og kog 6-8 min.",
     "Smag til med fiskesauce og lime.", "Server med ris."], kort="Syrlig, cremet suppe.")

# --- flere italienske
fam("Carbonara med {l}", "italiensk", "hverdag", 25, True, ["__bacon", "svampe", "laks"],
    [I("spaghetti", 100), I("æg", 1, "stk"), I("revet parmesan", 20), B("sort peber", 1)],
    ["Kog spaghettien.", "Steg {l} {steg}.", "Pisk æg og parmesan sammen.",
     "Vend den varme pasta med {l} og æggeblandingen af varmen, så saucen bliver cremet. Spæd med lidt pastavand."],
    kort="Cremet pasta uden fløde.")
fam("Minestrone med {l}", "italiensk", "hverdag", 40, True, ["kidneybonner", "kikaerter", "__bacon"],
    [I("hakkede tomater", 100), I("gulerødder", 1, "stk"), I("bladselleri", 0.5, "stk"), I("squash", 0.3, "stk"), I("bouillon", 300, "ml"), I("små pastaskruer", 30)],
    ["Svits gulerod og selleri i tern.", "Tilsæt tomater, bouillon og {l}, og kog 15 min.", "Tilsæt squash og pasta, og kog 10 min mere.",
     "Smag til med salt og peber."], kort="Fyldig italiensk grøntsagssuppe.")
fam("Pasta med {l} og citron", "italiensk", "hverdag", 20, True, ["tun", "laks", "rejer", "kylling"],
    [I("linguine", 100), I("citron", 0.25, "stk"), I("kapers", 5), I("frisk persille", 5), I("hvidløg", 1, "stk"), B("olivenolie", 1, "spsk")],
    ["Kog pastaen.", "Varm olivenolie med hvidløg.", "Tilsæt {l} ({steg}), citronskal, kapers og persille.",
     "Vend pastaen i og pres citron over."], kort="Frisk pasta med citron.")
fam("Pasta all'arrabbiata med {l}", "italiensk", "hverdag", 25, False, ["kylling", "kikaerter", "rejer", "tun"],
    [I("penne", 100), I("hakkede tomater", 120), I("hvidløg", 1, "stk"), I("chili", 0.25, "stk"), I("revet parmesan", 10), B("olivenolie", 1, "spsk")],
    ["Kog pastaen.", "Varm olie med hvidløg og chili.", "Tilsæt tomaterne og {l}, og lad det simre 10 min.",
     "Vend pastaen i og server med parmesan."], kort="Stærk tomatpasta.")
fam("Cannelloni med {l}", "italiensk", "hygge", 60, True, ["hakket_okse", "spinat", "plantefars"],
    [I("cannelloni", 50), I("ricotta", 50), I("hakkede tomater", 100), I("revet mozzarella", 30), B("oregano", 1)],
    ["Rør fyldet af {l} ({steg}) og ricotta.", "Fyld cannelloni-rørene og læg dem i et fad.", "Hæld tomaterne over og drys med ost.",
     "Bag ved 200 °C i 35 min."], kort="Fyldte pastarør i tomatsauce.")

# --- flere mexicanske
fam("Fajitas med {l}", "mexicansk", "hverdag", 25, True, ["kylling", "okse", "tofu", "svampe", "rejer", "halloumi"],
    [I("tortillas", 2, "stk"), I("peberfrugt", 0.5, "stk"), I("løg", 0.5, "stk"), I("guacamole", 30), I("creme fraiche", 25), B("fajitakrydderi", 1)],
    ["Steg {l} {steg}.", "Tilsæt peberfrugt og løg i strimler og krydderi, og steg 4 min.", "Varm tortillas.",
     "Server med guacamole og creme fraiche."], kort="Sydende pande med peberfrugt.")
fam("Nachos med {l}", "mexicansk", "hygge", 25, True, ["hakket_okse", "sorte_bonner", "kylling", "plantefars"],
    [I("tortillachips", 60), I("revet cheddar", 40), I("salsa", 40), I("jalapeños", 10), I("creme fraiche", 25), B("tacokrydderi", 1)],
    ["Steg {l} {steg} med tacokrydderi.", "Fordel chips på en bageplade og top med {l} og ost.", "Bag ved 200 °C i 8 min.",
     "Server med salsa, jalapeños og creme fraiche."], kort="Ovnnachos til fredagshygge.")
fam("Fyldte søde kartofler med {l}", "mexicansk", "hverdag", 50, True, ["sorte_bonner", "kylling", "kikaerter", "hakket_okse"],
    [I("søde kartofler", 250), I("majs", 40), I("avocado", 0.5, "stk"), I("lime", 0.25, "stk"), B("spidskommen", 1)],
    ["Bag de søde kartofler hele ved 200 °C i 40-45 min.", "Steg {l} {steg} med spidskommen.", "Mos avocado med limesaft.",
     "Flæk kartoflerne og fyld dem med {l}, majs og avocado."], kort="Bagte søde kartofler med fyld.")
fam("Fyldte peberfrugter med {l}", "mexicansk", "hverdag", 50, True, ["hakket_okse", "linser", "kidneybonner", "hakket_kylling"],
    [I("peberfrugt", 1.5, "stk"), I("jasminris", 40), I("hakkede tomater", 60), I("revet cheddar", 25), B("spidskommen", 1)],
    ["Kog risene.", "Steg {l} {steg} og bland med ris, tomater og spidskommen.", "Fyld de halverede peberfrugter og drys med ost.",
     "Bag ved 200 °C i 25 min."], kort="Ovnbagte peberfrugter med fyld.")

# --- flere danske
fam("Omelet med {l} og salat", "dansk", "hverdag", 20, True, ["svampe", "skinke", "spinat", "kartoffel", "laks", "halloumi"],
    [I("æg", 3, "stk"), I("mælk", 20, "ml"), I("salat", 40), I("tomat", 1, "stk"), B("purløg", 1)],
    ["Pisk æggene med mælk, salt og peber.", "Steg {l} {steg}.", "Hæld æggemassen over og lad den stivne ved lav varme under låg.",
     "Drys med purløg og server med salat."], kort="Hurtig æggeret.")
fam("Æggekage med {l}", "dansk", "hverdag", 25, True, ["__bacon", "svampe", "kartoffel"],
    [I("æg", 2.5, "stk"), I("mælk", 30, "ml"), I("tomat", 1, "stk"), I("rugbrød", 1, "stk"), B("purløg", 1)],
    ["Steg {l} {steg}.", "Pisk æg og mælk, hæld over og lad æggekagen stivne ved lav varme.",
     "Pynt med tomat og purløg.", "Server med rugbrød."], kort="Gammeldags æggekage.")
fam("Frittata med {l}", "italiensk", "hverdag", 30, True, ["kartoffel", "spinat", "svampe", "halloumi", "laks"],
    [I("æg", 2.5, "stk"), I("rødløg", 0.25, "stk"), I("cherrytomater", 60), I("salat", 40), B("olie", 1, "spsk")],
    ["Varm ovnen til 200 °C.", "Steg løg og {l} {steg} i en ovnfast pande.", "Hæld piskede æg over og tilsæt tomaterne.",
     "Bag i ovnen 12-15 min og server med salat."], kort="Ovnbagt æggekage med grønt.")
fam("Karbonader med {k}", "dansk", "hverdag", 40, True, ["hakket_blanding"],
    [I("rasp", 15), I("æg", 0.5, "stk"), I("kartofler", 250), I("frosne ærter", 60), I("smør", 10)],
    ["Form farsen til flade bøffer, vend dem i æg og rasp.", "Steg dem gyldne 4-5 min på hver side.", "Kog kartofler og ærter.",
     "Server med {k}."], kort="Panerede bøffer på dansk.")
fam("Grillet {l} med kartoffelsalat", "dansk", "hygge", 40, True, ["kyllingelaar", "nakke", "laks", "halloumi", "moerbrad"],
    [I("nye kartofler", 200), I("creme fraiche", 40), I("rødløg", 0.25, "stk"), I("radiser", 40), I("salat", 30), B("dild", 1)],
    ["Kog kartoflerne og lad dem køle af.", "Grill eller steg {l} {steg}.", "Vend kartoflerne med creme fraiche, løg, radiser og dild.",
     "Server med salat."], kort="Sommeraften med kartoffelsalat.", saeson="sommer")
fam("Tarteletter med {l} i asparges", "dansk", "hygge", 35, True, ["kylling", "__hoens", "svampe"],
    [I("tarteletter", 3, "stk"), I("hvide asparges", 60), I("mælk", 100, "ml"), I("smør", 10), I("hvedemel", 10)],
    ["Varm tarteletterne i ovnen.", "Lav en hvid sovs af smør, mel og mælk (og asparges-lage).", "Tilsæt {l} ({steg}) og asparges.",
     "Fyld tarteletterne lige før servering."], kort="Klassisk festret.")
fam("Kyllingefrikadeller med {k}", "dansk", "hverdag", 40, True, ["hakket_kylling"],
    [I("æg", 0.5, "stk"), I("havregryn", 15), I("løg", 0.25, "stk"), I("kartofler", 250), I("agurkesalat", 30)],
    ["Rør farsen af kød, æg, havregryn og revet løg.", "Kog kartoflerne.", "Steg frikadellerne 5 min på hver side.",
     "Server med {k} og agurkesalat."], kort="Lette frikadeller af kylling.")
fam("Laksefrikadeller med {k}", "dansk", "hverdag", 35, True, ["laks"],
    [I("æg", 0.5, "stk"), I("dild", 3), I("kartofler", 250), I("citron", 0.25, "stk"), I("remoulade", 25)],
    ["Hak laksen fint og rør den med æg, dild og salt.", "Kog kartoflerne.", "Form og steg frikadellerne 3 min på hver side.",
     "Server med kartofler, citron og remoulade."], kort="Hjemmelavede laksefrikadeller.")
fam("Pølser med kartoffelmos og {s}", "dansk", "hverdag", 30, True, ["__poelser"],
    [I("kartofler", 250), I("mælk", 50, "ml"), I("smør", 10), I("frosne ærter", 60), I("ketchup", 15)],
    ["Kog kartoflerne og mos dem med mælk og smør.", "Steg eller kog pølserne.", "Kog ærterne.",
     "Server med mos, ærter, ketchup og {s}."], kort="Hverdagsret, børn elsker.")

# --- flere fra mellemøsten og indien
fam("Korma med {l}", "indisk", "hverdag", 35, True, ["kylling", "kikaerter", "blomkaal", "tofu"],
    [I("kormasauce", 100, "ml"), I("basmati ris", 75), I("frosne ærter", 50), I("naturel yoghurt", 25), I("løg", 0.5, "stk")],
    ["Kog risene.", "Steg løg og {l} {steg}.", "Tilsæt saucen og ærterne, og lad det simre 10 min.",
     "Server med ris og yoghurt."], kort="Mild, cremet karry.")
fam("Saag med {l}", "indisk", "hverdag", 30, True, ["kikaerter", "halloumi", "kylling", "kartoffel"],
    [I("spinat", 100), I("løg", 0.5, "stk"), I("hvidløg", 1, "stk"), I("ingefær", 5), I("basmati ris", 70), I("madlavningsfløde", 30, "ml"), B("garam masala", 1)],
    ["Kog risene.", "Svits løg, hvidløg, ingefær og garam masala.", "Tilsæt spinaten og blend den groft med fløden.",
     "Tilsæt {l} ({steg}) og varm igennem."], kort="Grøn spinatkarry.")
fam("Kofta med {l} og bulgur", "mellemøstlig", "hygge", 40, True, ["hakket_lam", "hakket_okse", "plantefars"],
    [I("bulgur", 60), I("løg", 0.25, "stk"), I("tzatziki", 40), I("tomat", 1, "stk"), I("agurk", 0.25, "stk"), B("spidskommen", 1), B("koriander", 1)],
    ["Rør {l} med revet løg og krydderier, og form aflange kødboller på spyd.", "Kog bulguren.",
     "Steg eller grill koftaen 8-10 min.", "Server med bulgur, tzatziki, tomat og agurk."], kort="Krydrede spyd med tzatziki.")
fam("Kikærtegryde med {l}", "mellemøstlig", "hverdag", 35, True, ["spinat", "kikaerter", "halloumi", "kylling"],
    [I("kikærter", 80), I("hakkede tomater", 100), I("løg", 0.5, "stk"), I("jasminris", 60), I("citron", 0.25, "stk"), B("spidskommen", 1), B("paprika", 1)],
    ["Kog risene.", "Svits løg og krydderier.", "Tilsæt tomater, kikærter og {l} ({steg}), og lad det simre 15 min.",
     "Smag til med citron og server med ris."], kort="Mild gryde med kikærter.")
fam("Ovnbagt aubergine med {l}", "middelhav", "hygge", 50, False, ["hakket_lam", "kikaerter", "halloumi", "hakket_okse"],
    [I("aubergine", 0.5, "stk"), I("hakkede tomater", 80), I("naturel yoghurt", 30), I("frisk mynte", 3), I("bulgur", 50), B("spidskommen", 1)],
    ["Halver auberginerne, rids kødet og bag dem ved 200 °C i 25 min.", "Steg {l} {steg} med tomater og spidskommen.",
     "Fyld auberginerne og bag 10 min mere.", "Server med bulgur, yoghurt og mynte."], kort="Fyldte auberginer fra ovnen.")

# --- flere supper og salater
fam("Linsesuppe med {l}", "mellemøstlig", "hverdag", 35, True, ["linser", "__bacon", "kikaerter"],
    [I("røde linser", 50), I("gulerødder", 1, "stk"), I("løg", 0.5, "stk"), I("bouillon", 300, "ml"), I("citron", 0.25, "stk"), B("spidskommen", 1)],
    ["Svits løg og gulerod med spidskommen.", "Tilsæt linser og bouillon, og kog 20 min.", "Blend suppen.",
     "Top med {l} ({steg}) og citron."], kort="Varm, mættende suppe.", saeson="vinter")
fam("Græskarsuppe med {l}", "dansk", "hverdag", 40, True, ["kikaerter", "__bacon", "laks"],
    [I("græskar", 200), I("løg", 0.5, "stk"), I("bouillon", 250, "ml"), I("kokosmælk", 50, "ml"), I("græskarkerner", 10)],
    ["Svits løg og græskar i tern.", "Tilsæt bouillon og kog 20 min.", "Blend med kokosmælk.",
     "Top med {l} ({steg}) og græskarkerner."], kort="Silkeblød efterårssuppe.", saeson="vinter")
fam("Fiskesuppe med {l}", "fransk", "hygge", 40, False, ["torsk", "laks", "rejer", "sej"],
    [I("fennikel", 0.25, "stk"), I("løg", 0.5, "stk"), I("hakkede tomater", 80), I("fiskefond", 300, "ml"), I("kartofler", 100), I("flutes", 0.3, "stk")],
    ["Svits løg og fennikel.", "Tilsæt tomater, fond og kartofler i tern, og kog 15 min.", "Læg {l} i suppen og lad det trække 5 min.",
     "Server med brød."], kort="Fransk fiskesuppe.")
fam("Pastasalat med {l}", "italiensk", "hverdag", 20, True, ["kylling", "tun", "kikaerter", "skinke"],
    [I("pastaskruer", 80), I("cherrytomater", 80), I("agurk", 0.25, "stk"), I("majs", 40), I("pesto", 20)],
    ["Kog pastaen og skyl den kold.", "Tilbered {l} {steg}.", "Vend pasta, grønt, {l} og pesto sammen.",
     "Server kold eller lun."], kort="Nem salat - også til madpakken.", saeson="sommer")
fam("Caesarsalat med {l}", "amerikansk", "hverdag", 25, False, ["kylling", "rejer", "laks", "aeg"],
    [I("romainesalat", 80), I("revet parmesan", 15), I("croutoner", 15), I("caesardressing", 30, "ml")],
    ["Tilbered {l} {steg}.", "Skær salaten groft.", "Vend salat, dressing og croutoner.",
     "Top med {l} og parmesan."], kort="Klassisk salat som hovedret.")
fam("Nicoisesalat med {l}", "fransk", "hygge", 30, False, ["tun", "laks", "aeg"],
    [I("nye kartofler", 150), I("grønne bønner", 80), I("æg", 1, "stk"), I("oliven", 15), I("cherrytomater", 60), I("salat", 40), B("olivenolie", 1, "spsk")],
    ["Kog kartofler, bønner og æg.", "Tilbered {l} {steg}.", "Anret det hele på salaten med tomater og oliven.",
     "Dryp med olie og eddike."], kort="Fransk salat med kartofler og bønner.", saeson="sommer")

# ---------------------------------------------------------------- særlige proteiner og tilbehør
SPECIAL = {
    "__flaesk": dict(t="Stegeflæsk", l="stegt flæsk", vare=None, key="svinekød"),
    "__biksemad": dict(t="Biksemad", l="biksemad", vare=None, key="svinekød"),
    "__fiskefrikadeller": dict(t="Fiskefrikadeller", l="fiskefrikadeller", vare=None, key="fisk"),
    "__baconloeg": dict(t="Bacon", l="bacon", vare=None, key="svinekød"),
    "__baconsuppe": dict(t="Bacon", l="sprød bacon", vare="bacon i tern", m=30, e="g", steg="sprødt (5 min)", key="svinekød"),
    "__gulearter": dict(t="Pølse", l="pølse", vare=None, key="svinekød"),
    "__bacon": dict(t="Bacon", l="bacon", vare="bacon i tern", m=40, e="g", steg="sprødt (5 min)", key="svinekød"),
    "broccoli_mac": dict(t="Broccoli", l="broccoli", vare="broccoli", m=120, e="g", steg="i små buketter, kogt i 3 min", key="vegetar"),
    "__boller": dict(t="Kødboller", l="små kødboller", vare="kødboller", m=100, e="g", steg="varmet i suppen i 8 min", key="svinekød"),
    "__gullasch": dict(t="Oksekød", l="oksekød", vare="oksegullasch", m=150, e="g", steg="", key="oksekød"),
    "__kyllingesuppe": dict(t="Kylling", l="kylling", vare=None, key="kylling"),
    "__oksefilet": dict(t="Oksefilet", l="oksefilet", vare="oksefilet", m=150, e="g", steg="2-3 min på hver side ved høj varme", key="oksekød"),
    "__andebryst": dict(t="Andebryst", l="andebryst", vare="andebryst", m=170, e="g", steg="på skindsiden i 8 min og 3 min på den anden", key="and"),
    "__helleflynder": dict(t="Helleflynder", l="helleflynder", vare="helleflynder", m=150, e="g", steg="2-3 min på hver side", key="fisk"),
    "__muslinger": dict(t="Muslinger", l="muslinger", vare=None, key="fisk"),
    "__kalv": dict(t="Kalv", l="kalv", vare=None, key="oksekød"),
    "__hoens": dict(t="Høns", l="høns", vare="kogt hønsekød", m=100, e="g", steg="varmet i sovsen", key="kylling"),
    "__poelser": dict(t="Pølser", l="pølser", vare=None, key="svinekød"),
    "falafel_wrap": dict(t="Falafel", l="falafel", vare="falafel", m=4, e="stk", steg="bagt i ovnen efter anvisningen", key="vegetar"),
}
KEY = {"kylling": "kylling", "kyllingelaar": "kylling", "kalkun": "kylling", "hakket_kylling": "kylling",
       "svin": "svinekød", "hakket_svin": "svinekød", "hakket_blanding": "svinekød", "moerbrad": "svinekød", "nakke": "svinekød",
       "medister": "svinekød", "okse": "oksekød", "hakket_okse": "oksekød", "laks": "fisk", "torsk": "fisk", "sej": "fisk",
       "rejer": "fisk"}
TILBEHOER = {"k": "brun sovs og grønne bønner", "s": "remoulade"}
EKSTRA_K = {"Pølser med": ("wienerpølser", 2, "stk"), "Frikadeller": ("brun sovs", 50, "ml"), "Kyllingesuppe": ("flutes", 0.3, "stk"), "Rejer i hvidløg": ("flutes", 0.3, "stk"),
            "Kalvecutlets": ("ærter", 60, "g")}

# ---------------------------------------------------------------- enkeltretter (ét protein, egen opskrift)
def en(navn, koekken, niveau, tid, boern, key, ing, trin, saeson="hele", kort=""):
    SPECIAL[f"__{navn}"] = dict(t=navn, l=navn, vare=None, key=key)
    fam(navn, koekken, niveau, tid, boern, [f"__{navn}"], ing, trin, saeson=saeson, kort=kort)


# --- danske klassikere
en("Millionbøf med kartoffelmos", "dansk", "hverdag", 30, True, "oksekød",
   [I("hakket oksekød", 125), I("løg", 0.5, "stk"), I("kartofler", 250), I("mælk", 50, "ml"), I("smør", 10), I("bouillon", 100, "ml"), I("hvedemel", 5), B("paprika", 1)],
   ["Kog kartoflerne.", "Brun løg og kød i en gryde, drys med mel og paprika.", "Tilsæt bouillon og lad det simre 10 min.",
    "Mos kartoflerne med mælk og smør, og server millionbøffen over."], kort="Hverdagsklassiker i sovs.")
en("Flæskesteg med rødkål og brun sovs", "dansk", "hygge", 120, True, "svinekød",
   [I("flæskesteg", 250), I("kartofler", 250), I("rødkål", 100), I("brun sovs", 75, "ml"), B("salt", 1)],
   ["Gnid sværen med salt og steg flæskestegen ved 200 °C i ca. 1½ time - de sidste 15 min ved 240 °C for sprød svær.",
    "Kog kartoflerne.", "Varm rødkålen og lav sovsen af stegeskyen.", "Skær stegen i skiver og server."], kort="Søndagsmiddag med sprød svær.", saeson="vinter")
en("Pariserbøf med rødbeder og kapers", "dansk", "hygge", 25, False, "oksekød",
   [I("hakket oksekød", 140), I("franskbrød", 1, "stk"), I("æg", 1, "stk"), I("syltede rødbeder", 40), I("kapers", 10), I("rødløg", 0.25, "stk"), I("peberrod", 5), I("smør", 10)],
   ["Form kødet til bøffer og steg dem 2-3 min på hver side.", "Rist brødskiverne i smør.",
    "Læg bøffen på brødet med en æggeblomme på toppen.", "Server med rødbeder, kapers, løg og revet peberrod."], kort="Smørrebrødsklassikeren som aftensmad.")
en("Forloren hare med waldorfsalat", "dansk", "hygge", 75, True, "svinekød",
   [I("hakket grise- og kalvekød", 150), I("bacon i skiver", 25), I("æg", 0.5, "stk"), I("rasp", 15), I("kartofler", 250), I("brun sovs", 75, "ml"), I("æble", 0.5, "stk"), I("selleri", 50), I("ribsgelé", 15)],
   ["Rør farsen med æg og rasp, form et aflangt brød og dæk med bacon.", "Steg det ved 200 °C i 50-60 min.",
    "Kog kartoflerne og lav waldorfsalat af æble og selleri.", "Server i skiver med sovs og ribsgelé."], kort="Mormors farsbrød med bacon.", saeson="vinter")
en("Skipperlabskovs", "dansk", "hygge", 120, True, "oksekød",
   [I("oksebryst", 150), I("kartofler", 300), I("løg", 0.5, "stk"), I("smør", 10), I("rugbrød", 1, "stk"), I("syltede rødbeder", 40), B("laurbærblade", 1, "stk"), B("hele peberkorn", 1)],
   ["Skær kødet i tern og brun det med løg.", "Dæk med vand, tilsæt laurbær og peber, og lad det simre 1 time.",
    "Tilsæt kartofler i tern og kog, til de falder ud (30 min).", "Server med smør, purløg, rugbrød og rødbeder."], kort="Gammeldags gryde, der skal simre.", saeson="vinter")
en("Kogt torsk med sennepssovs", "dansk", "hverdag", 30, False, "fisk",
   [I("torskefilet", 160), I("kartofler", 250), I("mælk", 100, "ml"), I("smør", 10), I("hvedemel", 10), I("grov sennep", 15), I("gulerødder", 1, "stk")],
   ["Kog kartofler og gulerødder.", "Pochér torsken i let saltet vand i 6-8 min.", "Lav en hvid sovs af smør, mel og mælk, og rør sennep i.",
    "Server torsken med sovs, kartofler og gulerødder."], kort="Nytårsklassiker - god hele vinteren.", saeson="vinter")
en("Stegt rødspætte med persillesovs", "dansk", "hverdag", 30, True, "fisk",
   [I("rødspættefilet", 160), I("rugmel", 10), I("kartofler", 250), I("mælk", 100, "ml"), I("smør", 15), I("hvedemel", 10), I("persille", 10), I("citron", 0.25, "stk")],
   ["Kog kartoflerne.", "Vend fiskefileterne i rugmel med salt og steg dem i smør 2-3 min på hver side.",
    "Lav en hvid sovs af smør, mel og mælk med masser af hakket persille.", "Server med kartofler og citron."], kort="Sprød rødspætte på dansk.")
en("Hamburgerryg med flødekartofler", "dansk", "hygge", 60, True, "svinekød",
   [I("hamburgerryg", 150), I("kartofler", 250), I("piskefløde", 60, "ml"), I("hvidløg", 0.5, "stk"), I("frosne ærter", 60), B("muskatnød", 1)],
   ["Skær kartoflerne i tynde skiver og læg dem i et fad med fløde, hvidløg og muskat.", "Bag fadet ved 200 °C i 45 min.",
    "Læg hamburgerryggen i ovnen de sidste 25 min.", "Server i skiver med ærter."], kort="Hyggelig ret fra ovnen.")
en("Høns i asparges med ris", "dansk", "hverdag", 30, True, "kylling",
   [I("kogt hønsekød", 110), I("hvide asparges", 70), I("jasminris", 70), I("mælk", 100, "ml"), I("smør", 10), I("hvedemel", 10)],
   ["Kog risene.", "Lav en hvid sovs af smør, mel, mælk og lagen fra aspargesene.", "Tilsæt høns og asparges og varm igennem.",
    "Server over ris med persille."], kort="Mild klassiker - uden tarteletter.")
en("Kyllingefrikassé", "dansk", "hverdag", 40, True, "kylling",
   [I("kyllingebryst", 140), I("gulerødder", 1, "stk"), I("porre", 0.25, "stk"), I("frosne ærter", 40), I("bouillon", 150, "ml"), I("madlavningsfløde", 50, "ml"), I("hvedemel", 10), I("jasminris", 70)],
   ["Kog risene.", "Steg kyllingen i tern og tag den af panden.", "Kog gulerod og porre i bouillonen 8 min, jævn med mel og fløde.",
    "Kom kylling og ærter i og varm igennem."], kort="Cremet gryde med grønt.")
en("Svensk pølseret", "svensk", "hverdag", 25, True, "svinekød",
   [I("wienerpølser", 2, "stk"), I("løg", 0.5, "stk"), I("hakkede tomater", 80), I("madlavningsfløde", 50, "ml"), I("jasminris", 70), B("paprika", 1)],
   ["Kog risene.", "Steg løg og pølser i skiver.", "Tilsæt tomater, fløde og paprika og lad det simre 10 min.",
    "Server med ris."], kort="Hurtig pølsegryde, børn elsker.")

# --- familiefavoritter
en("Boeuf stroganoff med ris", "russisk", "hverdag", 30, True, "oksekød",
   [I("oksekød i strimler", 130), I("champignon", 60), I("løg", 0.5, "stk"), I("creme fraiche", 50), I("bouillon", 75, "ml"), I("jasminris", 70), B("paprika", 1)],
   ["Kog risene.", "Brun kødet hurtigt ved høj varme og tag det af.", "Steg løg og svampe, tilsæt bouillon, creme fraiche og paprika.",
    "Kom kødet tilbage og varm igennem."], kort="Cremet oksegryde på 30 min.")
en("Gyros i pita med tzatziki", "græsk", "hverdag", 25, True, "svinekød",
   [I("svinekød i strimler", 130), I("pitabrød", 1.5, "stk"), I("tzatziki", 40), I("tomat", 1, "stk"), I("rødløg", 0.25, "stk"), I("salat", 30), B("oregano", 1), B("paprika", 1)],
   ["Vend kødet i olie, oregano, paprika og salt.", "Steg det sprødt ved høj varme (6-8 min).", "Varm pitabrødene.",
    "Fyld dem med kød, tzatziki, tomat, løg og salat."], kort="Græsk gadekøkken hjemme.")
en("Pulled pork-burger med coleslaw", "amerikansk", "hygge", 45, True, "svinekød",
   [I("pulled pork", 120), I("burgerboller", 1, "stk"), I("spidskål", 80), I("gulerødder", 0.5, "stk"), I("mayonnaise", 15), I("bbq-sauce", 20, "ml")],
   ["Varm det færdige pulled pork med bbq-sauce efter anvisningen.", "Snit spidskål og gulerod fint og vend med mayonnaise.",
    "Rist bollerne.", "Byg burgerne med kød og coleslaw."], kort="Saftig burger - kødet er færdigt fra butikken.")

# --- hurtige
en("One-pot pasta med tomat og spinat", "italiensk", "hverdag", 20, True, "vegetar",
   [I("spaghetti", 90), I("hakkede tomater", 100), I("spinat", 40), I("løg", 0.25, "stk"), I("hvidløg", 0.5, "stk"), I("revet parmesan", 15), B("oregano", 1)],
   ["Kom pasta, tomater, løg, hvidløg, oregano og 2½ dl vand pr. person i en stor gryde.",
    "Kog under låg i 10-12 min og rør af og til, til pastaen er mør og væden næsten væk.", "Vend spinaten i.",
    "Server med parmesan."], kort="Alt i én gryde - kun én at vaske op.")
en("Smash tacos", "mexicansk", "hverdag", 20, True, "oksekød",
   [I("hakket oksekød", 110), I("tortillas", 2, "stk"), I("revet cheddar", 20), I("salat", 30), I("tomat", 1, "stk"), I("creme fraiche", 25), B("tacokrydderi", 1)],
   ["Bland kødet med tacokrydderi.", "Smør et tyndt lag kød på den ene side af hver tortilla.",
    "Steg dem med kødsiden ned i 3 min, vend og drys med ost.", "Top med salat, tomat og creme fraiche."], kort="Sprøde tacos med kødet stegt på.")
en("Kyllingespyd med tzatziki og ris", "græsk", "hverdag", 30, True, "kylling",
   [I("kyllingebryst", 140), I("peberfrugt", 0.5, "stk"), I("rødløg", 0.25, "stk"), I("tzatziki", 40), I("jasminris", 70), I("agurk", 0.25, "stk"), B("oregano", 1)],
   ["Kog risene.", "Skær kylling, peberfrugt og løg i stykker og sæt dem på spyd med olie og oregano.",
    "Steg eller grill spyddene 10-12 min.", "Server med ris, agurk og tzatziki."], kort="Spyd fra panden eller grillen.")
en("Kartoffeltortilla med salat", "spansk", "hverdag", 35, True, "vegetar",
   [I("æg", 2, "stk"), I("kartofler", 200), I("løg", 0.5, "stk"), I("salat", 40), I("tomat", 1, "stk"), B("olivenolie", 2, "spsk")],
   ["Skær kartofler og løg i tynde skiver og steg dem møre i olie (15 min).", "Pisk æggene, vend kartoflerne i og hæld det på panden.",
    "Steg ved svag varme under låg i 8-10 min, vend og steg 2 min mere.", "Server lun med salat."], kort="Spansk æggekage med kartofler.")

# --- weekend
en("Pandekager med sukker og syltetøj", "dansk", "hygge", 35, True, "vegetar",
   [I("hvedemel", 60), I("mælk", 150, "ml"), I("æg", 1, "stk"), I("smør", 10), I("jordbærsyltetøj", 25), I("sukker", 10)],
   ["Pisk mel, mælk, æg og en knivspids salt til en glat dej og lad den hvile 10 min.", "Steg tynde pandekager i lidt smør.",
    "Hold dem varme under et låg.", "Server med sukker og syltetøj."], kort="Weekendhygge for hele familien.")
en("Risengrød med kanelsukker", "dansk", "hygge", 60, True, "vegetar",
   [I("grødris", 50), I("mælk", 300, "ml"), I("smør", 10), I("sukker", 10), B("kanel", 1)],
   ["Kog risene i 1 dl vand i 2 min.", "Tilsæt mælken og lad grøden simre under låg i 45 min - rør jævnligt.",
    "Smag til med salt.", "Server med en klat smør og kanelsukker."], kort="Hyggelig grød - især i december.", saeson="vinter")

# --- udenlandske
en("Kylling shawarma med bulgur", "mellemøstlig", "hverdag", 35, True, "kylling",
   [I("kyllingeoverlår", 160), I("bulgur", 60), I("naturel yoghurt", 40), I("tomat", 1, "stk"), I("agurk", 0.25, "stk"), I("citron", 0.25, "stk"), B("spidskommen", 1), B("paprika", 1), B("kanel", 0.5)],
   ["Vend kyllingen i yoghurt, citron og krydderier.", "Kog bulguren.", "Steg kyllingen ved høj varme 10-12 min og skær den i strimler.",
    "Server med bulgur, tomat, agurk og yoghurt."], kort="Krydret kylling som på grillbaren.")
en("Souvlaki-spyd med ovnkartofler og tzatziki", "græsk", "hygge", 40, True, "svinekød",
   [I("svinekød i tern", 140), I("kartofler", 250), I("tzatziki", 40), I("tomat", 1, "stk"), I("rødløg", 0.25, "stk"), I("citron", 0.25, "stk"), B("oregano", 1)],
   ["Skær kartoflerne i både, vend dem i olie og bag dem ved 220 °C i 30 min.", "Vend kødet i olie, citron og oregano og sæt det på spyd.",
    "Grill eller steg spyddene 10 min.", "Server med ovnkartofler, tzatziki og salat."], kort="Græske spyd med hjemmelavede både.")
en("Nem moussaka", "græsk", "hygge", 60, True, "oksekød",
   [I("hakket oksekød", 120), I("aubergine", 0.5, "stk"), I("kartofler", 100), I("hakkede tomater", 100), I("løg", 0.5, "stk"), I("mælk", 100, "ml"), I("hvedemel", 10), I("smør", 10), I("revet mozzarella", 25), B("kanel", 0.5)],
   ["Steg aubergine og kartofler i skiver let gyldne.", "Brun kød og løg med tomater og kanel, og lad det simre 10 min.",
    "Lag grønt og kødsovs i et fad, og dæk med en hvid sovs af smør, mel og mælk og ost.", "Bag ved 200 °C i 25 min."], kort="Græsk lasagne uden pasta.")
en("Kyllingetagine med abrikoser og couscous", "marokkansk", "hverdag", 40, True, "kylling",
   [I("kyllingeoverlår", 160), I("tørrede abrikoser", 25), I("løg", 0.5, "stk"), I("gulerødder", 1, "stk"), I("hakkede tomater", 80), I("couscous", 60), B("spidskommen", 1), B("kanel", 0.5), B("ingefær", 0.5)],
   ["Brun kyllingen med løg og krydderier.", "Tilsæt gulerødder, tomater, abrikoser og lidt vand.", "Lad det simre under låg 25 min.",
    "Server med couscous."], kort="Sød og krydret gryde fra Marokko.")
en("Paella på pande", "spansk", "hygge", 45, False, "fisk",
   [I("risottoris", 70), I("kyllingebryst", 70), I("rejer", 60), I("peberfrugt", 0.5, "stk"), I("frosne ærter", 40), I("løg", 0.5, "stk"), I("bouillon", 250, "ml"), I("citron", 0.25, "stk"), B("paprika", 1), B("gurkemeje", 0.5)],
   ["Steg kylling, løg og peberfrugt i en stor pande.", "Rør ris, paprika og gurkemeje i og hæld bouillon på.",
    "Lad det simre uden at røre i 20 min.", "Læg rejer og ærter på de sidste 5 min og server med citron."], kort="Spansk festpande med kylling og rejer.")
en("Quiche med bacon og porrer", "fransk", "hygge", 60, True, "svinekød",
   [I("butterdej", 0.25, "stk"), I("bacon i tern", 40), I("porre", 0.5, "stk"), I("æg", 1, "stk"), I("madlavningsfløde", 60, "ml"), I("revet cheddar", 25), I("salat", 40)],
   ["Beklæd en tærteform med dejen og forbag den ved 200 °C i 10 min.", "Steg bacon og porrer.",
    "Fordel det i formen og hæld æg pisket med fløde og ost over.", "Bag ved 180 °C i 30 min og server med salat."], kort="Fransk tærte, også god dagen efter.")
en("Croque monsieur med salat", "fransk", "hverdag", 20, True, "svinekød",
   [I("toastbrød", 2, "stk"), I("pålægsskinke", 40), I("revet mozzarella", 30), I("mælk", 50, "ml"), I("smør", 5), I("hvedemel", 5), I("salat", 40)],
   ["Lav en tyk hvid sovs af smør, mel og mælk.", "Læg skinke og ost mellem to skiver brød og smør sovs og ost på toppen.",
    "Bag ved 220 °C i 10 min, til de er gyldne.", "Server med salat."], kort="Fransk toast - hurtig fredagsmad.")
en("Köttbullar med tyttebær og kartoffelmos", "svensk", "hverdag", 40, True, "svinekød",
   [I("hakket grise- og kalvekød", 130), I("rasp", 10), I("æg", 0.5, "stk"), I("kartofler", 250), I("mælk", 50, "ml"), I("smør", 10), I("madlavningsfløde", 50, "ml"), I("tyttebærsyltetøj", 25)],
   ["Rør farsen med rasp, æg og salt og form små kødboller.", "Kog kartoflerne og mos dem med mælk og smør.",
    "Steg kødbollerne 8-10 min og lav en flødesovs på panden.", "Server med mos og tyttebær."], kort="Svenske kødboller som i varehuset.")
en("Burrito bowl med kylling", "mexicansk", "hverdag", 30, True, "kylling",
   [I("kyllingebryst", 130), I("jasminris", 70), I("sorte bønner", 60), I("majs", 40), I("avocado", 0.5, "stk"), I("tomat", 1, "stk"), I("creme fraiche", 25), B("tacokrydderi", 1)],
   ["Kog risene.", "Steg kyllingen i strimler med tacokrydderi.", "Varm bønner og majs.",
    "Saml skålene med ris, kylling, bønner, majs, avocado, tomat og creme fraiche."], kort="Burrito i skål - alle bygger selv.")
en("Sloppy joes", "amerikansk", "hverdag", 25, True, "oksekød",
   [I("hakket oksekød", 120), I("burgerboller", 1, "stk"), I("løg", 0.5, "stk"), I("peberfrugt", 0.25, "stk"), I("hakkede tomater", 60), I("ketchup", 20), I("agurk", 0.25, "stk")],
   ["Brun kød, løg og peberfrugt.", "Tilsæt tomater og ketchup og lad det simre 10 min, til det er tykt.", "Rist bollerne.",
    "Fyld dem med kødsovsen og server med agurk."], kort="Rodet og lækker burger med kødsovs.")
en("Jambalaya med kylling og pølse", "amerikansk", "hverdag", 40, False, "kylling",
   [I("kyllingebryst", 90), I("chorizo", 30), I("jasminris", 70), I("peberfrugt", 0.5, "stk"), I("løg", 0.5, "stk"), I("hakkede tomater", 80), I("bouillon", 200, "ml"), B("paprika", 1), B("cayennepeber", 0.25)],
   ["Steg kylling og chorizo i tern.", "Tilsæt løg og peberfrugt og steg 3 min.", "Rør ris, krydderier, tomater og bouillon i.",
    "Lad det simre under låg 20 min."], kort="Krydret risret fra New Orleans.")
en("Chow mein med kylling", "kinesisk", "hverdag", 25, True, "kylling",
   [I("ægnudler", 70), I("kyllingebryst", 120), I("gulerødder", 0.5, "stk"), I("spidskål", 60), I("forårsløg", 1, "stk"), I("sojasauce", 15, "ml"), I("østerssauce", 10, "ml")],
   ["Kog nudlerne og skyl dem kolde.", "Steg kyllingen i strimler ved høj varme.", "Tilsæt grønt i strimler og steg 3 min.",
    "Vend nudler, soja og østerssauce i og server straks."], kort="Stegte nudler fra wokken.")
en("Yakisoba med svinekød", "japansk", "hverdag", 25, True, "svinekød",
   [I("ægnudler", 70), I("svinekød i strimler", 110), I("spidskål", 70), I("gulerødder", 0.5, "stk"), I("løg", 0.25, "stk"), I("worcestershiresauce", 10, "ml"), I("sojasauce", 10, "ml"), I("ketchup", 10)],
   ["Kog nudlerne.", "Steg kødet ved høj varme.", "Tilsæt løg, gulerod og kål og steg 3 min.",
    "Vend nudler og en sauce af soja, worcestershire og ketchup i."], kort="Japanske stegte nudler.")
en("Bulgogi med ris", "koreansk", "hverdag", 30, True, "oksekød",
   [I("oksekød i strimler", 130), I("jasminris", 70), I("sojasauce", 20, "ml"), I("æble", 0.25, "stk"), I("hvidløg", 0.5, "stk"), I("forårsløg", 1, "stk"), I("agurk", 0.25, "stk"), I("sesamfrø", 3), B("sukker", 1)],
   ["Rør soja, revet æble, hvidløg og sukker og vend kødet i (10 min).", "Kog risene.", "Steg kødet ved høj varme 3-4 min.",
    "Server med ris, agurk, forårsløg og sesam."], kort="Sødt, koreansk oksekød.")

# --- indisk
en("Chana masala med ris", "indisk", "hverdag", 30, True, "vegetar",
   [I("kikærter", 130), I("hakkede tomater", 100), I("løg", 0.5, "stk"), I("hvidløg", 0.5, "stk"), I("ingefær", 5), I("basmati ris", 70), I("naturel yoghurt", 30), B("garam masala", 1), B("spidskommen", 1)],
   ["Kog risene.", "Svits løg, hvidløg, ingefær og krydderier.", "Tilsæt tomater og kikærter og lad det simre 15 min.",
    "Server med ris og yoghurt."], kort="Indisk kikærtegryde.")
en("Nem kylling biryani", "indisk", "hverdag", 40, True, "kylling",
   [I("kyllingeoverlår", 150), I("basmati ris", 75), I("løg", 0.5, "stk"), I("naturel yoghurt", 40), I("frosne ærter", 40), I("bouillon", 150, "ml"), B("garam masala", 1), B("gurkemeje", 0.5)],
   ["Vend kyllingen i yoghurt og krydderier.", "Steg løget gyldent og tag halvdelen fra til pynt.",
    "Brun kyllingen, rør ris, ærter og bouillon i, og lad det simre under låg 20 min.", "Server med det stegte løg og yoghurt."], kort="Krydret ris med kylling i én gryde.")
en("Aloo gobi med naan", "indisk", "hverdag", 35, True, "vegetar",
   [I("blomkål", 150), I("kartofler", 150), I("løg", 0.5, "stk"), I("hakkede tomater", 60), I("naanbrød", 1, "stk"), I("naturel yoghurt", 30), B("gurkemeje", 1), B("spidskommen", 1), B("garam masala", 1)],
   ["Svits løg og krydderier.", "Tilsæt kartofler og blomkål i stykker og steg 5 min.", "Tilsæt tomater og lidt vand og lad det simre under låg 15 min.",
    "Server med varmt naanbrød og yoghurt."], kort="Kartofler og blomkål i karry.")
en("Keema med ærter", "indisk", "hverdag", 30, True, "oksekød",
   [I("hakket oksekød", 120), I("frosne ærter", 60), I("løg", 0.5, "stk"), I("hakkede tomater", 80), I("ingefær", 5), I("basmati ris", 70), B("garam masala", 1), B("spidskommen", 1)],
   ["Kog risene.", "Brun kød og løg med ingefær og krydderier.", "Tilsæt tomater og lad det simre 10 min.",
    "Rør ærterne i de sidste 3 min og server med ris."], kort="Indisk kødsovs med ærter.")
en("Tandoori kylling i ovn", "indisk", "hverdag", 45, True, "kylling",
   [I("kyllingeoverlår", 170), I("naturel yoghurt", 50), I("basmati ris", 70), I("agurk", 0.25, "stk"), I("citron", 0.25, "stk"), I("rødløg", 0.25, "stk"), B("tandoori krydderi", 1)],
   ["Vend kyllingen i yoghurt, tandoori krydderi og citron.", "Bag den ved 220 °C i 30 min.", "Kog risene.",
    "Server med ris, agurk, løg og resten af yoghurten."], kort="Krydret kylling fra ovnen.")
en("Mild vindaloo med svinekød", "indisk", "hverdag", 40, False, "svinekød",
   [I("svinekød i tern", 130), I("kartofler", 100), I("løg", 0.5, "stk"), I("hakkede tomater", 80), I("hvidløg", 0.5, "stk"), I("eddike", 5, "ml"), I("basmati ris", 70), B("garam masala", 1), B("paprika", 1), B("chiliflager", 0.25)],
   ["Kog risene.", "Brun kødet med løg og hvidløg.", "Tilsæt krydderier, tomater, eddike og kartofler i tern og lad det simre 25 min.",
    "Server med ris - stærk chili kan stå ved siden af."], kort="Syrlig karry - mild nok til børn.")


# ---------------------------------------------------------------- mærker
# kcal og protein pr. 100 g (eller pr. stk) - et skøn, som AI'ens
NAER = {"kyllingebryst": (110, 23), "kyllingeoverlår": (180, 18), "kalkunbryst": (105, 23), "svinekød i strimler": (150, 21),
        "oksekød i strimler": (140, 22), "hakket oksekød": (220, 19), "hakket svinekød": (230, 18), "hakket kylling": (150, 20),
        "hakket grise- og kalvekød": (210, 19), "plantefars": (200, 18), "laksefilet": (200, 20), "torskefilet": (80, 18),
        "sejfilet": (85, 19), "rejer": (80, 18), "tofu": (130, 13), "kikærter": (120, 7), "kidneybønner": (110, 8),
        "sorte bønner": (115, 8), "røde linser": (340, 24), "halloumi": (320, 22), "æg": (75, 6.5), "svinemørbrad": (120, 22),
        "nakkekoteletter": (230, 18), "medisterpølse": (300, 14), "blomkål": (25, 2), "champignon": (22, 3),
        "jasminris": (350, 7), "basmati ris": (350, 8), "sushiris": (350, 7), "risottoris": (350, 7), "spaghetti": (355, 12),
        "penne": (355, 12), "fusilli": (355, 12), "makaroni": (355, 12), "lasagneplader": (355, 12), "risnudler": (360, 6),
        "ægnudler": (370, 13), "kartofler": (77, 2), "nye kartofler": (70, 2), "søde kartofler": (86, 1.6), "couscous": (360, 12),
        "bulgur": (340, 12), "quinoa": (370, 14), "tortillas": (150, 4), "store tortillas": (210, 6), "pitabrød": (160, 5),
        "burgerboller": (230, 8), "kokosmælk": (180, 2), "madlavningsfløde": (130, 3), "piskefløde": (340, 2), "mælk": (46, 3.5),
        "revet parmesan": (400, 35), "revet mozzarella": (280, 20), "revet cheddar": (400, 25), "feta": (260, 15), "smør": (720, 1),
        "creme fraiche": (190, 3), "peanutbutter": (600, 25), "falafel": (60, 2.5), "fiskefrikadeller": (90, 6), "stegeflæsk": (330, 15),
        "bacon i tern": (300, 14), "gnocchi": (150, 4), "pizzadej": (700, 20), "oksefilet": (130, 22), "andebryst": (200, 19),
        "helleflynder": (110, 18), "blåmuslinger": (70, 12), "kalveschnitzel": (110, 21), "oksegullasch": (140, 21),
        "kødboller": (220, 14), "røget medisterpølse": (300, 14), "gule flækærter": (340, 23), "pålægsskinke": (110, 18)}


def _pp(m: float, e: str) -> float:
    return round(m, 2)


def _naering(ing: list[tuple]) -> tuple[int, int]:
    kcal = prot = 0.0
    for navn, m, e, basis in ing:
        if basis:
            continue
        k = NAER.get(navn)
        if not k:
            kcal += 30 if e == "g" else 40  # grønt og saucer
            continue
        if e == "stk":
            kcal += k[0] * m
            prot += k[1] * m
        else:
            kcal += k[0] * m / 100
            prot += k[1] * m / 100
    return round(kcal / 10) * 10, round(prot)


def _mærker(navn: str, ing: list[tuple]) -> dict:
    return maerker(navn, ing)


def _tid_spand(t: int) -> str:
    return "hurtig" if t <= 20 else "30" if t <= 30 else "45" if t <= 45 else "lang"


def byg() -> list[dict]:
    ud, set_navne = [], set()
    for f in F:
        for p in f["proteiner"]:
            pr = P.get(p) or SPECIAL.get(p)
            if pr is None:
                raise SystemExit(f"Ukendt protein {p}")
            tilbeh = TILBEHOER
            navn = f["navn"].format(t=pr["t"], l=pr["l"], k=tilbeh["k"], s=tilbeh["s"])
            navn = navn[0].upper() + navn[1:]
            if navn in set_navne:
                continue
            set_navne.add(navn)
            ing = list(f["ing"])
            if pr.get("vare"):
                # samme vare som i grundopskriften (fx sorte bønner i burritos): læg mængden sammen
                for n, (iv, im, ie, ib) in enumerate(ing):
                    if iv == pr["vare"]:
                        ing[n] = (iv, im + pr["m"], ie, ib)
                        break
                else:
                    ing.insert(0, (pr["vare"], pr["m"], pr["e"], False))
            for k, extra in EKSTRA_K.items():
                if navn.startswith(k):
                    ing.append((extra[0], extra[1], extra[2], False))
            trin = [t.format(l=pr["l"], t=pr["t"], steg=pr.get("steg", ""), k=TILBEHOER["k"], s=TILBEHOER["s"]).replace(" ()", "").replace("  ", " ")
                    for t in f["trin"]]
            trin = [re.sub(r"\s+([.,])", r"\1", t) for t in trin]
            kcal, prot = _naering(ing)
            m = _mærker(navn, ing)
            hovedvare = pr.get("vare") or next((i[0] for i in ing if not i[3]), "")
            rid = re.sub(r"[^a-z0-9]+", "-", navn.lower().replace("æ", "ae").replace("ø", "oe").replace("å", "aa")).strip("-")
            ud.append({
                "id": rid, "navn": navn, "kort": f["kort"].format(l=pr["l"]) if f["kort"] else "", "tid_min": f["tid"],
                "tid": _tid_spand(f["tid"]), "koekken": f["koekken"], "niveau": f["niveau"], "boern": f["boern"],
                "saeson": f["saeson"], "protein_type": KEY.get(p) or pr.get("key") or ("vegetar" if m["vegetar"] else "andet"),
                "kcal": kcal, "protein": prot, "hovedvare": hovedvare, **m,
                "trin": trin,
                "ingredienser": [{"navn": n, "pr_person": _pp(mm, e), "enhed": e, "basis": b} for n, mm, e, b in ing],
            })
    return ud


if __name__ == "__main__":
    retter = byg()
    UD.write_text(json.dumps({"version": 1, "retter": retter}, ensure_ascii=False, separators=(",", ":")) + "\n")
    tael = lambda f: sum(1 for r in retter if f(r))  # noqa: E731
    print(len(retter), "retter")
    for k in ("vegetar", "vegansk", "fisk", "glutenfri", "laktosefri", "noeddefri"):
        print(k, tael(lambda r, k=k: r[k]))
    print("vegetar+glutenfri", tael(lambda r: r["vegetar"] and r["glutenfri"]))
    print("uden svin", tael(lambda r: not r["svin"]))
