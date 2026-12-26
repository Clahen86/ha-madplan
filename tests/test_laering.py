"""Planen uden AI lærer af AI'en: beholdte retter, varevalg pr. butik, og AI-planens tjek."""

import datetime
import random
from unittest.mock import AsyncMock

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

from custom_components.madplan import laering, retbank
from custom_components.madplan.const import DOMAIN, STANDARD_REGLER
from custom_components.madplan.planlaegger import Madplan, _rettype_uge as _rettype

D = datetime.date(2027, 1, 4)


def ai_ret(navn="Kyllingegryde med abrikos og hirse", **k):
    return {"navn": navn, "kort": "Mild gryde.", "tid_min": 35, "vegetar": False, "fisk": False, "kcal": 600,
            "trin": ["Brun kyllingen.", "Kog hirsen.", "Lad det simre."],
            "ingredienser": [
                {"navn": "kyllingebryst", "pr_person": 130, "enhed": "g", "vare": "R:k1", "basis": False},
                {"navn": "hirse", "pr_person": 70, "enhed": "g", "vare": "S:hirse", "basis": False},
                {"navn": "tørrede abrikoser", "pr_person": 20, "enhed": "g", "vare": "T:t1", "basis": False},
                {"navn": "fløde", "pr_person": 50, "enhed": "ml", "vare": "S:fløde", "basis": False},
                {"navn": "salt", "pr_person": 1, "enhed": "tsk", "vare": "S:salt", "basis": True}], **k}


def test_ai_ret_bliver_samlingsret_med_maerker():
    r = laering.som_samlingsret(ai_ret())
    assert r["id"].startswith("ai-") and r["laert"] and r["protein_type"] == "kylling"
    assert not r["vegetar"] and not r["laktosefri"] and not r["svin"] and r["glutenfri"]
    assert retbank.tilladt(r, STANDARD_REGLER, lambda *a: False)


def test_kun_beholdte_ai_retter():
    for k in ({"fjernet": True}, {"fra_samlingen": "x"}, {"min_ret": "Mormors gryde"}, {"rester_fra": 1}):
        assert laering.som_samlingsret(ai_ret(**k)) is None
    assert laering.som_samlingsret({**ai_ret(), "trin": ["Kog."]}) is None  # ikke hel


def test_ingen_dubletter_af_samlingen():
    kendt = retbank.alle()[0]["navn"]
    retter, nye = laering.laer_retter([], [ai_ret(), ai_ret(kendt), ai_ret()])
    assert nye == 1 and [r["navn"] for r in retter] == ["Kyllingegryde med abrikos og hirse"]


def test_byttet_vaek_to_gange_glemmes():
    d = laering.data({"retter": laering.laer_retter([], [ai_ret()])[0]})
    assert not laering.byttet_vaek(d, "Kyllingegryde med abrikos og hirse")
    assert d["retter"]
    assert laering.byttet_vaek(d, "kyllingegryde med abrikos og hirse")
    assert not d["retter"]


def test_varevalg_huskes_og_glemmes():
    katalog = {"k1": {"navn": "Kyllingebrystfilet", "str": "450 GR.", "priser": []}}
    tilbud = {"t1": {"navn": "Tørrede abrikoser", "pris": 15}}
    v = laering.laer_varer({}, [ai_ret(), ai_ret()], tilbud, katalog)
    assert v["kyllingebryst"] == {"R:k1": 2} and v["tørrede abrikoser"] == {"T:tørrede abrikoser": 2}
    assert "hirse" not in v  # S: er ikke et valg
    assert laering.glem(v, {"andet": {}}) == 1 and "kyllingebryst" not in v


def test_laert_tilbud_kun_blandt_tydelige():
    tilbud = {"a": {"navn": "Danske kartofler", "pris": 10, "str": "1 kg"},
              "b": {"navn": "Øko kartofler", "pris": 20, "str": "1 kg"},
              "c": {"navn": "Gram Slot Pommes frites eller kartofler", "pris": 5, "str": "1 kg"}}
    assert retbank.Tilbud(tilbud).find("kartofler") == "a"
    assert retbank.Tilbud(tilbud, {"kartofler": ["øko kartofler"]}).find("kartofler") == "b"
    assert retbank.Tilbud(tilbud, {"kartofler": ["gram slot pommes frites eller kartofler"]}).find("kartofler") == "a"


