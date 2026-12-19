"""Madpakker (til/fra), tø op-påmindelsen og indkøbslisten i butikkens rækkefølge."""

import datetime
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol

from custom_components.madplan import REGLER_SKEMA
from custom_components.madplan.kategori import kategori, raekkefoelge
from custom_components.madplan.planlaegger import _parse_madpakker
from custom_components.madplan.sensor import MadplanDagSensor
from custom_components.madplan.todo import varer

from .common import lav_madplan

SILAS = {"navn": "Silas", "type": "barn"}
MOR = {"navn": "Mor", "type": "voksen"}
TILBUD = {"rug": {"navn": "Rugbrød", "str": "1000 g", "pris": 20}}


def svar(dage, personer=1, ing=None):
    return {
        "madpakker": [{"id": 1, "navn": "Rugbrød med leverpostej", "kort": "2 stk rugbrød, agurk",
                       "ingredienser": ing or [{"navn": "Rugbrød", "pr_person": 100, "enhed": "g", "vare": "T:rug"}]}],
        "dage": [{"dag": d, "person": p, "madpakke": 1} for d in dage for p in range(1, personer + 1)],
    }


def test_regler() -> None:
    mp = REGLER_SKEMA({"madpakker": {"til": True, "personer": [SILAS]}})["madpakker"]
    assert mp["dage"] == [0, 1, 2, 3, 4] and mp["stil"] == "blandet" and mp["besked"] is True
    assert REGLER_SKEMA({"toe_op": True})["toe_op"] is True
    with pytest.raises(vol.Invalid):
        REGLER_SKEMA({"madpakker": {"personer": [{"navn": "X", "type": "hund"}]}})


def test_parse() -> None:
    pak = _parse_madpakker(svar((2, 3), 2), [SILAS, MOR], {1: None, 2: None}, 7)
    assert not pak[0] and [p["navn"] for p in pak[1]] == ["Silas", "Mor"]
    assert pak[1][0]["madpakke"] is not pak[1][1]["madpakke"]  # hver sin portion
    mangler = svar((2,), 2)
    with pytest.raises(ValueError):
        _parse_madpakker(mangler, [SILAS, MOR], {1: None, 2: None}, 7)


async def test_madpakker_paa_listen_og_besked(hass) -> None:
    m, _ = await lav_madplan(hass)
    await m.async_gem_regler({"madpakker": {"til": True, "personer": [SILAS, MOR], "dage": [0, 1, 2, 3, 4, 5, 6]}})
    m.tilbud = TILBUD
    dage = m._madpakke_dage()
    assert len(dage) == 7
    pak = _parse_madpakker(svar([i + 1 for i in dage], 2), [SILAS, MOR], dage, 7)
    m._match_madpakker(pak, m.handledag(), m.regler["madpakker"])
    m._gem_madpakker(pak, m.regler["madpakker"])
    dag = MadplanDagSensor(m, 0).extra_state_attributes["madpakker"]
    assert dag[0]["navn"] == "Silas" and dag[0]["madpakke"]["_linjer"] == ["100 g Rugbrød"]
    rug = next(v for v in m.plan["varer"] if v["key"] == "T:rug")
    assert rug["madpakke"] and not rug["kostplan"] and rug["antal"] == 2  # 7 dage × 2 × 100 g = 1,4 kg
    assert any(v.summary.endswith("· Madpakke") for v in varer(m))
    sendt = []
    with patch.object(m, "_send_besked", AsyncMock(side_effect=lambda t, b: sendt.append((t, b)))), \
            patch.object(m, "dag_indeks", return_value=1):
        assert await m.async_madpakke_besked()
    assert "Silas: 2 stk rugbrød, agurk" in sendt[0][1]
    # slået fra: væk fra planen og listen
    await m.async_gem_regler({"madpakker": {**m.regler["madpakker"], "til": False}})
    with patch.object(m, "_hent_data", AsyncMock()):
        await m.async_madpakker()
    assert not m.madpakke_dag(0) and not any(v.get("madpakke") for v in m.plan["varer"])


