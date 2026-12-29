"""Opsætning af en butik: gammelt REMA-login (fra den fjernede REMA-app-funktion) slettes."""

from unittest.mock import AsyncMock, MagicMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

import custom_components.madplan as mp
from custom_components.madplan.const import DOMAIN


class _Madplan:
    ny = False

    def __init__(self, hass, entry) -> None:
        self.entry = entry

    async def async_indlaes(self) -> None:
        return None

    def opdater(self) -> None:
        return None


async def test_gammelt_rema_login_slettes(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"butik": "rema1000"}, title="rema1000", options={
        "indkobsliste": "todo.test", "rema_email": "x@y.dk", "rema_kode": "hemmelig",
    })
    entry.add_to_hass(hass)
    with patch.object(mp, "Madplan", _Madplan), patch.object(mp, "async_track_time_change", MagicMock()), \
            patch.object(hass.config_entries, "async_forward_entry_setups", AsyncMock()):
        assert await mp.async_setup_entry(hass, entry)
    assert dict(entry.options) == {"indkobsliste": "todo.test"}  # kodeordet er væk, resten er der stadig
