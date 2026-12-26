"""Kostplanens regler, AI-svar, dagsmål og indkøb."""

import json
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol

from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError

from custom_components.madplan import REGLER_SKEMA, app, async_setup
from custom_components.madplan.const import CONF_AI_ENTITY
from custom_components.madplan.planlaegger import _parse_json, _parse_kostplan
from custom_components.madplan.sensor import MadplanDagSensor
from custom_components.madplan.todo import varer

from .common import lav_madplan

ANNA = {"navn": "Anna", "kcal": 1900, "protein": 100}
BO = {"navn": "Bo", "kcal": 2200}
TILBUD = {"havre": {"navn": "Havregryn", "str": "500 g", "pris": 12}}


def svar(dage=(1,), personer=1):
    return {
        "maaltider": [{
            "id": 1, "navn": "Havregrød", "kort": "Kog med vand.", "kcal": "350", "protein": 15,
            "ingredienser": [{"navn": "Havregryn", "pr_person": "100", "enhed": "g", "vare": "T:havre"}],
        }],
        "dage": [{"dag": d, "person": p, "maaltider": [1, 1, 1]} for d in dage for p in range(1, personer + 1)],
    }


def test_kostplan_regler() -> None:
    assert REGLER_SKEMA({"kostplan": [ANNA, BO]})["kostplan"] == [ANNA, BO]
    assert REGLER_SKEMA({"kostplan": [{"navn": " Bo ", "kcal": 1000, "protein": 0}]}).get("kostplan") == [
        {"navn": "Bo", "kcal": 1000, "protein": 0}
    ]
    assert REGLER_SKEMA({"kostplan": []})["kostplan"] == []


@pytest.mark.parametrize("ugyldig", [
    [ANNA] * 5, ANNA, [{**ANNA, "navn": "a" * 31}], [{**ANNA, "navn": " "}],
    [{**ANNA, "kcal": 999}], [{**ANNA, "kcal": 4001}], [{**ANNA, "kcal": 1800.5}],
    [{**ANNA, "protein": -1}], [{**ANNA, "protein": 301}], [{**ANNA, "protein": False}],
])
def test_ugyldige_kostplan_regler(ugyldig) -> None:
    with pytest.raises(vol.Invalid):
        REGLER_SKEMA({"kostplan": ugyldig})


def test_parse_kostplan() -> None:
    raa = svar((2, 3), 2)
    raa["dage"].reverse()
    data = _parse_json(f"Her er planen:\n```json\n{json.dumps(raa)}\n```")
    kost = _parse_kostplan(data, [ANNA, BO], {2: {}, 3: {}}, 3)
    assert not kost[0]
    assert [p["navn"] for p in kost[1]] == ["Anna", "Bo"]
    assert kost[2][1]["maaltider"][0]["kcal"] == 350
    assert kost[2][1]["maaltider"][0]["ingredienser"][0]["pr_person"] == 100
    assert kost[1][0]["maaltider"][0] is not kost[1][0]["maaltider"][1]
    data["dage"].pop()  # en manglende person-dag står tom, resten bruges (#363)
    kost = _parse_kostplan(data, [ANNA, BO], {2: {}, 3: {}}, 3)
    assert sum(not p["maaltider"] for dag in kost if dag for p in dag) == 1
    data["dage"] = []
    with pytest.raises(ValueError):
        _parse_kostplan(data, [ANNA, BO], {2: {}, 3: {}}, 3)


