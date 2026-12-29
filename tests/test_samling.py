"""Madplans egne retter (retbank.py): madplanen virker uden AI, og der er noget til alle."""

import datetime
import random
from unittest.mock import AsyncMock

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

from custom_components.madplan import allergener, retbank
from custom_components.madplan.const import DOMAIN, STANDARD_REGLER
from custom_components.madplan.planlaegger import Madplan, _indeholder

START = datetime.date(2027, 1, 3)  # en søndag (dag 1 i planen)


def regler(**k):
    return {**STANDARD_REGLER, **k}


def test_der_er_noget_til_alle():
    d = retbank.daekning()
    assert d["alle"] >= 380
    for k in ("vegetar_glutenfri", "vegetar_laktosefri", "glutenfri_laktosefri", "vegansk"):
        assert d[k] >= 30, (k, d[k])
    assert d["fisk"] >= 40 and d["uden_svin"] >= 250 and d["boern"] >= 250 and d["noeddefri"] >= 300


def test_hver_ret_er_hel():
    for r in retbank.alle():
        assert r["navn"] and r["trin"] and len(r["ingredienser"]) >= 3, r["id"]
        assert all(i["enhed"] in ("g", "ml", "stk", "tsk", "spsk") and i["pr_person"] > 0 for i in r["ingredienser"]), r["id"]
        assert r["niveau"] in ("hverdag", "hygge", "gourmet") and r["saeson"] in ("hele", "vinter", "sommer")
        assert "{" not in " ".join(r["trin"]) + r["navn"], r["id"]  # ingen glemte skabeloner
    assert len({r["id"] for r in retbank.alle()}) == len(retbank.alle())


def test_en_uge_er_varieret():
    ud = retbank.vaelg(list(range(7)), START, regler(), {}, [], _indeholder, random.Random(1))
    assert len(ud) == 7
    navne = [r["navn"] for r in ud]
    alle = {r["navn"]: r for r in retbank.alle()}
    assert len({retbank.familie(alle[n]) for n in navne}) == 7  # ikke to slags tacos
    typer = [alle[n]["protein_type"] for n in navne if alle[n]["protein_type"] != "vegetar"]
    assert all(typer.count(t) <= 2 for t in typer)
    assert all(i["vare"].startswith(("S:", "T:")) for r in ud for i in r["ingredienser"])


def test_tilbuddene_styrer():
    tilbud = {"t1": {"navn": "Laksefilet 4 stk", "pris": 45, "str": "500 g"}}
    ud = retbank.vaelg(list(range(7)), START, regler(), tilbud, [], _indeholder, random.Random(2))
    laks = [r for r in ud if r["hovedvare"] == "T:t1"]
    assert laks and any(i["vare"] == "T:t1" for i in laks[0]["ingredienser"])


def test_allergi_og_det_i_ikke_spiser():
    ud = retbank.vaelg(list(range(7)), START, regler(allergier=["fisk"], undgaa=["svampe"]), {}, [], _indeholder, random.Random(3))
    assert len(ud) == 7
    # (fisk som allergi er fisk - skaldyr som rejer er sin egen allergi, som i resten af Madplan)
    assert not any(allergener.rammer(i["navn"], "fisk") for r in ud for i in r["ingredienser"])
    assert not any("champignon" in i["navn"] or "svampe" in r["navn"].lower() for r in ud for i in r["ingredienser"])
    nod = retbank.vaelg(list(range(7)), START, regler(allergier=["nødder"]), {}, [], _indeholder, random.Random(4))
    assert not any(i["navn"] in ("peanuts", "peanutbutter", "pesto") for r in nod for i in r["ingredienser"])


def test_mindst_x_vegetar_og_fisk_og_boern():
    ud = retbank.vaelg(list(range(7)), START, regler(vegetar=3, fisk=2), {}, [], _indeholder, random.Random(5))
    assert sum(r["vegetar"] for r in ud) >= 3 and sum(r["fisk"] for r in ud) >= 2
    alle = {r["navn"]: r for r in retbank.alle()}
    assert all(alle[r["navn"]]["boern"] for r in ud)  # børnefamilie som standard


