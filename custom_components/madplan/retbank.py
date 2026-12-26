"""Madplans egne retter (retter.json): ugeplanen uden AI.

Retterne er skrevet til Madplan (tools/lav_retter.py bygger filen). Planen vælger de retter, hvis ingredienser er
på tilbud i ugens avis, og følger familiens regler: personer, allergier og ting, I ikke spiser, dagene, niveau,
tid, børn eller voksne, yndlingskøkkener og mindst X fisk/vegetar. Samme ret kommer ikke igen fra de seneste uger,
og samme protein højst to gange om ugen. Resultatet har samme form som AI'ens svar, så resten af Madplan (priser,
indkøbsliste, rester, mails) virker som før.
"""

from __future__ import annotations

import datetime
import functools
import json
from pathlib import Path
import random
import re
from typing import Any, Callable

from . import allergener, soeg

FIL = Path(__file__).parent / "retter.json"
NIVEAUER = {"hverdag": {"hverdag"}, "hygge": {"hverdag", "hygge"}, "gourmet": {"hverdag", "hygge", "gourmet"}}
MAKS_SAMME_PROTEIN = 2


@functools.lru_cache(maxsize=1)
def alle() -> tuple[dict, ...]:
    """Samlingen, læst én gang (kald den fra en executor - filen er et par hundrede kB)."""
    return tuple(json.loads(FIL.read_text(encoding="utf-8"))["retter"])


def familie(ret: dict) -> str:
    """'Tacos med kylling' og 'Tacos med laks' er samme slags ret."""
    return re.split(r" med | i | og ", ret["navn"].lower(), maxsplit=1)[0]


# Samme protein højst to gange om ugen - fundet i navn og varer under alle navneformer (laks, laksefilet,
# laksefrikadeller; flæsk, bacon og medister er alle gris). Fisk i alt højst tre gange.
PROTEINER = [
    ("laks", r"laks"), ("torsk", r"torsk"), ("sej", r"\bsej"), ("rejer", r"reje"), ("tun", r"\btun\b"),
    ("rødspætte", r"rødspætte"), ("muslinger", r"muslinger"),
    ("fisk", r"fisk|sild|makrel|ørred|kuller|kulmule|pangasius|hvilling|rødfisk"), ("kylling", r"kylling|høns|kalkun"),
    ("gris", r"grise- og kalv|gris & kalv|svine- og kalv|köttbullar"),
    ("okse", r"okse|hakkebøf|bøf\b|millionbøf|pariserbøf|stroganoff|kalv|bulgogi|keema"),
    ("gris", r"svin|gris|flæsk|bacon|medister|pølse|skinke|hamburgerryg|nakke|mørbrad|frikadelle|karbonade|köttbullar|pulled pork|gyros"),
    ("lam", r"\blam|souvlaki"), ("and", r"\band\b|andebryst"),
]
DYRE = {"laks", "rejer", "okse"}
FISK_ARTER = {"laks", "torsk", "sej", "rejer", "tun", "rødspætte", "muslinger", "fisk"}


def protein(ret: dict) -> str:
    """Rettens protein som én nøgle (laks, kylling, gris …), "vegetar" for retter uden kød og fisk."""
    if ret.get("vegetar"):
        return "vegetar"
    if (rid := ret.get("fra_samlingen")) and (org := _efter_id().get(rid)) and org is not ret:
        return protein(org)  # en ret i planen (hovedvaren er blevet til et vare-id): samlingens egen
    tekst = " ".join([ret["navn"].lower(), str(ret.get("hovedvare") or "").lower()])
    for noegle, m in PROTEINER:
        if re.search(m, tekst):
            return noegle
    pt = ret.get("protein_type") or "andet"
    return {"svinekød": "gris", "oksekød": "okse", "lammekød": "lam", "fjerkræ": "kylling"}.get(pt, pt)


@functools.lru_cache(maxsize=1)
def _efter_id() -> dict[str, dict]:
    return {r["id"]: r for r in alle()}


