"""Sensorer: ugens total og én sensor pr. dag."""

from __future__ import annotations

import datetime
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import BUTIKKER, DAGE, DOMAIN
from .entity import MadplanEntity
from .planlaegger import Madplan


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    madplan = entry.runtime_data
    async_add_entities([MadplanSensor(madplan)] + [MadplanDagSensor(madplan, i) for i in range(7)])


def _kort_dato(iso: str | None) -> str:
    try:
        d = datetime.date.fromisoformat(iso or "")
    except ValueError:
        return ""
    return f"{d.day}/{d.month}"


def _tal(v: Any) -> int | None:
    try:
        return round(float(v)) if v is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


class MadplanSensor(MadplanEntity, SensorEntity):
    """Hvad der mangler at blive købt (kr), med ugens overblik som attributter."""

    _attr_name = None
    _attr_icon = "mdi:silverware-fork-knife"
    _attr_native_unit_of_measurement = "kr"
    # Regler med egne opskrifter kan blive store - de skal ikke i historikken.
    _unrecorded_attributes = frozenset({"regler", "en_ret", "mine_retter", "profiler"})

    def __init__(self, madplan) -> None:
        super().__init__(madplan, "total")

    @property
    def native_value(self) -> int:
        p = self.madplan.plan
        return p.get("total", p.get("total_alle", 0)) or 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        p = self.madplan.plan
        retter = p.get("retter") or []
        n = p.get("personer") or self.madplan.personer
        total = self.native_value
        aftensmad = p.get("aftensmad_total", total)
        aktive = sum(1 for r in retter if not r.get("fjernet"))
        try:
            start = datetime.date.fromisoformat(p["start"])
            slut = start + datetime.timedelta(days=6)
            periode = f"{start.day}/{start.month} – {slut.day}/{slut.month}"
        except (KeyError, ValueError):
            periode = ""
        reg = er.async_get(self.hass)
        eid = self.madplan.entry.entry_id

        def find(platform: str, noegle: str) -> str | None:
            return reg.async_get_entity_id(platform, DOMAIN, f"{eid}_{noegle}")

        def find_plan(m) -> str | None:
            return reg.async_get_entity_id("sensor", DOMAIN, f"{m.entry.entry_id}_total")

        info = self.madplan.butik_info
        return {
            "sparet_tilbud": p.get("sparet_tilbud") or 0,  # sparet på tilbud denne uge (førpris minus tilbudspris)
            "sparet_maaned": self.madplan.sparet_maaned(),
            "fra_samlingen": bool(p.get("fra_samlingen")),  # lavet af Madplans egne retter
            "har_ai": self.madplan.har_ai,
            # Hvordan retterne vælges (uden / blandet / ai), om familien har valgt det, og AI'ens tjek af planen
            "kilde": self.madplan.kilde,
            "kilde_valgt": bool(self.madplan.regler.get("kilde")) or bool(self.madplan.regler.get("kilde_senere")),
            "plan_kilde": p.get("kilde"),
            "ai_tjek_til": self.madplan.ai_tjek_til,
            "ai_tjek": p.get("ai_tjek"),
            "butik": self.madplan.butik_navn,
            "butik_logo": info.get("logo"),
            "butik_farve": info.get("farve"),
            "anslaaede_priser": not self.madplan.er_rema and not self.madplan.salling_aktiv,
            "salling_butik": self.madplan.entry.options.get("salling_butik_navn") if self.madplan.salling_aktiv else None,
            "kan_madspild": self.madplan.salling_aktiv,
            "madspild_butik": self.madplan.madspild_butik.get("navn") if self.madplan.salling_aktiv else None,
            "madspild_anden_butik": bool(p.get("madspild_butik")),
            "madspild_fundet": p.get("madspild_fundet"),
            # Kopier: HA sammenligner med den forrige tilstand, og den må ikke dele objekt med planen.
            "madspild": {v["key"]: dict(v["madspild"]) for v in p.get("varer", []) if v.get("madspild")},
            "madspild_udsolgt": [v["key"] for v in p.get("varer", []) if v.get("madspild_udsolgt")],
            "madspild_rest": [v["key"] for v in p.get("varer", []) if v.get("madspild_rest")],
            # Varer brugt flere dage, og hvad der er tilovers af pakken (kortet viser det ved varen).
            "brug": {
                v["key"]: {"dage": [DAGE[i][:3] for i in v.get("dage") or []],
                           "rest": f"{v['rest']['maengde']:g} {v['rest']['enhed']}".strip() if v.get("rest") else None}
                for v in p.get("varer", [])
                if not v.get("basis") and (len(v.get("dage") or []) > 1 or v.get("rest"))
            },
            "dag_entiteter": [find("sensor", f"dag_{i + 1}") for i in range(7)],
            "personer_entitet": find("number", "personer"),
            "varer_entitet": find("todo", "varer"),
            "ekstra_entitet": find("todo", "ekstra"),
            "behov": self.madplan.behov,
            "regler": self.madplan.regler,
            "kostplan_status": "Laver kostplan …" if self.madplan.kostplan_optaget else p.get("kostplan_status"),
            "kostplan_optaget": self.madplan.kostplan_optaget,
            "madpakker_status": "Laver madpakker …" if self.madplan.madpakker_optaget else p.get("madpakker_status"),
            "madpakker_optaget": self.madplan.madpakker_optaget,
            # Profiler: kortet viser kun den profil, den indloggede bruger hører til ("" = hovedprofilen).
            "profil": self.madplan.profil,
            "butik_noegle": self.madplan.butik,
            "profil_navn": self.madplan.profil_navn,
            "profiler": [{"id": "hoved", "navn": self.madplan.profiler["hoved"], "brugere": []}]
            + [{"id": k, "navn": v.get("navn") or k, "brugere": list(v.get("brugere") or [])}
               for k, v in self.madplan.profiler["profiler"].items()],
            "ekstra_butikker": self.madplan.ekstra_butikker,
            "auto_plan": self.madplan.auto_plan,
            # Kun overblikket - selve opskriften hentes med madplan.hent_min_ret, når den åbnes.
            "mine_retter": [
                {
                    "id": m["id"], "navn": m["navn"], "aktiv": m.get("aktiv", True), "dage": m.get("dage", 1),
                    "link": m.get("link", ""), "har_opskrift": bool(m.get("ingredienser") or m.get("fremgangsmaade")),
                }
                for m in self.madplan.mine_retter
            ],
            # Alle tilføjede butikker og om de laver plan automatisk - vises samlet under Regler.
            "auto_planer": [
                [find_plan(m), m.butik_navn, m.auto_plan]
                for m in (
                    e.runtime_data
                    for e in self.hass.config_entries.async_entries(DOMAIN)
                    if isinstance(getattr(e, "runtime_data", None), Madplan) and e.runtime_data.profil == self.madplan.profil
                )
            ],
            "kaeder": [[k, v[0]] for k, v in BUTIKKER.items() if k != self.madplan.butik],
            # En kopi: rettes en ret (fx antal personer), skal HA kunne se forskel og sende den nye tilstand ud.
            "en_ret": [{**{k: v for k, v in r.items() if k != "_ing"}, "kan_personer": bool(r.get("_ing"))}
                       for r in self.madplan.en_ret],
            "en_ret_status": self.madplan.en_ret_status,
            # Hvilke knapper "Én ret" kan vise.
            "har_indkobsliste": bool(self.madplan.entry.options.get("indkobsliste")),
            "har_mail": bool(self.madplan._notify_tjenester()),
            "har_rema": bool(self.madplan.entry.options.get("rema_email") and self.madplan.entry.options.get("rema_kode")),
            # Afkrydset i to-do-listerne er enten "i kurven" eller "har hjemme"; kortet skal kende forskel.
            "kurv": [v["key"] for v in p.get("varer", []) if v.get("kurv")]
            + [e["uid"] for e in p.get("ekstra", []) if e.get("kurv")],
            # Det, planen selv regner med, I har hjemme - og det af det, I bør tjekke (fx et krydderi til én ret).
            "auto_hjemme": [v["key"] for v in p.get("varer", []) if v.get("auto_hjemme") and v.get("hjemme")],
            "tjek": [v["key"] for v in p.get("varer", []) if v.get("tjek")],
            "advarsler": self.madplan.advarsler(),
            "ekstra_total": p.get("ekstra_total", 0),
            "ekstra_ca": p.get("ekstra_ca", 0),
            "ekstra_uden_pris": p.get("ekstra_uden_pris", 0),
            # Egne varer: hvilke det er, hvilke der kommer hver uge, og hvilken vare en fundet pris er for.
            "egne": [e["uid"] for e in p.get("ekstra", []) if e.get("egen")],
            "hver_uge": [e["uid"] for e in p.get("ekstra", []) if e.get("egen") and e.get("hver_uge")],
            "egne_fundet": {e["uid"]: e["vare"] for e in p.get("ekstra", []) if e.get("egen") and e.get("vare")},
            "status": p.get("status", "Ingen plan endnu"),
            "uge": p.get("uge"),
            "periode": periode,
            "personer": n,
            "total_alle": p.get("total_alle", 0),
            "pris_praecis": total - p.get("total_ca", 0),
            "pris_ca": p.get("total_ca", 0),
            "total_alle_ca": p.get("total_alle_ca", 0),
            "sparet": p.get("sparet", 0),
            "antal_mangler": p.get("antal_mangler", 0),
            "pr_kuvert": round(aftensmad / (aktive * n), 1) if n and aktive else 0,
            "antal_retter": aktive,
            "retter": [r.get("navn", "") for r in retter],
            "lavet": p.get("lavet"),
            "ai_reserve": p.get("ai_reserve"),  # en anden AI lavede planen, fordi den valgte ikke svarede
            "handl_senest": p.get("handl_senest"),
            "handledag": p.get("handledag"),
            # Standardvalget for næste plan: i morgen om lørdagen (søndagens tilbud), ellers i dag.
            "handler_standard": "i_morgen" if self.madplan.handledag() > dt_util.now().date() else "i_dag",
        }


