"""Madpakker uden AI: Madplans egne madpakker og snacks (madpakker.json, bygget af tools/lav_madpakker.py).

Følger de samme regler som AI'ens madpakker: personer (barn/voksen), dage, stil (også pr. person), nøddefri skole,
rester fra aftensmaden, det en person ikke vil have, og familiens allergier. Hver madpakke får én frisk og én pakket
snack; med "højst én sød snack om dagen" er højst én af dem sød. Resultatet har samme form som AI'ens madpakker, så
indkøbslisten, priserne og beskeden aftenen før virker som før.
"""

from __future__ import annotations

import functools
import json
import random
from pathlib import Path
from typing import Callable

from . import allergener

FIL = Path(__file__).parent / "madpakker.json"
BARN = 0.7  # et barns portion af en voksens


@functools.lru_cache(maxsize=1)
def samling() -> dict:
    return json.loads(FIL.read_text(encoding="utf-8"))


def _tekst(m: dict) -> str:
    return " ".join([m["navn"], *(i["navn"] for i in m["ingredienser"])]).lower()


def _ok(m: dict, regler: dict, mp: dict, person: dict, indeholder: Callable[[str, str, bool], bool]) -> bool:
    if mp.get("noeddefri") and not m.get("noeddefri", True):
        return False
    if person.get("type", "barn") == "barn" and not m.get("boern", True):
        return False
    alt_undgaa = {str(x).strip().lower() for x in [*(regler.get("undgaa") or []), *(person.get("undgaa") or [])]}
    if m.get("svin") and alt_undgaa & {"svinekød", "svin", "gris", "grisekød", "svinekod"}:
        return False  # mærket: også leverpostej, rullepølse og frikadeller
    if "vegetar" in m and not m["vegetar"] and alt_undgaa & {"kød", "kod", "vegetar"}:
        return False
    tekst, navne = _tekst(m), [i["navn"] for i in m["ingredienser"]]
    for o, g in allergener.opdel(regler.get("allergier") or []):
        if (g and any(allergener.rammer(n, g) for n in navne)) or (not g and indeholder(tekst, o, True)):
            return False
    for o, g in allergener.opdel([*(regler.get("undgaa") or []), *(person.get("undgaa") or [])]):
        if (g and any(allergener.rammer(n, g) for n in navne)) or (not g and indeholder(tekst, o, False)):
            return False
    return True


def _skaleret(ing: list[dict], faktor: float) -> list[dict]:
    return [{**i, "pr_person": round(float(i["pr_person"]) * faktor, 2), "vare": i.get("vare") or f"S:{i['navn']}"}
            for i in ing]


def lav(mp: dict, dage: dict[int, object], retter: list[dict], regler: dict,
        indeholder: Callable[[str, str, bool], bool], rng: random.Random | None = None) -> list[list[dict]]:
    """[plan-dag] -> [{navn, type, madpakke}] for de valgte dage (samme form som AI'ens)."""
    rng = rng or random.Random()
    s = samling()
    ud: list[list[dict]] = [[] for _ in range(len(retter))]
    for person in mp.get("personer") or []:
        stil = person.get("stil") or mp.get("stil") or "blandet"
        faktor = BARN if person.get("type", "barn") == "barn" else 1.0
        mulige = [m for m in s["madpakker"] if _ok(m, regler, mp, person, indeholder)]
        egne = [m for m in mulige if stil == "blandet" or m["stil"] == stil] or mulige
        # 3 forskellige om ugen - samme brød og pålæg går igen, så indkøbet bliver lille
        rng.shuffle(egne)
        uge = egne[:3] or mulige[:1]
        friske = [x for x in s["snacks"] if x["slags"] == "frisk" and _ok(x, regler, mp, person, indeholder)]
        pakkede = [x for x in s["snacks"] if x["slags"] == "pakket" and _ok(x, regler, mp, person, indeholder)]
        rng.shuffle(friske)
        rng.shuffle(pakkede)
        rester = 0
        for n, i in enumerate(sorted(dage)):
            # Rester fra aftensmaden dagen før (højst 2 dage om ugen), når det er slået til
            aften = retter[i - 1] if i >= 1 and i - 1 < len(retter) else None
            if mp.get("rester") and aften and not aften.get("fjernet") and aften.get("ingredienser") and rester < 2 \
                    and n % 2 == 1 and _ok({"navn": aften.get("navn", ""), "ingredienser": aften["ingredienser"]},
                                           regler, mp, person, indeholder):
                rester += 1
                hoved = {"navn": f"Rester: {aften.get('navn')}", "kort": f"Lidt af aftensmaden fra i går ({aften.get('navn')})",
                         "ingredienser": _skaleret([x for x in aften["ingredienser"] if not x.get("basis")], 0.5 * faktor)}
            elif uge:
                m = uge[n % len(uge)]
                hoved = {"navn": m["navn"], "kort": m["kort"], "ingredienser": _skaleret(m["ingredienser"], faktor)}
            else:
                continue
            snacks = []
            if friske:
                snacks.append(friske[n % len(friske)])
            if pakkede:
                p = pakkede[n % len(pakkede)]
                if mp.get("sod_en", True) and p.get("sod") and any(x.get("sod") for x in snacks):
                    p = next((x for x in pakkede if not x.get("sod")), None)
                if p:
                    snacks.append(p)
            ing = list(hoved["ingredienser"])
            for x in snacks:
                ing += _skaleret(x["ingredienser"], 1.0)
            kort = hoved["kort"] + (f" + {' og '.join(x['navn'].lower() for x in snacks)}" if snacks else "")
            ud[i].append({"navn": person.get("navn"), "type": person.get("type", "barn"),
                          "madpakke": {"navn": hoved["navn"], "kort": kort[:240], "ingredienser": ing, "_madpakke": True,
                                       "snacks": [x["navn"] for x in snacks]}})
    return ud