ERSTATNING = re.compile(r"plantefars|plantehak|vegansk fars|vegetarfars|\btofu\b", re.IGNORECASE)


def erstatning(ret: dict) -> bool:
    """Bygger retten på køderstatning (plantefars, tofu)?"""
    return bool(ERSTATNING.search(ret.get("navn") or "")) or any(
        not i.get("basis") and ERSTATNING.search(str(i.get("navn") or "")) for i in ret.get("ingredienser") or [])


def saeson(dato: datetime.date) -> str:
    return "vinter" if dato.month in (10, 11, 12, 1, 2, 3) else "sommer" if dato.month in (5, 6, 7, 8) else "hele"


def _tekst(ret: dict) -> str:
    return " ".join([ret["navn"].lower()] + [i["navn"].lower() for i in ret["ingredienser"]])


def tilladt(ret: dict, regler: dict, indeholder: Callable[[str, str, bool], bool]) -> bool:
    """Bryder retten ingen allergi og intet, familien ikke spiser? En vare med en fri variant (pasta -> glutenfri
    pasta) er fin - den byttes, når varerne findes."""
    navne = [i["navn"] for i in ret["ingredienser"]]
    tekst = _tekst(ret)
    for o, g in allergener.opdel(regler.get("allergier") or []):
        if g:
            if any(allergener.rammer(n, g) and not allergener.byt(n, o, g) for n in navne):
                return False
        elif indeholder(tekst, o, True):
            return False
    for o, g in allergener.opdel(regler.get("undgaa") or []):
        if (g and any(allergener.rammer(n, g) for n in navne)) or (not g and indeholder(tekst, o, False)):
            return False
    return True


# Ord i et tilbud, der viser, at det er en forarbejdet vare - ikke råvaren (pommes frites er ikke kartofler, K-Salat
# bearnaise er ikke salat, fyldte peberfrugter i olie er ikke peberfrugt). Står ordet også i ingrediensen, er det fint.
FORARBEJDET = {"pommes", "frites", "dåse", "fyldte", "fyldt", "marineret", "marinerede", "hvidløgsmarinerede", "paneret",
               "panerede", "røget", "røgede", "gravad", "gravet", "chips", "snack", "snacks", "pålæg", "postej", "lage",
               "færdigret", "frikadeller", "syltede", "syltet", "tørret", "tørrede", "bouillabaisse", "pizza", "suppe",
               "saft", "juice", "drik", "smoothie", "slik", "kage", "kager", "chokolade", "is", "tempura", "tempurarejer",
               "torpedo", "springrolls", "mix"}
# Saucer, olie og lign.: kun for den mulighed, de står i ("ost i olie" er ikke ost) - ketchup ved siden af remoulade er fint
SAUCER = {"sauce", "dressing", "mayo", "ketchup", "remoulade", "pesto", "creme", "olie", "eddike", "chili", "salat",
          "salater", "spread", "mousse"}
# Ord i ingrediensen, der skal stå i tilbuddet (hakket oksekød er ikke oksemørbrad, røde linser ikke grønne)
SKAL_MED = {"hakket", "hakkede", "røde", "sorte", "hvide", "grønne", "søde", "revet", "revne", "frosne", "nye"}
SKIVEVARER = {"bacon", "ost", "skinke", "pålægsskinke", "rugbrød", "toastbrød", "franskbrød", "cheddar", "mozzarella", "spegepølse"}
FORMER = ("", "e", "er", "r", "en", "et", "ne", "erne", "s")
DELE = ("filet", "efilet", "fileter", "efileter", "stykker", "estykker")
_ORD = re.compile(r"[a-zæøåé]+(?:-[a-zæøåé]+)*")


def _ord(tekst: str) -> list[str]:
    return _ORD.findall(tekst.lower())


