"""1.25: Det har vi - varer i fryser og skab, som planen bruger og ikke sætter på indkøbslisten (#98)."""

import pytest

from homeassistant.core import HomeAssistant

from custom_components.madplan.planlaegger import beholdning_vare, vare_tekst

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