def test_laerte_retter_bruges_uden_ai():
    laert = laering.laer_retter([], [ai_ret()])[0]
    fundet = any(
        any(r["navn"] == laert[0]["navn"] for r in retbank.vaelg(list(range(7)), D, STANDARD_REGLER, {}, [],
                                                                 lambda *a: False, rng=random.Random(s),
                                                                 retter=retbank.alle() + tuple(laert)))
        for s in range(60))
    assert fundet


def test_rettyper_som_ai_tjekket():
    """Samme tjek som AI-planen (RETTYPER): aldrig mere end 2 pastaretter eller kyllingeretter."""
    for s in range(20):
        uge = retbank.vaelg(list(range(7)), D, {**STANDARD_REGLER, "koekkener": ["italiensk"]}, {}, [],
                            lambda *a: False, rng=random.Random(s), rettype=_rettype)
        typer = [_rettype(r) for r in uge]
        assert all(typer.count(t) <= 2 for t in set(typer) if t), [r["navn"] for r in uge]


async def test_ny_plan_laerer_af_den_gamle(hass: HomeAssistant, hass_storage) -> None:
    """Ny uge: de AI-retter, familien beholdt sidst, kommer i hjemmets samling - og varevalget huskes."""
    entry = MockConfigEntry(domain=DOMAIN, data={"butik": "rema1000"}, options={}, title="rema1000")
    entry.add_to_hass(hass)
    m = Madplan(hass, entry)
    await m.async_indlaes()
    m.katalog = {"k1": {"navn": "Kyllingebrystfilet", "str": "450 GR. / REMA 1000",
                        "priser": [{"pris": 37.95, "fra": "2026-01-01", "til": "2027-12-31", "kampagne": False}]}}
    m.plan = {"start": "2026-01-05", "retter": [ai_ret(), {**ai_ret("Byttet væk-gryde"), "fjernet": True}], "tilbud": {}}

    async def data(*a, **k):
        pass

    m._hent_data = data
    m._hent_madspild = AsyncMock()
    m.async_kostplan = AsyncMock()
    m.async_madpakker = AsyncMock()
    await m.async_ny_plan(handler="i_dag")
    laer = await m._laering()
    assert [r["navn"] for r in laer["retter"]] == ["Kyllingegryde med abrikos og hirse"]
    assert laer["varer"]["rema1000"]["kyllingebryst"] == {"R:k1": 1}
    gemt = hass_storage[f"{DOMAIN}.laering"]["data"]
    assert gemt["retter"][0]["navn"] == "Kyllingegryde med abrikos og hirse"
    # næste gang vælges AI'ens vare - når den selv er et tydeligt match
    assert m._laert_vare("kyllingebryst", D, (1000, "g"), True) == "k1"
    m.regler["allergier"] = ["kylling"]
    assert m._laert_vare("kyllingebryst", D, (1000, "g"), True) is None


def test_hoejst_500_mindst_brugte_ryger(monkeypatch):
    monkeypatch.setattr(laering, "MAKS_RETTER", 3)
    gemt, _ = laering.laer_retter([], [ai_ret("Ret A"), ai_ret("Ret B"), ai_ret("Ret C")], "2026-01-05")
    d = laering.data({"retter": gemt})
    assert laering.brugt(d, [{"fra_samlingen": laering._rid("Ret A")}], "2026-02-02") == 1  # A brugt 2 gange
    d["retter"], _ = laering.laer_retter(d["retter"], [ai_ret("Ret B")], "2026-03-02")  # B brugt 2, nyest
    d["retter"], nye = laering.laer_retter(d["retter"], [ai_ret("Ret D")], "2026-03-09")
    assert nye == 1 and sorted(r["navn"] for r in d["retter"]) == ["Ret A", "Ret B", "Ret D"]  # C: 1 gang, ældst
    assert laering.MAKS_RETTER == 3


def test_graensen_er_500():
    assert laering.MAKS_RETTER == 500
