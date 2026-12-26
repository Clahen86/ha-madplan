"""Uden AI / Blandet / Kun AI, AI'ens tjek, næring fra Frida, lager og madspild, madpakker uden AI, variation og
tilbuddene først."""

import datetime
import json
import random
from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

from custom_components.madplan import madpakke_samling, naering, retbank
from custom_components.madplan.const import CONF_AI_ENTITY, DOMAIN, STANDARD_REGLER
from custom_components.madplan.planlaegger import Madplan, _indeholder, _rettype_uge

D = datetime.date(2027, 1, 4)


async def _m(hass, ai=False, **regler):
    entry = MockConfigEntry(domain=DOMAIN, data={"butik": "rema1000"}, title="rema1000",
                            options={CONF_AI_ENTITY: "ai_task.test"} if ai else {})
    entry.add_to_hass(hass)
    m = Madplan(hass, entry)
    await m.async_indlaes()
    if regler:
        await m.async_gem_regler(regler)
    m._hent_data = AsyncMock()
    m._hent_madspild = AsyncMock()
    m.async_kostplan = AsyncMock()
    return m


def _ai_ret(navn):
    return {"navn": navn, "kort": "Ny ret", "tid_min": 30, "vegetar": False, "fisk": False, "kcal": 999, "protein": 1,
            "trin": ["Steg.", "Kog.", "Server."],
            "ingredienser": [{"navn": "kyllingebryst", "pr_person": 130, "enhed": "g", "vare": "R:999", "basis": False},
                             {"navn": "jasminris", "pr_person": 70, "enhed": "g", "vare": "T:forkert", "basis": False}]}


# 1. valget
async def test_standardvalg_og_valgt(hass: HomeAssistant, hass_storage) -> None:
    uden = await _m(hass)
    assert uden.kilde == "uden" and not uden.ai_tjek_til
    med = await _m(hass, ai=True)
    assert med.kilde == "blandet" and med.ai_tjek_til
    await med.async_gem_regler({"kilde": "ai", "ai_tjek": False})
    assert med.kilde == "ai" and not med.ai_tjek_til
    await med.async_gem_regler({"kilde": "uden", "ai_tjek": True})
    assert med.kilde == "uden" and med.ai_tjek_til  # valgfrit tjek uden AI-retter


def test_kort_og_opstart_i_kortet():
    js = open("custom_components/madplan/frontend/madplan-card.js", encoding="utf-8").read()
    for tekst in ("Hvordan skal retterne vælges?", "Gratis og stabilt – retter fra samlingen og jeres egne",
                  "Kendte retter med sikre priser plus to nye fra AI'en hver uge",
                  "Nye retter hver gang, men lidt mere usikre varer og priser",
                  "Nyt: Madplan kan nu lave planer uden AI eller blande AI og faste retter", "Senere", "Tjekket af AI"):
        assert tekst in js
    assert "AI-kald" not in js.split("_kildeValg(a) {")[1].split("_kildeKort")[0]  # intet om antal AI-kald


# 2. blandet
async def test_blandet_fem_kendte_og_to_fra_ai(hass: HomeAssistant, hass_storage) -> None:
    m = await _m(hass, ai=True, ai_tjek=False)
    m.tilbud = {"t1": {"navn": "Kyllingebrystfilet", "pris": 30, "str": "450 g"}}
    prompts = []

    async def spoerg(opgave, byg):
        prompts.append(byg(True))
        return {"retter": [_ai_ret("AI-ret et"), _ai_ret("AI-ret to")]}

    with patch.object(m, "_spoerg", side_effect=spoerg), patch.object(m, "_tjek_opskrifter", AsyncMock(side_effect=lambda r: r)), \
            patch.object(m, "_plan_uge", return_value=(D, D + datetime.timedelta(days=6))), patch.object(m, "handledag", return_value=D):
        await m.async_ny_plan()
    retter = [r for r in m.plan["retter"] if not r.get("fjernet")]
    assert m.plan["status"] == "Klar" and len(retter) == 7 and m.plan["kilde"] == "blandet"
    ai = [r for r in retter if r.get("fra_ai")]
    assert [r["navn"] for r in ai] == ["AI-ret et", "AI-ret to"]
    assert len(prompts) == 1 and "Lav 2 aftensmåltider" in prompts[0]
    assert all(r["navn"] in prompts[0] for r in retter if not r.get("fra_ai"))  # de andre 5 skal undgås
    # Madplans egen matchning - aldrig AI'ens vare-id
    vare = {i["navn"]: i["vare"] for i in ai[0]["ingredienser"]}
    assert vare["kyllingebryst"] == "T:t1" and vare["jasminris"] != "T:forkert"