def _samme_navneord(t: str, m: str) -> bool:
    """Er ordet t i tilbuddet samme vare som ingrediensens navneord m (bøjning, eller -filet/-stykker)?"""
    if "-" in t:
        return False  # "k-salat" er ikke salat
    if any(t == m + f for f in FORMER) or (m.endswith(("er", "e")) and t in (m[:-2], m[:-1])):
        return True
    if len(m) >= 4 and t.startswith(m) and t[len(m):] in DELE:  # kyllingebryst -> kyllingebrystfilet
        return True
    if len(m) >= 5 and len(t) - len(m) >= 3 and t.endswith(m) and m not in SAUCER and m not in FORARBEJDET:
        return True  # en sort af varen: "Vannameirejer" er rejer, "Cherrytomater" er tomater
    return len(t) >= 4 and m.startswith(t) and m[len(t):] in DELE  # laksefilet -> laks


def _forarbejdet(t: str, iord: list[str]) -> bool:
    """Er ordet en forarbejdet vare - også som sidste led ("hummersuppe", "leverpostej")? Ikke hvis ingrediensen har det."""
    if t in iord:
        return False
    return t in FORARBEJDET or any(len(w) >= 4 and t.endswith(w) for w in FORARBEJDET | {"paté", "pate", "postej"})


def passer(ingrediens: str, tilbud_navn: str) -> bool:
    """Er tilbuddet tydeligt ingrediensens vare? Hver mulighed i "X, Y eller Z" vurderes for sig: navneordet (det
    sidste ord) skal være varen selv, de vigtige tillægsord skal stå der, og tilbuddet må ikke være en forarbejdet vare."""
    iord = _ord(re.sub(r"\s+(i|på|uden)\s+(tern|skiver|strimler|stykker|dåse|både|terninger)\b.*$", "", ingrediens.lower()))
    if not iord:
        return False
    m = iord[-1]
    krav = [w for w in iord[:-1] if w in SKAL_MED]
    # "Gram Slot Pommes frites eller kartofler", "fyldte peberfrugter, oliven og ost i olie", "laks, muslinger eller
    # sild i dåse": er der en forarbejdet vare i tilbuddet, gælder det hele (frosne kartofler, oliven i olie, laks på
    # dåse) - så bruges butikkens almindelige vare.
    forarb = any(_forarbejdet(t, iord) for t in _ord(tilbud_navn))
    # REMA skriver "Rød eller gul peber" om peberfrugter
    tilbud_navn = re.sub(r"\b(?:rød|røde|gul|gule|grøn|grønne|orange)(?:\s+(?:eller|og)\s+(?:rød|gul|grøn|orange))*\s+peber\b(?!frugt)",
                         "peberfrugt", tilbud_navn.lower())
    for alt in re.split(r",|\s+eller\s+|\s+og\s+|/|\s+&\s+", tilbud_navn.lower()):
        tord = _ord(alt)
        if not tord or not any(_samme_navneord(t, m) for t in tord):
            continue
        if forarb or any(t in SAUCER and t not in iord for t in tord):
            continue
        if any(t in ("søde", "sød") and t not in iord for t in tord):
            continue  # søde kartofler er ikke kartofler
        if m in SAUCER and not all(any(t.startswith(w[:5]) for t in tord) for w in iord[:-1]):
            continue  # "sursød sauce" er ikke en hvilken som helst sauce
        if "skiver" in tord and m not in SKIVEVARER and "skiver" not in ingrediens.lower():
            continue  # "Norsk laks i skiver" er pålæg, ikke laksefilet
        if all(any(t.startswith(k[:5]) for t in tord) for k in krav):
            return True
    return False


