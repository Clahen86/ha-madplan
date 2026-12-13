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
    assert hjemme and hjemme[0]["beholdning"]["g"] == pytest.approx(800)
    assert koeb, "det ud over 1 kg skal på indkøbslisten"
