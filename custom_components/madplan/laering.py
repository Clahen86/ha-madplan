"""Madplan lærer af AI'en - lokalt i hvert hjem.

1. AI'ens retter (navn, mængder, trin) bliver en del af hjemmets egen samling, som planen uden AI også vælger fra -
   med de samme mærker og regler som Madplans egne retter.
2. AI'ens varevalg huskes pr. butik (ingrediens -> vare, med antal gange), så planen uden AI vælger samme vare næste
   gang. Det går aldrig forbi allergier eller kravet om et tydeligt match - og en vare, butikken ikke har mere, glemmes.

Alt ligger i integrationens eget lager (Store "madplan.laering"), ikke i retter.json.
"""

from __future__ import annotations

import re
from typing import Any

from . import retbank
from .maerker import maerker

MAKS_RETTER = 500  # fuld: de mindst brugte og længst siden brugte ryger først
MAKS_VARER = 600  # pr. butik


def _noegle(navn: str) -> str:
    return " ".join(re.findall(r"[a-zæøåé0-9]+", (navn or "").lower()))


def _rid(navn: str) -> str:
    n = (navn or "").lower().replace("æ", "ae").replace("ø", "oe").replace("å", "aa")
    return "ai-" + re.sub(r"[^a-z0-9]+", "-", n).strip("-")


def som_samlingsret(ret: dict) -> dict | None:
    """En ret fra AI'en i samlingens format - eller None, hvis den ikke er hel (navn, mængder og trin)."""
    navn = str(ret.get("navn") or "").strip()
    trin = [str(t).strip() for t in ret.get("trin") or [] if str(t).strip()]
    ing = []
    for i in ret.get("ingredienser") or []:
        try:
            mgd = float(i.get("pr_person") or 0)
        except (TypeError, ValueError):
            mgd = 0.0
        n = str(i.get("navn") or "").strip().lower()
        if n:
            ing.append({"navn": n, "pr_person": round(mgd, 2), "enhed": str(i.get("enhed") or "g"),
                        "basis": bool(i.get("basis"))})
    if not navn or len(trin) < 2 or len([i for i in ing if not i["basis"] and i["pr_person"] > 0]) < 2:
        return None
    if ret.get("fjernet") or ret.get("rester_fra") is not None or ret.get("fra_samlingen") or ret.get("min_ret"):
        return None  # ikke en AI-ret (rester, samlingens egen, familiens egen opskrift)
    m = maerker(navn, [(i["navn"], i["pr_person"], i["enhed"], i["basis"]) for i in ing])
    try:
        tid = int(ret.get("tid_min") or 30)
    except (TypeError, ValueError):
        tid = 30
    hovedvare = next((i["navn"] for i in ing if not i["basis"]), "")
    r = {
        "id": _rid(navn), "navn": navn[:1].upper() + navn[1:], "kort": str(ret.get("kort") or ""),
        "tid_min": tid, "tid": "hurtig" if tid <= 20 else "30" if tid <= 30 else "45" if tid <= 45 else "lang",
        "koekken": str(ret.get("koekken") or "andet").lower(), "niveau": "hverdag" if tid <= 45 else "hygge",
        "boern": True,  # lavet til netop denne husstand
        "saeson": "hele", "kcal": ret.get("kcal") or 0, "protein": ret.get("protein") or 0, "hovedvare": hovedvare,
        **m, "trin": trin, "ingredienser": ing, "laert": True,
    }
    r["protein_type"] = "vegetar" if m["vegetar"] else retbank.protein({**r, "vegetar": False})
    return r


def _ryd(retter: list[dict]) -> list[dict]:
    """Højst MAKS_RETTER: de færrest gange og længst siden brugte fjernes (rækkefølgen bevares)."""
    if len(retter) <= MAKS_RETTER:
        return retter
    ud = sorted(range(len(retter)), key=lambda i: (retter[i].get("brugt", 1), retter[i].get("sidst") or "", i))
    vaek = set(ud[: len(retter) - MAKS_RETTER])
    return [r for i, r in enumerate(retter) if i not in vaek]


def brugt(d: dict, retter: list[dict], dato: str) -> int:
    """Lærte retter, der blev brugt (og beholdt) i en plan uden AI: tæl op og husk datoen."""
    ids = {str(r.get("fra_samlingen")) for r in retter if not r.get("fjernet") and str(r.get("fra_samlingen") or "").startswith("ai-")}
    n = 0
    for r in d["retter"]:
        if r["id"] in ids:
            r["brugt"], r["sidst"] = r.get("brugt", 1) + 1, dato
            n += 1
    return n