class Tilbud:
    """Ugens tilbud: kun et tydeligt match bruges (passer) - ellers butikkens almindelige vare."""

    def __init__(self, tilbud: dict[str, dict], laert: dict[str, list[str]] | None = None) -> None:
        self.liste = [(tid, str(t.get("navn") or ""), self._kilopris(t)) for tid, t in tilbud.items()
                      if t.get("pris") and t.get("navn")]
        self._navn = {tid: " ".join(re.findall(r"[a-zæøåé0-9]+", tn.lower())) for tid, tn, _ in self.liste}
        self._cache: dict[str, str | None] = {}
        self.laert = laert or {}

    def find(self, navn: str) -> str | None:
        n = navn.lower().strip()
        if n not in self._cache:
            hits = [(pris, tid) for tid, tn, pris in self.liste if passer(n, tn)]
            # Det tilbud, AI'en før valgte til ingrediensen, foretrækkes - men kun blandt de tydelige match
            kendt = {" ".join(re.findall(r"[a-zæøåé0-9]+", x)) for x in self.laert.get(" ".join(re.findall(r"[a-zæøåé0-9]+", n))) or []}
            if kendt and (foretrukne := [(p_, t_) for p_, t_ in hits if self._navn.get(t_) in kendt]):
                hits = foretrukne
            self._cache[n] = min(hits)[1] if hits else None  # det billigste af de tydelige - pr. kg/l/stk
        return self._cache[n]

    @staticmethod
    def _kilopris(t: dict) -> float:
        """Pris pr. gram/ml/stk, så 140 g røget laks til 45 kr ikke slår 600 g laksefilet til 79 kr."""
        pris = float(t.get("pris") or 0)
        s = soeg.stoerrelse(str(t.get("str") or ""))
        return pris / s[0] if s and s[0] else pris