def test_seneste_uger_kommer_ikke_igen():
    første = retbank.vaelg(list(range(7)), START, regler(), {}, [], _indeholder, random.Random(6))
    anden = retbank.vaelg(list(range(7)), START, regler(), {}, [r["navn"] for r in første], _indeholder, random.Random(6))
    assert not {r["navn"] for r in første} & {r["navn"] for r in anden}


def test_egen_opskrift_bliver_en_ret():
    m = {"navn": "Mormors lasagne", "portioner": 4, "ingredienser": "500 g hakket oksekød\n2 dåser tomater\nsalt",
         "noter": "Med masser af ost"}
    r = retbank.min_ret_til_ai(m, lambda t: [x for x in t.splitlines() if x.strip()])
    assert r["navn"] == "Mormors lasagne"
    assert r["ingredienser"][0] == {"navn": "hakket oksekød", "pr_person": 125.0, "enhed": "g", "vare": "S:hakket oksekød",
                                    "pakke": 0, "basis": False}
    assert r["ingredienser"][-1]["basis"] is True


async def test_madplan_uden_ai(hass: HomeAssistant, hass_storage) -> None:
    """Ingen AI valgt: Ny madplan laver ugen af samlingen, med priser og indkøbsliste som ellers."""
    entry = MockConfigEntry(domain=DOMAIN, data={"butik": "rema1000"}, options={}, title="rema1000")
    entry.add_to_hass(hass)
    m = Madplan(hass, entry)
    await m.async_indlaes()
    assert not m.har_ai and m._ai_raekke() == []
    m.tilbud = {"t1": {"navn": "Hakket oksekød 8-12%", "pris": 35, "str": "500 g"}}

    async def data(*a, **k):
        m.tilbud = {"t1": {"navn": "Hakket oksekød 8-12%", "pris": 35, "foer": 50, "str": "500 g"}}

    m._hent_data = data
    m._hent_madspild = AsyncMock()
    m.async_kostplan = AsyncMock()
    m.async_madpakker = AsyncMock()
    await m.async_ny_plan(handler="i_dag")
    retter = [r for r in m.plan.get("retter", []) if not r.get("fjernet")]
    assert m.plan.get("status") == "Klar", m.plan.get("status")
    assert retter and m.plan["fra_samlingen"] is True
    assert all(r.get("trin") and r.get("ingredienser") for r in retter)
    assert any(str(i.get("vare", "")).startswith("T:") for r in retter for i in r["ingredienser"])  # tilbuddet blev brugt
    # sparet på tilbud: førpris 50, tilbud 35 - pr. pakke, der købes
    assert m.plan["sparet_tilbud"] >= 15
    assert m.sparet_maaned(datetime.date.fromisoformat(m.plan["start"])) == m.plan["sparet_tilbud"]
    assert m.historik[-1]["sparet_tilbud"] == m.plan["sparet_tilbud"]


async def test_listen_sendes_af_sig_selv(hass: HomeAssistant, hass_storage) -> None:
    """Valgt liste (fx Bring!) og "send automatisk": ugens manglende varer kommer på den, når planen er lavet."""
    entry = MockConfigEntry(domain=DOMAIN, data={"butik": "rema1000"}, title="rema1000",
                            options={"indkobsliste": "todo.bring_indkob", "auto_liste": True})
    entry.add_to_hass(hass)
    m = Madplan(hass, entry)
    await m.async_indlaes()
    m._hent_data = AsyncMock()
    m._hent_madspild = AsyncMock()
    m.async_kostplan = AsyncMock()
    m.async_madpakker = AsyncMock()
    m._paa_listen = AsyncMock()
    await m.async_ny_plan(handler="i_dag")
    # siger hvor den blev sendt hen (listen findes ikke i testen, så dens id står der)
    assert m.plan.get("status", "").startswith("✅ Sendt til todo.bring_indkob (")
    hass.states.async_set("todo.bring_indkob", "3", {"friendly_name": "Bring Indkøb"})
    hass.config_entries.async_update_entry(entry, options={**entry.options, "notify_service": ["notify.mobile_app_anna", "notify.mail"]})
    assert m._sendt_til() == "Bring Indkøb, anna og mail"
    assert m._paa_listen.await_count >= 1 and m._paa_listen.await_args.args[0] == "todo.bring_indkob"
