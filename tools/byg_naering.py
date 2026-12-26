"""Bygger custom_components/madplan/naering.json: kcal og protein pr. 100 g for samlingens ingredienser.

Kilde: Den Danske Fødevaredatabase (Frida), version 6.1, maj 2026, DTU Fødevareinstituttet - udgivet under
CC BY 4.0 (https://doi.org/10.11583/DTU.32312844). Hent "FCDB_6.1_Dataset.xlsx" derfra og kør:

    python3 tools/byg_naering.py FCDB_6.1_Dataset.xlsx

Hver ingrediens peger på en fødevare i Frida (FoodID). Varer, Frida ikke har (fx tortillas, karrypasta, halloumi),
står med et skøn og "skøn" som kilde.
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree.ElementTree import iterparse

UD = Path(__file__).resolve().parents[1] / "custom_components" / "madplan" / "naering.json"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

# ingrediens -> Frida FoodID, eller (kcal, protein) pr. 100 g som skøn
KORT = {
    "agurk": 388, "agurkesalat": 317, "ananas": 1855, "andebryst": 738, "asparges": 64, "hvide asparges": 878,
    "aubergine": 69, "avocado": 616, "bacon i skiver": 1137, "bacon i tern": 1137, "bacon": 1137, "stegeflæsk": 216,
    "bambusskud": 868, "basmati ris": 1252, "jasminris": 1252, "risottoris": 1252, "sushiris": 1252, "ris": 1252,
    "grødris": 1225, "bbq-sauce": 459, "bladselleri": 13, "selleri": 13, "knoldselleri": (35, 1.5), "blomkål": 14,
    "blåmuslinger": 1661, "bouillon": 277, "fiskefond": 277, "broccoli": 17, "bulgur": 283, "quinoa": 1724,
    "burgerboller": 722, "franskbrød": 861, "flutes": 861, "toastbrød": 861, "pitabrød": 1704, "naanbrød": 1704,
    "rugbrød": 413, "bønner": 1814, "sorte bønner": 1814, "kidneybønner": 1811, "bønnespirer": 978,
    "champignon": 961, "chili": 808, "citron": 21, "lime": 21, "creme fraiche": 671, "dild": 22, "edamamebønner": 1806,
    "eddike": 226, "fennikel": 65, "feta": 73, "fiskefrikadeller": 598, "forårsløg": 740, "frisk koriander": 867,
    "frisk persille": 8, "persille": 8, "frosne ærter": 1821, "ærter": 1821, "sukkerærter": 55, "grov sennep": 204,
    "græskar": 366, "græskarkerner": 1507, "grønne bønner": 764, "gule flækærter": 592, "gulerødder": 24,
    "hakkede tomater": 52, "tomat": 52, "cherrytomater": 52, "hakket grise- og kalvekød": 1070,
    "hakket svinekød": 1612, "hakket oksekød": 942, "hakket kylling": 795, "hakket lammekød": 994,
    "kalkunbryst": 732, "kyllingebryst": 795, "kyllingeoverlår": 886, "kogt hønsekød": (180, 24),
    "hamburgerryg": 750, "havregryn": 59, "helleflynder": 711, "hvedemel": 1301, "hvidløg": 205, "æble": 2,
    "æg": (140, 12.6), "kapers": (25, 2), "kartofler": 4, "nye kartofler": 4, "kikærter": 1812, "kokosmælk": (180, 2),
    "laksefilet": 30, "løg": 716, "rødløg": 716, "skalotteløg": 716, "madlavningsfløde": 303, "piskefløde": 1174,
    "mælk": 33, "majs": 1164, "majskolber": 31, "mango": (60, 0.8), "mayonnaise": 1964, "ketchup": 1262,
    "remoulade": 1968, "pesto": 1958, "medisterpølse": 982, "røget medisterpølse": 1136, "wienerpølser": 900,
    "nakkekoteletter": 949, "svinemørbrad": 771, "svinekød i strimler": 1003, "svinekød i tern": 1003,
    "flæskesteg": 74, "oksekød i strimler": 770, "oksegullasch": 770, "oksebryst": 1782, "oksefilet": 831,
    "naturel yoghurt": 12, "oliven": (145, 1), "peberfrugt": 38, "porre": 824, "porrer": 824, "rejer": 518,
    "revet cheddar": 321, "cheddar i skiver": 321, "revet mozzarella": 97, "revet parmesan": 721,
    "røde linser": 1799, "rødkål": 44, "spidskål": 49, "spinat": 50, "squash": 56, "rødspættefilet": 45,
    "torskefilet": 72, "sejfilet": 661, "tun i vand": 825, "tofu": 272, "smør": 1052, "sojasauce": 92,
    "soja sauce": 92, "tomatpuré": 1246, "tørrede abrikoser": 458, "salat": (15, 1.3), "romainesalat": (15, 1.3),
    "rucola": (25, 2.6), "radiser": (16, 0.7), "pålægsskinke": 693, "skinketern": 693, "kødboller": 597,
    # Ikke i Frida - skøn ud fra varedeklarationer
    "spaghetti": 305, "penne": 305, "fusilli": 305, "makaroni": 305, "pastaskruer": 305, "små pastaskruer": 305,
    "linguine": 305, "lasagneplader": 305, "cannelloni": 305, "couscous": (360, 12), "ægnudler": (370, 13),
    "risnudler": (360, 6), "suppenudler": (360, 10), "ramennudler": (440, 10), "gnocchi": (150, 4),
    "tortillas": (300, 8), "store tortillas": (300, 8), "tortillachips": (490, 7), "halloumi": (320, 22),
    "hummus": (250, 7), "tzatziki": (110, 4), "plantefars": (200, 18), "falafel": (250, 8), "chorizo": (450, 24),
    "pulled pork": (160, 18), "kalveschnitzel": 798, "pizzadej": (260, 8), "butterdej": (400, 6),
    "tarteletter": (500, 7), "croutoner": (430, 11), "panko": (380, 12), "rasp": (380, 12), "rugmel": (330, 9),
    "peanutbutter": 1162, "peanuts": (590, 26), "sesamfrø": (570, 18), "rosiner": (300, 3),
    "rød karrypasta": (120, 2), "grøn karrypasta": (120, 2), "massaman karrypasta": (150, 2),
    "kormasauce": (120, 2), "tikka masala sauce": (110, 2), "tomatsauce": (50, 1.5), "sursød sauce": (150, 0.5),
    "sweet chili sauce": (220, 0.5), "teriyakisauce": (130, 4), "katsusauce": (140, 1), "østerssauce": (100, 2),
    "fiskesauce": (35, 5), "worcestershiresauce": (80, 0), "gochujang": (220, 4), "misopasta": 679,
    "hollandaise": (450, 2), "caesardressing": (400, 2), "burgerdressing": (380, 1), "hvidløgsdressing": 1954,
    "brun sovs": (60, 1.5), "salsa": (35, 1.5), "guacamole": (150, 2), "coleslaw": (150, 1),
    "jordbærsyltetøj": (200, 0.4), "tyttebærsyltetøj": (200, 0.3), "ribsgelé": 1011, "syltede rødbeder": (60, 1),
    "rødbeder": (40, 1.6), "peberrod": (75, 3), "ingefær": (80, 1.8), "jalapeños": (25, 1),
    "frisk basilikum": (25, 3), "frisk mynte": (45, 3.5), "thai basilikum": (25, 3), "citrongræs": (100, 1.8),
    "stjerneanis": (340, 18), "ricotta": (170, 11), "pak choi": (13, 1.5), "wokgrøntsager": (35, 2),
    "hvidvin": (80, 0), "rødvin": (85, 0), "sesamolie": (884, 0), "sukker": (400, 0), "tacokrydderi": (300, 9),
    "fiskefrikadelle": 598, "søde kartofler": (86, 1.6),
}


def _strings(z):
    ud = []
    for _, el in iterparse(z.open("xl/sharedStrings.xml")):
        if el.tag == NS + "si":
            ud.append("".join(t.text or "" for t in el.iter(NS + "t")))
            el.clear()
    return ud


def frida(sti: str) -> dict[int, tuple[str, float, float]]:
    z = zipfile.ZipFile(sti)
    ss = _strings(z)
    ud = {}
    for _, el in iterparse(z.open("xl/worksheets/sheet2.xml")):  # Data_Table
        if el.tag != NS + "row":
            continue
        r = {}
        for c in el.findall(NS + "c"):
            v = c.find(NS + "v")
            if v is not None:
                r[re.match(r"[A-Z]+", c.get("r")).group(0)] = ss[int(v.text)] if c.get("t") == "s" else v.text
        el.clear()
        try:
            ud[int(r["C"])] = (r["A"], float(r["F"]), float(r.get("H") or 0))
        except (KeyError, ValueError, TypeError):
            continue
    return ud


if __name__ == "__main__":
    data = frida(sys.argv[1])
    varer = {}
    for navn, k in sorted(KORT.items()):
        if isinstance(k, tuple):
            varer[navn] = [round(k[0]), round(k[1], 1), "skøn"]
        else:
            fnavn, kcal, prot = data[k]
            varer[navn] = [round(kcal), round(prot, 1), f"frida:{k}"]
    UD.write_text(json.dumps({
        "kilde": "Den Danske Fødevaredatabase (Frida), version 6.1, maj 2026, DTU Fødevareinstituttet. "
                 "CC BY 4.0, https://doi.org/10.11583/DTU.32312844. 'skøn' = ikke i Frida, skønnet af Madplan.",
        "enhed": "kcal og g protein pr. 100 g (ml regnes som g)",
        "varer": varer}, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(len(varer), "varer,", sum(1 for v in varer.values() if v[2] != "skøn"), "fra Frida")