async def test_noeddefri_afviser_noedder(hass) -> None:
    m, _ = await lav_madplan(hass)
    await m.async_gem_regler({"madpakker": {"til": True, "personer": [SILAS], "noeddefri": True}})
    pak = _parse_madpakker(svar([1], 1, [{"navn": "Nøddepålæg", "pr_person": 20, "enhed": "g", "vare": "S:Nutella"}]),
                           [SILAS], {0: None}, 7)
    with pytest.raises(ValueError):
        m._match_madpakker(pak, m.handledag(), m.regler["madpakker"])


async def test_toe_op(hass) -> None:
    m, _ = await lav_madplan(hass)
    await m.async_gem_regler({"beholdning": ["2 kg hakket oksekød", "1 pose ris"], "toe_op": True})
    m.plan["retter"][1].update(navn="Lasagne", ingredienser=[{"navn": "Hakket oksekød", "vare": "H:hakket oksekød", "pr_person": 125, "enhed": "g"},
                                                            {"navn": "Ris", "vare": "H:ris", "pr_person": 50, "enhed": "g"}])
    assert m.fra_fryseren(m.plan["retter"][1]) == ["hakket oksekød"]  # risen tør ikke op
    sendt = []
    with patch.object(m, "_send_besked", AsyncMock(side_effect=lambda t, b: sendt.append((t, b)))), \
            patch.object(m, "dag_indeks", return_value=1):
        assert await m.async_toe_op()
        assert "Hakket oksekød – til i morgen: Lasagne" in sendt[0][1]
        await m.async_gem_regler({"toe_op": False})
        assert not await m.async_toe_op()


def test_butikkens_raekkefoelge() -> None:
    navne = ["Frosne ærter", "Mælk", "Hakkede tomater", "Kyllingebryst", "Rugbrød", "Agurk", "Melon"]
    assert sorted(navne, key=raekkefoelge) == ["Agurk", "Melon", "Rugbrød", "Kyllingebryst", "Mælk", "Hakkede tomater", "Frosne ærter"]
    assert kategori("Is") == "frost" and kategori("Jasminris") == "kolonial"


async def test_vil_ikke_have_laver_kun_hans_om(hass) -> None:
    from custom_components.madplan.const import CONF_AI_ENTITY

    m, _ = await lav_madplan(hass)
    hass.config_entries.async_update_entry(m.entry, options={CONF_AI_ENTITY: "ai_task.test"})
    silas = {"navn": "Silas", "type": "barn", "stil": "wraps", "undgaa": ["leverpostej"]}
    lilly = {"navn": "Lilly", "type": "barn"}
    await m.async_gem_regler({"madpakker": {"til": True, "personer": [silas, lilly], "dage": [0, 1, 2, 3, 4, 5, 6]}})
    m.tilbud = TILBUD
    dage = m._madpakke_dage()
    lever = [{"navn": "Leverpostej", "pr_person": 30, "enhed": "g", "vare": "S:Leverpostej"}]
    foerste = {"madpakker": [{"id": 1, "navn": "Leverpostejmad", "kort": "rugbrød", "ingredienser": lever}],
               "dage": [{"dag": i + 1, "person": p, "madpakke": 1} for i in dage for p in (1, 2)]}
    ny = {"madpakker": [{"id": 9, "navn": "Wrap med kylling", "kort": "wrap",
                         "ingredienser": [{"navn": "Tortilla", "pr_person": 1, "enhed": "stk", "vare": "S:Tortilla"}]}],
          "dage": [{"dag": i + 1, "person": 1, "madpakke": 9} for i in dage]}
    kald = []

    async def ai(_ai, opgave, prompt):
        kald.append(opgave)
        if opgave == "Madpakker uge":
            assert "leverpostej" in prompt and "wraps og sandwich" in prompt
            return foerste
        assert "Silas" in prompt and "Lilly" not in prompt
        return ny

    with patch.object(m, "_ai_kald", side_effect=ai), patch.object(m, "_hent_data", AsyncMock()):
        await m.async_madpakker(igen=True)
    assert kald == ["Madpakker uge", "Madpakker ret"]
    dag = m.madpakke_dag(0)
    assert {p["navn"]: p["madpakke"]["navn"] for p in dag} == {"Silas": "Wrap med kylling", "Lilly": "Leverpostejmad"}