def vaelg(dage: list[int], start: datetime.date, regler: dict, tilbud: dict[str, dict], undgaa: list[str],
          indeholder: Callable[[str, str, bool], bool], rng: random.Random | None = None,
          retter: tuple[dict, ...] | None = None, uge: list[dict] | None = None,
          brug: str | None = None, kr_pr: Callable[[str, str], float | None] | None = None,
          laert: dict[str, list[str]] | None = None, rettype: Callable[[dict], str | None] | None = None,
          bonus: Callable[[dict], float] | None = None) -> list[dict]:
    """Én ret til hver dag i dage (indeks fra planens start), i AI'ens format. uge: ugens andre retter (ved byt ret),
    så proteinreglen også gælder dem. brug: en rest fra ugen (fx "Kyllingebryst"), som retten skal bruge.
    kr_pr(navn, enhed): butikkens pris pr. g/ml/stk - så vælges billige retter oftere (som AI'en gør).
    laert: tilbud, AI'en før valgte til en ingrediens. rettype: samme tjek som AI-planens (højst 2 af en slags).
    bonus(ret): ekstra point (fx varer fra jeres eget lager eller ugens madspild).

    Tilbuddene først (som AI'en): en ret, hvis hovedvare er på tilbud, får mange point, og hver anden tilbudsvare
    lidt - så de fleste dage bygger på et tilbud. Højst 2 retter fra samme køkken om ugen."""
    uge = list(uge or [])
    rng = rng or random.Random()
    retter = retter if retter is not None else alle()
    tb = Tilbud(tilbud, laert)
    nylig = {u.strip().lower() for u in undgaa if u}
    niveau = regler.get("niveau") or "hverdag"
    tilladte_niveauer = NIVEAUER.get(niveau, NIVEAUER["hverdag"])
    boern = (regler.get("husstand") or "boernefamilie") == "boernefamilie"
    koekkener = {k.lower() for k in regler.get("koekkener") or []}
    nu = saeson(start)
    kandidater = [r for r in retter if r["navn"].lower() not in nylig and (not boern or r["boern"])
                  and r["saeson"] in ("hele", nu) and tilladt(r, regler, indeholder)]

    def kr_tilbud(navn: str, enhed: str) -> float | None:
        if (tid := tb.find(navn)) and (t := tilbud.get(tid)) and (s_ := soeg.stoerrelse(str(t.get("str") or ""))):
            return _om(float(t["pris"]) / s_[0], s_[1], enhed, navn)
        return kr_pr(navn, enhed) if kr_pr else None

    def kr_person(r: dict, med_tilbud: bool = True) -> float | None:
        """Rettens pris pr. person (med eller uden ugens tilbud) - kun når de fleste varer har en pris."""
        sum_, kendt, alle_ = 0.0, 0, 0
        for i in r["ingredienser"]:
            if i["basis"]:
                continue
            alle_ += 1
            k = kr_tilbud(i["navn"], i["enhed"]) if med_tilbud else kr_pr(i["navn"], i["enhed"])
            if k is not None:
                sum_ += k * float(i["pr_person"])
                kendt += 1
        return sum_ / kendt * alle_ if alle_ and kendt >= 0.6 * alle_ else None

    priser = {r["id"]: kr_person(r) for r in kandidater} if kr_pr else {}
    normal = {r["id"]: kr_person(r, False) for r in kandidater} if kr_pr else {}
    kendte = sorted(v for v in priser.values() if v)
    midt = kendte[len(kendte) // 2] if kendte else None
    fin = niveau in ("hygge", "gourmet")

    def billig(r: dict) -> bool:
        kr = priser.get(r.get("id"))
        return bool(midt and kr and kr <= midt)

    def point(r: dict) -> float:
        p = bonus(r) if bonus else 0.0
        kr = priser.get(r["id"])
        if midt and kr:
            # Prisen pr. portion (med tilbuddene) mod ugens typiske ret: billig giver point, dyr koster
            rel = kr / midt
            p -= max(-3.0, min(6.0, (rel - 1) * 6))
            if rel > 1.3 and not fin:
                p -= 6  # klart over det typiske - kun ved hygge/gourmet
            # Tilbuddet tæller med det, det faktisk sparer pr. portion (ikke bare fordi det er på tilbud)
            if (n := normal.get(r["id"])) and n > kr:
                p += min(6.0, (n - kr) * 1.5)
            if tb.find(r["hovedvare"]) and rel <= 1.1:
                p += 1.5
        else:  # ingen priser (fx uden katalog): tilbuddene styrer som før
            if tb.find(r["hovedvare"]):
                p += 5
            p += 1.5 * min(3, sum(1 for i in r["ingredienser"] if not i["basis"] and i["navn"] != r["hovedvare"] and tb.find(i["navn"])))
        if r["koekken"] in koekkener:
            p += 1.5
        if niveau != "hverdag" and r["niveau"] == niveau:
            p += 1
        return p + rng.random() * 1.5

    def kan_dag(r: dict, i: int) -> bool:
        weekend = (start + datetime.timedelta(days=i)).weekday() >= 5
        maks = int(regler.get("max_tid_weekend") or 60) if weekend else int(regler.get("max_tid") or 40)
        niv = r["niveau"] in tilladte_niveauer or (weekend and r["niveau"] == "hygge")
        return r["tid_min"] <= maks and niv

    scorer = {r["id"]: point(r) for r in kandidater}
    if brug:  # resten bruges (ingen ny pakke): retter med varen først
        for r in kandidater:
            if any(not i["basis"] and passer(i["navn"], brug) for i in r["ingredienser"]):
                scorer[r["id"]] += 100
    valgt: dict[int, dict] = {}
    faste = {int(f["dag"]): str(f.get("ret") or "").lower() for f in regler.get("faste_dage") or [] if str(f.get("dag", "")).isdigit()}

    def brugt(r: dict) -> bool:
        return any(v.get("id") == r["id"] or familie(v) == familie(r) for v in [*valgt.values(), *uge])

    veg_hjem = int(regler.get("vegetar") or 0) >= 5 or any(
        str(a).strip().lower() in ("vegetar", "vegansk", "kød", "kod")
        for a in [*(regler.get("allergier") or []), *(regler.get("undgaa") or [])])

    def for_meget(r: dict, koekken: bool = True) -> bool:
        p = protein(r)
        if koekken and r.get("koekken") and sum(1 for v in [*valgt.values(), *uge] if v.get("koekken") == r["koekken"]) >= 2:
            return True  # højst 2 fra samme køkken om ugen
        if not veg_hjem and erstatning(r) and any(erstatning(v) for v in [*valgt.values(), *uge]):
            return True  # plantefars/tofu højst én gang om ugen - medmindre I er vegetarer
        alle_ = [*valgt.values(), *uge]
        if p in DYRE and not billig(r) and sum(1 for v in alle_ if protein(v) in DYRE) >= 1:
            return True  # laks, rejer og okse: højst én om ugen - medmindre retten er billig
        if rettype and (t := rettype(r)):
            # som AI-planens tjek (RETTYPER): højst 2 af en slags - pasta, kylling, fisk … (flere fisk, hvis I vil)
            graense = max(2, int(regler.get("fisk") or 0)) if t == "fisk" else 2
            if sum(1 for v in alle_ if rettype(v) == t) >= graense:
                return True
        if p == "vegetar":
            return False
        if sum(1 for v in alle_ if protein(v) == p) >= MAKS_SAMME_PROTEIN:
            return True
        return p in FISK_ARTER and sum(1 for v in alle_ if protein(v) in FISK_ARTER) >= 3

    # faste dage først (fx pizza fredag): den bedste ret, hvis navn passer
    for i in dage:
        if (oenske := faste.get(i)) and (m := sorted((r for r in kandidater if oenske in r["navn"].lower() and not brugt(r) and not for_meget(r)),
                                                     key=lambda r: -scorer[r["id"]])):
            valgt[i] = m[0]
    for i in dage:
        if i in valgt:
            continue
        rk = sorted((r for r in kandidater if kan_dag(r, i) and not brugt(r) and not for_meget(r)), key=lambda r: -scorer[r["id"]])
        if not rk:  # reglerne er for stramme til i dag: tiden og niveauet gives fri - aldrig samme protein en 3. gang
            rk = sorted((r for r in kandidater if not brugt(r) and not for_meget(r)), key=lambda r: -scorer[r["id"]])
        if not rk:  # så heller ikke køkkenet
            rk = sorted((r for r in kandidater if kan_dag(r, i) and not brugt(r) and not for_meget(r, False)),
                        key=lambda r: -scorer[r["id"]])
        if rk:
            valgt[i] = rk[0]

    # mindst så mange fisk- og vegetarretter: de svageste andre byttes
    for felt, antal in (("fisk", int(regler.get("fisk") or 0)), ("vegetar", int(regler.get("vegetar") or 0))):
        mangler = antal - sum(1 for v in valgt.values() if v[felt])
        for _ in range(max(0, mangler)):
            ofre = sorted((i for i, v in valgt.items() if not v[felt] and not v["fisk"] and not v["vegetar"] and i not in faste),
                          key=lambda i: scorer.get(valgt[i]["id"], 0))
            if not ofre:
                break
            i = ofre[0]
            gammel = valgt.pop(i)
            nye = sorted((r for r in kandidater if r[felt] and kan_dag(r, i) and not brugt(r) and not for_meget(r)),
                         key=lambda r: -scorer[r["id"]])
            valgt[i] = nye[0] if nye else gammel

    return [til_ai(valgt[i], tb) for i in dage if i in valgt]


def _om(kr: float, fra: str, til: str, navn: str) -> float | None:
    """kr pr. butikkens enhed (fra) til kr pr. opskriftens enhed (til) - stk og gram via vægten pr. stk."""
    if fra == til:
        return kr
    v = soeg.stk_vaegt(navn)
    if fra == "g" and til == "stk" and v:
        return kr * v
    if fra == "stk" and til == "g" and v:
        return kr / v
    if {fra, til} == {"g", "ml"}:
        return kr
    return None


def til_ai(r: dict, tb: Tilbud | None = None) -> dict:
    """En ret fra samlingen i AI'ens format: tilbudsvarer som T:id, resten som S:navn."""
    def vare(navn: str) -> str:
        tid = tb.find(navn) if tb else None
        return f"T:{tid}" if tid else f"S:{navn}"

    return {
        "navn": r["navn"], "kort": r.get("kort") or "", "tid_min": r["tid_min"], "sundhed": "",
        "vegetar": r["vegetar"], "fisk": r["fisk"], "kcal": r["kcal"], "protein": r["protein"],
        "hovedvare": vare(r["hovedvare"]), "trin": list(r["trin"]), "fra_samlingen": r["id"], "koekken": r.get("koekken"),
        "ingredienser": [{"navn": i["navn"], "pr_person": i["pr_person"], "enhed": i["enhed"], "vare": vare(i["navn"]),
                          "pakke": 0, "basis": i["basis"]} for i in r["ingredienser"]],
    }


def min_ret_til_ai(m: dict, linjer: Callable[[str], list[str]]) -> dict:
    """Familiens egen opskrift ("Mine retter") som en ret i planen. Ingredienslinjerne ("500 g hakket oksekød")
    deles op i mængde, enhed og vare pr. person; en linje uden mængde bliver en basisvare."""
    portioner = max(1, int(m.get("portioner") or 4))
    ing = []
    for linje in linjer(m.get("ingredienser", "")):
        mt = re.match(r"^\s*(\d+(?:[.,]\d+)?)\s*(kg|g|gram|l|dl|ml|stk|spsk|tsk)?\.?\s+(.+)$", linje, re.I)
        if not mt:
            navn = linje.strip(" -•")
            if navn:
                ing.append({"navn": navn, "pr_person": 0, "enhed": "", "vare": f"S:{navn}", "pakke": 0, "basis": True})
            continue
        maengde, enhed, navn = float(mt.group(1).replace(",", ".")), (mt.group(2) or "stk").lower(), mt.group(3).strip()
        if enhed == "kg":
            maengde, enhed = maengde * 1000, "g"
        elif enhed == "l":
            maengde, enhed = maengde * 1000, "ml"
        elif enhed == "dl":
            maengde, enhed = maengde * 100, "ml"
        elif enhed == "gram":
            enhed = "g"
        basis = enhed in ("spsk", "tsk")
        ing.append({"navn": navn, "pr_person": round(maengde / portioner, 2), "enhed": "stk" if basis else enhed,
                    "vare": f"S:{navn}", "pakke": 0, "basis": basis})
    return {"navn": m["navn"], "kort": " ".join(str(m.get("noter") or "").split())[:120], "tid_min": 40, "sundhed": "",
            "vegetar": False, "fisk": False, "trin": [], "ingredienser": ing, "hovedvare": ing[0]["vare"] if ing else ""}


def daekning(retter: tuple[dict, ...] | None = None) -> dict[str, int]:
    """Hvor mange retter der er tilbage med hvert filter - til test og til at holde samlingen bred."""
    retter = retter if retter is not None else alle()
    f = {
        "alle": lambda r: True, "vegetar": lambda r: r["vegetar"], "vegansk": lambda r: r["vegansk"], "fisk": lambda r: r["fisk"],
        "glutenfri": lambda r: r["glutenfri"], "laktosefri": lambda r: r["laktosefri"], "noeddefri": lambda r: r["noeddefri"],
        "uden_svin": lambda r: not r["svin"], "uden_fisk": lambda r: not r["fisk"], "boern": lambda r: r["boern"],
        "vegetar_glutenfri": lambda r: r["vegetar"] and r["glutenfri"], "vegetar_laktosefri": lambda r: r["vegetar"] and r["laktosefri"],
        "glutenfri_laktosefri": lambda r: r["glutenfri"] and r["laktosefri"],
    }
    return {k: sum(1 for r in retter if fn(r)) for k, fn in f.items()}


def til_ai_liste(retter: list[dict]) -> list[dict[str, Any]]:  # pragma: no cover - lille hjælper til services
    return [til_ai(r) for r in retter]