async def test_kostplan_dag_og_indkoeb(hass) -> None:
    m, _ = await lav_madplan(hass)
    await m.async_gem_regler({"kostplan": [ANNA, BO]})
    m.personer = 4
    m.plan["retter"][0].update(kcal=600, protein=35, ingredienser=[
        {"navn": "Havregryn", "vare": "T:havre", "pr_person": 50, "pakke": 500, "enhed": "g"},
    ])
    m.plan["retter"][1].update(fjernet=True)
    m.tilbud = TILBUD
    kost = _parse_kostplan(svar((1, 2), 2), [ANNA, BO], {1: {}, 2: {}}, 7)
    m._match_kostplan(kost, m.handledag())
    m._gem_kostplan(kost, [ANNA, BO])

    dag = MadplanDagSensor(m, 0).extra_state_attributes["kostplan"]
    assert dag[0]["total"] == {"kcal": 1650, "protein": 80}
    assert dag[0]["maaltider"][0]["_linjer"] == ["100 g Havregryn"]
    fri = MadplanDagSensor(m, 1).extra_state_attributes["kostplan"]
    assert fri[0]["total"] == {"kcal": 1050, "protein": 45}
    assert not fri[0]["aftensmad"]
    assert m.plan["retter"][0]["_linjer"] == ["200 g Havregryn"]
    assert m.plan["retter"][0]["_pris"] == 5
    assert len(m.plan["varer"]) == 1
    assert m.plan["varer"][0]["antal"] == 3  # (4 × 50 + 2 dage × 2 personer × 3 × 100) / 500
    assert m.plan["varer"][0]["pris"] == 36
    assert m.plan["aftensmad_total"] == 12
    assert varer(m)[0].summary.endswith("· Kostplan")

    m.plan["retter"][0].update(kcal=700)
    assert m.kostplan_dag(0, m.plan["retter"][0])[0]["total"]["kcal"] == 1750
    await m.async_gem_regler({"kostplan": []})
    with patch.object(m, "_hent_data", AsyncMock()):
        await m.async_kostplan()
    assert not m.kostplan_dag(0, m.plan["retter"][0])
    assert m.plan["varer"][0]["antal"] == 1
    assert not m.plan["varer"][0]["kostplan"]


async def test_kostplan_fejl_ved_ny_uge_og_et_kald_ved_genforsoeg(hass) -> None:
    m, _ = await lav_madplan(hass)
    hass.config_entries.async_update_entry(m.entry, options={CONF_AI_ENTITY: "ai_task.test"})
    await m.async_gem_regler({"kostplan": [ANNA, BO], "fri_dage": [6], "kilde": "ai", "ai_tjek": False})  # kun AI, uden tjek
    start = m.handledag()
    kald = []

    async def ai(call):
        kald.append(call.data["task_name"])
        assert "Anna" in call.data["instructions"] and "Bo" in call.data["instructions"]
        if len(kald) == 1:
            assert m.plan["status"] == "Klar" and m.plan["retter"][0]["navn"] == "Risret"
            raise HomeAssistantError("AI ude af drift")
        return {"data": svar(range(1, 8), 2)}

    hass.services.async_register("ai_task", "generate_data", ai, supports_response=SupportsResponse.ONLY)
    retter = [{"navn": "Risret", "kcal": 600, "protein": 35, "ingredienser": []} for _ in range(6)]
    with patch.object(m, "handledag", return_value=start), patch.object(m, "_plan_uge", return_value=(start, start)), \
            patch.object(m, "_hent_data", AsyncMock()), patch.object(m, "_hent_madspild", AsyncMock()), \
            patch.object(m, "_spoerg", AsyncMock(return_value={"retter": retter})), \
            patch.object(m, "_tjek_opskrifter", AsyncMock(return_value=retter)):
        await m.async_ny_plan()
    assert kald == ["Kostplan uge"]
    assert m.plan["status"] == "Klar" and m.plan["kostplan_status"] == "AI'en svarede ikke – prøv igen om lidt."
    assert len(m.plan["retter"]) == 7

    with patch.object(m, "_hent_data", AsyncMock()):
        await m.async_kostplan(igen=True)
        await m.async_kostplan()
    assert kald == ["Kostplan uge"] * 2
    assert m.plan["kostplan_status"] == ""
    assert m.kostplan_dag(6, m.plan["retter"][6])[0]["total"]["kcal"] == 1050