async def test_blandet_ai_fejler_hele_ugen_fra_samlingen(hass: HomeAssistant, hass_storage) -> None:
    from custom_components.madplan.planlaegger import AISvarerIkke
    m = await _m(hass, ai=True, ai_tjek=False)
    with patch.object(m, "_spoerg", AsyncMock(side_effect=AISvarerIkke("kvoten er brugt"))), \
            patch.object(m, "_plan_uge", return_value=(D, D + datetime.timedelta(days=6))), patch.object(m, "handledag", return_value=D):
        await m.async_ny_plan()
    retter = [r for r in m.plan["retter"] if not r.get("fjernet")]
    assert m.plan["status"] == "Klar" and len(retter) == 7 and m.plan["kilde"] == "uden"
    assert not any(r.get("fra_ai") for r in retter)


# 3. AI'ens tjek
async def test_ai_tjek_retter_kun_det_sikre(hass: HomeAssistant, hass_storage) -> None:
    m = await _m(hass, ai=True)
    periode = {"fra": "2026-01-01", "til": "2027-12-31", "kampagne": False}
    m.katalog = {"pf": {"navn": "Pommes frites", "str": "750 GR.", "priser": [{"pris": 15, **periode}]},
                 "k": {"navn": "Kartofler", "str": "1 KG.", "priser": [{"pris": 10, **periode}]},
                 "c": {"navn": "Cupnudler oksekød", "str": "65 GR.", "priser": [{"pris": 5, **periode}]}}
    m.plan = {"start": D.isoformat(), "retter": [{"navn": "Kartoffelret", "ingredienser": [
        {"navn": "kartofler", "pr_person": 250, "enhed": "g", "vare": "R:pf", "basis": False},
        {"navn": "oksekød", "pr_person": 20, "enhed": "g", "vare": "S:oksekød", "basis": False}]}], "varer": []}
    svar = {"rettelser": [
        {"dag": 1, "slags": "vare", "ingrediens": "kartofler", "soeg": "kartofler"},
        {"dag": 1, "slags": "vare", "ingrediens": "oksekød", "soeg": "cupnudler oksekød"},  # består ikke reglerne
        {"dag": 1, "slags": "maengde", "ingrediens": "oksekød", "pr_person": 125},  # 20 g er klart for lidt
    ]}
    with patch.object(m, "_spoerg_ai", AsyncMock(return_value=svar)), patch.object(m, "_beregn"):
        await m._ai_tjek()
    ing = m.plan["retter"][0]["ingredienser"]
    assert ing[0]["vare"] == "R:k" and ing[1]["vare"] == "S:oksekød" and ing[1]["pr_person"] == 125
    assert m.plan["ai_tjek"] == {"tjekket": True, "antal": 2, "rettet": [
        "kartofler til kartoffelret", "mængden af oksekød (125 g pr. person)"]}
    with patch.object(m, "_spoerg_ai", AsyncMock(side_effect=RuntimeError("nede"))):
        await m._ai_tjek()
    assert m.plan["ai_tjek"]["fejl"] and ing[0]["vare"] == "R:k"


