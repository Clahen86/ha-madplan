"""1.25: Det har vi - varer i fryser og skab, som planen bruger og ikke sætter på indkøbslisten (#98)."""

import pytest

from homeassistant.core import HomeAssistant

from custom_components.madplan.planlaegger import beholdning_maengde, beholdning_vare, vare_tekst

from .common import lav_madplan


@pytest.mark.parametrize("linje,vare", [("10 kg hakket oksekød", "hakket oksekød"), ("Hakket oksekød, 10 kg", "hakket oksekød"),
                                        ("2 poser ærter", "ærter"), ("kyllingebryst", "kyllingebryst")])
def test_vare_uden_maengde(linje: str, vare: str) -> None:
    assert beholdning_vare(linje) == vare


async def test_bruges_og_kommer_ikke_paa_listen(hass: HomeAssistant) -> None:
    m, _ = await lav_madplan(hass)
    m._p["regler"] = {**m.regler, "beholdning": ["10 kg hakket oksekød"]}
    m.katalog, m.tilbud = {}, {}
    ret = m.plan["retter"][0]
    ret["ingredienser"] = [{"navn": "Hakket oksekød", "vare": "H:Hakket oksekød", "pr_person": 150, "enhed": "g"},
                           {"navn": "Tun", "vare": "H:tun", "pr_person": 50, "enhed": "g"}]  # ikke i beholdningen
    m._find_varer([ret], __import__("datetime").date.today())
    assert ret["ingredienser"][0]["vare"] == "H:hakket oksekød" and ret["ingredienser"][1]["vare"].startswith(("S:", "R:", "N:"))
    m._beregn(ny=True)
    [v] = [v for v in m.plan["varer"] if v["key"] == "H:hakket oksekød"]
    assert v["hjemme"] and v["pris"] == 0 and v["beholdning"]["g"] == 150 * m.personer
    assert "har I" in vare_tekst(v)
    assert "DET HAR I ALLEREDE" in m._familiens_regler() and "10 kg hakket oksekød" in m._familiens_regler()


@pytest.mark.parametrize("linje,m", [("10 kg hakket oksekød", (10000, "g")), ("Kyllingekød, 1 kg", (1000, "g")),
                                     ("500 g bacon", (500, "g")), ("2 poser ærter", None), ("kyllingebryst", None)])
def test_maengde(linje: str, m) -> None:
    assert beholdning_maengde(linje) == m


async def test_mere_end_vi_har_koebes(hass: HomeAssistant) -> None:
    """1 kg kyllingekød hjemme, ugen bruger mere: retten ud over det køber kylling - den kommer på listen."""
    m, _ = await lav_madplan(hass)
    m._p["regler"] = {**m.regler, "beholdning": ["1 kg kyllingekød"]}
    m.katalog, m.tilbud = {}, {}
    retter = m.plan["retter"][:3]
    for ret in retter:
        ret["ingredienser"] = [{"navn": "Kyllingekød", "vare": "H:kyllingekød", "pr_person": 400 / m.personer, "enhed": "g"}]
    m._beregn(ny=True)
    hjemme = [v for v in m.plan["varer"] if v["key"] == "H:kyllingekød"]
    koeb = [v for v in m.plan["varer"] if "kylling" in v["navn"].lower() and not v.get("hjemme")]
    # 1 kg fra jeres eget først, kun de manglende 200 g købes
    assert hjemme and hjemme[0]["beholdning"]["g"] == pytest.approx(1000)
    assert koeb, "det ud over 1 kg skal på indkøbslisten"
    assert all(len(r["_linjer"]) == 1 for r in retter)  # opskriften får ingen ekstra linje


async def test_kylling_er_ikke_oksekoed(hass: HomeAssistant) -> None:
    """"hakket kylling" blev talt som "10 kg hakket oksekød" (begge 'hakket'): kyllingen kom aldrig på listen."""
    m, _ = await lav_madplan(hass)
    m._p["regler"] = {**m.regler, "beholdning": ["10 kg hakket oksekød", "1 kg hakket kyllingekød"]}
    assert m._fra_beholdning("hakket kylling") == "hakket kyllingekød"
    assert m._fra_beholdning("Hakket kyllingekød") == "hakket kyllingekød"
    assert m._fra_beholdning("hakket oksekød") == "hakket oksekød"
    assert m._fra_beholdning("hakket svinekød") is None
    assert m._fra_beholdning("hakket tunge") is None


async def test_gammel_plan_med_kylling_som_oksekoed(hass: HomeAssistant) -> None:
    m, _ = await lav_madplan(hass)
    m._p["regler"] = {**m.regler, "beholdning": ["10 kg hakket oksekød", "1 kg hakket kyllingekød"]}
    m.katalog, m.tilbud = {}, {}
    ret = m.plan["retter"][0]
    ret["ingredienser"] = [{"navn": "Hakket kylling", "vare": "H:hakket oksekød", "pr_person": 300 / m.personer, "enhed": "g"}]
    m._beregn(ny=True)
    assert ret["ingredienser"][0]["vare"] == "H:hakket kyllingekød"
    assert not [v for v in m.plan["varer"] if v["key"] == "H:hakket oksekød"]


async def test_koebt_kylling_bruger_eget_foerst(hass: HomeAssistant) -> None:
    """En plan fra 1.28.3: kyllingen blev købt (R:), selv om I har 1 kg - nu bruges jeres eget først."""
    m, _ = await lav_madplan(hass)
    m._p["regler"] = {**m.regler, "beholdning": ["1 kg hakket kyllingekød"]}
    m.katalog, m.tilbud = {}, {}
    for ret in m.plan["retter"][:2]:
        ret["ingredienser"] = [{"navn": "Hakket kylling", "vare": "S:hakket kylling", "pr_person": 1200 / m.personer, "enhed": "g"},
                               {"navn": "Kylling", "vare": "S:kylling", "pr_person": 10, "enhed": "g"}]
    m._beregn(ny=True)
    [h] = [v for v in m.plan["varer"] if v["key"] == "H:hakket kyllingekød"]
    assert h["beholdning"]["g"] == pytest.approx(1000)
    assert [v for v in m.plan["varer"] if v["key"] == "S:hakket kylling"]  # de manglende 1,4 kg
    assert m.plan["retter"][0]["ingredienser"][1]["vare"] != "H:hakket kyllingekød"  # "kylling" alene: ikke den hakkede


async def test_andelaar_stk_mod_gram(hass: HomeAssistant) -> None:
    """8 andelår, pakker á 425 g (2 lår): 4 pakker, ikke 1 pr. ret."""
    m, _ = await lav_madplan(hass)
    m.katalog, m.tilbud = {}, {"x": {"navn": "Confiterede andelår", "str": "425 g", "pris": 49}}
    m.plan["tilbud"] = m.tilbud
    ret = m.plan["retter"][0]
    ret["personer"] = 8
    ret["ingredienser"] = [{"navn": "Confiterede andelår", "vare": "T:x", "pr_person": 1, "enhed": "stk", "pakke_ukendt": True}]
    m._beregn(ny=True)
    [v] = [v for v in m.plan["varer"] if v["key"] == "T:x"]
    assert v["antal"] == 4