async def test_kostplan_via_gem_regler_og_link(hass) -> None:
    m, eid = await lav_madplan(hass, profil="familie")
    voksen = {"rolle": "voksen", "profil": m.profil}
    barn = {"rolle": "boern", "profil": m.profil}
    data = {"entity_id": eid, "kostplan": [ANNA]}
    dag = hass.states.get(eid).attributes["dag_entiteter"][0]
    hass.states.async_set(dag, "Ret 1", {"kostplan": [ANNA]})
    assert app.oejebliksbillede(hass, barn)["states"][dag]["attributes"]["kostplan"] == [ANNA]
    for service, payload in (("gem_regler", data), ("lav_kostplan", {"entity_id": eid})):
        kald = {"domain": "madplan", "service": service, "data": payload}
        assert app.tilladt(hass, voksen, kald) is m
        assert app.tilladt(hass, barn, kald) is None

    with patch("custom_components.madplan.hjaelp.async_setup_hjaelp", AsyncMock()), \
            patch("custom_components.madplan.add_extra_js_url"), \
            patch("custom_components.madplan.panel_custom.async_register_panel", AsyncMock()), \
            patch.object(app, "async_setup", AsyncMock()), \
            patch.object(m, "async_kostplan", AsyncMock()) as kost:
        assert await async_setup(hass, {})
        for aendring in (data, data, {"entity_id": eid, "budget": 500}):
            await hass.services.async_call("madplan", "gem_regler", aendring, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        kost.assert_awaited_once_with()


def test_kostplan_springer_daarlig_ingrediens_over() -> None:
    """#329: en ingrediens uden navn eller med "100 g" som tekst vælter ikke hele ugens kostplan."""
    data = svar((1,), 1)
    data["maaltider"][0]["ingredienser"] += [
        {"pr_person": 50, "enhed": "g"}, "salt", {"navn": "Mælk", "pr_person": "2,5 dl", "enhed": "dl"},
        {"navn": "Rosiner", "pr_person": "30 g", "enhed": "G"},
    ]
    ing = _parse_kostplan(data, [ANNA], {1: {}}, 1)[0][0]["maaltider"][0]["ingredienser"]
    assert [(i["navn"], i["pr_person"], i["enhed"]) for i in ing] == [("Havregryn", 100, "g"), ("Rosiner", 30, "g")]
    data["maaltider"][0]["ingredienser"] = [{"navn": "", "pr_person": 1, "enhed": "g"}]
    with pytest.raises(ValueError):
        _parse_kostplan(data, [ANNA], {1: {}}, 1)


def test_kostplan_en_fejl_vaelter_ikke_ugen() -> None:
    """#363: et dårligt måltid, et ukendt id eller "Mandag" som dag giver en tom plads - ikke en fejl for hele ugen."""
    data = svar((1, 2, 3), 1)
    data["maaltider"].append({"id": 2, "navn": "Toast", "kort": "Rist.", "kcal": None, "protein": 5,
                              "ingredienser": [{"navn": "Brød", "pr_person": 50, "enhed": "g"}]})
    data["dage"][0]["maaltider"] = [1, 2, 1]  # peger på det dårlige måltid
    data["dage"][1]["dag"] = "Mandag"
    data["dage"].append({"dag": 3, "person": 1, "maaltider": [1, 1, 1]})  # dobbelt
    data["dage"].append("rod")
    kost = _parse_kostplan(data, [ANNA], {1: {}, 2: {}, 3: {}}, 3)
    assert [len(dag[0]["maaltider"]) for dag in kost] == [0, 0, 3]
    data["maaltider"][0]["kort"] = None  # uden beskrivelse er måltidet stadig brugbart
    assert _parse_kostplan(data, [ANNA], {1: {}, 2: {}, 3: {}}, 3)[2][0]["maaltider"][0]["kort"] == ""


def test_ai_tjenestens_fejl_rapporteres_ikke(hass) -> None:
    """#362: en fejl fra AI-tjenesten selv (i _ai_kald) er ikke en fejl i Madplan; et dårligt svar (ValueError) er."""
    import logging
    import sys

    from custom_components.madplan.hjaelp import Hjaelp

    h = Hjaelp(hass)
    sendt = []
    h._linje = lambda kind, data: sendt.append(data["text"])

    def _ai_kald(exc):
        raise exc

    for exc in (HomeAssistantError("503 overloaded"), ValueError("tomt svar")):
        try:
            _ai_kald(exc)
        except Exception:  # noqa: BLE001
            rec = logging.LogRecord("custom_components.madplan", logging.WARNING, __file__, 1, "x", None, sys.exc_info())
        h.fejl(rec)
    assert [t.split(" at ")[0] for t in sendt] == ["ValueError"]
