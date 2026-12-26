"""Madplan uden AI: kun tydelige tilbud, ugens mængder samlet, ikke laks tre gange, og sparet på tilbud."""

import datetime
import random
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

from custom_components.madplan import retbank
from custom_components.madplan.const import DOMAIN, STANDARD_REGLER
from custom_components.madplan.retbank import passer

# Fra en rigtig uge hos REMA 1000: et ord et sted i tilbuddet er ikke et match.
FORKERTE = [
    ("citron", "K-Salat bearnaisesauce eller Jensens citronsauce"),
    ("salat", "K-Salat bearnaisesauce eller Jensens citronsauce"),
    ("kartofler", "Gram Slot Pommes frites eller kartofler"),
    ("skinketern", "Ibérico skinke eller mix med chorizo og salchichón"),
    ("hakket grise- og kalvekød", "REMA 1000 Teres major eller kalvekæber"),
    ("bouillon", "Munkebo Laks, muslinger eller sild i dåse eller bouillabaisse suppe"),
    ("hvidløgsdressing", "REMA 1000 Vannameirejer eller hvidløgsmarinerede butterflyrejer"),
    ("olie", "REMA 1000 fyldte peberfrugter, oliven og ost i olie, Ambrosi burrata eller CasAmore haydari"),
    ("oliven", "REMA 1000 fyldte peberfrugter, oliven og ost i olie, Ambrosi burrata eller CasAmore haydari"),
    ("peberfrugt", "REMA 1000 fyldte peberfrugter, oliven og ost i olie, Ambrosi burrata eller CasAmore haydari"),
    ("burgerdressing", "REMA 1000 Burgerboller, hotdog- eller pølsebrød"),
    ("hakket oksekød", "Oksemørbrad"),
    ("laksefilet", "Munkebo Laks, muslinger eller sild i dåse"),
    ("laksefilet", "Bornholms Hummersuppe, lakse- eller hummerpaté"),
    ("laksefilet", "Hyttels Norsk laks i skiver"),
    ("kartofler", "Søde kartofler"),
    ("rejer", "REMA 1000 Torpedo-, tempurarejer eller mini springrolls"),
    ("sursød sauce", "Knorr Sauce"),
    ("chorizo", "Ibérico skinke eller mix med chorizo og salchichón"),
    ("salat", "REMA 1000 Tun-, hønse- eller skinkesalat"),
]
RIGTIGE = [
    ("laksefilet", "REMA 1000 Fersk norsk laksefilet"),
    ("laks", "REMA 1000 Fersk norsk laksefilet"),
    ("burgerboller", "REMA 1000 Burgerboller, hotdog- eller pølsebrød"),
    ("bacon i tern", "Steff Houlberg Pølser eller bacon i skiver"),
    ("remoulade", "Beauvais ketchup, Hellman's mayo, Graasten remoulade, ketchup eller sennep"),
    ("hakket oksekød", "Hakket oksekød 8-12%"),
    ("kyllingebryst", "Kyllingebrystfilet"),
    ("kartofler", "Danske kartofler"),
    ("peberfrugt", "Peberfrugter"),
    ("rødløg", "Løg eller rødløg"),
    ("peberfrugt", "Rød eller gul peber"),
    ("tomater", "Cherry blommetomater"),
    ("rejer", "REMA 1000 Vannameirejer"),
]


@pytest.mark.parametrize(("ingrediens", "tilbud"), FORKERTE)
def test_kun_tydelige_tilbud(ingrediens, tilbud):
    assert not passer(ingrediens, tilbud)


@pytest.mark.parametrize(("ingrediens", "tilbud"), RIGTIGE)
def test_rigtige_tilbud_bruges(ingrediens, tilbud):
    assert passer(ingrediens, tilbud)


def test_forkerte_tilbud_bliver_til_almindelige_varer():
    tb = retbank.Tilbud({f"t{i}": {"navn": n, "pris": 20, "str": "1 stk"} for i, (_, n) in enumerate(FORKERTE)})
    assert all(tb.find(i) is None for i, _ in FORKERTE)
    ret = next(r for r in retbank.alle() if any(i["navn"] == "kartofler" for i in r["ingredienser"]))
    assert next(i for i in retbank.til_ai(ret, tb)["ingredienser"] if i["navn"] == "kartofler")["vare"] == "S:kartofler"


def test_samme_protein_under_alle_navne():
    navne = {r["navn"]: r for r in retbank.alle()}
    laks = [r for r in retbank.alle() if "laks" in r["navn"].lower()]
    assert laks and all(retbank.protein(r) == "laks" for r in laks)
    assert all(retbank.protein(r) == "gris" for r in retbank.alle() if "flæsk" in r["navn"].lower() and not r["vegetar"])
    assert navne and retbank.protein({"navn": "Burger med laks", "vegetar": False}) == "laks"