async def test_ai_tjek_falske_alarmer_ignoreres(hass: HomeAssistant, hass_storage) -> None:
    """Fra en rigtig blandet plan: normale portioner meldt som problemer - intet rettes, ✓ Tjekket af AI."""
    m = await _m(hass, ai=True)
    m.plan = {"start": D.isoformat(), "varer": [], "retter": [
        {"navn": "Wraps med falafel", "ingredienser": [{"navn": "falafel", "pr_person": 4, "enhed": "stk", "vare": "S:falafel", "basis": False}]},
        {"navn": "Laks med kartofler", "ingredienser": [
            {"navn": "kartofler", "pr_person": 250, "enhed": "g", "vare": "S:kartofler", "basis": False},
            {"navn": "laksefilet", "pr_person": 130, "enhed": "g", "vare": "S:laksefilet", "basis": False}]},
        {"navn": "Kylling i karry", "ingredienser": [{"navn": "kyllingebryst", "pr_person": 130, "enhed": "g", "vare": "S:kyllingebryst", "basis": False}]}]}
    foer = json.dumps(m.plan["retter"])
    svar = {"rettelser": [
        {"dag": 1, "slags": "maengde", "ingrediens": "falafel", "pr_person": 6},  # 4 falafel pr. person for lidt
        {"dag": 2, "slags": "maengde", "ingrediens": "kartofler", "pr_person": 350},  # 250 g er normalt
        {"dag": 2, "slags": "maengde", "ingrediens": "laksefilet", "pr_person": 180},
        {"dag": 3, "slags": "vare", "ingrediens": "kyllingebryst", "soeg": "kyllingekød pakkestørrelse"},
        {"dag": 3, "slags": "ret", "ingrediens": ""},  # ingen allergi - retten byttes ikke
    ]}
    with patch.object(m, "_spoerg_ai", AsyncMock(return_value=svar)):
        await m._ai_tjek()
    assert json.dumps(m.plan["retter"]) == foer
    assert m.plan["ai_tjek"] == {"tjekket": True, "rettet": [], "antal": 0}


# 4. næring fra Frida
def test_naering_fra_frida():
    d = json.load(open("custom_components/madplan/naering.json", encoding="utf-8"))
    assert "CC BY 4.0" in d["kilde"] and "Frida" in d["kilde"]
    assert d["varer"]["hakket oksekød"][2].startswith("frida:")
    ret = {"navn": "Test", "kcal": 1, "ingredienser": [
        {"navn": "hakket oksekød", "pr_person": 125, "enhed": "g", "basis": False},
        {"navn": "spaghetti", "pr_person": 90, "enhed": "g", "basis": False},
        {"navn": "salt", "pr_person": 1, "enhed": "tsk", "basis": True}]}
    assert naering.saet(ret) and ret["naering"] == "frida"
    assert 500 <= ret["kcal"] <= 560 and 30 <= ret["protein"] <= 38  # 125 g × 164 + 90 g × 361
    ukendt = {"navn": "x", "kcal": 640, "ingredienser": [{"navn": "drageæg", "pr_person": 200, "enhed": "g", "basis": False}]}
    assert not naering.saet(ukendt) and ukendt["kcal"] == 640  # AI'ens skøn står


# 5. lager og madspild
async def test_lager_og_madspild_giver_point(hass: HomeAssistant, hass_storage) -> None:
    m = await _m(hass, beholdning=["2 kg hakket oksekød"])
    m.tilbud = {"madspild-1": {"navn": "Kyllingebrystfilet", "pris": 20, "madspild": {"rabat": 50}}}
    b = m._bonus()
    oks = {"ingredienser": [{"navn": "hakket oksekød", "basis": False}]}
    kyl = {"ingredienser": [{"navn": "kyllingebryst", "basis": False}]}
    ingen = {"ingredienser": [{"navn": "tofu", "basis": False}]}
    assert b(oks) > 0 and b(kyl) > 0 and b(ingen) == 0
    uge = retbank.vaelg(list(range(7)), D, STANDARD_REGLER, {}, [], lambda *a: False, rng=random.Random(1), bonus=b)
    assert any("hakket oksekød" in [i["navn"] for i in r["ingredienser"]] for r in uge)


