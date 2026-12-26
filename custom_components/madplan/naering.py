"""Kcal og protein pr. portion ud fra ingredienserne - uden AI.

Tallene pr. 100 g kommer fra Den Danske Fødevaredatabase (Frida), version 6.1, DTU Fødevareinstituttet, CC BY 4.0
(https://doi.org/10.11583/DTU.32312844); se naering.json (bygget af tools/byg_naering.py). Varer, Frida ikke har,
er skønnet og mærket "skøn".
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

from . import soeg

FIL = Path(__file__).parent / "naering.json"
_SKE = {"spsk": 15, "tsk": 5, "dl": 100, "l": 1000, "kg": 1000}
_OLIE = {"olie", "olivenolie", "rapsolie", "madolie", "smør", "sesamolie"}


@functools.lru_cache(maxsize=1)
def tabel() -> dict[str, list]:
    return json.loads(FIL.read_text(encoding="utf-8"))["varer"]


def _opslag(navn: str) -> list | None:
    n = " ".join((navn or "").lower().split())
    t = tabel()
    if n in t:
        return t[n]
    # "frisk dild" -> "dild", "økologiske gulerødder" -> "gulerødder"
    ord_ = n.split()
    for i in range(1, len(ord_)):
        if (rest := " ".join(ord_[i:])) in t:
            return t[rest]
    return None


def gram(navn: str, mgd: float, enhed: str) -> float | None:
    """Mængden i gram (ml regnes som gram)."""
    if enhed in ("g", "ml"):
        return mgd
    if enhed in _SKE:
        return mgd * _SKE[enhed]
    if enhed == "stk":
        v = soeg.stk_vaegt(navn) or {"æg": 60}.get(navn.lower().strip())
        return mgd * v if v else None
    return None


def portion(ret: dict) -> tuple[int, int] | None:
    """(kcal, g protein) pr. portion - kun når de fleste af rettens varer (efter vægt) kan slås op."""
    kcal = prot = kendt = ukendt = 0.0
    for i in ret.get("ingredienser") or []:
        navn = str(i.get("navn") or "")
        try:
            mgd = float(i.get("pr_person") or 0)
        except (TypeError, ValueError):
            continue
        if i.get("basis") and navn.lower() not in _OLIE:
            continue  # krydderier, salt
        g = gram(navn, mgd, str(i.get("enhed") or ""))
        if g is None or g <= 0:
            ukendt += 50 if not i.get("basis") else 0
            continue
        if (v := _opslag(navn)) is None:
            ukendt += g
            continue
        kcal += v[0] * g / 100
        prot += v[1] * g / 100
        kendt += g
    if kendt <= 0 or kendt < 0.75 * (kendt + ukendt):
        return None
    faktor = (kendt + ukendt) / kendt  # det ukendte regnes med samme tæthed
    return round(kcal * faktor / 10) * 10, round(prot * faktor)


def saet(ret: dict) -> bool:
    """Skriver kcal/protein fra Frida i retten (AI'ens skøn bliver kun stående, hvis tallene ikke kan regnes)."""
    if (tal := portion(ret)) is None:
        return False
    ret["kcal"], ret["protein"], ret["naering"] = tal[0], tal[1], "frida"
    return True