def test_aldrig_laks_tre_gange():
    """Med laks på tilbud (giver point til alle laks-retter) kommer laks højst to gange - også når reglerne er stramme."""
    tb = {"l": {"navn": "REMA 1000 Fersk norsk laksefilet", "pris": 79, "str": "600 g"}}
    for seed in range(15):
        for r_ in ({}, {"maks_tid": 15}):
            regler = {**STANDARD_REGLER, **r_}
            uge = retbank.vaelg(list(range(7)), datetime.date(2027, 1, 4), regler, tb, set(), lambda *a: False, rng=random.Random(seed))
            p = [retbank.protein(r) for r in uge]
            assert p.count("laks") <= 2, [r["navn"] for r in uge]
            assert sum(1 for x in p if x in retbank.FISK_ARTER) <= 3


def test_billigst_pr_kilo():
    tb = retbank.Tilbud({"fersk": {"navn": "REMA 1000 Fersk norsk laksefilet", "pris": 79, "str": "600 g"},
                         "lille": {"navn": "Laksefilet", "pris": 45, "str": "140 g"}})
    assert tb.find("laksefilet") == "fersk"


def test_byt_ret_taeller_ugens_andre():
    """Byt ret (fx en rest skal bruges): ugens to laks-retter tæller med, så den nye ikke bliver laks nr. 3."""
    laks = [retbank.til_ai(r) for r in retbank.alle() if retbank.protein(r) == "laks"][:2]
    tb = {"l": {"navn": "REMA 1000 Fersk norsk laksefilet", "pris": 50, "str": "600 g"}}
    for seed in range(20):
        ny = retbank.vaelg([4], datetime.date(2027, 1, 4), STANDARD_REGLER, tb, [r["navn"] for r in laks],
                           lambda *a: False, rng=random.Random(seed), uge=laks)
        assert ny and retbank.protein(ny[0]) != "laks", ny[0]["navn"]


def test_byt_ret_bruger_resten():
    ny = retbank.vaelg([2], datetime.date(2027, 1, 4), STANDARD_REGLER, {}, [], lambda *a: False,
                       rng=random.Random(1), brug="REMA 1000 Kyllingebrystfilet")
    assert any(passer(i["navn"], "REMA 1000 Kyllingebrystfilet") for i in ny[0]["ingredienser"]), ny[0]["navn"]


async def _plan(hass, tilbud, katalog=None):
    entry = MockConfigEntry(domain=DOMAIN, data={"butik": "rema1000"}, options={}, title="rema1000")
    entry.add_to_hass(hass)
    from custom_components.madplan.planlaegger import Madplan

    m = Madplan(hass, entry)
    await m.async_indlaes()

    async def data(*a, **k):
        m.tilbud = dict(tilbud)
        if katalog is not None:
            m.katalog = dict(katalog)

    m._hent_data = data
    m._hent_madspild = AsyncMock()
    m.async_kostplan = AsyncMock()
    m.async_madpakker = AsyncMock()
    await m.async_ny_plan(handler="i_dag")
    return m


async def test_ingen_forkerte_tilbud_paa_listen(hass: HomeAssistant, hass_storage) -> None:
    """Ugen fra REMA: de forkerte tilbud kommer ikke på listen, og intet står 10 gange."""
    tilbud = {f"t{i}": {"navn": n, "pris": 10, "str": "6 stk"} for i, (_, n) in enumerate(FORKERTE)}
    tilbud["cherry"] = {"navn": "Cherry blommetomater", "pris": 10, "str": "250 g"}
    m = await _plan(hass, tilbud)
    assert m.plan.get("status") == "Klar", m.plan.get("status")
    brugt = [(i["navn"], tilbud[i["vare"][2:]]["navn"]) for r in m.plan["retter"] if not r.get("fjernet")
             for i in r["ingredienser"] if str(i.get("vare", "")).startswith("T:")]
    assert all(passer(*b) for b in brugt), brugt
    assert all(v["antal"] <= 6 for v in m.plan["varer"]), [(v["navn"], v["antal"]) for v in m.plan["varer"] if v["antal"] > 6]


async def test_sparet_ud_fra_normalpris(hass: HomeAssistant, hass_storage) -> None:
    """REMA's tilbud har sjældent en førpris: så er det katalogets almindelige pris, der tæller."""
    d = datetime.date.today()
    periode = {"fra": (d - datetime.timedelta(days=30)).isoformat(), "til": (d + datetime.timedelta(days=30)).isoformat()}
    katalog = {"100": {"navn": "Hakket oksekød 8-12%", "str": "500 g", "afdeling": "Kød",
                       "priser": [{"pris": 50.0, "kampagne": False, **periode}]}}
    m = await _plan(hass, {"t1": {"navn": "Hakket oksekød 8-12%", "pris": 35, "str": "500 g"}}, katalog)
    assert any(i.get("vare") == "T:t1" for r in m.plan["retter"] if not r.get("fjernet") for i in r["ingredienser"])
    assert m.plan["sparet_tilbud"] >= 15