# 6. madpakker uden AI
def test_madpakke_samlingen():
    s = madpakke_samling.samling()
    assert 40 <= len(s["madpakker"]) <= 60
    spor = {x["navn"] for x in s["snacks"] if not x["noeddefri"]}
    assert {"Figenstænger", "Müslibar", "Kiks"} <= spor  # "kan indeholde spor" er ikke nøddefri
    assert any(x["sod"] for x in s["snacks"]) and any(x["slags"] == "frisk" for x in s["snacks"])
    assert all(k in s["madpakker"][0] for k in ("noeddefri", "svin", "vegetar", "glutenfri", "boern"))


def test_madpakker_foelger_reglerne():
    mp = {**STANDARD_REGLER["madpakker"], "til": True, "noeddefri": True, "rester": True, "stil": "rugbroed",
          "personer": [{"navn": "Barn A", "type": "barn", "undgaa": ["leverpostej"]}, {"navn": "Voksen B", "type": "voksen", "stil": "salat"}]}
    retter = [{"navn": f"Aftensmad {i}", "ingredienser": [{"navn": "kyllingebryst", "pr_person": 130, "enhed": "g", "vare": "R:k", "basis": False}]}
              for i in range(7)]
    regler = {**STANDARD_REGLER, "undgaa": ["svinekød"]}
    for seed in range(10):
        pakker = madpakke_samling.lav(mp, {i: D for i in range(1, 6)}, retter, regler, _indeholder, random.Random(seed))
        s = madpakke_samling.samling()
        snacks = {x["navn"]: x for x in s["snacks"]}
        mpk = {x["navn"]: x for x in s["madpakker"]}
        for i in range(1, 6):
            assert [p["navn"] for p in pakker[i]] == ["Barn A", "Voksen B"]
            for p in pakker[i]:
                m = p["madpakke"]
                tekst = " ".join([m["navn"], *(x["navn"] for x in m["ingredienser"])]).lower()
                assert "leverpostej" not in tekst or p["navn"] != "Barn A"
                assert all(snacks[n]["noeddefri"] for n in m["snacks"])
                assert sum(1 for n in m["snacks"] if snacks[n]["sod"]) <= 1
                if m["navn"] in mpk:
                    assert not mpk[m["navn"]]["svin"]
                    assert mpk[m["navn"]]["stil"] == ("rugbroed" if p["navn"] == "Barn A" else "salat")
        assert any(p["madpakke"]["navn"].startswith("Rester:") for d in pakker for p in d)
        barn = pakker[1][0]["madpakke"]["ingredienser"][0]["pr_person"]
        assert barn < 3 or pakker[1][0]["madpakke"]["navn"].startswith("Rester")  # barnets portion er mindre


async def test_madpakker_uden_ai_paa_listen(hass: HomeAssistant, hass_storage) -> None:
    m = await _m(hass, madpakker={**STANDARD_REGLER["madpakker"], "til": True, "dage": [0, 1, 2, 3, 4],
                                  "personer": [{"navn": "Barn A", "type": "barn"}]})
    with patch.object(m, "_plan_uge", return_value=(D, D + datetime.timedelta(days=6))), patch.object(m, "handledag", return_value=D):
        m.async_madpakker = Madplan.async_madpakker.__get__(m)
        await m.async_ny_plan()
    assert m.plan.get("madpakker") and sum(1 for d in m.plan["madpakker"] if d) == 5
    assert any(v.get("madpakke") for v in m.plan["varer"])


# 7. variation
async def test_gentag_uger_og_mine_ofte(hass: HomeAssistant, hass_storage) -> None:
    m = await _m(hass, gentag_uger=6)
    m.historik = [{"start": (D - datetime.timedelta(weeks=w)).isoformat(), "retter": [f"Ret {w}"]} for w in range(9, 0, -1)]
    navne = m._seneste_retter(D.isoformat())
    assert "Ret 1" in navne and "Ret 6" in navne and "Ret 8" not in navne
    await m.async_gem_regler({"gentag_uger": 2})
    assert "Ret 6" not in m._seneste_retter(D.isoformat())