def laer_retter(gemt: list[dict], retter: list[dict], dato: str = "") -> tuple[list[dict], int]:
    """De AI-retter, familien beholdt (planen er afsluttet - ikke byttet væk eller fjernet), lægges til hjemmets
    samling (ikke dem, samlingen har i forvejen). (ny liste, antal nye)."""
    kendte = {_noegle(r["navn"]) for r in retbank.alle()}
    egne = {_noegle(r["navn"]): r for r in gemt}
    nye = 0
    for ret in retter:
        if (r := som_samlingsret(ret)) is None or _noegle(r["navn"]) in kendte:
            continue
        gammel = egne.pop(_noegle(r["navn"]), None)
        if gammel is None:
            nye += 1
        # den nyeste udgave; AI'en foreslog den igen = brugt en gang mere
        r["brugt"], r["sidst"] = (gammel or {}).get("brugt", 0) + 1, dato or (gammel or {}).get("sidst") or ""
        egne[_noegle(r["navn"])] = r
    return _ryd(list(egne.values())), nye


def laer_varer(gemt: dict[str, dict], retter: list[dict], tilbud: dict[str, dict], katalog: dict[str, dict]) -> dict:
    """AI'ens varevalg: {ingrediens: {"R:id" eller "T:tilbudsnavn": antal}} for én butik."""
    ud = {k: dict(v) for k, v in gemt.items()}
    for ret in retter:
        if ret.get("fra_samlingen") or ret.get("fjernet"):
            continue
        for i in ret.get("ingredienser") or []:
            v, n = str(i.get("vare") or ""), _noegle(str(i.get("navn") or ""))
            if not n or i.get("basis") or i.get("byttet"):
                continue  # byttet for en allergi: ikke det, opskriften normalt bruger
            if v.startswith("R:") and v[2:] in katalog:
                k = v
            elif v.startswith("T:") and (t := tilbud.get(v[2:])) and t.get("navn") and not t.get("madspild"):
                k = "T:" + _noegle(t["navn"])  # tilbuddets id skifter hver uge - navnet går igen
            else:
                continue
            ud.setdefault(n, {})[k] = ud.get(n, {}).get(k, 0) + 1
    return dict(list(ud.items())[-MAKS_VARER:])


def bedste(gemt: dict[str, dict], navn: str, prefix: str) -> list[str]:
    """De lærte valg for en ingrediens (fx prefix "R:"), oftest valgt først."""
    valg = gemt.get(_noegle(navn)) or {}
    return [k[len(prefix):] for k, _ in sorted(valg.items(), key=lambda kv: -kv[1]) if k.startswith(prefix)]


def glem(gemt: dict[str, dict], katalog: dict[str, dict]) -> int:
    """Varer, butikken ikke har mere, glemmes. Antal glemte."""
    if not katalog:
        return 0
    glemt = 0
    for n in list(gemt):
        for k in [k for k in gemt[n] if k.startswith("R:") and k[2:] not in katalog]:
            del gemt[n][k]
            glemt += 1
        if not gemt[n]:
            del gemt[n]
    return glemt


def byttet_vaek(d: dict, navn: str) -> bool:
    """En ret blev byttet væk med "Byt ret". Anden gang for en lært ret: den glemmes. True hvis glemt."""
    n = _noegle(navn)
    if not n or not any(_noegle(r["navn"]) == n for r in d["retter"]):
        return False
    d["byttet"][n] = d["byttet"].get(n, 0) + 1
    if d["byttet"][n] < 2:
        return False
    d["retter"] = [r for r in d["retter"] if _noegle(r["navn"]) != n]
    d["byttet"].pop(n, None)
    return True


def tilbud_navne(gemt: dict[str, dict]) -> dict[str, list[str]]:
    """{ingrediens: [tilbudsnavn, …]} til retbank.Tilbud."""
    return {n: bedste(gemt, n, "T:") for n in gemt if any(k.startswith("T:") for k in gemt[n])}


def data(raw: Any) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    return {"retter": list(raw.get("retter") or []), "varer": dict(raw.get("varer") or {}),
            "byttet": dict(raw.get("byttet") or {})}