class MadplanDagSensor(MadplanEntity, SensorEntity):
    """Dagens ret med opskrift som attributter. Dag 1 er søndag."""

    _attr_icon = "mdi:food"

    def __init__(self, madplan, i: int) -> None:
        super().__init__(madplan, f"dag_{i + 1}")
        self._i = i
        self._attr_name = DAGE[i]

    def _ret(self) -> dict:
        retter = self.madplan.plan.get("retter") or []
        return retter[self._i] if self._i < len(retter) else {}

    @property
    def native_value(self) -> str:
        return self._ret().get("navn", "–")[:250]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        r = self._ret()
        n = r.get("personer") or self.madplan.plan.get("personer") or self.madplan.personer
        mit = self.madplan.min_ret(r) if r else None
        return {
            "dag": DAGE[self._i],
            "personer": n,
            "gaester": bool(r.get("personer")),
            "dobbelt": bool(r.get("dobbelt")),
            "rester_fra": DAGE[r["rester_fra"]] if isinstance(r.get("rester_fra"), int) else None,
            "fjernet": bool(r.get("fjernet")),
            "forbi": bool(r.get("forbi")),
            "dato": r.get("_dato"),
            "dato_kort": _kort_dato(r.get("_dato")),
            "kort": r.get("kort", ""),
            "tid": r.get("tid_min"),
            "pris": r.get("_pris"),
            "pr_person": round((r.get("_pris") or 0) / n, 1) if n else None,
            "sundhed": r.get("sundhed", ""),
            # AI'ens skøn pr. voksen portion.
            "kcal": _tal(r.get("kcal")),
            "protein": _tal(r.get("protein")),
            "kostplan": self.madplan.kostplan_dag(self._i, r),
            "madpakker": self.madplan.madpakke_dag(self._i),
            "billede": r.get("_billede"),
            "ingredienser": r.get("_linjer", []),
            "trin": r.get("trin", []),
            # Det i retten, der aldrig har stået på indkøbslisten - så man ser det, før man står og laver mad.
            "ikke_paa_listen": self.madplan.ikke_paa_listen(r) if r and not r.get("fjernet") else [],
            # Den udførlige opskrift, når man har bedt om den (eller om den er ved at blive lavet).
            "udfoerlig": r.get("udfoerlig"),
            "udfoerlig_status": r.get("udfoerlig_status"),
            # Familiens egen ret: navnet i "Mine retter", link og noter.
            "min_ret": mit["navn"] if mit else None,
            "link": mit.get("link") if mit else None,
            "noter": mit.get("noter") if mit else None,
            # Hvem laver mad: person.x eller et navn - og navnet, kortet viser.
            "kok": r.get("kok"),
            "kok_navn": self.madplan.kok_navn(r.get("kok")),
        }