def test_hoejst_to_fra_samme_koekken():
    for s in range(20):
        uge = retbank.vaelg(list(range(7)), D, {**STANDARD_REGLER, "koekkener": ["italiensk"]}, {}, [], lambda *a: False,
                            rng=random.Random(s), rettype=_rettype_uge)
        k = [r["koekken"] for r in uge]
        assert len(uge) == 7 and all(k.count(x) <= 2 for x in set(k)), k


# 8. tilbuddene først
def test_tilbud_paa_hovedvaren_styrer_ugen():
    tilbud = {"k": {"navn": "REMA 1000 Kyllingebrystfilet", "pris": 30, "str": "450 g"},
              "h": {"navn": "Hakket oksekød 8-12%", "pris": 30, "str": "500 g"},
              "l": {"navn": "Fersk norsk laksefilet", "pris": 60, "str": "600 g"}}
    tb = retbank.Tilbud(tilbud)
    med = 0
    for s in range(10):
        uge = retbank.vaelg(list(range(7)), D, STANDARD_REGLER, tilbud, [], lambda *a: False, rng=random.Random(s),
                            rettype=_rettype_uge)
        hoved = [r for r in uge if str(r["hovedvare"]).startswith("T:")]
        med += len(hoved)
        assert len(hoved) >= 3, [r["navn"] for r in uge]
    assert med >= 30
    assert tb.find("kyllingebryst") == "k"


def test_tilbud_skal_goere_retten_billig():
    """Et dyrt tilbud (laks) vinder ikke bare, fordi det er på tilbud: prisen pr. portion med tilbuddet tæller, og laks,
    rejer og okse kommer højst én gang om ugen, medmindre retten er billig."""
    tilbud = {"k": {"navn": "REMA 1000 Kyllingebrystfilet", "pris": 30, "str": "450 g"},
              "l": {"navn": "Fersk norsk laksefilet", "pris": 140, "str": "600 g"}}
    normal = {"kyllingebryst": 0.12, "laksefilet": 0.28, "hakket oksekød": 0.10, "rejer": 0.30}

    def kr_pr(navn, enhed):
        return normal.get(navn, 0.02 if enhed in ("g", "ml") else 3.0)

    dyre = kyl = 0
    for s in range(10):
        uge = retbank.vaelg(list(range(7)), D, STANDARD_REGLER, tilbud, [], lambda *a: False, rng=random.Random(s),
                            rettype=_rettype_uge, kr_pr=kr_pr)
        p = [retbank.protein(r) for r in uge]
        dyre = max(dyre, sum(1 for x in p if x in ("laks", "rejer", "okse")))
        kyl += sum(1 for r in uge if r["hovedvare"] == "T:k")
    assert kyl >= 10  # det billige tilbud bruges
    assert dyre <= 2


async def test_ugens_behov_skaeres_ikke_ned(hass: HomeAssistant, hass_storage) -> None:
    """22 peberfrugter over ugen (mandag 4, tirsdag 12, fredag 4, lørdag 2) er et rigtigt behov - ikke "sat til 10"."""
    m = await _m(hass)
    m.personer = 2
    m.tilbud = {"p": {"navn": "Rød eller gul peber", "pris": 7, "str": "1 pcs"}}
    stk = {1: 2, 2: 6, 5: 2, 6: 1}  # pr. person
    m.plan = {"start": D.isoformat(), "tilbud": m.tilbud, "retter": [
        {"navn": f"Ret {i}", "ingredienser": [{"navn": "peberfrugt", "pr_person": stk[i], "enhed": "stk", "vare": "T:p",
                                               "pakke": 1, "basis": False}] if i in stk else []} for i in range(7)]}
    m._beregn(ny=True)
    v = next(v for v in m.plan["varer"] if v["key"] == "T:p")
    assert v["antal"] == 22 and v["pris"] == 22 * 7 and not v["for_mange"]
    # en absurd mængde (fx en forkert pakning) bliver stadig fanget
    m.plan["retter"][1]["ingredienser"][0]["pr_person"] = 400
    m._beregn(ny=True)
    v = next(v for v in m.plan["varer"] if v["key"] == "T:p")
    assert v["antal"] == 10 and v["for_mange"]
