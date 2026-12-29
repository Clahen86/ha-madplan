"""Selve madplanen: AI vælger retter, priser og mængder regnes ud her."""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import math
import random
import re
import time
import uuid
from collections.abc import Callable
from copy import deepcopy
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.components.todo import TodoListEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import kategori, allergener, kilder, laering, madpakke_samling, naering, rema_app, retbank, soeg
from .const import (
    BUTIKKER,
    CONF_AI_ENTITY,
    CONF_BUTIK,
    CONF_AUTO_LISTE,
    CONF_INDKOBSLISTE,
    CONF_NOTIFY,
    CONF_PROFIL,
    CONF_REMA_EMAIL,
    CONF_REMA_KODE,
    CONF_SALLING_BUTIK,
    CONF_SALLING_NOEGLE,
    DAGE,
    DOMAIN,
    EVENT_KOK,
    HISTORIK_UGER,
    IKKE_MAD,
    KATALOG_MAX_ALDER,
    MAKS_MINE_RETTER,
    NY_MIN_RET,
    SALLING,
    SIGNAL_OPDATERET,
    STANDARD_PERSONER,
    STANDARD_REGLER,
    UNDGAA_UGER,
)

_LOGGER = logging.getLogger(__name__)
MAKS_PAKKER = 10
# Færre tilbud end dette til næste uge betyder, at den nye avis ikke er ude endnu.
MIN_TILBUD = 20
MAKS_EKSTRA_BUTIKKER = 2
# En anden butik bruges kun til mindst så mange forskellige varer - ellers købes de i hovedbutikken.
MIN_PR_BUTIK = 3
# Madens niveau: styrer pris, tilbehør og antal trin.
NIVEAU_TEKST = {
    "hverdag": "",
    "hygge": "NIVEAU: Hygge – retterne må gerne være lidt festligere med godt tilbehør (fx hjemmelavet dressing, "
    "ovnbagte grøntsager, god sauce), og en dyrere råvare er fin 1-2 gange om ugen. ",
    "gourmet": "NIVEAU: Gourmet – retterne skal være spændende og restaurantagtige med flere komponenter, gode råvarer "
    "(fx mørbrad, and, god fisk) og et godt tilbehør. Prisen er mindre vigtig end smagen. ",
}
# Ord, der afgør rettens hovedprotein eller -type (til tjek for gentagelser).
# rettype: (ord, undtagelser) - "=ord" skal stå alene (fx "=sej" må ikke ramme "sejt").
RETTYPER = {
    "kylling": (["kylling"], []),
    "oksekød": (["okse", "bøf", "ungkvæg", "kalv"], []),
    "svinekød": (
        ["gris", "svin", "flæsk", "bacon", "pølse", "medister", "skinke", "frikadelle", "kotelet"],
        ["kalkunbacon", "kyllingeskinke", "kalkunskinke", "kyllingepølse", "kalkunpølse", "vegetarpølse",
         "vegetarfrikadelle", "grissini"],
    ),
    "fisk": (allergener.FISK, allergener.FISK_UNDTAG),
    "pasta": (
        ["pasta", "spaghetti", "penne", "lasagne", "fusilli", "tagliatelle", "makaroni"],
        ["tomatpasta", "karrypasta", "currypasta", "chilipasta", "sesampasta", "misopasta", "hvidløgspasta",
         "ingefærpasta"],
    ),
}
# Fyldord, der ikke siger noget om retten ("Lasagne med salat" må ikke passe på "Kylling med ris").
_FYLDORD = {"med", "og", "til", "fra", "den", "det", "der", "som", "på", "hjemmelavet", "hjemmelavede", "lækker",
            "nem", "hurtig", "god", "gode", "dag", "aften", "fredag", "lørdag", "søndag", "mandag", "tirsdag",
            "onsdag", "torsdag", "ret", "retter", "mad"}
# Højst så mange retter byttes automatisk, når de bryder en allergi (ét AI-kald hver).
MAKS_ALLERGI_BYT = 3
# Madspild: højst så mange varer med i AI'ens liste (de mest nedsatte), og kun i planens første dage.
MAKS_MADSPILD = 40
MADSPILD_DAGE = 2
# En vare byttes til en anden butik, når den er mindst så meget billigere pr. kg/stk.
MIN_BESPARELSE = 0.10
# Varer, hvis kilopris sammenlignes på tværs af butikkerne i prompten.
SAMMENLIGN = (
    "hakket oksekød", "hakket grisekød", "hakket kylling", "kyllingebryst", "kyllingelår", "hel kylling", "laks",
    "torsk", "bacon", "pølser", "medister", "kartofler", "løg", "gulerødder", "broccoli", "peberfrugt", "tomater",
    "agurk", "æg", "piskefløde", "revet ost", "mozzarella", "pasta", "ris",
)


class ForLangtSvar(HomeAssistantError):
    """AI'ens svar ramte loftet for længde (MAX_TOKENS)."""


class AISvarerIkke(HomeAssistantError):
    """AI'en svarede ikke (travl, kvoten brugt op) - et kendt problem, ikke en fejl i Madplan."""


class Madplan:
    """Holder planen, varelisten og historikken for én config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._madspild_dage = ""
        self.ai_brugt: str | None = None
        self.hass = hass
        self.entry = entry
        self.butik = entry.data[CONF_BUTIK]
        self.butik_navn, self.dealer = BUTIKKER[self.butik]
        self.butik_info: dict[str, Any] = {"navn": self.butik_navn, "logo": None, "farve": None}
        # Fælles for alle butikker: ét REMA-katalog og ét AI-kald ad gangen.
        faelles = hass.data.setdefault(
            DOMAIN,
            {
                "katalog_laas": asyncio.Lock(),
                "ai_laas": asyncio.Lock(),
                "profiler": {},
                "profil_store": Store(hass, 1, f"{DOMAIN}.profiler"),
                "profil_reg": None,
            },
        )
        self._faelles = faelles
        # Regler og Mine retter hører til profilen; alle butikker i samme profil deler dem.
        self.profil: str = entry.data.get(CONF_PROFIL, "")
        endelse = f"_{self.profil}" if self.profil else ""
        self._p = faelles["profiler"].setdefault(
            self.profil,
            {
                "regler_store": Store(hass, 1, f"{DOMAIN}.regler{endelse}"),
                "regler": None,
                "mine_store": Store(hass, 1, f"{DOMAIN}.mine_retter{endelse}"),
                "mine": None,
                # Det, Madplan har lært af AI'en i dette hjem (retter og varevalg) - til planen uden AI
                "laer_store": Store(hass, 1, f"{DOMAIN}.laering{endelse}"),
                "laer": None,
            },
        )
        self._katalog_laas = faelles["katalog_laas"]
        self._ai_laas = faelles["ai_laas"]
        self._store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._katalog_store = Store(hass, 1, f"{DOMAIN}.katalog")
        self.plan: dict[str, Any] = {}
        self.historik: list[dict] = []
        self.personer = STANDARD_PERSONER
        self.katalog: dict[str, dict] = {}
        self.tilbud: dict[str, dict] = {}
        self._navne: list[str] = []
        # Salling Group (valgfrit): kædens eget katalog og priser i den valgte butik.
        self.salling: dict[str, dict] = {}
        self._salling_priser: dict[str, float | None] = {}
        self._salling_fejl = False
        self._salling_store = Store(hass, 1, f"{DOMAIN}.salling_{self.butik}") if self.butik in SALLING else None
        self._kostplan_laas = asyncio.Lock()
        self.kostplan_optaget = False
        self.madpakker_optaget = False
        self._en_laas = asyncio.Lock()
        self._laas = asyncio.Lock()

    # ------------------------------------------------------------------ opsætning

    @property
    def signal(self) -> str:
        return SIGNAL_OPDATERET.format(self.entry.entry_id)

    @property
    def optaget(self) -> bool:
        return self._laas.locked()

    async def async_indlaes(self) -> None:
        data = await self._store.async_load()
        self.ny = data is None
        data = data or {}
        self.plan = data.get("plan", {})
        self.historik = data.get("historik", [])
        await self._laering()
        # Basisvarer, familien har flyttet til indkøb: dem regnes der ikke med, at de har, næste gang.
        self.mangler_ofte: set[str] = set(data.get("mangler_ofte", []))
        # En ny butik arver antal personer fra de andre butikker.
        andre = [e.runtime_data.personer for e in self.hass.config_entries.async_loaded_entries(DOMAIN)
                 if e.runtime_data.profil == self.profil]
        self.personer = data.get("personer", max(andre, default=STANDARD_PERSONER))
        self.butik_info = data.get("butik_info") or self.butik_info
        self.behov = data.get("behov", [])
        self.en_ret: list[dict] = data.get("en_ret", [])
        # Andre kæder, familien også handler i (fx REMA + Netto, der ligger tæt). Kun tilbud derfra.
        self.ekstra_butikker: list[str] = [b for b in data.get("ekstra_butikker", []) if b in BUTIKKER]
        # Automatisk plan lørdag/søndag. Slået fra = "sovende" butik, der kun laver plan, når man trykker.
        self.auto_plan: bool = data.get("auto_plan", True)
        self.en_ret_status = ""
        if self._faelles["profil_reg"] is None:
            self._faelles["profil_reg"] = await self._faelles["profil_store"].async_load() or {"hoved": "Hjem", "profiler": {}}
        if self._p["regler"] is None:
            gemt = await self._p["regler_store"].async_load() or {}
            self._p["regler"] = {**STANDARD_REGLER, **gemt}
        if self._p["mine"] is None:
            self._p["mine"] = await self._p["mine_store"].async_load() or []
            r = self._p["regler"]
            # Fra 1.3: yndlingsretter (kun navne), fra 1.4.0: "mine_retter" i reglerne - nu eget lager.
            gamle = [{"navn": f} for f in r.pop("favoritter", None) or []] + list(r.pop("mine_retter", None) or [])
            for g in gamle:
                await self.async_gem_min_ret(g)
            if gamle:
                await self._p["regler_store"].async_save(r)
        self._ret_id_navne()
        for e in self.plan.get("ekstra") or []:
            if e.get("egen"):
                e["behov"] = EGNE  # hed "Egne varer" i 1.24.0
            if e.get("kurv") and not e.get("koebt_tid"):
                e["koebt_tid"] = time.time()  # købt før 1.24.1: de 2 timer regnes herfra
        self._ryd_koebte()  # købt for mere end 2 timer siden, mens HA var nede
        if self.plan.get("retter") and self.plan.get("start") and self.plan.get("rettet", 0) < 9:
            self.entry.async_create_background_task(self.hass, self._reparer_listen(), "madplan_reparer_listen")
        if any(e.get("kurv") and not e.get("skjult") for e in self.plan.get("ekstra") or []):
            self.entry.async_on_unload(async_call_later(self.hass, KOEBT_VAEK + 5, self._ryd_koebte_job))
        # En plan, der var i gang, da HA genstartede, er ikke i gang længere.
        if str(self.plan.get("status", "")).endswith("…"):
            self.plan["status"] = "Klar" if self.plan.get("retter") else "Ingen plan endnu"

    async def _reparer_listen(self) -> None:
        """1.24.2, én gang for en plan lavet før: ingredienser, der faldt stille af indkøbslisten, kommer på (kun til
        kommende dage), "eller"-tilbud siger, hvilken der skal tages, og en udførlig opskrift til en kommende dag, der
        bygger på en forkert vare, laves igen næste gang. Uden AI."""
        try:
            async with self._laas:
                start = datetime.date.fromisoformat(self.plan["start"])
                await self._hent_data(start, start + datetime.timedelta(days=6))
                foer = {v["key"] for v in self.plan.get("varer", [])}
                self._beregn()
                idag = (dt_util.now().date() - start).days
                for v in self.plan.get("varer", []):
                    if v["key"] not in foer and v.get("dage") and max(v["dage"]) <= idag:
                        v["skjult"] = True  # kun til en dag, der er gået: ikke købt nu
                kilde = self.plan.get("tilbud") or {}
                for i, ret in enumerate(self.plan.get("retter") or []):
                    forkert = any(ing.get("rettet") or _FLERE_VARIANTER.search(str((kilde.get(str(ing.get("vare"))[2:]) or {}).get("navn", "")))
                                  for ing in ret.get("ingredienser") or [] if isinstance(ing, dict))
                    if i > idag and forkert or i == idag and self.ikke_paa_listen(ret):
                        ret.pop("udfoerlig", None)  # laves igen, når man beder om den - nu med det rigtige
                self.plan["rettet"] = 9  # 6: 1.28.2, beholdningens mængde; 7: 1.28.3, kylling er ikke oksekød; 8: 1.28.4, eget først; 9: 1.28.5, stk mod gram
                self._totaler()
                await self._gem()
            self.opdater()
        except Exception:  # noqa: BLE001 - planen er som før
            _LOGGER.warning("Kunne ikke rette indkøbslisten", exc_info=True)

    def ikke_paa_listen(self, ret: dict) -> list[str]:
        """Ingredienser (ikke basisvarer), der ikke er på indkøbslisten og ikke er købt - fx en vare, der faldt af
        listen i en plan lavet før 1.24.2."""
        varer = {v["key"]: v for v in self.plan.get("varer") or []}
        ud = []
        for ing in ret.get("ingredienser") or []:
            if not isinstance(ing, dict) or _basis(ing) or not ing.get("vare"):
                continue
            v = varer.get(str(ing["vare"]))
            if v is None or (v.get("skjult") and not v.get("kurv") and not v.get("hjemme")):
                ud.append(str(ing.get("navn") or ""))
        return [n for n in dict.fromkeys(ud) if n]

    def _linjer_til_ai(self, ret: dict) -> list[str]:
        """Ingredienslinjerne - og hvordan en vare er købt, når det ikke er det samme ("tomater" = en dåse)."""
        linjer = list(ret.get("_linjer") or [])
        kilder_ = {"T": self.plan.get("tilbud") or self.tilbud, "R": self.katalog, "N": self.salling}
        koebt = []
        for ing in ret.get("ingredienser") or []:
            v = str(ing.get("vare") or "") if isinstance(ing, dict) else ""
            vare = (kilder_.get(v[:1]) or {}).get(v[2:]) if v[1:2] == ":" else None
            if vare and not soeg.ligner(str(ing.get("navn", "")), str(vare.get("navn", ""))) or vare and _FLERE_VARIANTER.search(str(vare.get("navn", ""))):
                koebt.append(f"{ing.get('navn')} = købt som {vare['navn']} ({vare.get('str', '')})")
        linjer += ["", "SÅDAN ER VARERNE KØBT (brug dem sådan, fx dåse frem for frisk):", *koebt] if koebt else []
        if mangler := self.ikke_paa_listen(ret):
            linjer += ["", "IKKE KØBT - lav retten uden (eller med noget af det andet): " + ", ".join(mangler)]
        return linjer

    def _ret_id_navne(self) -> None:
        """En plan lavet før 1.23.1: en ingrediens, der hedder et tilbuds-id, får tilbuddets navn - i listen og i den
        udførlige opskrift. Uden AI og uden ny plan."""
        tilbud = self.plan.get("tilbud") or {}
        for ret in self.plan.get("retter") or []:
            for ing in ret.get("ingredienser") or []:
                gammel = str(ing.get("navn") or "").strip() if isinstance(ing, dict) else ""
                if not gammel or not (t := tilbud.get(gammel)) or not t.get("navn"):
                    continue
                ny = str(t["navn"])
                ing["navn"], ing["vare"], ing["rettet"] = ny, f"T:{gammel}", True
                ret["_linjer"] = [str(x).replace(gammel, ny) for x in ret.get("_linjer") or []]
                if isinstance(u := ret.get("udfoerlig"), dict):
                    for k in ("trin", "tips"):
                        u[k] = [str(x).replace(gammel, ny) for x in u.get(k) or []]

    async def _laering(self) -> dict:
        if self._p.get("laer") is None:
            self._p["laer"] = laering.data(await self._p["laer_store"].async_load())
        return self._p["laer"]

    async def _gem_laering(self) -> None:
        if self._p.get("laer") is not None:
            await self._p["laer_store"].async_save(self._p["laer"])

    def _laer_af_plan(self, plan: dict, laer: dict) -> None:
        """Planen, der afsluttes: de AI-retter, familien beholdt, og AI'ens varevalg til dem, huskes."""
        retter = [r for r in plan.get("retter") or [] if not r.get("fjernet")]
        if not retter or not plan.get("start"):
            return
        laering.brugt(laer, retter, plan["start"])
        laer["retter"], nye = laering.laer_retter(laer["retter"], retter, plan["start"])
        butik = laer["varer"].setdefault(self.butik, {})
        laer["varer"][self.butik] = laering.laer_varer(butik, retter, plan.get("tilbud") or {}, self.katalog)
        if nye:
            _LOGGER.info("Madplan har lært %s nye retter af AI'en (%s i alt)", nye, len(laer["retter"]))

    def _laerte_retter(self) -> tuple[dict, ...]:
        """Samlingen + hjemmets lærte retter."""
        return retbank.alle() + tuple((self._p.get("laer") or {}).get("retter") or ())

    def _laerte_tilbud(self) -> dict[str, list[str]]:
        return laering.tilbud_navne(((self._p.get("laer") or {}).get("varer") or {}).get(self.butik) or {})

    def _vare_tilladt(self, navn: str) -> bool:
        """Rammer varen ikke en allergi eller noget, I ikke spiser?"""
        return not any((allergener.rammer(navn, g) if g else o.lower() in navn.lower())
                       for o, g in allergener.opdel([*(self.regler.get("allergier") or []), *(self.regler.get("undgaa") or [])]))

    async def _ai_tjek(self) -> None:
        """Ét AI-kald gennemgår den færdige plan og foreslår rettelser - kun ægte problemer: forkert vare til retten,
        allergi/undgå, mængder langt fra det normale (under 60 % eller over 200 %) og retter, der ikke hænger sammen.
        Madplan gennemfører en rettelse kun, når den består Madplans egne regler og holder sig inden for normale
        portioner; resten droppes. Familien ser én linje: "AI rettede N ting: …" eller "✓ Tjekket af AI"."""
        plan = self.plan
        start = datetime.date.fromisoformat(plan["start"])
        antal = {v["key"]: v for v in plan.get("varer") or []}
        linjer = []
        for i, ret in enumerate(plan.get("retter") or []):
            if ret.get("fjernet") or ret.get("rester_fra") is not None:
                continue
            dele = []
            for ing in ret.get("ingredienser") or []:
                if ing.get("basis"):
                    continue
                info = self._slaa_op(ing.get("vare"), start)
                v = antal.get(ing.get("vare")) or {}
                dele.append(f"{ing.get('navn')} {ing.get('pr_person')} {ing.get('enhed')}/pers → "
                            + (f"{info[0]} ({v.get('antal', 1)} × {info[1]})" if info and info[0] else "ingen vare"))
            linjer.append(f"Dag {i + 1}: {ret.get('navn')}: " + "; ".join(dele))
        instr = (
            f"Tjek denne madplan for {self.personer} personer. Allergier: {', '.join(self.regler.get('allergier') or []) or 'ingen'}. "
            f"Spiser ikke: {', '.join(self.regler.get('undgaa') or []) or 'intet'}.\n" + "\n".join(linjer) + "\n\n"
            "Meld KUN ægte problemer: 1) en vare, der er forkert til retten (fx pommes frites for kartofler), 2) en allergi "
            "eller noget, de ikke spiser, 3) en mængde, der er klart forkert - under 60 % eller over 200 % af det normale "
            "pr. person (normalt: kød/fisk 100-150 g, ris 60-80 g tør, pasta 75-100 g tør, kartofler 200-300 g som "
            "tilbehør; 4 falafel eller 130 g laks er normalt), 4) en ret, der ikke hænger sammen. Ingen småting, ingen "
            "pakkestørrelser, ingen smag og behag. Svar KUN med JSON: {\"rettelser\": [{\"dag\": int, \"slags\": "
            "\"vare\"|\"maengde\"|\"ret\", \"ingrediens\": str, \"soeg\": str (ved vare: bedre søgeord, fx 'kartofler'), "
            "\"pr_person\": number (ved maengde: ny mængde pr. person i samme enhed)}]} - tom liste, hvis planen er fin."
        )
        try:
            svar = await self._spoerg_ai("Madplan tjek", instr)
        except Exception as e:  # noqa: BLE001 - tjekket er en ekstra hjælp; planen står
            _LOGGER.warning("AI-tjek af planen fejlede: %s", e)
            plan["ai_tjek"] = {"fejl": "AI'en kunne ikke tjekke planen denne gang"}
            return
        rettet: list[str] = []
        forslag = (svar.get("rettelser") or svar.get("fund") or []) if isinstance(svar, dict) else []
        for f in forslag[:12]:
            if not isinstance(f, dict):
                continue
            try:
                dag = int(f.get("dag"))
            except (TypeError, ValueError):
                continue
            ret = plan["retter"][dag - 1] if 1 <= dag <= len(plan["retter"]) else None
            if not ret or ret.get("fjernet"):
                continue
            ingrediens, slags = str(f.get("ingrediens") or ""), f.get("slags")
            tekst = None
            if slags == "vare" and self._sikker_vare(ret, ingrediens, str(f.get("soeg") or ""), start):
                tekst = f"{ingrediens} til {ret.get('navn', '').lower()}"
            elif slags == "maengde":
                tekst = self._sikker_maengde(ret, ingrediens, f.get("pr_person"))
            elif slags == "ret" and (ny := await self.hass.async_add_executor_job(self._sikker_ret, dag - 1, start)):
                tekst = f"{ny} i stedet for {ret.get('navn', '').lower()}"
            if tekst:
                rettet.append(tekst)
        if rettet:
            self._beregn(ny=True)
        plan["ai_tjek"] = {"tjekket": True, "rettet": rettet[:3], "antal": len(rettet)}

    def _sikker_maengde(self, ret: dict, ingrediens: str, ny: Any) -> str | None:
        """En ny mængde kun, når den nuværende er klart skæv (under 60 % / over 200 % af det normale) og den nye ligger
        inden for de normale portioner for den slags vare."""
        ing = next((i for i in ret.get("ingredienser") or [] if str(i.get("navn") or "").lower() == ingrediens.lower()), None)
        if not ing or ing.get("enhed") != "g" or (graense := _normal_portion(ingrediens)) is None:
            return None
        try:
            nu, ny = float(ing.get("pr_person") or 0), float(ny)
        except (TypeError, ValueError):
            return None
        lav, hoej = graense
        if 0.6 * lav <= nu <= 2 * hoej or not lav <= ny <= hoej:
            return None  # normalt i forvejen, eller AI'ens tal er selv uden for det normale
        ing["pr_person"] = round(ny)
        return f"mængden af {ingrediens} ({round(ny)} g pr. person)"

    def _sikker_ret(self, i: int, start: datetime.date) -> str | None:
        """En ret byttes kun, når Madplans egen kontrol bekræfter, at den bryder en allergi eller noget, I ikke spiser."""
        ret = self.plan["retter"][i]
        if retbank.tilladt({"navn": ret.get("navn", ""), "ingredienser": [{"navn": str(x.get("navn") or "")}
                                                                          for x in ret.get("ingredienser") or []]},
                           self.regler, _indeholder):
            return None
        andre = [r for j, r in enumerate(self.plan["retter"]) if j != i and not r.get("fjernet")]
        nye = retbank.vaelg([i], start, self.regler, self.tilbud, [r.get("navn", "") for r in andre] + [ret.get("navn", "")],
                            _indeholder, kr_pr=self._kr_pr(start), retter=self._laerte_retter(), laert=self._laerte_tilbud(),
                            rettype=_rettype_uge, bonus=self._bonus(), uge=andre)
        if not nye:
            return None
        self._find_varer(nye, start)
        naering.saet(nye[0])
        self.plan["retter"][i] = nye[0]
        return nye[0]["navn"].lower()

    def _sikker_vare(self, ret: dict, ingrediens: str, soeg_ord: str, dato: datetime.date) -> str | None:
        """AI'en mener, varen er forkert: Madplan finder selv en ny med AI'ens søgeord - kun hvis den er et tydeligt match
        til ingrediensen (samme regler som ellers) og ikke rammer en allergi. Teksten til "rettet", ellers None."""
        ing = next((i for i in ret.get("ingredienser") or [] if str(i.get("navn") or "").lower() == ingrediens.lower()), None)
        if not ing or not soeg_ord or not self.katalog:
            return None
        vid = soeg.find_vare(self.katalog, soeg_ord, dato, None, True)
        v = self.katalog.get(vid) if vid else None
        if not v or f"R:{vid}" == ing.get("vare") or not self._vare_tilladt(v["navn"]):
            return None
        if soeg.find_vare({vid: v}, ingrediens, dato, None, True) != vid:
            return None  # ikke et tydeligt match til ingrediensen
        gammel = (self._slaa_op(ing.get("vare"), dato) or [ing.get("vare")])[0]
        ing["vare"] = f"R:{vid}"
        ing.pop("pakke", None)
        s_ = soeg.stoerrelse(v.get("str", ""))
        if s_ and s_[1] == ing.get("enhed"):
            ing["pakke"], ing["pakke_ukendt"] = s_[0], False
        else:
            ing["pakke_ukendt"] = True
        return f"{ingrediens}: {v['navn']} i stedet for {gammel}"

    def _laert_vare(self, navn: str, dato: datetime.date, behov: tuple[float, str] | None, kun_mad: bool) -> str | None:
        """AI'ens tidligere valg i REMA's katalog for ingrediensen - kun når varen findes og selv er et tydeligt match
        (samme regler som søgningen), og aldrig en vare, der rammer en allergi."""
        varer = ((self._p.get("laer") or {}).get("varer") or {}).get(self.butik) or {}
        if not varer or not self.katalog:
            return None
        laering.glem(varer, self.katalog)  # varer, butikken ikke har mere (gemmes ved næste plan)
        for vid in laering.bedste(varer, navn, "R:"):
            v = self.katalog.get(vid)
            if not v or not self._vare_tilladt(v["navn"]):
                continue  # allergi eller noget, I ikke spiser, går altid forud
            if soeg.find_vare({vid: v}, navn, dato, behov, kun_mad) == vid:
                return vid
        return None

    async def _gem(self) -> None:
        await self._store.async_save(
            {
                "plan": self.plan,
                "historik": self.historik,
                "personer": self.personer,
                "butik_info": self.butik_info,
                "behov": self.behov,
                "en_ret": self.en_ret,
                "ekstra_butikker": self.ekstra_butikker,
                "auto_plan": self.auto_plan,
                "mangler_ofte": sorted(self.mangler_ofte),
            }
        )

    @property
    def profiler(self) -> dict[str, Any]:
        """{"hoved": navn, "profiler": {id: {"navn", "brugere": [HA-bruger-id]}}} - fælles for hele Madplan."""
        return self._faelles["profil_reg"] or {"hoved": "Hjem", "profiler": {}}

    @property
    def profil_navn(self) -> str:
        if not self.profil:
            return self.profiler["hoved"]
        return (self.profiler["profiler"].get(self.profil) or {}).get("navn") or self.profil

    async def async_gem_profiler(self, reg: dict[str, Any]) -> None:
        self._faelles["profil_reg"] = reg
        await self._faelles["profil_store"].async_save(reg)

    @property
    def regler(self) -> dict[str, Any]:
        return self._p["regler"] or dict(STANDARD_REGLER)

    async def async_gem_regler(self, nye: dict[str, Any]) -> None:
        """Gemmer familiens regler (fælles for alle butikker). De bruges fra næste plan."""
        regler = {**self.regler, **{k: v for k, v in nye.items() if k in STANDARD_REGLER}}
        # Yndlingsretter (fx fra en gammel automatisering) lægges i "Mine retter".
        for f in nye.get("favoritter") or []:
            await self.async_gem_min_ret({"navn": f})
        self._p["regler"] = regler
        await self._p["regler_store"].async_save(regler)

    def advarsler(self) -> list[str]:
        """Hvor planen bryder familiens regler. Tjekkes i koden, så det ikke koster AI-kald."""
        r = self.regler
        retter = self.plan.get("retter") or []
        if not retter:
            return []
        ud: list[str] = []
        aktive = [(i, ret) for i, ret in enumerate(retter) if not ret.get("fjernet") and ret.get("rester_fra") is None]
        forbudt = [(o, g, "allergi") for o, g in allergener.opdel(r["allergier"])]
        forbudt += [(o, g, "undgå") for o, g in allergener.opdel(r["undgaa"])]
        for i, ret in aktive:
            ing = [str(x.get("navn", "")) for x in ret.get("ingredienser", [])]
            tekst = " ".join([ret.get("navn", "")] + ing).lower()
            for ord_, g, slags in forbudt:
                if g:
                    # Hver vare for sig, så "glutenfri pasta" er ok, men "pasta" ikke er.
                    hit = next((h for v in (ing or [ret.get("navn", "")]) if (h := allergener.rammer(v, g))), None)
                    if hit:
                        ud.append(f"{DAGE[i]}: indeholder {hit} ({ord_}, {slags})")
                elif _indeholder(tekst, ord_, slags == "allergi"):
                    ud.append(f"{DAGE[i]}: indeholder {ord_} ({slags})")
            if 1 <= i <= 5 and int(ret.get("tid_min") or 0) > r["max_tid"]:
                ud.append(f"{DAGE[i]}: tager {ret.get('tid_min')} min (højst {r['max_tid']} på hverdage)")
            elif i in (0, 6) and int(ret.get("tid_min") or 0) > r.get("max_tid_weekend", 60):
                ud.append(f"{DAGE[i]}: tager {ret.get('tid_min')} min (højst {r.get('max_tid_weekend', 60)} i weekenden)")
        # Samme hovedprotein eller rettype mere end 2 gange på en uge.
        typer: dict[str, int] = {}
        for _, ret in aktive:
            if t := _rettype(ret):
                typer[t] = typer.get(t, 0) + 1
        ud += [f"{t.capitalize()} går igen {n} gange i ugen" for t, n in typer.items() if n > 2]
        for felt, navn in (("vegetar", "vegetarretter"), ("fisk", "fiskeretter")):
            if not any(felt in ret for _, ret in aktive):
                continue  # planen er lavet, før retterne blev markeret
            antal = sum(1 for _, ret in aktive if ret.get(felt))
            if r[felt] and antal < r[felt] and len(aktive) >= r[felt]:
                ud.append(f"Kun {antal} {navn} (ønsket: {r[felt]})")
        for fast in r["faste_dage"]:
            i, ret_navn = int(fast.get("dag", -1)), str(fast.get("ret", "")).lower()
            ord_ = [_stamme(o) for o in re.findall(r"\w{3,}", ret_navn) if o not in _FYLDORD]
            if 0 <= i < len(retter) and ord_ and not retter[i].get("fjernet"):
                if not any(o in retter[i].get("navn", "").lower() for o in ord_):
                    ud.append(f"{DAGE[i]}: skulle være {fast['ret']}")
        # Makromål: kun en samlet advarsel - AI'ens tal er skøn.
        kcal, protein = r.get("kcal"), r.get("protein")
        def tal(v: Any) -> float | None:
            try:
                return float(v)
            except (TypeError, ValueError):
                return None

        skaev = [
            ret for _, ret in aktive
            if (kcal and (k := tal(ret.get("kcal"))) and abs(k - kcal) > kcal * 0.25)
            or (protein and (p := tal(ret.get("protein"))) is not None and p < protein * 0.8)
        ]
        if skaev:
            ud.append(f"{len(skaev)} {'ret ligger' if len(skaev) == 1 else 'retter ligger'} langt fra jeres kcal/protein-mål")
        for v in self.plan.get("varer", []):
            if v.get("for_mange"):
                ud.append(f"Tjek mængden af {v['navn']} – sat til {MAKS_PAKKER} pakker")
        andre: dict[str, list[str]] = {}
        for v in self.plan.get("varer", []):
            if v.get("butik") and not v.get("hjemme"):
                andre.setdefault(v["butik"], []).append(v["navn"])
        for butik, navne in andre.items():
            if len(navne) < self._min_varer:  # kan ske efter "Byt ret"
                ud.append(f"Kun {len(navne)} vare{'r' if len(navne) > 1 else ''} fra {butik} – er turen det værd?")
        if self.plan.get("salling_fejl"):
            ud.append("Salling-priser kunne ikke hentes for alle varer – nogle priser er ca.")
        # Budgettet holdes op mod det, der skal købes - det, I har hjemme, er allerede betalt.
        aftensmad = self.plan.get("aftensmad_total", self.plan.get("total", 0))
        if r["budget"] and aftensmad > r["budget"]:
            ud.append(f"Aftensmaden koster {aftensmad} kr at købe (budget {r['budget']} kr)")
        if self.plan.get("madspild_fejl"):
            ud.append("Madspild: Salling-nøglen har ikke adgang til Food Waste API – se Salling-guiden")
        return ud

    def opdater(self) -> None:
        async_dispatcher_send(self.hass, self.signal)

    def _status(self, tekst: str) -> None:
        self.plan["status"] = tekst
        self.opdater()

    # ------------------------------------------------------------------ handlinger

    async def async_ny_plan(self, vent_paa_tilbud: bool = False, handler: str | None = None) -> None:
        """Ny ugeplan. handler: "i_dag" eller "i_morgen" - tilbuddene skal gælde den dag.
        vent_paa_tilbud: den automatiske lørdagsplan venter til søndag morgen, hvis næste uges
        avis ikke er ude endnu (fx REMA og Lidl, der skifter søndag)."""
        if self.optaget:
            return
        foer = self.plan
        async with self._laas:
            try:
                self._status("Henter tilbud og laver madplan …")
                self.ai_brugt = None
                dag = self.handledag(handler)
                start, slut = self._plan_uge(dag)
                await self._hent_data(dag, slut, nye_tilbud=True)  # tilbuddene skal gælde på indkøbsdagen
                if vent_paa_tilbud and len(self.tilbud) < MIN_TILBUD:
                    _LOGGER.info("%s: kun %s tilbud til næste uge - venter til søndag", self.butik_navn, len(self.tilbud))
                    self._status("Næste uges tilbud er ikke ude endnu – planen laves søndag kl. 7")
                    return
                await self._hent_madspild(dag, start, fra=max(0, min(6, (dag - start).days)))
                undgaa = self._seneste_retter(start.isoformat())
                # Midt på ugen planlægges kun fra i dag; dagene før står som "forbi".
                # Planen begynder på indkøbsdagen; dagene før står som "før planen".
                fra = max(0, min(6, (dag - start).days))
                # Dage uden madlavning (fx spiser ude onsdag) planlægges ikke - det sparer også AI'en.
                fri = {int(d) for d in self.regler.get("fri_dage") or []}
                dage = [i for i in range(fra, 7) if i not in fri]
                if not dage:
                    raise HomeAssistantError("Alle dage er slået fra - vælg mindst én dag")
                antal = len(dage)
                # 1.24: "Egne varer" afløser de faste behov - ugeplanen spørger ikke AI'en om dem mere.
                behov: list[str] = []

                def byg(dd: list[int], med_behov: bool, ogsaa_undgaa: list[str]) -> str:
                    n = len(dd)
                    datoer = ", ".join(f"{DAGE[i]} {(start + datetime.timedelta(days=i)).isoformat()}" for i in dd)
                    alle_undgaa = [*undgaa, *ogsaa_undgaa]
                    return (
                        self._regler()
                        + self._mine_retter_tekst(undgaa)
                        + f"Lav {n} aftensmåltider for {datoer}.\n"
                        + (f"Undgå disse retter: {', '.join(alle_undgaa)}.\n" if alle_undgaa else "")
                        + (f"\nEKSTRA VARER: {self._behov_regler(behov)}\n" if behov and med_behov else "")
                        + f'Svar KUN med JSON: {{"retter": [{n} x '
                        + self._ret_skema()
                        + "]"
                        + (", " + self._behov_skema() if behov and med_behov else "")
                        + "} med retterne i samme rækkefølge som dagene.\n\n"
                    )

                svar = None
                if self.kilde == "uden":
                    self._status("Laver madplanen af Madplans egne retter …")
                    svar = {"retter": await self.hass.async_add_executor_job(self._samlingens_retter, dage, start, undgaa)}
                elif self.kilde == "blandet":
                    try:
                        svar = await self._blandet(dage, start, undgaa, byg)
                    except (AISvarerIkke, ForLangtSvar, HomeAssistantError, ValueError, KeyError, TypeError) as e:
                        # AI'en fejlede: hele ugen fra samlingen
                        _LOGGER.warning("%s: blandet plan - AI'en fejlede (%s), hele ugen fra samlingen", self.butik_navn, e)
                        svar = {"retter": await self.hass.async_add_executor_job(self._samlingens_retter, dage, start, undgaa),
                                "fra_samlingen": True}
                try:
                    if svar is None:
                        instr = byg(dage, True, [])
                        svar = await self._spoerg("Madplan uge", lambda liste: instr + self._vare_tekst(liste))
                except AISvarerIkke as e:
                    # AI'en svarer ikke (fx dagskvoten er brugt): Madplans egne retter i stedet for ingen plan
                    _LOGGER.warning("%s: %s - bruger Madplans egne retter", self.butik_navn, e)
                    self._status("AI'en svarede ikke - laver planen af Madplans egne retter …")
                    svar = {"retter": await self.hass.async_add_executor_job(self._samlingens_retter, dage, start, undgaa),
                            "fra_samlingen": True}
                except ForLangtSvar:
                    if len(dage) < 2:
                        raise
                    # Hele ugen i ét svar blev for langt for AI'en: to halve uger, hver kun halvt så lang.
                    _LOGGER.warning("%s: svaret blev for langt - deler ugen i to", self.butik_navn)
                    self._status("Laver madplanen i to dele …")
                    halv = (len(dage) + 1) // 2
                    i1 = byg(dage[:halv], True, [])
                    a = await self._spoerg("Madplan uge 1/2", lambda liste: i1 + self._vare_tekst(liste))
                    i2 = byg(dage[halv:], False, [str(r.get("navn", "")) for r in a.get("retter", [])])
                    b = await self._spoerg("Madplan uge 2/2", lambda liste: i2 + self._vare_tekst(liste))
                    svar = {**a, "retter": a.get("retter", [])[:halv] + b.get("retter", [])}
                nye = svar.get("retter", [])[:antal]
                _LOGGER.debug("Madspild valgt af AI: %s", [
                    (i.get("navn"), i.get("vare")) for r in nye for i in r.get("ingredienser", [])
                    if str(i.get("vare", "")).startswith("T:madspild-")
                ])
                if len(nye) < antal:
                    raise HomeAssistantError(f"AI gav kun {len(nye)} retter" if self.har_ai else
                                             f"Kun {len(nye)} retter passer til jeres regler - løsn lidt på dem")
                if self.kilde == "ai" and not svar.get("fra_samlingen"):
                    nye = await self._tjek_opskrifter(nye)  # samlingens opskrifter hænger sammen i forvejen
                if self.ekstra_butikker:
                    self._saml_butikker(nye)
                await self.hass.async_add_executor_job(self._find_varer, nye, start)
                if self.ekstra_butikker:
                    await self.hass.async_add_executor_job(self._billigere_andre_steder, nye, dag)
                for ret in nye:
                    self._marker_min_ret(ret)
                    naering.saet(ret)  # kcal/protein fra Fødevaredatabanken - AI'ens skøn kun, når det ikke kan regnes
                ai_retter = iter(nye)
                retter = [
                    {"navn": "Før planen", "fjernet": True, "forbi": True}
                    if i < fra
                    else {"navn": "Spiser ude", "fjernet": True, "fri": True, "kort": "Slået fra i planen.",
                          "trin": [], "ingredienser": []}
                    if i in fri
                    else next(ai_retter)
                    for i in range(7)
                ]
                # Egne retter, der rækker til 2 dage: dagen efter bliver rester.
                for i in range(6):
                    m = self.min_ret(retter[i])
                    if m and m.get("dage") == 2 and self._kan_blive_rester(retter, i):
                        self._lav_rester(retter, i)
                egne = _egne_videre(self.plan.get("ekstra") or [])
                if self.plan.get("retter") and self.plan.get("start") != start.isoformat():
                    self._laer_af_plan(self.plan, await self._laering())  # den gamle uge er slut: det, I beholdt
                    await self._gem_laering()
                self.plan = {
                    "ekstra": egne,
                    "start": start.isoformat(),
                    "slut": slut.isoformat(),
                    "uge": (start + datetime.timedelta(days=1)).isocalendar()[1],
                    "tilbud": self.tilbud,
                    "salling_priser": self._salling_priser,
                    "handledag": dag.isoformat(),
                    "salling_fejl": self._salling_fejl,
                    "madspild_fejl": getattr(self, "_madspild_fejl", False),
                    "madspild_fundet": getattr(self, "_madspild_fundet", None),
                    "retter": retter,
                    "lavet": dt_util.now().isoformat(timespec="minutes"),
                    "ai_reserve": self._ai_navn(self.ai_brugt),  # en anden AI lavede planen
                    # lavet af Madplans egne retter (uden AI, eller fordi AI'en ikke svarede)
                    "fra_samlingen": self.kilde == "uden" or bool(svar.get("fra_samlingen")),
                    # hvordan ugen blev lavet: uden / blandet / ai (blandet eller ai, der faldt tilbage: uden)
                    "kilde": "uden" if self.kilde == "uden" or svar.get("fra_samlingen") else self.kilde,
                }
                self._beregn(ny=True)
                self._gem_historik()
                if self.ai_tjek_til:
                    self._status("AI'en tjekker planen …")
                    await self._ai_tjek()
                self.plan["status"] = "Klar"
                await self._gem()
                self.opdater()
                _LOGGER.info("Madplan lavet for %s - %s", start, slut)
                # Faste behov får nye tilbud hver uge.
                if behov:
                    try:
                        await self.hass.async_add_executor_job(self._gem_behov, svar.get("varer", []), behov, start)
                        self.plan["salling_priser"] = self._salling_priser
                    except Exception as e:  # noqa: BLE001 - planen er lavet; kun ekstra fejlede
                        _LOGGER.warning("Ekstra varer fejlede: %s", e)
                    await self._gem()
                    self.opdater()
            except HomeAssistantError as e:  # kendt: AI'en svarede ikke, for langt svar, et valg - ingen programfejl
                _LOGGER.warning("Madplan fejlede: %s", e)
                self._status(f"Fejl: {str(e)[:120]}")
                return
            except Exception as e:  # noqa: BLE001 - vises i status på dashboardet
                _LOGGER.exception("Madplan fejlede")
                self._status(f"Fejl: {str(e)[:120]}")
                return
        if self.plan is foer:
            return  # ingen ny plan (fx venter på næste uges tilbud)
        # Bryder en ret stadig en allergi (fx halloumi), byttes den - højst 3 retter, så AI-kvoten skånes.
        for dag in self._allergi_dage()[:MAKS_ALLERGI_BYT]:
            _LOGGER.info("Madplan: %s bryder en allergi - byttes", DAGE[dag - 1])
            await self.async_byt_ret(dag)
        # En stor rest (fx 600 g kylling af en pakke på 750 g): én senere ret laves om, så den bruger resten.
        if (rest := self._stoerste_rest()) is not None:
            vare, dag = rest
            _LOGGER.info("Madplan: rest af %s bruges %s", vare["navn"], DAGE[dag - 1])
            await self.async_byt_ret(dag, brug_rest=vare)
        await self.async_kostplan()
        await self.async_madpakker()
        if self.entry.options.get(CONF_AUTO_LISTE) and self.entry.options.get(CONF_INDKOBSLISTE):
            # Sendes af sig selv til den valgte liste (Bring!, Google Keep, Todoist, HA's egen …)
            try:
                await self.async_overfoer("liste")
            except HomeAssistantError as e:
                _LOGGER.warning("Indkøbslisten kunne ikke sendes af sig selv: %s", e)

    async def async_kostplan(self, igen: bool = False) -> None:
        """Lav alle personers måltider i ét kald. Gem og vis resultatet adskilt fra aftensmaden."""
        if igen and self.kostplan_optaget:
            return
        async with self._kostplan_laas:
            plan = self.plan
            personer = self.regler.get("kostplan") or []
            if not plan.get("retter") or not (personer or plan.get("kostplan")):
                return
            if not igen and plan.get("kostplan_regler") == personer:
                return
            self.kostplan_optaget = True
            self.opdater()
            try:
                async with self._laas:
                    if plan is not self.plan:
                        return
                    start = datetime.date.fromisoformat(plan["start"])
                    indkoeb = datetime.date.fromisoformat(plan.get("handledag") or plan["start"])
                    await self._hent_data(indkoeb, start + datetime.timedelta(days=6))
                    if personer and plan.get("kostplan") and plan.get("kostplan_regler") != personer:
                        self._gem_kostplan([], [])
                        await self._gem()
                        self.opdater()
                    dage = {i: ret for i, ret in enumerate(plan["retter"], 1) if not ret.get("forbi")}
                    if personer and dage:
                        prompt = await self.hass.async_add_executor_job(self._kostplan_prompt, personer, dage)
                if personer and dage:
                    # Bevidst uden reserve-AI eller automatiske genforsøg.
                    if not self.har_ai:
                        raise HomeAssistantError("Kostplanen kræver en AI - vælg en under Konfigurer")
                    svar = await self._ai_kald(self.entry.options[CONF_AI_ENTITY], "Kostplan uge", prompt)
                    kost = _parse_kostplan(svar, personer, dage, len(plan["retter"]))
                else:
                    kost = []
                async with self._laas:
                    if plan is not self.plan or personer != (self.regler.get("kostplan") or []):
                        return
                    if kost:
                        await self.hass.async_add_executor_job(self._match_kostplan, kost, indkoeb)
                    if personer != (self.regler.get("kostplan") or []):
                        return
                    self._gem_kostplan(kost, personer)
                    if any(not p["maaltider"] for dag in kost if dag for p in dag):
                        self.plan["kostplan_status"] = "Enkelte dage mangler i kostplanen. Prøv igen for at få dem."
                    await self._gem()
            except HomeAssistantError as e:
                # AI-tjenesten selv fejlede (travl, kvote, timeout) - ikke en fejl i Madplan (#362)
                _LOGGER.warning("Kunne ikke lave kostplan: AI'en svarede ikke (%s)", str(e)[:200])
                if plan is self.plan:
                    plan["kostplan_status"] = ("AI'en svarede ikke – prøv igen om lidt." if self.har_ai
                                               else str(e))
            except Exception:
                _LOGGER.warning("Kunne ikke lave kostplan", exc_info=True)
                if plan is self.plan:
                    plan["kostplan_status"] = "Kostplanen kunne ikke laves. Prøv igen."
            finally:
                self.kostplan_optaget = False
                self.opdater()

    def _gem_kostplan(self, dage: list, personer: list) -> None:
        """Beregn indkøbene på en kopi, så en fejl ikke ændrer den eksisterende plan."""
        plan = self.plan
        kandidat = {**plan, "retter": deepcopy(plan["retter"]), "kostplan": dage,
                    "kostplan_regler": personer, "kostplan_status": ""}
        self.plan = kandidat
        try:
            self._beregn()
            gamle = {v["key"]: v for v in plan.get("varer", [])}
            for vare in kandidat["varer"]:
                if vare.get("kostplan") and vare["antal"] > gamle.get(vare["key"], {}).get("antal", 0):
                    vare["kurv"] = vare["skjult"] = False
            kandidat["salling_priser"] = self._salling_priser
        finally:
            self.plan = plan
        # Indlæs beregnede felter i de samme retter, som en igangværende udførlig opskrift bruger.
        for ret, beregnet in zip(plan["retter"], kandidat.pop("retter"), strict=True):
            ret.update(beregnet)
        plan.update(kandidat)

    def _kostplan_prompt(self, personer: list, dage: dict[int, dict]) -> str:
        r = self.regler
        aftensmad = []
        for i, ret in dage.items():
            aftensmad.append({
                "dag": i, "ugedag": DAGE[i - 1],
                "aftensmad": None if ret.get("fjernet") else ret.get("navn"),
                "kcal": _aftensmad_tal(ret, "kcal"), "protein": _aftensmad_tal(ret, "protein"),
            })
        return (
            "Lav en dansk kostplan for hver person for alle de viste dage. Brug én portion pr. måltid. "
            "Vælg enkel dansk hverdagsmad og genbrug måltider og ingredienser på tværs af ugen og personerne. "
            "Brug tilbud, når det giver mening. Genbrug samme måltids-id, når navn OG portionsstørrelse er ens. "
            "Sigt efter personens daglige kcal og protein (g), hvis protein er angivet. "
            "Træk aftensmadens tal pr. voksen portion fra målene. Når der ikke er aftensmad, "
            "skal de øvrige måltider tilsammen dække dagsmålet. Null betyder ukendt næringsværdi. "
            "Aftensmaden må ikke ændres eller medtages i svaret. Angiv kcal og gram protein pr. måltid.\n"
            f"Allergier (skal udelukkes): {json.dumps(r['allergier'], ensure_ascii=False)}. "
            f"Undgå: {json.dumps(r['undgaa'], ensure_ascii=False)}. "
            f"På mindst {min(r['vegetar'], len(dage))} af de viste dage skal alle de foreslåede måltider være vegetariske. "
            f"Følg også relevante kostkrav: {r['krav']}.\n"
            f"Personer i rækkefølge fra 1: {json.dumps(personer, ensure_ascii=False)}.\n"
            f"Dage og aftensmad: {json.dumps(aftensmad, ensure_ascii=False)}.\n"
            'Svar kun med JSON: {"maaltider": [{"id": 1, "navn": str, "kort": str (én kort anvisning), '
            '"kcal": int, "protein": int, "ingredienser": [{"navn": str, "pr_person": number, '
            '"enhed": "g"|"ml"|"stk", "vare": "T:id" eller "S:varenavn", "basis": bool}]}], '
            '"dage": [{"dag": int, "person": int, "maaltider": [morgenmad-id, frokost-id, snack-id, evt. snack-id]}]}. '
            "Brug de viste dagnumre og præcis én række pr. dag og person.\n"
            + self._vare_tekst(liste=False, aftensmad=False)
        )

    def _match_kostplan(self, dage: list, indkoeb: datetime.date) -> None:
        maaltider = [m for dag in dage for p in dag for m in p["maaltider"]]
        self._saml_butikker(maaltider)
        self._find_varer(maaltider, indkoeb, 1)
        if self.ekstra_butikker:
            self._billigere_andre_steder(maaltider, indkoeb)
        for m in maaltider:
            ing = [x["navn"] for x in m["ingredienser"]]
            tekst = " ".join([m["navn"], m["kort"], *ing]).lower()
            if any(_indeholder(tekst, o) for o, _ in allergener.opdel(self.regler["undgaa"])) or any(
                any(allergener.rammer(v, g) for v in ing) if g else _indeholder(tekst, o, True)
                for o, g in allergener.opdel(self.regler["allergier"])
            ):
                raise ValueError("Kostplanen bryder familiens madregler")
        planlagte = [dag for dag in dage if dag]
        vegetar = min(self.regler["vegetar"], len(planlagte))
        if vegetar and any(
            sum(all(m["vegetar"] for m in dag[i]["maaltider"]) for dag in planlagte) < vegetar
            for i in range(len(planlagte[0]))
        ):
            raise ValueError("Kostplanen har for få vegetardage")

    def kostplan_dag(self, i: int, ret: dict) -> list[dict]:
        """Vis dagens måltider med den aktuelle aftensmads portion, også efter et bytte."""
        dage = self.plan.get("kostplan") or []
        if i >= len(dage) or self.plan.get("kostplan_regler") != self.regler.get("kostplan"):
            return []
        tal = {k: _aftensmad_tal(ret, k) for k in ("kcal", "protein")}
        return [
            {
                **person,
                "maaltider": [{k: m[k] for k in ("navn", "kort", "kcal", "protein", "_linjer")} for m in person["maaltider"]],
                "aftensmad": not ret.get("fjernet"),
                "total": {k: sum(m[k] for m in person["maaltider"]) + v if v is not None else None
                          for k, v in tal.items()},
            }
            for person in dage[i]
        ]

    # ---------- madpakker: en ugeplan med frokost, adskilt fra aftensmaden ----------

    def _madpakke_dage(self) -> dict[int, datetime.date]:
        """Planens dage (0 = første), der skal have madpakke: de valgte ugedage (0 = mandag), ikke dage før planen."""
        mp = self.regler.get("madpakker") or {}
        if not mp.get("til") or not mp.get("personer") or not self.plan.get("retter"):
            return {}
        start = datetime.date.fromisoformat(self.plan["start"])
        valgte = set(mp.get("dage") if mp.get("dage") is not None else [0, 1, 2, 3, 4])
        return {i: start + datetime.timedelta(days=i) for i, ret in enumerate(self.plan["retter"])
                if (start + datetime.timedelta(days=i)).weekday() in valgte and not ret.get("forbi")}

    async def async_madpakker(self, igen: bool = False) -> None:
        """Madpakkerne for ugen i ét AI-kald (kun når de er slået til). Fejler det, står aftensmaden uændret."""
        mp = dict(self.regler.get("madpakker") or {})
        plan = self.plan
        if not plan.get("retter") or (igen and self.madpakker_optaget):
            return
        if not mp.get("til") or not mp.get("personer"):
            if plan.get("madpakker"):  # slået fra: væk fra planen og indkøbslisten
                async with self._laas:
                    self._gem_madpakker([], mp)
                    await self._gem()
                self.opdater()
            return
        if not igen and plan.get("madpakker_regler") == mp and plan.get("madpakker"):
            return
        dage = self._madpakke_dage()
        if not dage:
            return
        if self.kilde == "uden":
            await self._madpakker_samling(mp, dage)  # Madplans egne madpakker og snacks
            return
        self.madpakker_optaget = True
        self.opdater()
        try:
            async with self._laas:
                indkoeb = datetime.date.fromisoformat(plan.get("handledag") or plan["start"])
                await self._hent_data(indkoeb, datetime.date.fromisoformat(plan["start"]) + datetime.timedelta(days=6))
                prompt = await self.hass.async_add_executor_job(self._madpakke_prompt, mp, dage)
            svar = await self._ai_kald(self.entry.options[CONF_AI_ENTITY], "Madpakker uge", prompt)
            pakker = _parse_madpakker(svar, mp["personer"], dage, len(plan["retter"]))
            # Fik nogen det, de ikke vil have? Kun deres madpakker de dage laves om - de andre beholder deres.
            for p_i, p_dage in _madpakke_brud(pakker, mp["personer"]).items():
                person = mp["personer"][p_i]
                del_mp = {**mp, "personer": [person], "rester": False}
                dele = {i: dage[i] for i in p_dage}
                ny_prompt = await self.hass.async_add_executor_job(self._madpakke_prompt, del_mp, dele)
                nyt = await self._ai_kald(self.entry.options[CONF_AI_ENTITY], "Madpakker ret", ny_prompt)
                nye = _parse_madpakker(nyt, [person], dele, len(plan["retter"]))
                for i in p_dage:
                    pakker[i] = [nye[i][0] if q["navn"] == person.get("navn") else q for q in pakker[i]]
            if _madpakke_brud(pakker, mp["personer"]):
                raise ValueError("En madpakke har stadig noget, personen ikke vil have")
            async with self._laas:
                if plan is not self.plan or mp != (self.regler.get("madpakker") or {}):
                    return
                await self.hass.async_add_executor_job(self._match_madpakker, pakker, indkoeb, mp)
                self._gem_madpakker(pakker, mp)
                await self._gem()
        except Exception:  # noqa: BLE001 - AI'en fejlede: Madplans egne madpakker i stedet
            _LOGGER.warning("Kunne ikke lave madpakker med AI'en - bruger Madplans egne", exc_info=True)
            if plan is self.plan:
                self.madpakker_optaget = False
                await self._madpakker_samling(mp, dage)
        finally:
            self.madpakker_optaget = False
            self.opdater()

    async def _madpakker_samling(self, mp: dict, dage: dict[int, datetime.date]) -> None:
        """Madpakker uden AI: samlingens madpakker og snacks efter de samme regler; varerne findes af Madplan selv
        (det, der også bruges til aftensmaden, genbruges på indkøbslisten)."""
        plan = self.plan
        self.madpakker_optaget = True
        self.opdater()
        try:
            async with self._laas:
                indkoeb = datetime.date.fromisoformat(plan.get("handledag") or plan["start"])
                pakker = madpakke_samling.lav(mp, dage, plan["retter"], self.regler, _indeholder,
                                              random.Random(f"{plan['start']}-{self.butik}"))
                if plan is not self.plan or mp != (self.regler.get("madpakker") or {}):
                    return
                await self.hass.async_add_executor_job(self._match_madpakker, pakker, indkoeb, mp)
                self._gem_madpakker(pakker, mp)
                await self._gem()
        except Exception:  # noqa: BLE001 - vist i panelet
            _LOGGER.warning("Kunne ikke lave madpakker", exc_info=True)
            if plan is self.plan:
                plan["madpakker_status"] = "Madpakkerne kunne ikke laves. Prøv igen."
        finally:
            self.madpakker_optaget = False
            self.opdater()

    def _madpakke_prompt(self, mp: dict, dage: dict[int, datetime.date]) -> str:
        r = self.regler
        navn = lambda d: DAGE[(d.weekday() + 1) % 7]  # noqa: E731 - DAGE begynder med søndag
        stile = {"rugbroed": "rugbrød med pålæg", "wraps": "wraps og sandwich", "salat": "salat og pastasalat",
                 "blandet": "blandet"}
        personer = []
        for i, p in enumerate(mp["personer"], 1):
            row = {"person": i, "navn": p.get("navn"), "type": p.get("type", "barn")}
            if p.get("stil"):
                row["egen_stil"] = stile.get(p["stil"], p["stil"])
            if p.get("undgaa"):
                row["vil_ikke_have"] = p["undgaa"]
            personer.append(row)
        rester = ""
        if mp.get("rester"):
            aften = {navn(d): self.plan["retter"][i - 1].get("navn") for i, d in dage.items()
                     if i >= 1 and not self.plan["retter"][i - 1].get("fjernet")}
            if aften:
                rester = (" Brug gerne en lille rest af aftensmaden dagen før i madpakken (fx kylling i en wrap). "
                          f"Aftensmaden dagen før hver madpakke-dag: {json.dumps(aften, ensure_ascii=False)}. "
                          "Mængden til resten skal med i madpakkens ingredienser.")
        stil = {"rugbroed": "mest rugbrød med pålæg", "wraps": "mest wraps og sandwich", "salat": "mest salater og pastasalat",
                "blandet": "en blanding af rugbrød, wraps og salat"}.get(mp.get("stil"), "en blanding af rugbrød, wraps og salat")
        return (
            "Lav en dansk madpakke-ugeplan (frokost) – én madpakke pr. person pr. viste dag. Aftensmaden er lavet "
            "for sig og må ikke ændres. Madpakken skal kunne ligge koldt til frokost og spises uden opvarmning. "
            "Barn: børnevenlig, lille portion, mild smag, gerne grønt og frugt i stave. Voksen: mættende. "
            f"Stil: {stil}. En person med egen_stil følger den i stedet. Det, en person ikke vil have (vil_ikke_have), "
            "må aldrig være i den persons madpakke – giv personen en anden madpakke den dag, så de andre kan beholde deres. "
            "Varier lidt hen over ugen, men genbrug brød, pålæg og grønt på tværs af dage og personer, "
            "så indkøbet bliver lille. Brug tilbud, når det giver mening. "
            + ("Skolen er NØDDEFRI: ingen nødder, mandler, peanuts, nøddepålæg eller -smør. " if mp.get("noeddefri") else "")
            + rester
            + f"\nAllergier (skal udelukkes): {json.dumps(r['allergier'], ensure_ascii=False)}. "
            f"Undgå: {json.dumps(r['undgaa'], ensure_ascii=False)}. Krav: {r['krav']}.\n"
            f"Personer: {json.dumps(personer, ensure_ascii=False)}.\n"
            f"Dage: {json.dumps([{'dag': i + 1, 'ugedag': navn(d)} for i, d in dage.items()], ensure_ascii=False)}.\n"
            'Svar kun med JSON: {"madpakker": [{"id": 1, "navn": str, "kort": str (hvad der er i den, kort), '
            '"ingredienser": [{"navn": str, "pr_person": number, "enhed": "g"|"ml"|"stk", "vare": "T:id" eller "S:varenavn", '
            '"basis": bool}]}], "dage": [{"dag": int, "person": int, "madpakke": id}]}. '
            "Præcis én række pr. dag og person. Genbrug samme madpakke-id, når indholdet er ens.\n"
            + self._vare_tekst(liste=False, aftensmad=False)
        )

    def _match_madpakker(self, pakker: list, indkoeb: datetime.date, mp: dict) -> None:
        maaltider = [p["madpakke"] for dag in pakker for p in dag]
        self._saml_butikker(maaltider)
        self._find_varer(maaltider, indkoeb, 1)
        if self.ekstra_butikker:
            self._billigere_andre_steder(maaltider, indkoeb)
        for m in maaltider:
            ing = [x["navn"] for x in m["ingredienser"]]
            tekst = " ".join([m["navn"], m["kort"], *ing]).lower()
            if any(_indeholder(tekst, o) for o, _ in allergener.opdel(self.regler["undgaa"])) or any(
                any(allergener.rammer(v, g) for v in ing) if g else _indeholder(tekst, o, True)
                for o, g in allergener.opdel(self.regler["allergier"])
            ):
                raise ValueError("Madpakkerne bryder familiens madregler")
            if mp.get("noeddefri") and _NOEDDER.search(tekst):
                raise ValueError("Madpakkerne er ikke nøddefri")

    def _gem_madpakker(self, pakker: list, mp: dict) -> None:
        """Indkøbene regnes på en kopi, så en fejl ikke ændrer den eksisterende plan."""
        plan = self.plan
        kandidat = {**plan, "retter": deepcopy(plan["retter"]), "madpakker": pakker, "madpakker_regler": mp,
                    "madpakker_status": ""}
        self.plan = kandidat
        try:
            self._beregn()
            gamle = {v["key"]: v for v in plan.get("varer", [])}
            for vare in kandidat["varer"]:
                if vare.get("madpakke") and vare["antal"] > gamle.get(vare["key"], {}).get("antal", 0):
                    vare["kurv"] = vare["skjult"] = False
            kandidat["salling_priser"] = self._salling_priser
        finally:
            self.plan = plan
        for ret, beregnet in zip(plan["retter"], kandidat.pop("retter"), strict=True):
            ret.update(beregnet)
        plan.update(kandidat)

    def madpakke_dag(self, i: int) -> list[dict]:
        """Dagens madpakker (plan-dag i, 0 = første): [{navn, type, madpakke: {navn, kort, _linjer}}]."""
        pakker = self.plan.get("madpakker") or []
        if i >= len(pakker) or self.plan.get("madpakker_regler") != (self.regler.get("madpakker") or {}):
            return []
        return [{"navn": p["navn"], "type": p["type"],
                 "madpakke": {k: p["madpakke"].get(k) for k in ("navn", "kort", "_linjer")}} for p in pakker[i]]

    async def async_madpakke_besked(self) -> bool:
        """Aftenen før: hvad der skal i morgendagens madpakker (når madpakker og beskeden er slået til)."""
        mp = self.regler.get("madpakker") or {}
        if not mp.get("til") or not mp.get("besked", True):
            return False
        i = self.dag_indeks(dt_util.now().date() + datetime.timedelta(days=1))
        dag = self.madpakke_dag(i) if i is not None else []
        if not dag:
            return False
        linjer = [f"{p['navn']}: {p['madpakke']['kort'] or p['madpakke']['navn']}" for p in dag]
        await self._send_besked("🥪 Madpakker i morgen", "\n".join(linjer))
        return True

    async def async_udfoerlig(self, dag: int) -> None:
        """Den udførlige opskrift for én ret: trin med temperaturer, tider, størrelser og mængder - kun når man beder
        om den, og gemt, så det kun koster ét AI-kald pr. ret."""
        retter = self.plan.get("retter") or []
        if not 1 <= dag <= len(retter) or retter[dag - 1].get("fjernet"):
            return
        ret = retter[dag - 1]
        if ret.get("udfoerlig") or ret.get("udfoerlig_status") == "laver":
            return
        await self._skriv_udfoerlig(ret, ret.get("personer") or self.personer, self._linjer_til_ai(ret))

    async def _skriv_udfoerlig(self, ret: dict, n: int, linjer: list[str]) -> None:
        """Ét AI-kald: trin med temperaturer, tider og mængder, og op til 3 tips. Gemmes i retten."""
        ret["udfoerlig_status"] = "laver"
        self.opdater()
        try:
            instr = (
                f"Skriv en udførlig opskrift på dansk på retten \"{ret.get('navn')}\" til {n} personer, så en, der ikke "
                "laver mad så tit, kan følge den. Brug PRÆCIS disse ingredienser og mængder:\n"
                + "\n".join(linjer) + "\n\n"
                "Hvert trin skal være konkret: hvad der skæres og hvor stort, mængder i trinet, ovn- eller "
                "pandetemperatur, tider, og hvordan man ser, at det er færdigt. Højst 12 trin. Tilføj op til 3 korte "
                "tips (fx forberedelse, rester, eller hvad børn kan lide). "
                'Svar KUN med JSON: {"trin": [str], "tips": [str]}'
            )
            svar = await self._spoerg_ai("Madplan udførlig opskrift", instr)
            trin = [str(t).strip() for t in svar.get("trin") or [] if str(t).strip()][:12]
            if not trin:
                raise HomeAssistantError("AI'en gav ingen trin")
            ret["udfoerlig"] = {"trin": trin, "tips": [str(t).strip() for t in svar.get("tips") or [] if str(t).strip()][:3]}
            ret.pop("udfoerlig_status", None)
        except Exception as e:  # noqa: BLE001 - vises på kortet
            _LOGGER.warning("Udførlig opskrift fejlede: %s", e)
            ret["udfoerlig_status"] = f"fejl: {str(e)[:80]}"
        await self._gem()
        self.opdater()

    def _stoerste_rest(self) -> tuple[dict, int] | None:
        """Den rest, der er mest værd (mindst en halv pakke og 10 kr), og den dag, der skal bruge den: en senere
        dag højst 3 dage efter sidste brug, som ikke allerede bruger varen og ikke er en fast dag, egen ret eller
        rester."""
        retter = self.plan.get("retter") or []
        faste = {int(f["dag"]) for f in self.regler.get("faste_dage") or []}
        bedst = None
        for v in self.plan.get("varer", []):
            r = v.get("rest")
            if not r or v.get("basis") or v.get("madspild") or r["andel"] < 0.5 or r["vaerdi"] < 10:
                continue
            sidst = max(v.get("dage") or [0])
            for i in range(sidst + 1, min(7, sidst + 4)):
                ret = retter[i] if i < len(retter) else None
                if (not ret or ret.get("fjernet") or ret.get("rester_fra") is not None or ret.get("dobbelt")
                        or i in faste or self.min_ret(ret) or i in (v.get("dage") or [])):
                    continue
                if bedst is None or r["vaerdi"] > bedst[0]["rest"]["vaerdi"]:
                    bedst = (v, i + 1)
                break
        return bedst

    async def async_byt_ret(self, dag: int, brug_rest: dict | None = None) -> None:
        if self.optaget or not self.plan.get("retter") or not 1 <= dag <= 7:
            return
        async with self._laas:
            try:
                gammel_ret = self.plan["retter"][dag - 1]
                gammel = gammel_ret.get("navn", "")
                self._status(f"Finder en ny ret til {DAGE[dag - 1].lower()} …")
                start = datetime.date.fromisoformat(self.plan["start"])
                await self._hent_data(start, start + datetime.timedelta(days=6))
                andre = [
                    r.get("navn", "") for i, r in enumerate(self.plan["retter"]) if i != dag - 1 and not r.get("fjernet")
                ]
                fravalgt = self.plan.setdefault("fravalgt", [])
                if not gammel_ret.get("fjernet") and not brug_rest:
                    fravalgt.append(gammel)  # en ret byttet for at bruge en rest er ikke fravalgt
                    if laering.byttet_vaek(await self._laering(), gammel):  # lært ret byttet væk 2. gang: glemt
                        _LOGGER.info("Madplan glemmer den lærte ret %s (byttet væk to gange)", gammel)
                    await self._gem_laering()
                r = (brug_rest or {}).get("rest") or {}
                rest_tekst = (
                    f"Retten SKAL bruge resten fra en anden dag: ca. {r.get('maengde')} {r.get('enhed', '')} "
                    f"{brug_rest['navn']}. Brug præcis vare-id '{brug_rest['key']}' til den, og højst så meget, så der "
                    "ikke skal købes mere. Resten må gerne give samme protein som en anden dag.\n"
                    if brug_rest
                    else ""
                )
                instr = (
                    self._regler()
                    + f"Ugens andre retter er: {', '.join(andre)}. "
                    + (f"Familien vil IKKE have: {', '.join(fravalgt)}.\n" if fravalgt else "\n")
                    + ("" if brug_rest else self._samme_slags(dag - 1))
                    + rest_tekst
                    + f"Lav én ny ret til {DAGE[dag - 1].lower()}, som er anderledes end ugens andre retter "
                    + ("(andet køkken)" if brug_rest else "(andet protein eller køkken)") + ", og undgå retter fra de seneste uger: "
                    + ", ".join(self._seneste_retter(self.plan["start"]))
                    + ".\n"
                    + "Svar KUN med JSON: "
                    + self._ret_skema()
                    + "\n\n"
                )
                ret = None
                if self.har_ai:
                    try:
                        ret = await self._spoerg("Madplan byt ret", lambda liste: instr + self._vare_tekst(liste))
                        if "retter" in ret:
                            ret = ret["retter"][0]
                        ret = (await self._tjek_opskrifter([ret]))[0]
                        if str(ret.get("navn") or "").strip().lower() in {a.strip().lower() for a in andre}:
                            ret = None  # samme ret som en anden dag: en fra samlingen i stedet
                    except AISvarerIkke as e:
                        _LOGGER.warning("Byt ret: %s - tager en af Madplans egne retter", e)
                        ret = None
                if ret is None:
                    # uden AI: en anden ret fra samlingen (ikke ugens andre, ikke de seneste uger, ikke fravalgte)
                    undgaa = [*andre, *self._seneste_retter(self.plan["start"]), *fravalgt, gammel]
                    nye = await self.hass.async_add_executor_job(
                        lambda: retbank.vaelg([dag - 1], start, self.regler, self.tilbud, undgaa, _indeholder,
                                              kr_pr=self._kr_pr(start), retter=self._laerte_retter(),
                                              laert=self._laerte_tilbud(), rettype=_rettype_uge, bonus=self._bonus(),
                                              uge=[r for j, r in enumerate(self.plan["retter"])
                                                   if j != dag - 1 and not r.get("fjernet")],
                                              brug=(brug_rest or {}).get("navn")))
                    if not nye:
                        raise HomeAssistantError("Ingen anden ret passer til jeres regler")
                    ret = nye[0]
                if gammel_ret.get("personer"):
                    ret["personer"] = gammel_ret["personer"]  # gæsterne kommer stadig
                if gammel_ret.get("kok"):
                    ret["kok"] = gammel_ret["kok"]  # samme kok - nu med den nye ret
                await self.hass.async_add_executor_job(self._find_varer, [ret], start)
                naering.saet(ret)
                self.plan["salling_priser"] = self._salling_priser
                self._ophaev_rester(dag - 1)
                self.plan["retter"][dag - 1] = ret
                self._beregn()
                self._gem_historik()
                self.plan["status"] = "Klar"
                await self._gem()
                self.opdater()
                self.fyr_kok(dag - 1)
            except HomeAssistantError as e:  # kendt: AI'en svarede ikke, for langt svar, et valg - ingen programfejl
                _LOGGER.warning("Byt ret fejlede: %s", e)
                self._status(f"Fejl: {str(e)[:120]}")
            except Exception as e:  # noqa: BLE001
                _LOGGER.exception("Byt ret fejlede")
                self._status(f"Fejl: {str(e)[:120]}")

    def _samme_slags(self, i: int) -> str:
        """Mangler ugen en fiske- eller vegetarret uden denne dag, skal den nye ret være det.
        Så overholder et bytte reglerne - og kan rette en plan, der mangler fx fisk."""
        r = self.regler
        gammel = self.plan["retter"][i]
        andre = [ret for j, ret in enumerate(self.plan.get("retter", [])) if j != i and not ret.get("fjernet")]
        mangler = [
            (felt, navn)
            for felt, navn in (("fisk", "fiskeret"), ("vegetar", "vegetarret"))
            if r[felt] and sum(1 for ret in andre if ret.get(felt)) < r[felt]
        ]
        if not mangler:
            return ""
        # Mangler begge, så den slags, den gamle ret var.
        felt, navn = next(((f, n) for f, n in mangler if gammel.get(f)), mangler[0])
        return f"Den nye ret SKAL være en {navn}.\n"

    # ------------------------------------------------------------------ én ret (køleskab)

    async def async_en_ret(self, har: list[str], personer: int | None = None, oenske: str = "",
                           erstat: str | None = None) -> None:
        """Én ret til i dag ud fra det, man har i køleskabet. Helt adskilt fra ugeplanen.
        erstat: en tidligere rets id - så findes en anden ret ud fra det samme, og den gamle byttes ud."""
        if self._en_laas.locked():
            return
        undgaa: list[str] = []
        if erstat:
            gammel = self._en(erstat)
            undgaa = [*(gammel.get("fravalgt") or []), gammel["navn"]][-6:]
        async with self._en_laas:
            try:
                n = int(personer or self.personer)
                har = [h.strip() for h in har if h.strip()]
                self._en_status("Finder en ret …")
                idag = dt_util.now().date()
                await self._hent_data(idag, idag, nye_tilbud=not self.tilbud)
                instr = (
                    self._regler()
                    + f"Lav ÉN aftensret til {n} personer i dag.\n"
                    + (
                        f"Familien har allerede: {', '.join(har)}. Retten SKAL bruge det, familien har (alle tingene, "
                        "hvis de passer sammen). Sæt 'har': true KUN på de ingredienser, der står på den liste - "
                        "alt andet skal købes og har 'har': false.\n"
                        if har
                        else ""
                    )
                    + (f"Ønske: {oenske.strip()}.\n" if oenske.strip() else "")
                    + (f"Familien vil IKKE have: {', '.join(undgaa)} - lav noget andet.\n" if undgaa else "")
                    + "Det, der mangler, skal købes: brug helst tilbudsvarer (T:), ellers S:navn. Køb så lidt som muligt.\n"
                    + 'Svar KUN med JSON: {"ret": '
                    + self._ret_skema().replace('"basis": bool}', '"basis": bool, "har": bool}')
                    + "}\n\n"
                )
                svar = await self._spoerg("Madplan én ret", lambda liste: instr + self._vare_tekst(liste))
                ret = svar.get("ret") or (svar.get("retter") or [None])[0] or svar
                if not ret.get("navn"):
                    raise HomeAssistantError("AI'en gav ingen ret")
                ret = (await self._tjek_opskrifter([ret]))[0]
                await self.hass.async_add_executor_job(self._find_varer, [ret], idag)
                ny = self._beregn_en_ret(ret, n, idag, har, oenske)
                if undgaa:
                    ny["fravalgt"] = undgaa
                self.en_ret = [ny] + [r for r in self.en_ret if r["id"] != erstat][:4]
                await self._gem()
                self._en_status("")
            except HomeAssistantError as e:  # kendt: AI'en svarede ikke, for langt svar, et valg - ingen programfejl
                _LOGGER.warning("Én ret fejlede: %s", e)
                self._en_status(f"Fejl: {str(e)[:120]}")
            except Exception as e:  # noqa: BLE001 - vises på siden
                _LOGGER.exception("Én ret fejlede")
                self._en_status(f"Fejl: {str(e)[:120]}")

    def _beregn_en_ret(self, ret: dict, n: int, dato: datetime.date, har: list[str], oenske: str) -> dict:
        """Mængder, og hvad der skal købes, for én ret. Ingen AI her."""
        linjer, varer = self._koeb_til_ret(ret, n, dato, har)
        total = round(sum(v["kr"] for v in varer))
        return {
            "id": uuid.uuid4().hex[:10],
            "lavet": dt_util.now().isoformat(timespec="minutes"),
            "navn": ret.get("navn", ""),
            "kort": ret.get("kort", ""),
            "tid": ret.get("tid_min"),
            "sundhed": ret.get("sundhed", ""),
            "kcal": ret.get("kcal"),
            "protein": ret.get("protein"),
            "billede": self._billede(ret, dato),
            "personer": n,
            "har": har,
            "oenske": oenske,
            "ingredienser": linjer,
            "trin": ret.get("trin", []),
            "koeb": varer,
            "koeb_total": total,
            "koeb_ca": any(v["ca"] for v in varer),
            "pr_person": round(total / n, 1) if n else None,
            "_ing": ret.get("ingredienser", []),  # AI'ens mængder pr. person - så kan antallet ændres bagefter
        }

    def _koeb_til_ret(self, ret: dict, n: int, dato: datetime.date, har: list[str]) -> tuple[list[str], list[dict]]:
        """(ingredienslinjer, varer at købe) for én ret til n personer - uden basisvarer og det, man har."""
        linjer, koeb = [], {}
        for ing in ret.get("ingredienser", []):
            try:
                mgd = float(ing.get("pr_person") or 0) * n
                pakke = float(ing.get("pakke") or 0)
            except (TypeError, ValueError):
                mgd, pakke = 0.0, 0.0
            enhed = ing.get("enhed", "")
            vis = f"{round(mgd) if mgd >= 10 else round(mgd, 1):g} {enhed}".strip() if mgd else ""
            linjer.append(f"{vis} {ing.get('navn', '')}".strip() if vis else f"{ing.get('navn', '')} (efter smag)")
            # Det, familien har, afgøres af deres egen liste - ikke af AI'ens 'har', som kan tage fejl.
            navn_ing = str(ing.get("navn", ""))
            ing["har"] = any(soeg.samme_vare(navn_ing, h) for h in har) or str(ing.get("vare") or "").startswith("H:")
            if ing["har"] or _basis(ing) or not (info := self._slaa_op(ing.get("vare"), dato)):
                continue
            navn, strr, enhedspris, _, tilbud = info
            k = koeb.setdefault(ing["vare"], {"navn": navn, "str": strr, "enhedspris": enhedspris, "tilbud": tilbud,
                                              "ukendt": ing["vare"].startswith("S:"), "ca": self._ca(ing["vare"]), "andel": 0.0})
            if ing.get("pakke_ukendt") or pakke <= 0:
                k["andel"] += 1.0 if not k.get("_n") else 1 / 3  # ukendt pakning: en pakke rækker til ca. tre retter
                k["_n"] = k.get("_n", 0) + 1
            else:
                k["andel"] += mgd / pakke
        varer = []
        for key, k in koeb.items():
            antal = max(1, math.ceil(k["andel"] - 0.15))
            if antal > MAKS_PAKKER and k.get("_n"):
                antal = MAKS_PAKKER  # ukendt pakning: aldrig flere end grænsen
            v = {"navn": k["navn"], "str": k["str"], "antal": antal, "pris": round(antal * k["enhedspris"], 2),
                 "tilbud": k["tilbud"], "ukendt": k["ukendt"], "anslaaet": k["ca"]}
            varer.append({"tekst": vare_tekst(v), "pris": pris_tekst(v, 0), "kr": 0 if k["ukendt"] else v["pris"],
                          "tilbud": k["tilbud"], "ca": k["ca"], "key": key, "navn": k["navn"], "str": k["str"], "antal": antal})
        return linjer, varer

    async def async_slet_en_ret(self, ret_id: str) -> None:
        self.en_ret = [r for r in self.en_ret if r["id"] != ret_id]
        await self._gem()
        self.opdater()

    def _en(self, ret_id: str) -> dict:
        ret = next((r for r in self.en_ret if r["id"] == ret_id), None)
        if not ret:
            raise HomeAssistantError("Retten findes ikke længere")
        return ret

    async def async_en_ret_byt(self, ret_id: str) -> None:
        """En anden ret ud fra det samme køleskab, antal og ønske. Den gamle ret byttes ud."""
        r = self._en(ret_id)
        await self.async_en_ret(r.get("har") or [], r.get("personer"), r.get("oenske") or "", erstat=ret_id)

    async def async_en_ret_udfoerlig(self, ret_id: str) -> None:
        r = self._en(ret_id)
        if r.get("udfoerlig") or r.get("udfoerlig_status") == "laver":
            return
        await self._skriv_udfoerlig(r, r["personer"], r["ingredienser"])

    async def async_en_ret_personer(self, ret_id: str, antal: int) -> None:
        """Flere eller færre personer: mængder og indkøb regnes om (ingen AI)."""
        r = self._en(ret_id)
        antal = max(1, min(30, int(antal)))
        if not r.get("_ing"):
            raise HomeAssistantError("Retten er fra en ældre version - find den igen for at ændre antallet")
        if antal == r["personer"]:
            return
        idag = dt_util.now().date()
        await self._hent_data(idag, idag)
        linjer, varer = self._koeb_til_ret({"ingredienser": r["_ing"]}, antal, idag, r.get("har") or [])
        total = round(sum(v["kr"] for v in varer))
        r.update(personer=antal, ingredienser=linjer, koeb=varer, koeb_total=total, koeb_ca=any(v["ca"] for v in varer),
                 pr_person=round(total / antal, 1))
        r.pop("udfoerlig", None)  # mængderne i trinene passer ikke længere
        r.pop("udfoerlig_status", None)
        await self._gem()
        self.opdater()

    async def async_en_ret_gem(self, ret_id: str) -> None:
        """Retten under Mine retter, med ingredienser og trin som de er nu."""
        r = self._en(ret_id)
        trin = (r.get("udfoerlig") or {}).get("trin") or r.get("trin") or []
        r["min_ret"] = await self.async_gem_min_ret({
            "navn": r["navn"][:60], "portioner": r["personer"],
            "ingredienser": "\n".join(r["ingredienser"])[:2000], "fremgangsmaade": "\n".join(trin)[:4000],
        })
        await self._gem()
        self._en_status("✅ Gemt under Mine retter")

    async def async_en_ret_rema(self, ret_id: str) -> None:
        """Det, der mangler til retten, i REMA 1000-appen."""
        r = self._en(ret_id)
        o = self.entry.options
        if not (o.get(CONF_REMA_EMAIL) and o.get(CONF_REMA_KODE)):
            raise HomeAssistantError("REMA-appen er ikke sat op under Konfigurer")
        if not r["koeb"]:
            self._en_status("✅ Der er intet at købe")
            return
        if not self.katalog:
            idag = dt_util.now().date()
            await self._hent_data(idag, idag)
        varer = [{"key": v.get("key"), "navn": v.get("navn") or re.sub(r"^🏷️\s*", "", v["tekst"]), "str": v.get("str", ""),
                  "antal": v.get("antal", 1), "pris": v["kr"], "tilbud": v.get("tilbud")} for v in r["koeb"]]
        self._en_status(await self._send_til_rema(varer, [{"ingredienser": r.get("_ing") or []}]))

    async def async_en_ret_paa_listen(self, ret_id: str) -> None:
        """Det, der mangler til én ret, på den valgte indkøbsliste."""
        ret = next((r for r in self.en_ret if r["id"] == ret_id), None)
        liste = self.entry.options.get(CONF_INDKOBSLISTE)
        if not ret or not liste:
            raise HomeAssistantError("Vælg en indkøbsliste under integrationens indstillinger")
        for v in ret["koeb"]:
            await self._paa_listen(liste, v["tekst"], v["pris"])
        self._en_status(f"✅ {len(ret['koeb'])} varer lagt på indkøbslisten")

    async def async_en_ret_mail(self, ret_id: str) -> None:
        """Det, der mangler til én ret, og opskriften - sendt med den valgte notify-tjeneste (fx mail)."""
        ret = next((r for r in self.en_ret if r["id"] == ret_id), None)
        if not ret:
            raise HomeAssistantError("Retten findes ikke længere")
        await self._send_ret(ret["navn"], ret["personer"], ret.get("tid"), ret["koeb"], ret["ingredienser"],
                             ret["trin"], ret.get("har"))
        self._en_status("✅ Sendt på mail")

    async def async_dag_mail(self, dag: int) -> None:
        """Én dag fra ugeplanen på mail: varerne til netop den ret og opskriften."""
        retter = self.plan.get("retter") or []
        if not 1 <= dag <= len(retter) or retter[dag - 1].get("fjernet"):
            raise HomeAssistantError("Der er ingen ret den dag")
        ret = retter[dag - 1]
        start = datetime.date.fromisoformat(self.plan["start"])
        await self._hent_data(start, None)
        n = int(ret.get("personer") or self.personer)
        linjer, varer = self._koeb_til_ret(ret, n, start, [])
        await self._send_ret(f"{DAGE[dag - 1]}: {ret.get('navn', '')}", n, ret.get("tid_min"), varer, linjer,
                             ret.get("trin", []), None)
        self._status(f"✅ {DAGE[dag - 1]} er sendt på mail")

    async def _send_ret(self, navn: str, n: int, tid: Any, koeb: list[dict], ingredienser: list[str],
                        trin: list[str], har: list[str] | None) -> None:
        if not self._notify_tjenester():
            raise HomeAssistantError("Vælg en notify-tjeneste (fx mail) under integrationens indstillinger")
        total = round(sum(v["kr"] for v in koeb))
        ca = any(v["ca"] for v in koeb)
        besked = (
            f"{navn} · {n} personer · {tid or '?'} min\n\n"
            f"INDKØB · {self.butik_navn}" + (f" · {'ca. ' if ca else ''}{total} kr" if koeb else "") + "\n"
            + ("\n".join(f"☐ {v['tekst']}  {v['pris']}" for v in koeb) or "Intet – I har det hele 🎉")
            + "\n(Basisvarer som salt, olie og mel er ikke med.)\n"
            + (f"\nDet har I: {', '.join(har)}\n" if har else "")
            + "\nIngredienser:\n" + "\n".join(f"• {x}" for x in ingredienser)
            + "\n\nSådan gør du:\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(trin, start=1))
        )
        await self._send_besked(f"Indkøb til {navn}", besked)

    async def _paa_listen(self, liste: str, tekst: str, pris: str) -> None:
        """Én vare på indkøbslisten. Prisen som beskrivelse, når listen kan have en (Indkøbsliste, Bring m.fl. kan
        ikke) - ellers efter varen, så den ikke går tabt."""
        st = self.hass.states.get(liste)
        kan = int((st.attributes.get("supported_features") if st else 0) or 0) & TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
        data = {"entity_id": liste, "item": tekst, "description": pris} if kan or not pris else {
            "entity_id": liste, "item": f"{tekst} ({pris})"}
        await self.hass.services.async_call("todo", "add_item", data, blocking=True)

    def _sendt_til(self) -> str:
        """Hvor "Send" lagde listen - listens navn og modtagerne - så man kan se, hvor den blev af."""
        steder = []
        if liste := self.entry.options.get(CONF_INDKOBSLISTE):
            st = self.hass.states.get(liste)
            steder.append(str(st.attributes.get("friendly_name") or st.name) if st else liste)
        for t in self._notify_tjenester():
            navn = t.partition(".")[2] or t
            steder.append(navn.removeprefix("mobile_app_").replace("_", " "))
        return " og ".join([", ".join(steder[:-1]), steder[-1]]) if len(steder) > 1 else (steder[0] if steder else "listen")

    def _notify_tjenester(self) -> list[str]:
        """De valgte notify-tjenester - én eller flere (fx mail og begge telefoner)."""
        v = self.entry.options.get(CONF_NOTIFY) or []
        if isinstance(v, str):
            v = v.split(",")
        return [t.strip() for t in v if t and t.strip()]

    async def _send_besked(self, titel: str, besked: str) -> None:
        """Send til alle valgte modtagere. Fejler én, kommer de andre stadig frem."""
        fejl = []
        for t in self._notify_tjenester():
            domaene, _, tjeneste = t.partition(".")
            try:
                await self.hass.services.async_call(
                    domaene, tjeneste, {"title": titel, "message": besked}, blocking=True
                )
            except Exception as e:  # noqa: BLE001
                _LOGGER.warning("Kunne ikke sende til %s: %s", t, e)
                fejl.append(t)
        if fejl and len(fejl) == len(self._notify_tjenester()):
            raise HomeAssistantError(f"Kunne ikke sende til {', '.join(fejl)}")

    def dag_indeks(self, dato: datetime.date) -> int | None:
        """Planens dag (0 = første) for en dato - None uden for planen."""
        if not self.plan.get("start") or not self.plan.get("retter"):
            return None
        i = (dato - datetime.date.fromisoformat(self.plan["start"])).days
        return i if 0 <= i < len(self.plan["retter"]) else None

    def fra_fryseren(self, ret: dict) -> list[str]:
        """Kød og fisk fra "Det har vi", som retten bruger - det skal tø op dagen før."""
        if not ret or ret.get("fjernet") or ret.get("rester_fra") is not None:
            return []
        linjer = {beholdning_vare(linje): linje.lower() for linje in self.regler.get("beholdning") or [] if beholdning_vare(linje)}
        ud = []
        for ing in ret.get("ingredienser") or []:
            if not isinstance(ing, dict):
                continue
            v = str(ing.get("vare") or "")
            egen = self._fra_beholdning(v[2:]) if v.startswith("H:") else self._fra_beholdning(str(ing.get("navn") or ""), streng=True)
            if not egen:
                continue
            linje = linjer.get(egen, egen)
            if kategori.kategori(egen) in ("koed", "frost") or any(o in linje for o in ("frys", "frost", "frossen", "frosne")):
                if egen not in ud:
                    ud.append(egen)
        return ud

    async def async_aftenbesked(self) -> None:
        try:
            await self.async_toe_op()
        except Exception:  # noqa: BLE001 - en besked, der ikke kom frem, stopper ikke resten
            _LOGGER.warning("Tø op-beskeden kunne ikke sendes", exc_info=True)
        try:
            await self.async_madpakke_besked()
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Madpakke-beskeden kunne ikke sendes", exc_info=True)

    async def async_toe_op(self) -> bool:
        """Aftenens besked: tag det op af fryseren, som morgendagens ret bruger. True når der blev sendt."""
        if not self.regler.get("toe_op"):
            return False
        i = self.dag_indeks(dt_util.now().date() + datetime.timedelta(days=1))
        if i is None:
            return False
        ret = self.plan["retter"][i]
        varer = self.fra_fryseren(ret)
        if not varer:
            return False
        await self._send_besked("🧊 Tag op af fryseren", f"{', '.join(v.capitalize() for v in varer)} – til i morgen: {ret.get('navn', '')}")
        return True

    def _en_status(self, tekst: str) -> None:
        self.en_ret_status = tekst
        self.opdater()

    async def async_rester(self, dag: int, til: bool) -> None:
        """Lav dagens ret til 2 dage: mængden fordobles, og næste dag bliver rester uden indkøb."""
        retter = self.plan.get("retter") or []
        i = dag - 1
        if self.optaget or not 0 <= i < 6 or i + 1 >= len(retter) or retter[i].get("fjernet"):
            raise HomeAssistantError("Retten kan ikke laves til 2 dage")
        ret = retter[i]
        if til and not ret.get("dobbelt"):
            if retter[i + 1].get("rester_fra") is not None or retter[i + 1].get("forbi"):
                raise HomeAssistantError(f"{DAGE[i + 1]} kan ikke blive restedag")
            self._lav_rester(retter, i)
        elif not til:
            self._ophaev_rester(i)
        await self._hent_data(datetime.date.fromisoformat(self.plan["start"]), None)
        self._beregn()
        await self._gem()
        self.opdater()

    @staticmethod
    def _kan_blive_rester(retter: list[dict], i: int) -> bool:
        if i + 1 >= len(retter) or retter[i].get("fjernet") or retter[i].get("dobbelt"):
            return False
        naeste = retter[i + 1]
        return not (naeste.get("fjernet") or naeste.get("forbi") or naeste.get("dobbelt") or naeste.get("rester_fra") is not None)

    @staticmethod
    def _lav_rester(retter: list[dict], i: int) -> None:
        ret = retter[i]
        ret["dobbelt"] = True
        retter[i + 1] = {
            "navn": f"Rester: {ret.get('navn', '')}",
            "rester_fra": i,
            "kort": f"Rester fra {DAGE[i].lower()} - intet at købe.",
            "tid_min": 10,
            "hovedvare": ret.get("hovedvare"),
            "vegetar": ret.get("vegetar"),
            "fisk": ret.get("fisk"),
            "kcal": ret.get("kcal"),
            "protein": ret.get("protein"),
            "trin": [f"Varm resterne fra {DAGE[i].lower()}, og server."],
            "ingredienser": [],
            "erstattet": retter[i + 1],
        }

    def _ophaev_rester(self, i: int) -> None:
        """Byttes, fjernes eller fortrydes en dobbeltportion, får næste dag sin gamle ret igen - og omvendt."""
        retter = self.plan.get("retter") or []
        ret = retter[i]
        if ret.get("dobbelt"):
            ret.pop("dobbelt", None)
            if i + 1 < len(retter) and retter[i + 1].get("rester_fra") == i:
                retter[i + 1] = retter[i + 1].get("erstattet") or {
                    "navn": "Ingen aftensmad", "fjernet": True, "trin": [], "ingredienser": []
                }
        if (fra := ret.get("rester_fra")) is not None and 0 <= fra < len(retter):
            retter[fra].pop("dobbelt", None)

    async def async_fjern_ret(self, dag: int) -> None:
        """Ingen aftensmad den dag (ude, rester osv.). 'Byt ret' giver en ret igen."""
        if self.optaget or not self.plan.get("retter") or not 1 <= dag <= 7:
            return
        async with self._laas:
            self._ophaev_rester(dag - 1)
            self.plan["retter"][dag - 1] = {
                "navn": "Ingen aftensmad",
                "fjernet": True,
                "kort": "Ingen madlavning i dag. Tryk 'Byt ret' for at få en ret igen.",
                "trin": [],
                "ingredienser": [],
            }
            await self._hent_data(datetime.date.fromisoformat(self.plan["start"]), None)
            self._beregn()
            self.plan["status"] = "Klar"
            await self._gem()
            self.opdater()

    @staticmethod
    def _blok(retter: list[dict], i: int) -> list[int]:
        """Dagene, der hører sammen: en ret lavet til 2 dage og dens restedag flyttes sammen."""
        if (fra := retter[i].get("rester_fra")) is not None:
            return [fra, fra + 1]
        if retter[i].get("dobbelt") and i + 1 < len(retter):
            return [i, i + 1]
        return [i]

    @staticmethod
    def _har_madspild(ret: dict) -> bool:
        return any(str(x.get("vare", "")).startswith("T:madspild-") for x in ret.get("ingredienser") or [])

    def _flyt(self, retter: list[dict], fra: int, til: int) -> None:
        """Retten på dag 'fra' (med evt. restedag) kommer på dag 'til'; de retter, den skubber væk, får de ledige dage.
        Hvem der laver mad og antal personer hører til dagen og bliver stående."""
        n = len(retter)
        blok = self._blok(retter, fra)
        if retter[fra].get("rester_fra") is not None:
            fra = blok[0]
        if not 0 <= til < n or til + len(blok) > n:
            raise HomeAssistantError("Retten kan ikke flyttes dertil")
        if til == fra:
            return
        maal = list(range(til, til + len(blok)))
        ud_af = [j for j in maal if j not in blok]  # de retter, der skubbes væk
        ledige = [j for j in blok if j not in maal]
        for j in maal + ud_af:
            r = retter[j]
            if r.get("forbi"):
                raise HomeAssistantError(f"{DAGE[j]} er før planen")
            if j not in blok and (r.get("dobbelt") or r.get("rester_fra") is not None):
                raise HomeAssistantError(f"{DAGE[j]} er en del af en ret til 2 dage - flyt den først")
        if til > fra and self._har_madspild(retter[fra]):
            raise HomeAssistantError("Retten har madspild-varer med kort holdbarhed og kan ikke flyttes senere")
        for k, j in enumerate(ud_af):
            if ledige[k] > j and self._har_madspild(retter[j]):
                raise HomeAssistantError(f"{DAGE[j]} har madspild-varer med kort holdbarhed og kan ikke flyttes senere")
        dagens = {j: {k: retter[j].get(k) for k in ("kok", "personer")} for j in range(n)}
        gamle = list(retter)
        for k, j in enumerate(blok):
            retter[maal[k]] = gamle[j]
        for k, j in enumerate(ud_af):
            retter[ledige[k]] = gamle[j]
        for j in set(maal + ledige):
            for k, v in dagens[j].items():
                if v is None:
                    retter[j].pop(k, None)
                else:
                    retter[j][k] = v
        # Restedagen peger på sin ret - og siger, hvilken dag den er fra.
        for j, r in enumerate(retter):
            if r.get("rester_fra") is not None and j > 0 and retter[j - 1].get("dobbelt"):
                r["rester_fra"] = j - 1
                r["kort"] = f"Rester fra {DAGE[j - 1].lower()} - intet at købe."
                r["trin"] = [f"Varm resterne fra {DAGE[j - 1].lower()}, og server."]

    async def async_flyt_ret(self, dag: int, til: int) -> None:
        """Flyt dagens ret til en anden dag; retten dér kommer på denne dag. Samme retter, samme indkøb."""
        retter = self.plan.get("retter") or []
        if self.optaget or not 1 <= dag <= len(retter):
            raise HomeAssistantError("Retten kan ikke flyttes lige nu")
        async with self._laas:
            self._flyt(retter, dag - 1, til - 1)
            await self._hent_data(datetime.date.fromisoformat(self.plan["start"]), None)
            self._beregn()
            await self._gem()
            self.opdater()

    async def async_saet_personer(self, antal: int) -> None:
        self.personer = max(1, int(antal))
        self.opdater()  # tallet vises med det samme - omregningen af planen kan tage lidt tid
        start = datetime.date.fromisoformat(self.plan["start"]) if self.plan.get("start") else None
        udloebet = start is None or start + datetime.timedelta(days=7) <= dt_util.now().date()
        if self.plan.get("retter") and not self.optaget and not udloebet:
            await self._hent_data(start, None)
            # Pakkestørrelserne regnes forfra (rettelser i omregningen gælder også en gemt plan).
            await self.hass.async_add_executor_job(self._find_varer, self.plan["retter"], start)
            self._beregn()
        self._totaler()
        await self._gem()
        self.opdater()

    async def async_dag_personer(self, dag: int, antal: int) -> None:
        """Antal personer én dag (fx gæster). 0 eller det normale antal = følg resten af ugen."""
        retter = self.plan.get("retter") or []
        if not 1 <= dag <= len(retter) or self.optaget:
            return
        ret = retter[dag - 1]
        if antal and antal != self.personer:
            ret["personer"] = int(antal)
        else:
            ret.pop("personer", None)
        await self._hent_data(datetime.date.fromisoformat(self.plan["start"]), None)
        self._beregn()
        await self._gem()
        self.opdater()

    async def async_dag_kok(self, dag: int, kok: str) -> None:
        """Hvem laver mad den dag: en person i HA (person.x) eller et navn. "" = ingen. Gemmes med planen."""
        retter = self.plan.get("retter") or []
        if not 1 <= dag <= len(retter):
            return
        ret = retter[dag - 1]
        kok = kok.strip()
        if kok:
            ret["kok"] = kok
        else:
            ret.pop("kok", None)
        await self._gem()
        self.opdater()
        self.fyr_kok(dag - 1)

    def kok_navn(self, kok: str | None) -> str | None:
        """Navnet på den, der laver mad - personens navn i HA, ellers den frie tekst."""
        if not kok:
            return None
        if kok.startswith("person.") and (s := self.hass.states.get(kok)):
            return s.name
        return kok

    def fyr_kok(self, i: int) -> bool:
        """madplan_cook på HA's bus (fælles aftale med Pligt-pilot og Hus-chat). Lytter ingen, sker der intet."""
        retter = self.plan.get("retter") or []
        if not 0 <= i < len(retter):
            return False
        ret = retter[i]
        dato = ret.get("_dato")
        if not ret.get("kok") or not dato or ret.get("fjernet") or dato < dt_util.now().date().isoformat():
            return False
        trin = [str(t) for t in ret.get("trin") or []]
        data: dict[str, Any] = {
            "person": ret["kok"],
            "kid": self.kok_navn(ret["kok"]),
            "date": dato,
            "meal": str(ret.get("navn", "")),
            "recipe": "\n".join(f"{n}. {t}" for n, t in enumerate(trin, 1))[:1500],
            "ingredients": list(ret.get("_linjer") or []),
        }
        link = (self.min_ret(ret) or {}).get("link") or ""
        if re.match(r"^https?://", link):
            data["url"] = link
        self.hass.bus.async_fire(EVENT_KOK, data)
        return True

    def fyr_kok_i_dag(self) -> bool:
        """Om morgenen: dagens kok får besked igen."""
        idag = dt_util.now().date().isoformat()
        return any(self.fyr_kok(i) for i, r in enumerate(self.plan.get("retter") or []) if r.get("_dato") == idag)

    async def async_saet_hjemme(self, key: str, hjemme: bool) -> None:
        """Afkrydsning i HA's egen to-do-liste: lagt i kurven (eller fortrudt)."""
        await self.async_marker("varer", key, "kurv", hjemme)

    def _mangler(self, navn: str) -> bool:
        return any(soeg.samme_vare(navn, m) for m in self.mangler_ofte)

    async def async_marker(self, liste: str, uid: str, felt: str, vaerdi: bool) -> None:
        """'kurv' = lagt i kurven mens man handler (tæller stadig med i prisen).
        'hjemme' = har det allerede (trækkes fra). En vare er højst det ene af dem."""
        noegle = "key" if liste == "varer" else "uid"
        for v in self.plan.get(liste, []):
            if v[noegle] == uid:
                foer = bool(v.get("hjemme"))
                v["auto_hjemme"] = False
                v[felt] = vaerdi
                if vaerdi:
                    v["hjemme" if felt == "kurv" else "kurv"] = False
                elif felt == "kurv":
                    v["hjemme"] = False
                # Købt: en øvrig vare forsvinder 2 timer efter (fortrudt: bliver).
                if felt == "kurv" and vaerdi:
                    v["koebt_tid"] = time.time()
                else:
                    v.pop("koebt_tid", None)
                    v.pop("skjult", None)
                if liste == "ekstra" and felt == "kurv" and vaerdi:
                    self.entry.async_on_unload(async_call_later(self.hass, KOEBT_VAEK + 5, self._ryd_koebte_job))
                if liste == "varer" and v.get("basis") and foer != bool(v.get("hjemme")):
                    # Køkkenskabet læres: en basisvare, I manglede, regnes ikke med næste gang - og omvendt.
                    (self.mangler_ofte.discard if v.get("hjemme") else self.mangler_ofte.add)(v["navn"])
        self._totaler()
        await self._gem()
        self.opdater()

    async def async_toem_kurv(self) -> None:
        """Færdig med at handle: det købte forsvinder fra listen. Aftensmadens varer skjules kun - planen skal stadig
        vide, at de er købt (madspild byttes ikke, rester regnes). Øvrige indkøb slettes; ↻-varer kommer igen næste uge."""
        self._ryd_koebte(alle=True)
        self._totaler()
        await self._gem()
        self.opdater()

    def _ryd_koebte(self, alle: bool = False) -> bool:
        """Øvrige indkøb købt for mere end 2 timer siden (alle=True: alt købt, også aftensmaden). True = noget ændret."""
        nu, aendret = time.time(), False
        if alle:
            for v in self.plan.get("varer", []):
                if v.get("kurv") and not v.get("skjult"):
                    v["skjult"] = aendret = True
        behold = []
        for e in self.plan.get("ekstra", []):
            koebt = e.get("kurv") and not e.get("skjult") and (alle or nu - float(e.get("koebt_tid") or nu) >= KOEBT_VAEK)
            if not koebt:
                behold.append(e)
                continue
            aendret = True
            if e.get("hver_uge"):
                e["skjult"] = True  # kommer igen i næste uges plan
                behold.append(e)
        self.plan["ekstra"] = behold
        return aendret

    async def _ryd_koebte_job(self, _now: Any = None) -> None:
        if self._ryd_koebte():
            self._totaler()
            await self._gem()
            self.opdater()

    async def async_ekstra_antal(self, uid: str, antal: int) -> None:
        """Ret antallet af pakninger for én ekstra vare."""
        for e in self.plan.get("ekstra", []):
            if e["uid"] == uid:
                e["antal"] = max(1, int(antal))
                e["pris"] = round(e["antal"] * e["enhedspris"], 2)
        self._totaler()
        await self._gem()
        self.opdater()

    async def async_tilfoej_behov(self, tekster: list[str]) -> None:
        """Fx "pålæg" og "frugt til madpakker": AI vælger tilbudsvarer - alle i ét kald."""
        tekster = list(dict.fromkeys(t.strip() for t in tekster if t.strip()))
        if not tekster or self.optaget:
            return
        async with self._laas:
            try:
                for tekst in tekster:
                    if tekst.lower() not in (b.lower() for b in self.behov):
                        self.behov.append(tekst)
                self._status(f"Finder tilbud på {', '.join(tekster)} …")
                await self._loes_behov(tekster)
                self.plan["status"] = "Klar"
                await self._gem()
                self.opdater()
            except HomeAssistantError as e:  # kendt: AI'en svarede ikke, for langt svar, et valg - ingen programfejl
                _LOGGER.warning("Ekstra vare fejlede: %s", e)
                self._status(f"Fejl: {str(e)[:120]}")
            except Exception as e:  # noqa: BLE001
                _LOGGER.exception("Ekstra vare fejlede")
                self._status(f"Fejl: {str(e)[:120]}")

    async def async_fjern_behov(self, tekst: str) -> None:
        self.behov = [b for b in self.behov if b.lower() != tekst.strip().lower()]
        self.plan["ekstra"] = [e for e in self.plan.get("ekstra", []) if e["behov"].lower() != tekst.strip().lower()]
        self._totaler()
        await self._gem()
        self.opdater()

    async def async_saet_ekstra(self, uid: str, hjemme: bool | None = None, slet: bool = False) -> None:
        """Afkryds eller slet én ekstra vare."""
        ekstra = self.plan.get("ekstra", [])
        if slet:
            self.plan["ekstra"] = [e for e in ekstra if e["uid"] != uid]
        else:
            for e in ekstra:
                if e["uid"] == uid:
                    e["hjemme"] = bool(hjemme)
        self._totaler()
        await self._gem()
        self.opdater()

    async def async_egen_vare(self, tekst: str, hver_uge: bool = False) -> None:
        """En vare, man selv skriver ("toiletpapir"): på listen Egne varer præcis som skrevet - uden AI og uden pris,
        til man trykker "Find priser"."""
        tekst = re.sub(r"\s+", " ", tekst).strip()
        if not tekst:
            return
        ekstra = self.plan.setdefault("ekstra", [])
        if any(e.get("egen") and e["navn"].lower() == tekst.lower() and not e.get("hjemme") for e in ekstra):
            return  # står der allerede
        ekstra.append(_egen(tekst, hver_uge))
        self._totaler()
        await self._gem()
        self.opdater()

    async def async_hver_uge(self, uid: str, hver_uge: bool) -> None:
        """En egen vare, der kommer med på listen hver uge (også i en ny plan) - eller kun denne uge."""
        for e in self.plan.get("ekstra", []):
            if e["uid"] == uid and e.get("egen"):
                e["hver_uge"] = bool(hver_uge)
        await self._gem()
        self.opdater()

    async def async_find_priser(self) -> None:
        """Slår kun de egne varer op: ugens tilbud først, ellers butikkens almindelige pris. Ugeplanens varer og
        priser røres ikke, og der bruges ingen AI."""
        egne = [e for e in self.plan.get("ekstra", []) if e.get("egen")]
        if not egne or self.optaget:
            return
        async with self._laas:
            try:
                self._status("Finder priser …")
                if self.plan.get("start"):
                    start = datetime.date.fromisoformat(self.plan["start"])
                    await self._hent_data(start, start + datetime.timedelta(days=6))
                else:
                    start, slut = self._plan_uge()
                    await self._hent_data(start, slut, nye_tilbud=True)
                    self.plan.update({"start": start.isoformat(), "slut": slut.isoformat(), "tilbud": self.tilbud})
                await self.hass.async_add_executor_job(self._find_egne_priser, egne, start)
                self.plan["salling_priser"] = self._salling_priser
                self.plan["status"] = "Klar" if self.plan.get("retter") else "Ingen plan endnu"
            except Exception as e:  # noqa: BLE001 - vises på kortet; varerne står der stadig
                _LOGGER.warning("Find priser fejlede: %s", e)
                self._status(f"Fejl: {str(e)[:120]}")
            self._totaler()
            await self._gem()
            self.opdater()

    def _find_egne_priser(self, egne: list[dict], dato: datetime.date) -> None:
        tilbud = {tid: t for tid, t in self.tilbud.items() if t.get("pris") and not t.get("madspild")}
        for e in egne:
            tekst = e["navn"]
            key = None
            if tid := soeg.find_vare(tilbud, tekst, dato, None, False, pris=lambda _v, t: float(t["pris"])):
                key = f"T:{tid}"
            else:
                fundet = self._find_vare(f"S:{tekst}", dato, None, kun_mad=False)
                key = fundet if not fundet.startswith("S:") else None
            info = self._slaa_op(key, dato) if key else None
            if not info:
                e.update(key=f"E:{tekst.lower()}", vare="", str="", enhedspris=0.0, pris=0.0, tilbud=False,
                         anslaaet=False, ukendt=True, butik=None, ikke_fundet=True)
                continue
            vnavn, strr, enhedspris, _, paa_tilbud = info
            e.update(key=key, vare=vnavn, str=strr, enhedspris=enhedspris, pris=round(e["antal"] * enhedspris, 2),
                     tilbud=paa_tilbud, anslaaet=self._ca(key), ukendt=False, butik=self._anden_butik(key),
                     ikke_fundet=False)

    async def _loes_behov(self, behov: list[str]) -> None:
        if self.plan.get("start"):
            start = datetime.date.fromisoformat(self.plan["start"])
            await self._hent_data(start, start + datetime.timedelta(days=6))
        else:
            start, slut = self._plan_uge()
            await self._hent_data(start, slut, nye_tilbud=True)
            self.plan.update({"start": start.isoformat(), "slut": slut.isoformat(), "tilbud": self.tilbud})
        instr = (
            f"Du hjælper en dansk familie med indkøb i {self.butik_navn}. {self._behov_regler(behov)}\n"
            "Svar KUN med JSON: {" + self._behov_skema() + "}\n\n"
        )
        svar = await self._spoerg(
            "Madplan ekstra varer", lambda liste: instr + self._vare_tekst(liste, aftensmad=False)
        )
        # I en baggrundstråd: Salling-priser slås op undervejs.
        await self.hass.async_add_executor_job(self._gem_behov, svar.get("varer", []), behov, start)
        self.plan["salling_priser"] = self._salling_priser

    @staticmethod
    def _behov_regler(behov: list[str]) -> str:
        return (
            "Ud over aftensmaden skal familien bruge varer til hvert behov herunder. Vælg konkrete, almindelige "
            "varer, som familien vil kunne lide, og brug så vidt muligt tilbudsvarer (T:id fra listen). Er der "
            "ikke et passende tilbud, så skriv varen som 'S:navn' med et navn præcis fra listen ALMINDELIGE VARER "
            "(fx 'S:Leverpostej'), eller et kort, almindeligt dansk varenavn, hvis den ikke findes der. Hold det billigt, og vælg højst 3-4 forskellige varer pr. "
            f"behov. Behov: {'; '.join(behov)}"
        )

    @staticmethod
    def _behov_skema() -> str:
        return '"varer": [{"behov": str (præcis som skrevet), "vare": "T:id" eller "S:navn", "hvorfor": str (kort)}]'

    def _gem_behov(self, varer: list[dict], behov: list[str], start: datetime.date) -> None:
        nye = []
        for i, v in enumerate(varer):
            v["vare"] = self._find_vare(v.get("vare"), start, None, kun_mad=False)
            info = self._slaa_op(v.get("vare"), start)
            if not info:
                continue
            navn, strr, enhedspris, _, tilbud = info
            # Altid 1 pakning; brugeren retter selv antallet.
            antal = 1
            # AI'en staver ikke altid behovet præcis som brugeren; brug brugerens ord.
            b = str(v.get("behov") or "").lower()
            hoerer_til = next((x for x in behov if x.lower() == b), None) or next(
                (x for x in behov if b and (x.lower() in b or b in x.lower())), behov[0]
            )
            nye.append(
                {
                    "uid": f"{v['vare']}-{int(time.time())}-{i}",
                    "key": v["vare"],
                    "behov": hoerer_til,
                    "navn": navn,
                    "str": strr,
                    "antal": antal,
                    "enhedspris": enhedspris,
                    "pris": round(antal * enhedspris, 2),
                    "tilbud": tilbud,
                    "anslaaet": self._ca(v["vare"]),
                    "ukendt": v["vare"].startswith("S:"),
                    "hvorfor": v.get("hvorfor", ""),
                    "hjemme": False,
                }
            )
        if not nye:
            raise HomeAssistantError(f"Fandt ingen varer til {', '.join(behov)}")
        # Behov, der løses igen, erstatter deres gamle varer.
        loest = {b.lower() for b in behov}
        self.plan["ekstra"] = [e for e in self.plan.get("ekstra", []) if e["behov"].lower() not in loest] + nye
        self._totaler()

    async def async_overfoer(self, til: str = "liste") -> None:
        """til="liste": indkøbslisten i HA og/eller som besked. til="rema": kun REMA 1000-appen."""
        mangler = [v for v in self.plan.get("varer", []) if not v.get("hjemme") and not v.get("kurv")]
        mangler += [e for e in self.plan.get("ekstra", []) if not e.get("hjemme") and not e.get("kurv")]
        opts = self.entry.options
        # Said back to whoever sent it (the panel shows it): before, nothing to send or nowhere to send it to looked
        # like nothing happened
        if not mangler:
            raise HomeAssistantError("Der er ingen varer at sende – alt er i kurven eller derhjemme")
        if til == "rema":
            if not (opts.get(CONF_REMA_EMAIL) and opts.get(CONF_REMA_KODE)):
                raise HomeAssistantError("REMA-appen er ikke sat op under Konfigurer")
            svar = await self._send_til_rema(mangler)
            self._status(svar)
            if svar.startswith("⚠️"):
                raise HomeAssistantError(svar.removeprefix("⚠️ "))
            return
        if not opts.get(CONF_INDKOBSLISTE) and not self._notify_tjenester():
            raise HomeAssistantError("Vælg en indkøbsliste under Konfigurer")
        try:
            if liste := opts.get(CONF_INDKOBSLISTE):
                for v in mangler:
                    await self._paa_listen(liste, vare_tekst(v) + (f" – {v['butik']}" if v.get("butik") else ""), pris_tekst(v))
            if self._notify_tjenester():
                await self._send_besked(
                    f"Indkøbsliste uge {self.plan.get('uge', '')} – {self.butik_navn}", self._besked(mangler)
                )
            self._status(f"✅ Sendt til {self._sendt_til()} ({len(mangler)} varer)")
        except HomeAssistantError as e:
            _LOGGER.error("Overførsel fejlede: %s", e)
            self._status(f"Fejl ved overførsel: {str(e)[:120]}")
            raise

    async def _send_til_rema(self, varer: list[dict], retter: list[dict] | None = None) -> str:
        """Til REMA 1000-appen: REMA-varer med varenummer (præcis vare), resten som tekst."""
        if not self.katalog:
            await self._hent_data(datetime.date.fromisoformat(self.plan["start"]), None)
        ud = await self.hass.async_add_executor_job(self._rema_varer, varer, retter)
        o = self.entry.options
        try:
            n = await rema_app.async_send(self.hass, o[CONF_REMA_EMAIL], o[CONF_REMA_KODE], ud)
        except rema_app.RemaFejl as e:
            _LOGGER.warning("REMA-appen: %s", e)
            if e.kode == "login":
                return "⚠️ REMA afviste e-mail eller kodeord – ret dem under Konfigurer"
            return "⚠️ REMA-appen svarede ikke – prøv igen om lidt"
        return f"✅ {n} varer lagt i REMA-appen"

    def _rema_varer(self, varer: list[dict], retter: list[dict] | None = None) -> list[dict]:
        """REMA-appen viser kun varer med varenummer rigtigt (tekst bliver "uspecificeret"). Tilbud fra avisen
        og andre varer slås derfor op i REMA's katalog. Kører uden for event loop (vareopslag)."""
        dato = dt_util.now().date()
        # Det, retterne kalder varen ("Laksefileter"), er mere præcist end tilbuddets navn
        # ("Laksefileter, rødspættefileter eller mørksejfilet").
        brug: dict[str, str] = {}
        for ret in (self.plan.get("retter") or []) if retter is None else retter:
            for ing in ret.get("ingredienser", []):
                if isinstance(ing, dict) and ing.get("vare") and ing.get("navn"):
                    brug.setdefault(str(ing["vare"]), str(ing["navn"]))
        ud = []
        for v in varer:
            vid = str(v.get("key") or v.get("vare") or "")
            navn = str(v.get("navn") or "")
            if not (vid.startswith("R:") and vid[2:].isdigit()) and navn and self.katalog:
                # Præcis samme navn først (REMA's egne varer i avisen), ellers den bedste søgning.
                rent = re.sub(r"^REMA 1000\s+", "", brug.get(vid) or navn, flags=re.I).strip().lower()
                vid = next((f"R:{k}" for k, x in self.katalog.items()
                            if re.sub(r"^REMA 1000\s+", "", x["navn"], flags=re.I).strip().lower() == rent), "") \
                    or f"R:{self._rema_kampagne(rent, v, dato) or self._rema_soeg(rent, dato, _maengde(v.get('str'))) or ''}"
            if vid.startswith("R:") and vid[2:].isdigit():
                ud.append({"product_id": int(vid[2:]), "amount": self._rema_antal(v, self.katalog.get(vid[2:]))})
            elif navn:
                ud.append({"name": navn[:60], "amount": v.get("antal", 1)})
        return ud

    @staticmethod
    def _rema_antal(v: dict, vare: dict | None) -> int:
        """Antal af appens vare, når den har en anden størrelse end tilbuddet (2 × ½ hvidkål = 1 × hel)."""
        antal = int(v.get("antal") or 1)
        tilbud, rema = _maengde(v.get("str")), _maengde(str((vare or {}).get("str", "")).split(" / ")[0])
        if not tilbud or not rema or tilbud[1] != rema[1] or not rema[0] or abs(tilbud[0] - rema[0]) < 1:
            return antal
        return max(1, math.ceil(antal * tilbud[0] / rema[0] - 0.15))

    def _rema_kampagne(self, navn: str, v: dict, dato: datetime.date) -> str | None:
        """Et tilbud fra avisen er en af REMA's varer med netop tilbudsprisen i dag ("Dansk kylling 29 kr" er
        kyllingetern 250 g, chunks 350 g eller lår 800 g). Vælg blandt dem den, hvis størrelse passer bedst."""
        if not v.get("tilbud") or not v.get("antal") or not v.get("pris"):
            return None
        pris = v["pris"] / v["antal"]
        d = dato.isoformat()
        kandidater = {
            k: x for k, x in self.katalog.items()
            if any(p.get("kampagne") and p.get("pris") and abs(p["pris"] - pris) < 0.6 and p["fra"] <= d <= p["til"]
                   for p in x.get("priser", []))
            and soeg.ligner(navn, x["navn"])  # samme pris i dag + fælles ord er sikkert nok
        }
        if not kandidater:
            return None
        maal = _maengde(v.get("str"))
        if not maal:
            return soeg.find_vare(kandidater, navn, dato, None)

        def afstand(k: str) -> float:
            m = _maengde(kandidater[k]["str"].split(" / ")[0])
            return abs(m[0] - maal[0]) if m and m[1] == maal[1] else float("inf")

        return min(kandidater, key=afstand)

    def _rema_soeg(self, navn: str, dato: datetime.date, behov: tuple[float, str] | None) -> str | None:
        """Bedste REMA-vare; økologisk kun når det er det, der står (ellers fx "Øko. kartofler" for "kartofler")."""
        katalog = self.katalog
        if "øko" not in navn:
            katalog = {k: v for k, v in katalog.items() if "øko" not in v["navn"].lower()}
        fundet = soeg.find_vare(katalog, navn, dato, behov) or soeg.find_vare(self.katalog, navn, dato, behov)
        if not fundet and (h := self.hass.data.get("madplan_hjaelp")):
            h.ikke_fundet(navn)  # lær sammen: varer søgningen ikke fandt
        return fundet

    # ------------------------------------------------------------------ data

    @staticmethod
    def handledag(valg: str | None = None) -> datetime.date:
        """Indkøbsdagen: i dag eller i morgen. Standard er i dag - om lørdagen i morgen (søndag),
        så næste uges plan bruger søndagens tilbud."""
        idag = dt_util.now().date()
        if valg is None:
            valg = "i_morgen" if idag.weekday() == 5 else "i_dag"
        return idag + datetime.timedelta(days=1 if valg == "i_morgen" else 0)

    def _plan_uge(self, handledag: datetime.date | None = None) -> tuple[datetime.date, datetime.date]:
        """Ugen (søndag-lørdag), der handles ind til. Handles der om lørdagen, er det næste uge."""
        dag = handledag or self.handledag()
        if dag.weekday() == 5:
            start = dag + datetime.timedelta(days=1)
        else:
            start = dag - datetime.timedelta(days=(dag.weekday() + 1) % 7)
        return start, start + datetime.timedelta(days=6)

    async def _hent_data(self, start: datetime.date, slut: datetime.date | None, nye_tilbud: bool = False) -> None:
        if not self.katalog:
            async with self._katalog_laas:
                k = await self._katalog_store.async_load() or {}
                if k.get("hentet") and time.time() - k["hentet"] < KATALOG_MAX_ALDER:
                    self.katalog = k["varer"]
                else:
                    self.katalog = await kilder.hent_rema_katalog(self.hass)
                    await self._katalog_store.async_save({"hentet": time.time(), "varer": self.katalog})
        if nye_tilbud or not self.plan:
            self._salling_priser = {}
            self._salling_fejl = False
        else:
            self._salling_priser = dict(self.plan.get("salling_priser") or {})
        if self.salling_aktiv and not self.salling:
            await self._hent_salling()
        # Navnelisten tager nogle sekunder første gang; den laves uden for HA's event loop.
        if self.salling:
            self._navne = await self.hass.async_add_executor_job(
                lambda: soeg.navneliste(self.salling, start, pris=lambda _vid, _v: 1.0)
            )
        else:
            self._navne = await self.hass.async_add_executor_job(soeg.navneliste, self.katalog, start)
        if nye_tilbud:
            # Kopier, så butiksmærket ikke ændrer i det, der blev hentet.
            hentet = await kilder.hent_tilbud(self.hass, self.dealer, start, slut)
            self.tilbud = {tid: {**t, "butik": self.butik} for tid, t in hentet.items()}
            antal = {self.butik_navn: len(hentet)}
            for andre in self.ekstra_butikker[:MAKS_EKSTRA_BUTIKKER]:
                try:
                    ekstra = await kilder.hent_tilbud(self.hass, BUTIKKER[andre][1], start, slut)
                except Exception as e:  # noqa: BLE001 - planen laves med hovedbutikken alene
                    _LOGGER.warning("Tilbud fra %s kunne ikke hentes: %s", BUTIKKER[andre][0], e)
                    continue
                antal[BUTIKKER[andre][0]] = len(ekstra)
                for tid, t in ekstra.items():
                    if tid not in self.tilbud:
                        self.tilbud[tid] = {**t, "butik": andre}
            if h := self.hass.data.get("madplan_hjaelp"):
                h.tilbud(antal)  # lær sammen: 0 tilbud fra flere hjem = kilden er gået i stykker
            try:
                self.butik_info = await kilder.hent_butik_info(self.hass, self.dealer)
            except Exception:  # noqa: BLE001 - logo og farve er pynt
                _LOGGER.debug("Kunne ikke hente butiksinfo for %s", self.butik_navn)
        else:
            self.tilbud = self.plan.get("tilbud") or {}

    @property
    def madspild_aktiv(self) -> bool:
        return bool(self.regler.get("madspild")) and self.salling_aktiv

    async def _hent_madspild(self, dag: datetime.date, start: datetime.date, fra: int) -> None:
        """Salling's madspild-varer i den valgte butik, som ekstra tilbud til planens første dage.
        Kun når der handles i dag eller i morgen - varerne holder sjældent længere."""
        self._madspild_dage = ""
        self._madspild_fejl = False
        self._madspild_fundet = None  # None: ikke hentet (slået fra, eller der handles ikke i dag/i morgen)
        if not self.madspild_aktiv or (dag - dt_util.now().date()).days > 1:
            return
        o = self.entry.options
        try:
            varer = await kilder.hent_salling_madspild(self.hass, o[CONF_SALLING_NOEGLE], o[CONF_SALLING_BUTIK])
        except Exception as e:  # noqa: BLE001 - planen laves uden madspild
            _LOGGER.warning("Madspild fra %s kunne ikke hentes: %s", self.butik_navn, e)
            # 401/403: nøglen har ikke fået adgang til Food Waste API - det skal brugeren vide.
            self._madspild_fejl = getattr(e, "status", None) in (401, 403)
            return
        varer = [v for v in varer if not IKKE_MAD.search(v["navn"])]
        self._madspild_fundet = len(varer)
        _LOGGER.info("Madspild i %s: %s madvarer", self.butik_navn, len(varer))
        _LOGGER.debug("Madspild-varer: %s", "; ".join(f"{v['navn']} ({v['pct']} %, {v['stk']} stk)" for v in varer))
        varer.sort(key=lambda v: -v["pct"])
        nu = dt_util.now().strftime("%H:%M")
        for v in varer[:MAKS_MADSPILD]:
            self.tilbud[f"madspild-{v['ean']}"] = {
                "navn": v["navn"], "str": "", "pris": v["pris"], "billede": v.get("billede"), "butik": self.butik,
                "madspild": {"ean": v["ean"], "foer": v["foer"], "pct": v["pct"], "stk": v["stk"], "til": v["til"],
                             "fryses": v["fryses"], "tjekket": nu, "udsolgt": False},
            }
        frie = {int(d) for d in self.regler.get("fri_dage") or []}
        dage = [i for i in range(fra, 7) if i not in frie][:MADSPILD_DAGE]
        self._madspild_dage = " og ".join(DAGE[i] for i in dage)

    @property
    def madspild_butik(self) -> dict[str, str]:
        """Butikken, madspild tjekkes i: den valgte, eller en anden man handler i i dag."""
        o = self.entry.options
        return self.plan.get("madspild_butik") or {"id": o.get(CONF_SALLING_BUTIK), "navn": o.get("salling_butik_navn") or ""}

    async def async_madspild_butikker(self) -> list[dict]:
        """Kædens butikker nær hjemmet, til "Handler i en anden butik i dag"."""
        brand, _, radius = SALLING[self.butik]
        o = self.entry.options
        butikker = await kilder.hent_salling_butikker(
            self.hass, o[CONF_SALLING_NOEGLE], brand, self.hass.config.latitude, self.hass.config.longitude, radius
        )
        nu = self.madspild_butik["id"]
        return [{**b, "valgt": b["id"] == nu, "egen": b["id"] == o.get(CONF_SALLING_BUTIK)} for b in butikker]

    async def async_skift_madspild_butik(self, butik_id: str, navn: str) -> None:
        """Handler i en anden butik i dag: madspild tjekkes dér. Varer, den butik ikke har, byttes til den
        almindelige vare og pris - retterne er de samme, og der bruges ingen AI."""
        if not self.salling_aktiv:
            raise HomeAssistantError("Kræver en Salling-nøgle")
        egen = butik_id == self.entry.options.get(CONF_SALLING_BUTIK)
        if egen:
            self.plan.pop("madspild_butik", None)
        else:
            self.plan["madspild_butik"] = {"id": butik_id, "navn": navn}
        await self.async_opdater_madspild()
        await self._gem()
        self.opdater()

    def _byttede(self) -> dict[str, str]:
        """Madspild-varer, der er byttet til den almindelige vare: {T:madspild-id: ean}. De kan komme tilbage."""
        ud = {}
        tilbud = self.plan.get("tilbud") or {}
        for ret in self.plan.get("retter") or []:
            for ing in ret.get("ingredienser", []):
                org = ing.get("madspild_original")
                if not org and ing.get("madspild_udsolgt"):
                    # Byttet før Madplan huskede den: find madspild-varen ud fra navnet.
                    org = next((f"T:{k}" for k, t in tilbud.items() if t.get("madspild")
                                and soeg.ligner(str(ing.get("navn", "")), t["navn"])), None)
                    if org:
                        ing["madspild_original"] = org
                if org and (t := tilbud.get(org[2:])):
                    ud[org] = (t.get("madspild") or {}).get("ean")
        return ud

    async def async_opdater_madspild(self) -> None:
        """Er madspild-varerne på listen stadig der? Tjekkes jævnligt, så man ved det, før man går ned.
        Byttede varer, der er kommet igen (eller findes i den butik, man nu handler i), kommer tilbage."""
        varer = [v for v in self.plan.get("varer", []) if v.get("madspild") and not v.get("kurv") and not v.get("hjemme")]
        byttede = self._byttede()
        if not (varer or byttede) or not self.salling_aktiv or self.optaget:
            _LOGGER.debug("%s: intet madspild-tjek (varer=%s, byttede=%s, salling=%s, optaget=%s)",
                          self.butik_navn, len(varer), len(byttede), self.salling_aktiv, self.optaget)
            return
        o = self.entry.options
        t0 = time.monotonic()
        try:
            async with asyncio.timeout(60):
                nu = {
                    v["ean"]: v
                    for v in await kilder.hent_salling_madspild(self.hass, o[CONF_SALLING_NOEGLE], self.madspild_butik["id"])
                }
        except Exception as e:  # noqa: BLE001 - prøver igen næste gang
            _LOGGER.warning("%s: madspild-tjek fejlede efter %.0f s: %r", self.butik_navn, time.monotonic() - t0, e)
            return
        _LOGGER.debug("%s: madspild hentet på %.1f s (%s varer)", self.butik_navn, time.monotonic() - t0, len(nu))
        tid = dt_util.now().strftime("%H:%M")
        tilbud = self.plan.get("tilbud") or {}
        udsolgt: set[str] = set()
        for v in varer:
            fundet = nu.get(v["madspild"]["ean"])
            v["madspild"] = m = {**v["madspild"], "tjekket": tid, "udsolgt": fundet is None, "stk": fundet["stk"] if fundet else 0}
            if (t := tilbud.get(v["key"][2:])) and t.get("madspild"):
                t["madspild"] = dict(m)
            if fundet is None:
                udsolgt.add(v["key"])
        tilbage = {k for k, ean in byttede.items() if ean in nu}
        for k in tilbage:
            fundet = nu[byttede[k]]
            tilbud[k[2:]]["madspild"] = {**tilbud[k[2:]]["madspild"], "tjekket": tid, "udsolgt": False, "stk": fundet["stk"],
                                         "pct": round(fundet.get("pct") or tilbud[k[2:]]["madspild"].get("pct") or 0)}
            tilbud[k[2:]]["pris"] = fundet.get("pris") or tilbud[k[2:]]["pris"]
        if udsolgt or tilbage or nu:
            await self._byt_madspild(udsolgt, tilbage, nu)
        await self._gem()
        self.opdater()
        _LOGGER.debug("%s: madspild-tjek færdigt kl. %s (%s udsolgt, %s tilbage)", self.butik_navn, tid, len(udsolgt), len(tilbage))

    async def _byt_madspild(self, udsolgt: set[str], tilbage: set[str], nu: dict[str, dict] | None = None) -> None:
        """Udsolgte madspild-varer byttes til den almindelige vare med dens rigtige pris - og kommer tilbage,
        når de er der igen. Nye madspild-varer, der passer til ugens retter, sættes ind. Ingen AI."""
        async with self._laas:
            nye = await self.hass.async_add_executor_job(self._match_madspild, nu or {}) if nu else 0
            if not (udsolgt or tilbage or nye):
                return
            for ret in self.plan.get("retter") or []:
                for ing in ret.get("ingredienser", []):
                    if ing.get("vare") in udsolgt:
                        ing["madspild_original"] = ing["vare"]
                        ing["vare"] = f"S:{ing.get('navn', '')}"
                        ing["madspild_udsolgt"] = True
                    elif ing.get("madspild_original") in tilbage:
                        ing["vare"] = ing.pop("madspild_original")
                        ing.pop("madspild_udsolgt", None)
                if ret.get("hovedvare") in udsolgt:
                    ret["hovedvare_original"] = ret["hovedvare"]
                    ret["hovedvare"] = None
                elif ret.get("hovedvare_original") in tilbage:
                    ret["hovedvare"] = ret.pop("hovedvare_original")
            start = datetime.date.fromisoformat(self.plan["start"])
            await self._hent_data(start, None)
            await self.hass.async_add_executor_job(self._find_varer, self.plan["retter"], start)
            self._beregn()
            self.plan["salling_priser"] = self._salling_priser
            _LOGGER.info("Madspild: udsolgt %s, tilbage %s, %s nye", ", ".join(sorted(udsolgt)) or "-",
                         ", ".join(sorted(tilbage)) or "-", nye)

    def _match_madspild(self, nu: dict[str, dict]) -> int:
        """Butikkens madspild, der passer til ugens retter (fx hakket oksekød til tacos), sættes ind i stedet for
        den almindelige vare - kun når den er billigere, i dag og i morgen (kød og fisk også senere, de fryses).
        Kører uden for event loop (vareopslag)."""
        tilbud = self.plan.setdefault("tilbud", {})
        retter = self.plan.get("retter") or []
        brugt = {str(i.get("vare"))[len("T:madspild-"):] for r in retter for i in r.get("ingredienser", [])
                 if str(i.get("vare") or "").startswith("T:madspild-")}
        brugt |= {str(i.get("madspild_original"))[len("T:madspild-"):] for r in retter for i in r.get("ingredienser", [])
                  if i.get("madspild_original")}
        katalog = {
            ean: {"navn": v["navn"], "str": "", "billede": v.get("billede")}
            for ean, v in nu.items()
            if ean not in brugt and not IKKE_MAD.search(v["navn"]) and not soeg.IKKE_AFTENSMAD.search(v["navn"])
        }
        if not katalog:
            return 0
        laast = {v["key"] for v in self.plan.get("varer", []) if v.get("kurv") or v.get("hjemme")}
        forbudt = [(o, g, True) for o, g in allergener.opdel(list(self.regler.get("allergier") or []))]
        forbudt += [(o, g, False) for o, g in allergener.opdel(list(self.regler.get("undgaa") or []))]
        start = datetime.date.fromisoformat(self.plan["start"])
        idag = dt_util.now().date()
        tid = dt_util.now().strftime("%H:%M")
        nye = 0
        for i, ret in enumerate(retter):
            dato = start + datetime.timedelta(days=i)
            dage = (dato - idag).days
            if ret.get("fjernet") or ret.get("rester_fra") is not None or dage < 0:
                continue
            for ing in ret.get("ingredienser", []):
                v = str(ing.get("vare") or "")
                if not katalog or v.startswith("T:madspild-") or ing.get("madspild_original") or v in laast or _basis(ing):
                    continue
                ean = soeg.find_vare(katalog, str(ing.get("navn") or ""), dato, None, True, pris=lambda e, _v: nu[e]["pris"])
                if not ean:
                    continue
                md = nu[ean]
                if dage > 1 and not md.get("fryses"):
                    continue
                if any(allergener.rammer(md["navn"], g) if g else _indeholder(md["navn"].lower(), o, a) for o, g, a in forbudt):
                    continue  # bryder en allergi eller noget, familien ikke vil have
                navn_l = str(ing.get("navn") or "").lower()
                if any(m in navn_l and m not in md["navn"].lower() for m in ("glutenfri", "laktosefri", "økologisk")):
                    continue  # retten skal bruge en fri eller økologisk variant
                nuv = self._slaa_op(v, start)
                if nuv and nuv[2] and nuv[2] <= md["pris"]:
                    continue  # den almindelige er lige så billig
                tilbud[f"madspild-{ean}"] = {
                    "navn": md["navn"], "str": "", "pris": md["pris"], "billede": md.get("billede"), "butik": self.butik,
                    "madspild": {"ean": ean, "foer": md.get("foer"), "pct": md.get("pct"), "stk": md.get("stk"),
                                 "til": md.get("til"), "fryses": md.get("fryses"), "tjekket": tid, "udsolgt": False},
                }
                ing["vare"] = f"T:madspild-{ean}"
                ing["madspild_fundet"] = True
                del katalog[ean]
                nye += 1
        return nye

    async def _hent_salling(self) -> None:
        """Kædens katalog fra Salling (gemt en uge). Fejler det, bruges REMA's katalog som før."""
        brand, feed, _ = SALLING[self.butik]
        gemt = await self._salling_store.async_load() or {}
        if gemt.get("hentet") and time.time() - gemt["hentet"] < KATALOG_MAX_ALDER and gemt.get("varer"):
            self.salling = gemt["varer"]
            return
        try:
            self.salling = await kilder.hent_salling_katalog(self.hass, self.entry.options[CONF_SALLING_NOEGLE], feed)
            await self._salling_store.async_save({"hentet": time.time(), "varer": self.salling})
        except Exception as e:  # noqa: BLE001
            _LOGGER.warning("Salling-katalog for %s kunne ikke hentes - bruger ca.-priser: %s", self.butik_navn, e)
            self.salling = gemt.get("varer") or {}
            self._salling_fejl = True

    async def _spoerg(self, opgave: str, byg: Callable[[bool], str]) -> dict:
        """Spørg med navnelisten; bliver svaret for langt, så én gang til uden (som før listen kom).

        Prompten bygges uden for HA's event loop: med andre butikker slår sammenligningen hver vare op i alle
        butikkers tilbud, og det kan tage mærkbar tid (især på en Raspberry Pi)."""
        try:
            instruktioner = await self.hass.async_add_executor_job(byg, True)
            return await self._spoerg_ai(opgave, instruktioner)
        except ForLangtSvar:
            _LOGGER.warning("%s: svaret blev for langt - prøver uden navnelisten", opgave)
            instruktioner = await self.hass.async_add_executor_job(byg, False)
            return await self._spoerg_ai(opgave, instruktioner + "\nHold svaret ekstra kort.")

    def _ai_navn(self, entity_id: str | None) -> str | None:
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        return (st.attributes.get("friendly_name") if st else None) or entity_id

    def _ai_raekke(self) -> list[str]:
        """Den valgte AI først; svarer den ikke, prøves de andre AI-opgaver i Home Assistant (en anden model har
        sin egen gratis kvote)."""
        valgt = self.entry.options.get(CONF_AI_ENTITY)
        if not valgt:
            return []  # uden AI: Madplans egne retter (retbank.py)
        andre = [s.entity_id for s in self.hass.states.async_all("ai_task") if s.entity_id != valgt and s.state != "unavailable"]
        return [valgt, *sorted(andre)]

    @property
    def har_ai(self) -> bool:
        """Er der valgt en AI? Uden laves madplanen af Madplans egne retter."""
        return bool(self.entry.options.get(CONF_AI_ENTITY))

    @property
    def kilde(self) -> str:
        """Hvordan retterne vælges: "uden" (samlingen), "blandet" (5 kendte + 2 nye fra AI'en) eller "ai".
        Ikke valgt endnu: blandet, når der er en AI - ellers uden."""
        if not self.har_ai:
            return "uden"
        k = self.regler.get("kilde")
        return k if k in ("uden", "blandet", "ai") else "blandet"

    @property
    def ai_tjek_til(self) -> bool:
        """Tjekker AI'en den færdige plan? Til som standard ved blandet og kun AI; valgfrit uden AI."""
        if not self.har_ai:
            return False
        v = self.regler.get("ai_tjek")
        return self.kilde != "uden" if v is None else bool(v)

    def _ai_dage(self, dage: list[int]) -> list[int]:
        """Blandet: de to dage, AI'en laver nye retter til - spredt over ugen (ikke faste dage)."""
        faste = {int(f["dag"]) for f in self.regler.get("faste_dage") or [] if str(f.get("dag", "")).isdigit()}
        fri = [d for d in dage if d not in faste]
        if len(fri) < 3:
            return []
        return [fri[len(fri) // 3], fri[(2 * len(fri)) // 3]]

    async def _blandet(self, dage: list[int], start: datetime.date, undgaa: list[str], byg: Callable) -> dict:
        """Blandet: kendte retter fra samlingen (og hjemmets lærte) og to nye fra AI'en. AI'en får kun de to dage og
        de andre retter at undgå. Varer og priser findes af Madplan selv - også til AI'ens retter."""
        ai_dage = self._ai_dage(dage)
        andre = [d for d in dage if d not in ai_dage]
        kendte = await self.hass.async_add_executor_job(self._samlingens_retter, andre, start, undgaa)
        if not ai_dage:
            return {"retter": kendte, "fra_samlingen": True}
        self._status("Vælger kendte retter og to nye fra AI'en …")
        brugt = {str(i.get("vare"))[2:] for r in kendte for i in r.get("ingredienser") or [] if str(i.get("vare", "")).startswith("T:")}
        ledige = [t["navn"] for tid, t in self.tilbud.items() if tid not in brugt and t.get("pris") and not t.get("madspild")
                  and not soeg.IKKE_AFTENSMAD.search(str(t.get("navn") or ""))][:40]
        instr = byg(ai_dage, False, [r["navn"] for r in kendte]) + (
            f"Byg helst de {len(ai_dage)} retter på disse tilbud, som ugens andre retter ikke bruger: {'; '.join(ledige)}.\n"
            if ledige else "")
        svar = await self._spoerg("Madplan blandet", lambda liste: instr + self._vare_tekst(liste))
        nye = list(svar.get("retter") or [])[: len(ai_dage)]
        if len(nye) < len(ai_dage):
            raise AISvarerIkke(f"AI gav kun {len(nye)} af {len(ai_dage)} retter")
        nye = await self._tjek_opskrifter(nye)
        tb = retbank.Tilbud(self.tilbud, self._laerte_tilbud())
        for r in nye:
            r["fra_ai"] = True
            for i in r.get("ingredienser") or []:
                if not i.get("basis"):  # Madplans egen matchning - aldrig AI'ens varevalg
                    tid = tb.find(str(i.get("navn") or ""))
                    i["vare"], i["pakke"] = (f"T:{tid}" if tid else f"S:{str(i.get('navn') or '').strip().lower()}"), 0
        # AI'ens retter tæller med i proteinreglen: en kendt ret med samme protein en 3. gang byttes
        for k_i, r in enumerate(kendte):
            p = retbank.protein(r)
            if p != "vegetar" and sum(1 for x in [*kendte, *nye] if retbank.protein(x) == p) > retbank.MAKS_SAMME_PROTEIN \
                    and not r.get("min_ret"):
                andre_r = [x for j, x in enumerate(kendte) if j != k_i] + nye
                ny = await self.hass.async_add_executor_job(lambda: retbank.vaelg(
                    [andre[k_i] if k_i < len(andre) else andre[-1]], start, self.regler, self.tilbud,
                    [*undgaa, *(x["navn"] for x in [*kendte, *nye])], _indeholder, kr_pr=self._kr_pr(start),
                    retter=self._laerte_retter(), laert=self._laerte_tilbud(), rettype=_rettype_uge, bonus=self._bonus(),
                    uge=andre_r))
                if ny:
                    kendte[k_i] = ny[0]
        kendt, ai = iter(kendte), iter(nye)
        return {"retter": [next(ai) if d in ai_dage else next(kendt) for d in dage], "blandet": True}

    def _samlingens_retter(self, dage: list[int], start: datetime.date, undgaa: list[str]) -> list[dict]:
        """Ugens retter fra Madplans egen samling - plus 1-3 af familiens egne opskrifter (Mine retter), som AI'en
        ellers tager med (kører i en executor: samlingen læses og tilbuddene slås op)."""
        fravalgt = list(self.plan.get("fravalgt") or [])
        hyppighed = self.regler.get("mine_hyppighed", "nogle")
        nylig = {u.lower() for u in undgaa}
        # "Ofte": familiens egne retter må gerne komme igen - de andre tidligst efter gentag_uger
        mine = [m for m in self.mine_retter if m.get("aktiv", True) and (hyppighed == "ofte" or m["navn"].lower() not in nylig)
                ] if hyppighed != "aldrig" else []
        antal_mine = min(len(mine), len(dage) - 1, 2 if hyppighed == "ofte" else 1) if mine else 0
        egne = random.sample(mine, antal_mine) if antal_mine > 0 else []
        dage_samling = dage[: len(dage) - len(egne)]
        retter = retbank.vaelg(dage_samling, start, self.regler, self.tilbud, [*undgaa, *fravalgt], _indeholder,
                               kr_pr=self._kr_pr(start), retter=self._laerte_retter(), laert=self._laerte_tilbud(),
                               rettype=_rettype_uge, bonus=self._bonus())
        ud = retter + [retbank.min_ret_til_ai(m, _linjer) for m in egne]
        random.shuffle(ud)
        return ud

    def _bonus(self) -> Callable[[dict], float]:
        """Point til retter, der bruger det, I har (Det har vi / fryser og skab), og ugens madspild-varer."""
        madspild = [str(t.get("navn") or "") for t in self.tilbud.values() if t.get("madspild")]
        cache: dict[str, float] = {}

        def vaerdi(navn: str) -> float:
            if navn not in cache:
                cache[navn] = (2.5 if self._fra_beholdning(navn, streng=True) else 0.0) + (
                    2.0 if any(retbank.passer(navn, m) for m in madspild) else 0.0)
            return cache[navn]

        return lambda r: sum(vaerdi(str(i.get("navn") or "")) for i in r.get("ingredienser") or [] if not i.get("basis"))

    def _kr_pr(self, dato: datetime.date) -> Callable[[str, str], float | None] | None:
        """Butikkens pris pr. g/ml/stk for en ingrediens (REMA's katalog, lokalt) - til at vælge billige retter uden AI."""
        if not self.katalog:
            return None
        if getattr(self, "_kr_cache", (None,))[0] is not self.katalog:
            self._kr_cache = (self.katalog, [(vid, str(v.get("navn") or "").lower()) for vid, v in self.katalog.items()], {})
        _, navne, cache = self._kr_cache  # huskes, til kataloget hentes igen

        def kr_pr(navn: str, enhed: str) -> float | None:
            if (navn, enhed) not in cache:
                kr = None
                try:
                    # kun varer med navneordet i navnet - hurtigt nok til alle samlingens retter
                    ord_ = re.findall(r"[a-zæøåé]{3,}", navn.lower())
                    noegle = ord_[-1][:5] if ord_ else ""
                    del_ = {vid: self.katalog[vid] for vid, n in navne if noegle and noegle in n}
                    vid = soeg.find_vare(del_, navn, dato, None, True) if del_ else None
                    v = self.katalog.get(vid) if vid else None
                    if v and (pris := kilder.rema_pris(v, dato)) and (s_ := soeg.stoerrelse(v.get("str", ""))):
                        kr = retbank._om(pris / s_[0], s_[1], enhed, navn)
                except Exception:  # noqa: BLE001 - kun et skøn til valget af retter
                    kr = None
                if kr is None and (g := naering.gram(navn, 1.0, enhed)):
                    # butikken har den ikke under det navn: samme skøn som på indkøbslisten (kr pr. kg)
                    n_ = navn.lower()
                    kr = next((v for m_, v in _SKOEN if re.search(m_, n_)), 30) / 1000 * g
                cache[(navn, enhed)] = kr
            return cache[(navn, enhed)]

        return kr_pr

    async def _ai_kald(self, ai: str, opgave: str, instruktioner: str) -> dict:
        async with self._ai_laas:
            svar = await self.hass.services.async_call(
                "ai_task",
                "generate_data",
                {"entity_id": ai, "task_name": opgave, "instructions": instruktioner},
                blocking=True,
                return_response=True,
            )
        if data := (svar or {}).get("data"):
            return _parse_json(data)
        raise ValueError("tomt svar")

    async def _spoerg_ai(self, opgave: str, instruktioner: str) -> dict:
        """Kalder ai_task; prøver igen ved travlhed (503/429) og derefter en anden AI. Hvert forsøg er et kald."""
        sidste_fejl = ""
        raekke = self._ai_raekke()
        if not raekke:
            raise AISvarerIkke("Det kræver en AI - vælg en under Konfigurer (madplanen virker også uden)")
        for nr, ai in enumerate(raekke):
            for forsoeg in range(3 if nr == 0 else 1):
                try:
                    ud = await self._ai_kald(ai, opgave, instruktioner)
                    self.ai_brugt = ai if nr else None  # vises i planen, når en anden AI tog over
                    return ud
                except (HomeAssistantError, ValueError) as e:
                    sidste_fejl = str(e)
                if "MAX_TOKENS" in sidste_fejl.upper():
                    # Et for langt svar bliver ikke kortere af at spørge igen - kalderen deler opgaven op.
                    _LOGGER.warning("%s: svaret blev for langt (%s)", ai, sidste_fejl[:150])
                    raise ForLangtSvar("AI'ens svar blev for langt – sæt 'Maksimale tokens' op i AI-integrationen og prøv igen")
                if re.search(r"per.?day|PerDay", sidste_fejl):
                    _LOGGER.warning("%s: dagskvoten er brugt op", ai)
                    break  # nye forsøg ville bare bruge af morgendagens kvote - næste AI
                _LOGGER.warning("AI-forsøg %s med %s fejlede: %s", forsoeg + 1, ai, sidste_fejl[:200])
                if forsoeg < (2 if nr == 0 else 0):
                    # Kvoten pr. minut (429) nulstilles efter et minut; ved travlhed (503) ventes længere og længere.
                    kvote = re.search(r"429|quota|resource.?exhausted|rate.?limit", sidste_fejl, re.I)
                    await asyncio.sleep(65 if kvote else 30 + forsoeg * 30)
        if re.search(r"per.?day|PerDay", sidste_fejl):
            raise AISvarerIkke("AI'ens gratis dagskvote er brugt op – prøv igen i morgen")
        raise AISvarerIkke(f"AI svarede ikke: {sidste_fejl[:150]}")

    def _vare_tekst(self, liste: bool = True, aftensmad: bool = True) -> str:
        """Ugens tilbud og REMA's navne på basisvarerne. Pris og størrelse slås op bagefter.

        Uden liste (reserveforsøget efter et for langt svar) sendes også højst 150 tilbud."""
        tilbud = [
            (tid, t) for tid, t in self.tilbud.items()
            if not t.get("madspild") and not (aftensmad and soeg.IKKE_AFTENSMAD.search(t["navn"]))
        ]
        madspild = [
            (tid, t) for tid, t in self.tilbud.items()
            if t.get("madspild") and not t["madspild"].get("udsolgt") and not soeg.IKKE_AFTENSMAD.search(t["navn"])
        ]
        if not liste:
            tilbud = tilbud[:150]
        linjer = []
        for butik in [self.butik, *self.ekstra_butikker]:
            egne = [(tid, t) for tid, t in tilbud if t.get("butik", self.butik) == butik]
            if not egne:
                continue
            anden = "" if butik == self.butik else " – ANDEN BUTIK"
            linjer += ["" if linjer else None, f"TILBUD I {BUTIKKER[butik][0].upper()}{anden} (id|vare|størrelse|pris kr):"]
            linjer += [f"T:{tid}|{t['navn']}|{t['str']}|{t['pris']}" for tid, t in egne]
        linjer = [x for x in linjer if x is not None]
        if aftensmad and madspild and getattr(self, "_madspild_dage", ""):
            linjer += [
                "",
                f"MADSPILD I {BUTIKKER[self.butik][0].upper()} – ekstra nedsat, kort dato, få stk. Familien VIL gerne bruge dem: "
                f"byg mindst 1 (gerne 2) af retterne {self._madspild_dage} op om en af disse varer, og skriv dens T:-id "
                "som vare. Varer mærket FRYS (kød/fisk) må også bruges senere i ugen (de fryses samme dag). "
                "Brug ikke flere, end der er stk. (id|vare|pris kr|før kr|stk):",
            ]
            linjer += [
                f"T:{tid}|{t['navn']}|{t['pris']}|{t['madspild']['foer'] or ''}|{t['madspild']['stk']}"
                + ("|FRYS" if t["madspild"]["fryses"] else "")
                for tid, t in madspild
            ]
        if self.ekstra_butikker:
            linjer += self._sammenligning(tilbud)
        if liste and self._navne:
            linjer += ["", "ALMINDELIGE VARER (skriv 'S:' + et navn præcis som her):"]
            linjer.append("; ".join(self._navne))
        return "\n".join(linjer)

    def _find_vare(self, vare: Any, dato: datetime.date, behov: tuple[float, str] | None, kun_mad: bool = True) -> str:
        """'S:søgeord' -> 'R:id' på den billigste passende vare. Andet (og søgeord uden fund) gives tilbage."""
        v = str(vare or "").strip()
        if not v.startswith("S:"):
            return v
        if self.salling and (
            vid := soeg.find_vare(self.salling, v[2:], dato, behov, kun_mad, pris=lambda e, _v: self._salling_pris(e))
        ):
            return f"N:{vid}"
        if vid := self._laert_vare(v[2:], dato, behov, kun_mad):
            return f"R:{vid}"  # samme vare, som AI'en valgte sidst
        if vid := soeg.find_vare(self.katalog, v[2:], dato, behov, kun_mad):
            return f"R:{vid}"
        return "S:" + v[2:].strip().lower()

    def _fra_beholdning(self, navn: str, streng: bool = False) -> str | None:
        """Beholdningens vare, der passer til AI'ens 'H:navn' ("10 kg hakket oksekød" for "hakket oksekød"), i små bogstaver."""
        n = re.sub(r"\s+", " ", str(navn or "")).strip().lower()
        if not n:
            return None
        varer = [v for v in (beholdning_vare(linje) for linje in self.regler.get("beholdning") or []) if v]
        # Aldrig et andet dyr: "hakket kylling" er ikke "hakket oksekød", selv om begge er hakket.
        varer = [v for v in varer if not (_dyr(v) and _dyr(n) and _dyr(v) != _dyr(n))]
        # streng (en vare, AI'en ville købe): "hakket kylling" er jeres "hakket kyllingekød", men "kylling" alene er ikke
        for passer in (lambda v: v == n, lambda v: v in n or n in v and (not streng or len(n.split()) > 1),
                       lambda v: not streng and soeg.ligner(_kerne(n), _kerne(v))):
            if hit := next((v for v in varer if passer(v)), None):
                return hit
        return None

    def _find_varer(self, retter: list[dict], dato: datetime.date, personer: int | None = None) -> None:
        """Slår AI'ens søgeord op for hele ugen på én gang, så samme vare bliver samme produkt,
        og pakningen vælges efter den samlede mængde."""
        for ret in retter:
            rens_ret(ret, lambda v: (self.tilbud.get(v[2:]) if v.startswith("T:") else
                                     self.katalog.get(v[2:]) if v.startswith("R:") else None))
            self._byt_allergener(ret)
            _ret_slags(ret)
            for ing in ret.get("ingredienser", []):
                # AI'en giver af og til et forkert tilbuds-id (fx clementiner til nudler) - så søges der i stedet.
                v = str(ing.get("vare") or "")
                t = self.tilbud.get(v[2:]) if v.startswith("T:") else None
                if v.startswith("T:") and not (t and soeg.ligner(str(ing.get("navn", "")), t["navn"])):
                    ing["vare"] = f"S:{ing.get('navn', '')}"
                elif v[:2].upper() == "H:":
                    # Kun det, der står i beholdningen - ellers købes det som en almindelig vare.
                    egen = self._fra_beholdning(v[2:])
                    ing["vare"] = f"H:{egen}" if egen else f"S:{v[2:].strip() or ing.get('navn', '')}"
        mgd: dict[str, dict[str, float]] = {}
        for ret in retter:
            for ing in ret.get("ingredienser", []):
                if str(ing.get("vare") or "").startswith("S:"):
                    try:
                        m = float(ing.get("pr_person") or 0) * (personer or self.personer)
                    except (TypeError, ValueError):
                        m = 0.0
                    e = mgd.setdefault(_soege_noegle(ing["vare"]), {})
                    e[ing.get("enhed", "")] = e.get(ing.get("enhed", ""), 0.0) + m
        fundet = {}
        for v, enheder in mgd.items():
            enhed, m = max(enheder.items(), key=lambda x: x[1])
            fundet[v] = self._find_vare(v, dato, (m, enhed) if enhed in ("g", "ml", "stk") else None)
        for ret in retter:
            for ing in ret.get("ingredienser", []):
                v = _soege_noegle(ing.get("vare"))
                if v not in fundet:
                    continue
                if ing.get("byttet") and not self._er_fri_vare(fundet[v], v[2:], dato):
                    continue  # butikken har ikke den frie variant - bliver stående som søgeord (ca.-pris ukendt)
                ing["soeg"], ing["vare"] = v[2:], fundet[v]
        # Den rigtige pakningsstørrelse frem for AI'ens gæt - både for tilbud og katalogvarer.
        for ret in retter:
            for ing in ret.get("ingredienser", []):
                v = str(ing.get("vare") or "")
                kilde = {"T": self.tilbud, "R": self.katalog, "N": self.salling}.get(v[:1]) if v[1:2] == ":" else None
                vare = kilde.get(v[2:]) if kilde is not None else None
                s = soeg.stoerrelse(vare["str"]) if vare else None
                ing.pop("pakke_ukendt", None)
                vaegt = soeg.stk_vaegt(ing.get("navn", ""))
                if s and s[1] == ing.get("enhed"):
                    ing["pakke"] = s[0]
                elif s and s[1] == "g" and ing.get("enhed") == "stk" and vaegt:
                    ing["pakke"] = round(s[0] / vaegt, 1)  # fx 1 kg løg ≈ 8 stk
                elif s and s[1] == "stk" and ing.get("enhed") == "g" and vaegt:
                    ing["pakke"] = s[0] * vaegt  # fx 1 spidskål ≈ 800 g
                elif s and ing.get("enhed") in ("g", "ml", "stk"):
                    # Kan ikke regnes om (fx gram mod en vare pr. stk): AI'ens gæt kan være helt skævt,
                    # så regn med én pakning pr. ret i stedet.
                    ing["pakke_ukendt"] = True
            hv = str(ret.get("hovedvare") or "").strip()
            if hv.startswith("S:"):
                ret["hovedvare"] = fundet.get(_soege_noegle(hv)) or self._find_vare(hv, dato, None)
            self._find_billede(ret, dato)
            # Madspild: den almindelige vare, hvis der er færre på lager, end retten skal bruge.
            for ing in ret.get("ingredienser", []):
                if str(ing.get("vare") or "").startswith("T:madspild-"):
                    ing["reserve"] = self._find_vare(f"S:{ing.get('navn', '')}", dato, None)

    def _billede(self, ret: dict, dato: datetime.date) -> str | None:
        hv = self._slaa_op(ret.get("hovedvare"), dato)
        if hv and _godt_billede(hv[3]):
            return hv[3]
        reserve = self._slaa_op(ret.get("billede_vare"), dato)
        return reserve[3] if reserve and _godt_billede(reserve[3]) else None

    def _find_billede(self, ret: dict, dato: datetime.date) -> None:
        """Har hovedvaren intet billede (fx madspild), så et billede af samme slags vare fra kataloget."""
        ret.pop("billede_vare", None)
        info = self._slaa_op(ret.get("hovedvare"), dato)
        if info and _godt_billede(info[3]):
            return
        navne = ([info[0]] if info else []) + [str(i.get("navn") or "") for i in ret.get("ingredienser", [])[:3]]
        for navn in filter(None, navne):
            vid = self._find_vare(f"S:{navn}", dato, None)
            if (i2 := self._slaa_op(vid, dato)) and _godt_billede(i2[3]):
                ret["billede_vare"] = vid
                return

    def _byt_allergener(self, ret: dict) -> None:
        """Bytter varer, der bryder en allergi, til en fri variant (pasta -> glutenfri pasta) uden AI-kald."""
        grupper = [(o, g) for o, g in allergener.opdel(self.regler["allergier"]) if g]
        for ing in ret.get("ingredienser", []):
            if not isinstance(ing, dict):
                continue
            for allergi, g in grupper:
                if ny := allergener.byt(str(ing.get("navn", "")), allergi, g):
                    _LOGGER.debug("Allergi: %s byttes til %s", ing.get("navn"), ny)
                    ing["navn"], ing["vare"], ing["byttet"] = ny, f"S:{ny}", True

    def _er_fri_vare(self, vare_id: Any, soegeord: str, dato: datetime.date) -> bool:
        """Er den fundne vare også fri for det (står 'glutenfri'/'laktosefri' i navnet)?"""
        fri = [m for m in ("glutenfri", "laktosefri") if m in soegeord.lower()]
        if not fri:
            return True
        info = self._slaa_op(vare_id, dato)
        tekst = " ".join(str(x) for x in info[:2]).lower() if info else ""
        return all(m in tekst or (m == "laktosefri" and "lactofree" in tekst) for m in fri)

    def _allergi_dage(self) -> list[int]:
        """Dage (1-7), hvor planen stadig bryder en allergi."""
        dage = []
        for i, ret in enumerate(self.plan.get("retter") or []):
            if ret.get("fjernet") or ret.get("rester_fra") is not None:
                continue
            ing = [str(x.get("navn", "")) for x in ret.get("ingredienser", []) if isinstance(x, dict)]
            tekst = " ".join([ret.get("navn", "")] + ing).lower()
            for o, g in allergener.opdel(self.regler["allergier"]):
                if (g and any(allergener.rammer(v, g) for v in ing or [ret.get("navn", "")])) or (
                    not g and _indeholder(tekst, o, True)
                ):
                    dage.append(i + 1)
                    break
        return dage

    @property
    def er_rema(self) -> bool:
        return self.butik == "rema1000"

    @property
    def salling_aktiv(self) -> bool:
        o = self.entry.options
        return self.butik in SALLING and bool(o.get(CONF_SALLING_NOEGLE)) and bool(o.get(CONF_SALLING_BUTIK))

    def _ca(self, vare_id: str) -> bool:
        """Cirkapris: REMA's katalogpris brugt i en anden kæde (ikke tilbud, ikke Salling, ikke ukendt)."""
        return str(vare_id).startswith("R:") and not self.er_rema

    def _salling_pris(self, ean: str) -> float | None:
        """Pris i den valgte butik. Kaldes fra en baggrundstråd under vareopslaget; fejl giver ca.-pris."""
        if ean not in self._salling_priser:
            o = self.entry.options
            try:
                self._salling_priser[ean] = asyncio.run_coroutine_threadsafe(
                    kilder.hent_salling_pris(self.hass, o[CONF_SALLING_NOEGLE], ean, o[CONF_SALLING_BUTIK]),
                    self.hass.loop,
                ).result(30)
            except Exception as e:  # noqa: BLE001 - falder tilbage til REMA's ca.-pris
                _LOGGER.warning("Salling-pris for %s kunne ikke hentes: %s", ean, e)
                self._salling_fejl = True
                return None
        return self._salling_priser[ean]

    def _alle_butikker(self) -> str:
        navne = [self.butik_navn, *(BUTIKKER[b][0] for b in self.ekstra_butikker[:MAKS_EKSTRA_BUTIKKER])]
        return navne[0] if len(navne) == 1 else ", ".join(navne[:-1]) + " og " + navne[-1]

    def _flere_butikker(self) -> str:
        if not self.ekstra_butikker:
            return ""
        return (
            f"FLERE BUTIKKER: Familien handler i {self._alle_butikker()}, og butikkerne er ligestillede. Familien vil "
            "gerne spare: sammenlign aktivt kød, fisk, grønt og mejerivarer på tværs af butikkerne (se SAMMENLIGNING "
            "nederst) og vælg den billigste, når forskellen er mærkbar. Saml indkøbet: en butik bruges kun, hvis I "
            f"køber mindst {self._min_varer} forskellige varer der – så vælg hellere flere gode tilbud fra samme butik. "
            f"Varer, der ikke er på tilbud (S:), købes i {self.butik_navn}.\n"
        )

    def _sammenligning(self, tilbud: list[tuple[str, dict]]) -> list[str]:
        """Kilopris for de vigtigste varer på tværs af butikkerne, så AI'en kan se, hvor det kan betale sig."""
        dato = dt_util.now().date()
        linjer = []
        for vare in SAMMENLIGN:
            bud = []
            for butik in [self.butik, *self.ekstra_butikker[:MAKS_EKSTRA_BUTIKKER]]:
                egne = {tid: t for tid, t in tilbud if t.get("butik", self.butik) == butik and t.get("pris")}

                def enhedspris(tid: str, t: dict) -> float | None:
                    s = soeg.stoerrelse(t["str"])
                    return float(t["pris"]) / s[0] * (1 if s[1] == "stk" else 1000) if s else None

                if (tid := soeg.find_vare(egne, vare, dato, pris=enhedspris)) and (p := enhedspris(tid, egne[tid])):
                    enhed = "stk" if soeg.stoerrelse(egne[tid]["str"])[1] == "stk" else "kg"
                    bud.append((p, BUTIKKER[butik][0], tid, enhed))
            if len(bud) > 1 and len({b[3] for b in bud}) == 1:
                bud.sort()
                linjer.append(f"{vare}: " + ", ".join(f"{b} {p:.0f} kr/{e} (T:{tid})" for p, b, tid, e in bud))
        if not linjer:
            return []
        return ["", "SAMMENLIGNING – billigste tilbud pr. kg/stk i hver butik (brug det billigste, når forskellen er "
                "mærkbar):", *linjer[:14]]

    def _billigere_andre_steder(self, retter: list[dict], dato: datetime.date) -> None:
        """Byt en vare til samme slags tilbud i en anden valgt butik, når det er mindst 10 % billigere pr. kg/stk.
        AI'en er forsigtig med andre butikker; her sammenligner koden selv. Bagefter samles indkøbet igen."""

        def kilopris(vare_id: str) -> tuple[float, str] | None:
            info = self._slaa_op(vare_id, dato)
            s = soeg.stoerrelse(info[1]) if info else None
            return (info[2] / s[0], s[1]) if info and s and info[2] else None

        andre = {
            b: {tid: t for tid, t in self.tilbud.items() if t.get("butik") == b and t.get("pris")}
            for b in self.ekstra_butikker[:MAKS_EKSTRA_BUTIKKER]
        }
        byttet = 0
        for ret in retter:
            for ing in ret.get("ingredienser", []):
                v = str(ing.get("vare") or "")
                if _basis(ing) or self._anden_butik(v) or not (nu := kilopris(v)):
                    continue
                bedst = None
                for egne in andre.values():

                    def pris(tid: str, t: dict) -> float | None:
                        s = soeg.stoerrelse(t["str"])
                        return float(t["pris"]) / s[0] if s and s[1] == nu[1] else None

                    tid = soeg.find_vare(egne, str(ing.get("navn", "")), dato, pris=pris)
                    if tid and soeg.samme_vare(str(ing.get("navn", "")), egne[tid]["navn"]) and (p := pris(tid, egne[tid])):
                        if p <= nu[0] * (1 - MIN_BESPARELSE) and (bedst is None or p < bedst[0]):
                            bedst = (p, tid)
                if bedst:
                    ing["_foer"] = (v, ing.get("pakke"))
                    ing["vare"] = f"T:{bedst[1]}"
                    s = soeg.stoerrelse(self.tilbud[bedst[1]]["str"])
                    if s and s[1] == ing.get("enhed"):
                        ing["pakke"] = s[0]
                    byttet += 1
        if byttet:
            _LOGGER.info("%s varer er billigere i en anden butik", byttet)
        # En butik med under 3 varer er ikke turen værd: byttede varer går tilbage.
        pr_butik: dict[str, set[str]] = {}
        for ret in retter:
            for ing in ret.get("ingredienser", []):
                if self._anden_butik(v := str(ing.get("vare") or "")):
                    pr_butik.setdefault(self.tilbud[v[2:]]["butik"], set()).add(v)
        for ret in retter:
            for ing in ret.get("ingredienser", []):
                v = str(ing.get("vare") or "")
                if "_foer" in ing and len(pr_butik.get(self.tilbud.get(v[2:], {}).get("butik"), ())) < self._min_varer:
                    ing["vare"], ing["pakke"] = ing["_foer"]
                ing.pop("_foer", None)

    @property
    def _min_varer(self) -> int:
        """Mindst så mange varer, før en ekstra butik bruges. 1 = ingen grænse (og ingen advarsel)."""
        return max(1, int(self.regler.get("min_varer_ekstra", MIN_PR_BUTIK)))

    def _saml_butikker(self, retter: list[dict]) -> None:
        """En tur i en anden butik for 1-2 varer er ikke det værd: de varer købes i hovedbutikken i stedet.
        Kører i koden efter AI'en, så det ikke koster ekstra kald."""
        pr_butik: dict[str, set[str]] = {}
        for ret in retter:
            for ing in ret.get("ingredienser", []):
                v = str(ing.get("vare") or "")
                if self._anden_butik(v):
                    pr_butik.setdefault(self.tilbud[v[2:]]["butik"], set()).add(v)
        for butik, varer in pr_butik.items():
            if len(varer) >= self._min_varer:
                continue
            _LOGGER.info("Kun %s vare(r) fra %s - købes i %s i stedet", len(varer), BUTIKKER[butik][0], self.butik_navn)
            for ret in retter:
                for ing in ret.get("ingredienser", []):
                    if ing.get("vare") in varer:
                        ing["vare"] = f"S:{ing.get('navn', '')}"
                if ret.get("hovedvare") in varer:
                    ret["hovedvare"] = None

    def _anden_butik(self, vare_id: str) -> str | None:
        """Navnet på den anden kæde, hvis varen er et tilbud derfra - ellers None (hovedbutikken)."""
        if str(vare_id).startswith("T:") and (t := self.tilbud.get(str(vare_id)[2:])):
            if (b := t.get("butik")) and b != self.butik and b in BUTIKKER:
                return BUTIKKER[b][0]
        return None

    async def async_saet_auto_plan(self, til: bool) -> None:
        self.auto_plan = bool(til)
        await self._gem()
        self.opdater()

    async def async_saet_ekstra_butikker(self, butikker: list[str]) -> None:
        self.ekstra_butikker = [b for b in dict.fromkeys(butikker) if b in BUTIKKER and b != self.butik][
            :MAKS_EKSTRA_BUTIKKER
        ]
        await self._gem()
        self.opdater()

    def _familiens_regler(self) -> str:
        """Familiens egne regler fra panelet, som tekst til AI'en."""
        r = self.regler
        n = self.personer
        dele = []
        if r["budget"]:
            dele.append(
                f"BUDGET: hele ugens aftensmad må højst koste {r['budget']} kr for {n} personer "
                f"(ca. {r['budget'] / 7 / n:.0f} kr pr. person pr. ret)."
            )
        else:
            kr = {"hverdag": 15, "hygge": 25, "gourmet": 45}.get(r.get("niveau", "hverdag"), 15)
            dele.append(f"BUDGET: sigt efter højst {kr} kr pr. person pr. ret.")
        if r["allergier"]:
            dele.append(
                "ALLERGI – må ALDRIG indgå i nogen ret, heller ikke i saucer, marinader, dej o.l.: "
                + "; ".join(_forklar(o, g) for o, g in allergener.opdel(r["allergier"]))
                + ". Brug i stedet varianter, der er fri for det, og skriv det i varens navn "
                "(fx 'S:glutenfri pasta', 'S:laktosefri fløde', 'S:majstortillas')."
            )
        if r["undgaa"]:
            dele.append(f"Familien vil ikke have: {'; '.join(_forklar(o, g) for o, g in allergener.opdel(r['undgaa']))}.")
        if r["oeko"]:
            dele.append("Vælg økologiske varer, når prisforskellen er lille (skriv fx 'S:økologisk letmælk').")
        if r["faste_dage"]:
            faste = "; ".join(f"{DAGE[int(f['dag'])]}: {f['ret']}" for f in r["faste_dage"] if 0 <= int(f["dag"]) < 7)
            dele.append(f"FASTE DAGE – disse dage SKAL have denne ret: {faste}.")
        if r.get("kcal") or r.get("protein"):
            maal = " og ".join(
                ([f"ca. {r['kcal']} kcal"] if r.get("kcal") else []) + ([f"mindst {r['protein']} g protein"] if r.get("protein") else [])
            )
            dele.append(f"MAKROER: hver portion skal give {maal} (en voksen portion inkl. tilbehør).")
        if r.get("beholdning"):
            dele.append(
                "DET HAR I ALLEREDE (fryser og skab, er betalt): " + "; ".join(r["beholdning"]) + ". Brug det gerne i "
                "ugens retter i stedet for at købe det (en stor mængde gerne i 2-3 retter), men aldrig mere end den mængde, "
                "der står - resten købes. Skriv varen som 'H:' + "
                "navnet præcis som her uden mængde (fx 'H:hakket oksekød')."
            )
        if r["krav"].strip():
            dele.append(f"Andre krav fra familien: {r['krav'].strip()}")
        return "\n".join(dele) + "\n"

    # ------------------------------------------------------------------ mine retter

    @property
    def mine_retter(self) -> list[dict]:
        """Familiens egne opskrifter - fælles for alle butikker."""
        return self._p["mine"] or []

    async def async_gem_min_ret(self, data: dict[str, Any]) -> str:
        """Ny opskrift, eller ret felterne i en eksisterende (id). Samme navn = samme ret."""
        mine = self._p["mine"] = list(self.mine_retter)
        felter = {k: v for k, v in data.items() if k in NY_MIN_RET}
        navn = str(felter.get("navn", "")).strip().lower()
        m = next((m for m in mine if m["id"] == data.get("id") or (navn and m["navn"].strip().lower() == navn)), None)
        if m is None:
            if not navn:
                raise HomeAssistantError("Retten skal have et navn")
            if len(mine) >= MAKS_MINE_RETTER:
                raise HomeAssistantError(f"Højst {MAKS_MINE_RETTER} retter")
            m = {**NY_MIN_RET, "id": uuid.uuid4().hex[:8]}
            mine.append(m)
        elif m["id"] != data.get("id"):
            felter.pop("navn", None)  # fundet på navnet - behold stavemåden
        m.update(felter)
        await self._p["mine_store"].async_save(mine)
        return m["id"]

    async def async_slet_min_ret(self, ret_id: str) -> None:
        self._p["mine"] = [m for m in self.mine_retter if m["id"] != ret_id]
        await self._p["mine_store"].async_save(self._p["mine"])

    async def _tjek_opskrifter(self, retter: list[dict]) -> list[dict]:
        """Trin, der nævner noget, som ikke er på ingredienslisten (svits løg, tilsæt krydderier), rettes.

        Retterne med fejl sendes tilbage til AI'en i ét samlet kald. Går det ikke (fx dagskvoten), sættes de
        manglende råvarer på listen, så de i det mindste kommer med på indkøbslisten."""
        fejl = [i for i, r in enumerate(retter) if not self.min_ret(r) and ret_problemer(r)]
        if not fejl:
            return retter
        problemer = "\n".join(
            f"{n + 1}. {retter[i].get('navn')}: " + "; ".join(ret_problemer(retter[i])) for n, i in enumerate(fejl)
        )
        instr = (
            "Disse retter hænger ikke sammen:\n"
            + problemer + "\n\nRet dem: sæt alt, trinene nævner, på ingredienslisten med mængde, skriv de "
            "konkrete krydderier, retten skal have, i både trin og ingredienser, lad navnet passe til det, der er i "
            "retten, giv nok kød/fisk, og skriv en realistisk tid. Behold resten af retten. "
            + self._regler()
            + f'Svar KUN med JSON: {{"retter": [{len(fejl)} x ' + self._ret_skema() + "]} i samme rækkefølge.\n"
            + "RETTERNE:\n" + json.dumps([retter[i] for i in fejl], ensure_ascii=False) + "\n\n"
        )
        try:
            svar = await self._spoerg("Madplan ret opskrifter", lambda liste: instr + self._vare_tekst(liste))
            rettede = svar.get("retter") or []
        except Exception as e:  # noqa: BLE001 - planen bruges stadig
            _LOGGER.warning("Kunne ikke rette opskrifter: %s", e)
            rettede = []
        ud = list(retter)
        for n, i in enumerate(fejl):
            ny = rettede[n] if n < len(rettede) and isinstance(rettede[n], dict) else None
            if ny and ny.get("ingredienser") and len(ret_problemer(ny)) < len(ret_problemer(retter[i])):
                for k in ("personer", "min_ret"):
                    if k in retter[i]:
                        ny[k] = retter[i][k]
                ud[i] = ny
            else:
                for m in opskrift_mangler(retter[i]):
                    if m != "krydderier":
                        ud[i].setdefault("ingredienser", []).append(
                            {"navn": m, "pr_person": 0, "enhed": "", "vare": f"S:{m.capitalize()}", "pakke": 0,
                             "basis": soeg.er_basis(m)})
        return ud

    def min_ret(self, ret: dict) -> dict | None:
        """Familiens egen ret, som dagens ret er lavet efter - eller None."""
        if ret.get("rester_fra") is not None or ret.get("fjernet"):
            return None
        navn = ret.get("min_ret") if isinstance(ret.get("min_ret"), str) else ret.get("navn")
        navn = str(navn or "").strip().lower()
        return next((m for m in self.mine_retter if m["navn"].strip().lower() == navn), None)

    def _marker_min_ret(self, ret: dict) -> None:
        """AI'en skriver ikke altid navnet helt ens - fx "Lasagne med salat" for "Lasagne".
        Har familien skrevet sin egen fremgangsmåde, er det den, der vises."""
        ret.pop("min_ret", None)
        navn = str(ret.get("navn", "")).lower()
        mine = sorted((m for m in self.mine_retter if m.get("aktiv", True)), key=lambda m: -len(m["navn"]))
        if m := next((m for m in mine if re.search(rf"\b{re.escape(m['navn'].strip().lower())}\b", navn)), None):
            ret["min_ret"] = m["navn"]
            if trin := _linjer(m.get("fremgangsmaade", "")):
                ret["trin"] = trin[:25]

    def _mine_retter_tekst(self, undgaa: list[str]) -> str:
        """Familiens egne retter til ugeplanen. Højst 8 i prompten - det holder AI-kaldet lille.
        Fremgangsmåden sendes ikke med; den sættes ind bagefter."""
        hyppighed = self.regler.get("mine_hyppighed", "nogle")
        mine = [m for m in self.mine_retter if m.get("aktiv", True)]
        if not mine or hyppighed == "aldrig":
            return ""
        nylig = {u.lower() for u in undgaa}
        kandidater = [m for m in mine if m["navn"].lower() not in nylig] or mine
        kandidater = random.sample(kandidater, min(8, len(kandidater)))
        linjer = []
        for m in kandidater:
            linje = f"- {m['navn']}" + (" (rækker til 2 dage)" if m.get("dage") == 2 else "")
            if m.get("noter"):
                linje += f": {' '.join(m['noter'].split())}"
            if ing := _linjer(m.get("ingredienser", "")):
                linje += f". Familiens ingredienser til {m.get('portioner') or 4} personer: {'; '.join(ing)[:800]}"
            linjer.append(linje)
        antal = "2-3" if hyppighed == "ofte" else "1"
        return (
            f"FAMILIENS EGNE RETTER – tag {antal} af dem med denne uge, helst dem ugens tilbud passer til. "
            "Skriv navnet præcis som her, og følg familiens noter. Står der ingredienser, bruger du PRÆCIS dem "
            "(pr_person = mængden delt med antal personer i opskriften), men varerne skal stadig være T:/S:-id'er. "
            "En ret, der rækker til 2 dage, må ikke ligge på sidste dag - dagen efter bliver automatisk rester.\n"
            + "\n".join(linjer)
            + "\n"
        )

    def _regler(self) -> str:
        r = self.regler
        varieret = []
        if r["fisk"]:
            varieret.append(f"mindst {r['fisk']} fiskeret{'ter' if r['fisk'] > 1 else ''}")
        if r["vegetar"]:
            varieret.append(f"mindst {r['vegetar']} vegetarret{'ter' if r['vegetar'] > 1 else ''}")
        boern = r.get("husstand", "boernefamilie") == "boernefamilie"
        niveau = r.get("niveau", "hverdag")
        koekkener = ", ".join(r.get("koekkener") or []) or "dansk, italiensk, asiatisk, mexicansk osv."
        return (
            f"Du er en dansk madplanlægger for {'en børnefamilie' if boern else 'en husstand med voksne'}. "
            + NIVEAU_TEKST[niveau]
            + "Retterne skal være: "
            + ("billige, nemme, " if niveau == "hverdag" else "gode og varierede, ")
            + f"forholdsvis sunde (grøntsager i hver ret), hurtige (højst {r['max_tid']} min fra start til "
            f"servering på hverdage, højst {r.get('max_tid_weekend', 60)} min søndag og lørdag), "
            f"{'børnevenlige og ' if boern else ''}smage godt. Byg retterne primært på "
            f"ugens tilbudsvarer fra {self._alle_butikker()} (T:id fra listen). Varer, der ikke er på tilbud, skriver "
            "du som 'S:navn', hvor navn står PRÆCIS som på listen ALMINDELIGE VARER (fx 'S:Hakkede tomater', "
            "'S:Piskefløde 36%', 'S:Basmati ris'). Kun hvis varen slet ikke findes på listen, skriver du et kort, "
            "almindeligt dansk varenavn uden mærke og mængde. "
            + (
                ""
                if self.er_rema or self.salling_aktiv
                else "Varer uden tilbud får kun en cirkapris, så brug tilbudsvarer (T:) til så mange "
                "ingredienser som muligt – altid til kød, fisk, ost og grøntsager, når der findes et passende "
                "tilbud – og S:-varer kun til det, der ikke er på tilbud. "
            )
            + "Varier proteinet"
            + (f": {' og '.join(varieret)} om ugen, og" if varieret else ":")
            + f" samme protein højst to gange. Varier også køkkenet ({koekkener}).\n"
            + "Genbrug gerne den samme vare i flere retter (fx resten af en pakke hakket kød, fløde, ost eller "
            "grøntsager), så der bliver mindst muligt tilovers, og indkøbslisten bliver kort.\n"
            + (
                f"I er kun {self.personer} {'person' if self.personer == 1 else 'personer'}, og pakkerne er ofte "
                "større end én ret bruger: planlæg, så en åbnet pakke kød, fisk, fløde eller ost bliver brugt op i "
                "2-3 retter i løbet af ugen (fx kylling mandag og onsdag), i stedet for at købe en ny pakke.\n"
                if self.personer <= 3
                else ""
            )
            + self._flere_butikker()
            + self._familiens_regler()
            + (
                "Undgå dyre varer (and, mørbrad, oksesteg, rejer, færdigretter) med mindre tilbudsprisen gør "
                "retten billig.\n"
                if niveau == "hverdag"
                else ""
            )
            + "TID: 'tid_min' er den samlede tid fra start til servering og skal være realistisk. Vælg "
            "kun retter, der reelt kan nås inden for tidsgrænsen for den dag (gryderetter, lasagne og "
            "steg kun, når der er tid nok).\n"
            "For hver ingrediens: 'pr_person' er mængden pr. person, 'enhed' er g, ml eller stk, og "
            "'pakke' er hvor meget af samme enhed der er i varens pakning (læs størrelsen på tilbud; for S:-varer "
            "en almindelig pakningsstørrelse). "
            "Sæt 'basis': true for basisvarer de fleste har hjemme (salt, peber, olie, smør, mel, "
            "sukker, tørrede krydderier, bouillon). 'hovedvare' er id'et på rettens vigtigste vare.\n"
            "Hver ingrediens skal have en mængde: 'pr_person' er altid større end 0 – også krydderier, olie, salt og "
            "peber (fx 1 g spidskommen eller 5 ml olie pr. person). "
            "Alt, trinene nævner (også løg, hvidløg, ingefær, olie, smør og hvert krydderi), skal stå i "
            "'ingredienser' med mængde. Skriv aldrig bare 'krydderier' - nævn hvert krydderi ved navn, og giv "
            "retten de krydderier, den rigtigt skal have (fx spidskommen, gurkemeje og garam masala i en dahl).\n"
            "MÆNGDER: kød eller fisk som hovedprotein 125-175 g pr. voksen (steg med ben eller svær ca. 250 g), "
            "ris/pasta 75-100 g tør vægt og kartofler 250 g pr. person.\n"
            "HELE MÅLTIDET: hver ret er et færdigt aftensmåltid med det tilbehør, den normalt serveres med "
            "(fx flæskesteg med kartofler, brun sovs og rødkål; karbonader med kartofler og ærter), og navnet "
            "skal passe til det, der faktisk er i retten. Skriv præcise varenavne (fx 'Creme fraiche 18%', "
            "ikke 'Creme').\n"
            f"Opskriftens trin skal være korte og konkrete på dansk: højst {8 if niveau == 'gourmet' else 6} trin, "
            "med temperatur (fx 200 °C) og tider (fx 'steg 4-5 min ved middel varme'), men UDEN mængder - "
            "mængderne står i ingredienslisten og regnes om til antal personer. "
            "'kort' højst 12 ord og "
            "'sundhed' højst 8 ord. Svar med kompakt JSON uden linjeskift.\n"
        )

    @staticmethod
    def _ret_skema() -> str:
        return (
            '{"navn": str, "kort": str (én linje), "tid_min": int, "sundhed": str (kort), '
            '"vegetar": bool, "fisk": bool, "kcal": int (skøn pr. voksen portion), "protein": int (gram pr. portion), '
            '"hovedvare": "T:id" eller "S:navn", "trin": [str], '
            '"ingredienser": [{"navn": str, "pr_person": number, "enhed": "g"|"ml"|"stk", '
            '"vare": "T:id" eller "S:navn", "pakke": number, "basis": bool}]}'
        )

    # ------------------------------------------------------------------ beregning

    def _slaa_op(self, vare_id: Any, dato: datetime.date) -> tuple | None:
        """(navn, størrelse, pris, billede, tilbud) for et T:/R:-id, eller None."""
        if not vare_id or ":" not in str(vare_id):
            return None
        kilde, vid = str(vare_id).split(":", 1)
        if kilde == "T":
            t = self.tilbud.get(vid)
            if t and t.get("pris"):
                return t["navn"], t["str"], float(t["pris"]), t.get("billede"), True
        elif kilde == "R" and (v := self.katalog.get(vid)):
            if pris := kilder.rema_pris(v, dato):
                return v["navn"], v["str"], float(pris), v.get("billede"), False
        elif kilde == "N" and (v := self.salling.get(vid)) and (pris := self._salling_priser.get(vid)):
            return v["navn"], v["str"], float(pris), v.get("billede"), False
        elif kilde == "H" and vid.strip():
            # Fra jeres egen beholdning (fryser/skab): allerede betalt, kommer ikke på indkøbslisten.
            return vid.strip().capitalize(), "", 0.0, None, False
        elif kilde == "S" and vid.strip():
            # Søgeord uden fund i kataloget: kommer på listen uden pris i stedet for et gæt.
            return vid.strip().capitalize(), "", 0.0, None, False
        return None

    def _beregn(self, ny: bool = False) -> None:
        """Mængder og priser ud fra antal personer. Ingen AI her."""
        n = self.personer
        start = datetime.date.fromisoformat(self.plan["start"])
        forbrug: dict[str, dict] = {}
        retter = [(i, ret, False) for i, ret in enumerate(self.plan["retter"])]
        retter += [(i, maaltid, True) for i, personer in enumerate(self.plan.get("kostplan") or [])
                   for person in personer for maaltid in person["maaltider"]]
        # Madpakkerne: én portion hver, mærket "Madpakke" på indkøbslisten
        retter += [(i, p["madpakke"], True) for i, dag in enumerate(self.plan.get("madpakker") or []) for p in dag]
        # Så meget har I af hver vare i beholdningen (fx {"kyllingekød": (1000, "g")}): det, planen bruger ud over det,
        # købes som en almindelig vare og kommer på indkøbslisten.
        har_hjemme = {}
        for linje in self.regler.get("beholdning") or []:
            if (vare := beholdning_vare(linje)) and (m := beholdning_maengde(linje)):
                har_hjemme[vare] = list(m)
        for i, ret, kostplan in retter:
            pris = 0.0
            linjer = []
            # Gæster en enkelt dag: den dag har sit eget antal personer.
            # Dobbeltportion: der laves også til resterne næste dag.
            n_ret = 1 if kostplan else int(ret.get("personer") or n) * (2 if ret.get("dobbelt") else 1)
            arbejde = list(ret.get("ingredienser", []))
            for ing in arbejde:
                try:
                    mgd = float(ing.get("pr_person") or 0) * n_ret
                    pakke = float(ing.get("pakke") or 0)
                except (TypeError, ValueError):
                    mgd, pakke = 0.0, 0.0
                enhed = ing.get("enhed", "")
                v_ = str(ing.get("vare") or "")
                if not ing.get("_rest") and not v_.startswith("H:") and not _basis(ing) \
                        and (egen := self._fra_beholdning(str(ing.get("navn") or ""), streng=True)) and egen in har_hjemme:
                    # Det har I hjemme (fx kyllingen, købt i en plan fra 1.28.2/1.28.3): det bruges først
                    ing["vare"] = v_ = f"H:{egen}"
                    ing.pop("pakke", None)
                if v_.startswith("H:") and _dyr(v_[2:]) and _dyr(str(ing.get("navn") or "")) not in (None, _dyr(v_[2:])):
                    # En plan fra før 1.28.3: kylling talt som "hakket oksekød" - den rigtige vare eller købes
                    egen = self._fra_beholdning(str(ing.get("navn") or ""))
                    ing["vare"] = v_ = f"H:{egen}" if egen else f"S:{str(ing.get('navn') or '').strip().lower()}"
                    ing.pop("pakke", None)
                if ing.get("pakke_ukendt") and enhed == "stk" and (vaegt := soeg.stk_vaegt(str(ing.get("navn") or ""))) \
                        and v_[1:2] == ":" and (vare_ := ({"T": self.plan.get("tilbud") or self.tilbud, "R": self.katalog,
                                                           "N": self.salling}.get(v_[:1]) or {}).get(v_[2:])) \
                        and (s_ := soeg.stoerrelse(vare_.get("str", ""))) and s_[1] == "g":
                    # Stk i opskriften, gram i butikken (8 andelår, pakker á 425 g): så mange stk pr. pakke, ikke 1 pr. ret
                    ing["pakke"], pakke = round(s_[0] / vaegt, 1), round(s_[0] / vaegt, 1)
                    ing.pop("pakke_ukendt")
                mgd_h = mgd  # det, der tages fra jeres eget
                if v_.startswith("H:") and (rest := har_hjemme.get(v_[2:])) and mgd:
                    brug = _i_enhed(mgd, enhed, rest[1])
                    if brug and brug > rest[0] + 1e-6:
                        # Mere end I har: resten af jeres eget bruges, og kun det, der mangler, kommer på listen
                        mgd_h = mgd * max(0.0, rest[0]) / brug
                        mangler = mgd - mgd_h
                        arbejde.append({"navn": ing.get("navn"), "vare": f"S:{str(ing.get('navn') or v_[2:]).strip().lower()}",
                                        "pr_person": mangler / n_ret, "enhed": enhed, "_rest": True})
                        rest[0] = 0.0
                    elif brug:
                        rest[0] -= brug
                vis = f"{round(mgd) if mgd >= 10 else round(mgd, 1):g} {enhed}".strip() if mgd else ""
                if not ing.get("_rest"):  # resten, der købes, er ikke en ny linje i opskriften
                    linjer.append(f"{vis} {ing.get('navn', '')}".strip() if vis else f"{ing.get('navn', '')} (efter smag)")
                info = self._slaa_op(ing.get("vare"), start)
                if (not info or str(ing.get("vare")).startswith("S:")) and not _basis(ing) \
                        and (eget := str(ing.get("navn") or "").strip()):
                    # Aldrig stille væk fra listen: et tilbud uden pris eller et forkert id slås op i butikkens katalog
                    # (lokalt, ingen AI) - og står ellers med sit navn, 1 pr. ret.
                    fundet = soeg.find_vare(self.katalog, eget, start, None, False) if self.katalog else None
                    if fundet or not info:
                        ing["vare"] = f"R:{fundet}" if fundet else f"S:{eget.lower()}"
                        ing.pop("pakke", None)
                        s_ = soeg.stoerrelse((self.katalog.get(fundet) or {}).get("str", "")) if fundet else None
                        if s_ and s_[1] == ing.get("enhed"):
                            ing["pakke"], ing["pakke_ukendt"] = s_[0], False
                        else:
                            ing["pakke_ukendt"] = True
                        info = self._slaa_op(ing["vare"], start)
                    if info and str(ing.get("vare")).startswith("S:") and not ing.get("pakke_ukendt"):
                        ing["pakke_ukendt"] = True  # ingen rigtig pakning: 1 pr. ret, ikke AI'ens gæt
                        ing.pop("pakke", None)
                    try:
                        pakke = float(ing.get("pakke") or 0)
                    except (TypeError, ValueError):
                        pakke = 0.0
                if not info:
                    continue
                navn, strr, enhedspris, _, tilbud = info
                f = forbrug.setdefault(
                    ing["vare"],
                    {"navn": navn, "str": strr, "pris": enhedspris, "tilbud": tilbud, "andel": 0.0, "basis": True},
                )
                f.setdefault("navne", set()).add(str(ing.get("navn") or ""))
                if tilbud and ing["vare"].startswith("T:") and "foer" not in f:
                    # førprisen fra avisen: det, tilbuddet sparer pr. pakke ("sparet på tilbud")
                    t_ = (self.plan.get("tilbud") or self.tilbud).get(ing["vare"][2:]) or {}
                    foer = t_.get("foer") or self._normal_foer(str(ing.get("navn") or ""), t_, start)
                    f["foer"] = float(foer) if isinstance(foer, (int, float)) and foer > enhedspris else None
                f["kostplan"] = f.get("kostplan", False) or (kostplan and not ret.get("_madpakke"))
                f["madpakke"] = f.get("madpakke", False) or bool(ret.get("_madpakke"))
                if not kostplan:
                    f.setdefault("aftensmad_andel", 0.0)
                f["butik"] = self._anden_butik(ing["vare"])
                f.setdefault("retter", set()).add(i)
                # Den første dag, varen bruges - madspild skal bruges med det samme eller fryses.
                dato_i = (start + datetime.timedelta(days=i)).isoformat()
                f["brug"] = min(f.get("brug") or dato_i, dato_i)
                # Uden for REMA er normalprisen kun et cirkatal.
                f["ukendt"] = ing["vare"].startswith("S:")
                f["anslaaet"] = self._ca(ing["vare"])
                if f["ukendt"] and mgd and enhed:
                    f.setdefault("_mgd", {})[enhed] = f.get("_mgd", {}).get(enhed, 0.0) + mgd
                f["basis"] = f["basis"] and _basis(ing)
                f["madspild_udsolgt"] = f.get("madspild_udsolgt") or bool(ing.get("madspild_udsolgt"))
                if ing["vare"].startswith("H:"):
                    f["beholdning"] = True
                    f["basis"] = False
                    if mgd_h and enhed:
                        f.setdefault("brugt", {})[enhed] = f.get("brugt", {}).get(enhed, 0.0) + mgd_h
                    continue
                f["reserve"] = f.get("reserve") or ing.get("reserve")
                if not _basis(ing) and (pakke > 0 or ing.get("pakke_ukendt")):
                    # Ukendt pakning: 1 til første ret, så rækker en pakke til ca. tre retter - ugen samlet, ikke 1 pr. dag
                    andel = (1.0 if not f.get("_ukendt_n") else 1 / 3) if ing.get("pakke_ukendt") else mgd / pakke
                    if ing.get("pakke_ukendt"):
                        f["_ukendt_n"] = f.get("_ukendt_n", 0) + 1
                    f["andel"] += andel
                    if not kostplan:
                        f["aftensmad_andel"] += andel
                    if pakke > 0 and not ing.get("pakke_ukendt"):
                        f["pakke"], f["enhed"] = pakke, enhed  # til resten: købt minus brugt
                    pris += andel * enhedspris
            ret["_linjer"] = linjer
            if not kostplan:
                ret["_billede"] = self._billede(ret, start)
                ret["_pris"] = round(pris)
                ret["_dato"] = (start + datetime.timedelta(days=i)).isoformat()
        # Basisvarer starter som "har hjemme"; ellers huskes brugerens valg.
        gamle = {} if ny else {v["key"]: v.get("hjemme", False) for v in self.plan.get("varer", [])}
        gamle_auto = {} if ny else {v["key"]: v.get("auto_hjemme", False) for v in self.plan.get("varer", [])}
        i_kurv = set() if ny else {v["key"] for v in self.plan.get("varer", []) if v.get("kurv")}
        skjult = set() if ny else {v["key"] for v in self.plan.get("varer", []) if v.get("skjult")}
        varer = []
        for key, f in forbrug.items():
            if f.get("ukendt") and not f["basis"] and (skoen := _skoen(f["navn"], f.get("_mgd") or {})):
                # Butikken har den ikke under det navn: en anslået pris (ca.), så ugens total ikke bliver for lav
                # (stadig "ukendt" i butikken - opskriften siger, at den ikke er på listen under det navn)
                f.update(anslaaet=True, pris=skoen, andel=1.0, skoen=True)
            antal = 1 if f["basis"] else max(1, math.ceil(f["andel"] - 0.15))
            # Sikkerhedsgrænse: kun når mængden ikke passer til det, retterne skal bruge (fx en forkert pakningsstørrelse).
            # Er pakken kendt, er antallet ugens rigtige behov (22 peberfrugter til 4 retter er ikke en fejl).
            if antal > MAKS_PAKKER and _usandsynlig(f, antal, self.personer):
                _LOGGER.warning("Usandsynlig mængde af %s (%s pakker) - sat til %s", f["navn"], antal, MAKS_PAKKER)
                f["for_mange"] = True
                antal = MAKS_PAKKER
            varer.append(
                {
                    "key": key,
                    "navn": f["navn"],
                    "str": f["str"],
                    "antal": antal,
                    "pris": round(antal * f["pris"], 2),
                    "tilbud": f["tilbud"],
                    "sparet_tilbud": round(antal * (f["foer"] - f["pris"]), 2) if f.get("foer") else 0.0,
                    "anslaaet": f.get("anslaaet", False),
                    "ukendt": f.get("ukendt", False),
                    "skoen": f.get("skoen", False),  # anslået pris for en vare, butikken ikke har under det navn
                    "basis": f["basis"],
                    "for_mange": f.get("for_mange", False),
                    "hjemme": True if f.get("beholdning") else gamle.get(key, f["basis"] and not self._mangler(f["navn"])),
                    # Fra jeres beholdning: hvor meget ugens plan bruger af det (fx {"g": 1200}).
                    "beholdning": {k: round(v) for k, v in f["brugt"].items()} if f.get("beholdning") and f.get("brugt")
                    else ({} if f.get("beholdning") else None),
                    # Sat som "har hjemme" af planen selv (ikke af jer) - vises øverst, så man kan rette det.
                    "auto_hjemme": gamle_auto[key] if key in gamle else (f["basis"] and not self._mangler(f["navn"])),
                    # Et krydderi eller lign., der kun bruges i én ret, har man ikke altid: "Tjek".
                    "kostplan": f["kostplan"],
                    "madpakke": f.get("madpakke", False),
                    "tjek": f["basis"] and not soeg.er_almindelig(f["navn"]) and len(f.get("retter") or ()) <= 1,
                    "kurv": key in i_kurv,
                    "skjult": key in skjult,  # købt og "Tøm kurven" trykket
                    "butik": f.get("butik"),
                    "til": _eller_til(f["navn"], f.get("navne")),  # "Kikærter, bønner eller tomater" → tomater
                    "madspild_udsolgt": f.get("madspild_udsolgt", False),
                    # De dage varen bruges, og hvad der er tilovers af pakkerne (fx 750 g kylling, 150 g brugt).
                    "dage": sorted(f.get("retter") or ()),
                    "rest": _rest(antal, f),
                    # Madspild: ekstra nedsat i dag og kan blive udsolgt - reserven er den almindelige vare.
                    "madspild": {**((self.tilbud.get(key[2:]) or {}).get("madspild") or {}), "brug": f.get("brug")}
                    if key.startswith("T:madspild-") and (self.tilbud.get(key[2:]) or {}).get("madspild") else None,
                }
            )
        for v in varer:
            if v.get("kostplan"):
                f = forbrug[v["key"]]
                andel = f.get("aftensmad_andel")
                antal = min(v["antal"], max(1, math.ceil(andel - 0.15))) if andel is not None else 0
                v["aftensmad_pris"] = round(antal * f["pris"], 2)
        varer += self._del_madspild(varer, forbrug, start)
        # I butikkens rækkefølge (kategori.py): frugt og grønt, brød, kød, mejeri, kolonial, frost
        varer.sort(key=lambda v: (v["basis"], bool(v.get("butik")), kategori.raekkefoelge(v["navn"]), not v["tilbud"], v["navn"]))
        self.plan["varer"] = varer
        self.plan["personer"] = n
        # Sparet på tilbud: avisens førpris minus tilbudsprisen for de varer, ugens aftensmad køber
        self.plan["sparet_tilbud"] = round(sum(v.get("sparet_tilbud") or 0 for v in varer if not v.get("hjemme") and not v.get("madpakke")))
        # Tilbuddene skal købes, før det første af dem udløber.
        brugt = {k[2:] for k in forbrug if k.startswith("T:") and not k.startswith("T:madspild-")}
        self.plan["handl_senest"] = min((t["til"] for k, t in self.tilbud.items() if k in brugt and t.get("til")), default=None)
        self.plan["total_alle"] = round(sum(v["pris"] for v in varer))
        self._totaler()

    def _del_madspild(self, varer: list[dict], forbrug: dict[str, dict], start: datetime.date) -> list[dict]:
        """Færre madspild-varer på lager end retten skal bruge: de nedsatte på én linje, resten som almindelig vare."""
        gamle = {v["key"]: v for v in self.plan.get("varer", [])}
        nye = []
        for v in varer:
            md = v.get("madspild")
            if not md or md.get("udsolgt") or not isinstance(md.get("stk"), (int, float)) or v["antal"] <= md["stk"]:
                continue
            info = self._slaa_op(forbrug[v["key"]].get("reserve"), start)
            if not info:
                continue  # ingen almindelig vare fundet: kortet viser "Kun X stk"
            navn, strr, pris, _, tilbud = info
            rest = v["antal"] - int(md["stk"])
            enhed = v["pris"] / v["antal"]
            v["antal"], v["pris"] = int(md["stk"]), round(int(md["stk"]) * enhed, 2)
            key = f"{v['key']}#rest"
            nye.append({**v, "key": key, "navn": navn, "str": strr, "antal": rest, "pris": round(rest * pris, 2),
                        "tilbud": tilbud, "madspild": None, "madspild_rest": True,
                        "hjemme": gamle.get(key, {}).get("hjemme", False), "kurv": gamle.get(key, {}).get("kurv", False),
                        "skjult": gamle.get(key, {}).get("skjult", False)})
        return nye

    def _totaler(self) -> None:
        varer = self.plan.get("varer", [])
        self.plan["total"] = round(sum(v["pris"] for v in varer if not v.get("hjemme")))
        self.plan["aftensmad_total"] = round(sum(v.get("aftensmad_pris", v["pris"]) for v in varer if not v.get("hjemme")))
        # Delt op i butikkens rigtige priser og cirkapriser (kun uden for REMA).
        self.plan["total_ca"] = round(sum(v["pris"] for v in varer if not v.get("hjemme") and v.get("anslaaet")))
        self.plan["total_alle_ca"] = round(sum(v["pris"] for v in varer if v.get("anslaaet")))
        self.plan["sparet"] = round(sum(v["pris"] for v in varer if v.get("hjemme")))
        self.plan["antal_mangler"] = sum(1 for v in varer if not v.get("hjemme"))
        ekstra = self.plan.get("ekstra", [])
        self.plan["ekstra_total"] = round(sum(e["pris"] for e in ekstra if not e.get("hjemme")))
        self.plan["ekstra_ca"] = round(sum(e["pris"] for e in ekstra if not e.get("hjemme") and e.get("anslaaet")))
        # Egne varer uden pris: summen er kun et cirkatal
        self.plan["ekstra_uden_pris"] = sum(1 for e in ekstra if not e.get("hjemme") and e.get("ukendt"))

    def _besked(self, mangler: list[dict]) -> str:
        try:
            start = datetime.date.fromisoformat(self.plan["start"])
            slut = start + datetime.timedelta(days=6)
            periode = f"{start.day}/{start.month}–{slut.day}/{slut.month}"
        except (KeyError, ValueError):
            periode = ""
        retter = [f"{DAGE[i]}: {r.get('navn', '')}" for i, r in enumerate(self.plan.get("retter", [])) if not r.get("fjernet")]
        opskrifter = []
        for i, r in enumerate(self.plan.get("retter", [])):
            if r.get("fjernet"):
                continue
            blok = [
                "─" * 30,
                f"{DAGE[i].upper()}: {r.get('navn', '')}",
                f"⏱️ {r.get('tid_min', '?')} min · 💰 ca. {r.get('_pris', '?')} kr"
                + (f" · 👥 {r['personer']} personer" if r.get("personer") else ""),
                "",
                "Ingredienser:",
            ]
            blok += [f"• {x}" for x in r.get("_linjer", [])]
            blok += ["", "Sådan gør du:"]
            blok += [f"{n}. {t}" for n, t in enumerate(r.get("trin", []), start=1)]
            opskrifter.append("\n".join(blok))
        ekstra = [v for v in mangler if "behov" in v]
        mangler = [v for v in mangler if "behov" not in v]
        ekstra_tekst = ""
        if ekstra:
            ekstra_tekst = f"\n\nØVRIGE INDKØB · {len(ekstra)} varer · ca. {self.plan.get('ekstra_total', 0)} kr\n"
            for behov in dict.fromkeys(e["behov"] for e in ekstra):
                ekstra_tekst += f"\n{behov.capitalize()}:\n" + "\n".join(
                    f"☐ {vare_tekst(e)}  {pris_tekst(e, 0)}" for e in ekstra if e["behov"] == behov
                )
        return (
            f"Madplan uge {self.plan.get('uge', '')} ({periode}) · {self.plan.get('personer', '')} personer\n\n"
            + "\n".join(retter)
            + f"\n\nINDKØB · {len(mangler)} varer · ca. {self.plan.get('total', 0)} kr"
            + (f" (heraf ca. {self.plan['total_ca']} kr anslået)" if self.plan.get("total_ca") else "")
            + "\n"
            + f"🏷️ = på tilbud i {self.butik_navn}" + ("" if self.er_rema else " · ca. = anslået pris") + "\n\n"
            + "\n".join(f"☐ {vare_tekst(v)}  {pris_tekst(v, 0)}" for v in mangler if not v.get("butik"))
            + "".join(
                f"\n\nFRA {butik.upper()}:\n"
                + "\n".join(f"☐ {vare_tekst(v)}  {pris_tekst(v, 0)}" for v in mangler if v.get("butik") == butik)
                for butik in dict.fromkeys(v["butik"] for v in mangler if v.get("butik"))
            )
            + ekstra_tekst
            + "\n\n\nOPSKRIFTER\n"
            + "\n\n".join(opskrifter)
        )

    # ------------------------------------------------------------------ historik

    def _seneste_retter(self, start: str) -> list[str]:
        navne: list[str] = []
        uger = max(2, min(12, int(self.regler.get("gentag_uger") or UNDGAA_UGER)))
        for uge in self.historik[-(uger + 1) :]:
            if uge.get("start") != start:
                navne += uge.get("retter", [])
        return navne

    def _gem_historik(self) -> None:
        h = [u for u in self.historik if u.get("start") != self.plan["start"]]
        h.append(
            {
                "start": self.plan["start"],
                "sparet_tilbud": self.plan.get("sparet_tilbud") or 0,  # til "sparet i alt denne måned"
                "retter": [
                    r.get("navn", "") for r in self.plan["retter"] if not r.get("fjernet") and r.get("rester_fra") is None
                ],
            }
        )
        self.historik = h[-HISTORIK_UGER:]

    def _normal_foer(self, navn: str, t: dict, dato: datetime.date) -> float | None:
        """Tilbudsvarens normalpris, når avisen ikke har en førpris (de fleste af REMA's tilbud): samme slags vare i
        butikkens katalog til almindelig pris (ikke kampagne), regnet om til tilbuddets størrelse. Kun når de kan
        sammenlignes (samme enhed), og aldrig mere end dobbelt så dyr - så er det nok en anden vare."""
        if not self.katalog or not navn or not t.get("pris"):
            return None
        try:
            vid = soeg.find_vare(self.katalog, navn, dato, None, True)
        except Exception:  # noqa: BLE001 - kun til "sparet"
            return None
        v = self.katalog.get(vid) if vid else None
        if not v:
            return None
        normal = [p_["pris"] for p_ in v.get("priser") or [] if p_.get("pris") and not p_.get("kampagne")]
        s_t, s_v = soeg.stoerrelse(t.get("str", "")), soeg.stoerrelse(v.get("str", ""))
        if not normal or not s_t or not s_v or s_t[1] != s_v[1] or not s_v[0]:
            return None
        foer = float(normal[0]) / s_v[0] * s_t[0]
        return round(foer, 2) if float(t["pris"]) < foer <= 2 * float(t["pris"]) else None

    def sparet_maaned(self, dato: datetime.date | None = None) -> int:
        """Sparet på tilbud i ugerne, der begynder i denne måned (gemt med historikken, så det overlever genstart)."""
        m = (dato or dt_util.now().date()).strftime("%Y-%m")
        uger = {u.get("start"): u.get("sparet_tilbud") or 0 for u in self.historik if str(u.get("start", "")).startswith(m)}
        if str(self.plan.get("start", "")).startswith(m):
            uger[self.plan["start"]] = self.plan.get("sparet_tilbud") or 0  # denne uge med den nyeste udregning
        return round(sum(uger.values()))


def _maengde(strr: Any) -> tuple[float, str] | None:
    """'2 kg' -> (2000, 'g'), '400 g' -> (400, 'g'), '1 l' -> (1000, 'ml'): så vælges samme størrelse."""
    m = re.match(r"\s*([\d.,]+)\s*(kg|gr|g|ltr|l|ml|stk)\b", str(strr or "").lower())
    if not m:
        return None
    tal = float(m[1].replace(",", "."))
    return {"kg": (tal * 1000, "g"), "gr": (tal, "g"), "l": (tal * 1000, "ml"), "ltr": (tal * 1000, "ml")}.get(m[2], (tal, m[2]))


def _godt_billede(url: Any) -> bool:
    """Et rigtigt billede - ikke Salling's tomme skabelon (".../upload/…/image")."""
    return bool(url) and not str(url).rstrip("/").endswith("/image")


EGNE = "Øvrige indkøb"
KOEBT_VAEK = 2 * 3600  # en købt øvrig vare forsvinder efter 2 timer


def _egen(tekst: str, hver_uge: bool = False) -> dict:
    """En vare, man selv har skrevet - uden pris, til man slår priserne op."""
    return {
        "uid": f"egen-{uuid.uuid4().hex[:12]}", "key": f"E:{tekst.lower()}", "egen": True, "behov": EGNE,
        "navn": tekst, "str": "", "antal": 1, "enhedspris": 0.0, "pris": 0.0, "tilbud": False, "anslaaet": False,
        "ukendt": True, "hver_uge": bool(hver_uge), "hjemme": False,
    }


def _egne_videre(ekstra: list[dict]) -> list[dict]:
    """De egne varer, der skal med hver uge, til en ny plan: ikke krydset af, og uden sidste uges pris."""
    return [_egen(e["navn"], True) | {"uid": e["uid"], "antal": e.get("antal", 1)}
            for e in ekstra if e.get("egen") and e.get("hver_uge")]


def vare_tekst(v: dict) -> str:
    """Kort varenavn til lister, fx '🏷️ 2 × Kyllingebryst (900 g)'."""
    kostplan = " · Kostplan" if v.get("kostplan") else " · Madpakke" if v.get("madpakke") else ""
    if v.get("beholdning") is not None:
        # Fra jeres egen beholdning: hvor meget ugens plan bruger af det.
        brugt = " + ".join(f"{(round(m / 1000, 1) if e == 'g' and m >= 1000 else m):g} {'kg' if e == 'g' and m >= 1000 else e}"
                           for e, m in (v.get("beholdning") or {}).items())
        return (f"{v['navn']} (har I – {brugt} i planen)" if brugt else f"{v['navn']} (har I)") + kostplan
    mark = "🏷️ " if v["tilbud"] else ""
    # REMA's "underline" er fx "1 KG. / DANMARK KL. 1" -> behold kun størrelsen.
    strr = v["str"].split(" / ")[0].replace("pcs", "stk").replace("GR.", "g").replace("KG.", "kg")
    strr = strr.replace("LTR.", "l").replace("ML.", "ml").replace("STK.", "stk").strip()
    antal = f"{v['antal']} × " if v["antal"] > 1 else ""
    navn = f"{v['navn']} → {v['til']}" if v.get("til") else v["navn"]
    return (f"{mark}{antal}{navn} ({strr})" if strr else f"{mark}{antal}{navn}") + kostplan


# Et tilbud, der dækker flere varer: "x eller y", "Bønner/kikærter", "flere varianter", "div. sorter", "udvalgte".
_FLERE_VARIANTER = re.compile(
    r"\seller\s|[a-zæøå]/[a-zæøå]|flere\s+(?:varianter|slags|sorter|typer)|div\.|diverse|udvalgte|forskellige\s+(?:varianter|slags|sorter)",
    re.I)


def _eller_til(tilbud: str, navne: Any) -> str | None:
    """Et tilbud på flere ting ("Kikærter, bønner eller tomater"): hvilken retterne skal bruge."""
    if not navne or not _FLERE_VARIANTER.search(str(tilbud)):
        return None
    rene = sorted({re.sub(r"^REMA 1000\s+", "", str(n), flags=re.I).strip().lower() for n in navne if str(n).strip()})
    return ", ".join(rene)[:60] or None


def _basis(ing: dict) -> bool:
    """Basisvare (salt, olie, mel …): AI'en skal mene det, og navnet skal passe."""
    return bool(ing.get("basis")) and soeg.er_basis(str(ing.get("navn", "")))


def _forklar(ord_: str, g: str | None) -> str:
    """'gluten' -> 'gluten (dvs. ingen hvede, pasta, …)', så selv en svag AI forstår det."""
    return f"{ord_} (dvs. ingen {', '.join(allergener.varer(g))})" if g else ord_


_GENERELLE = _FYLDORD | {"køkken", "stil", "agtig", "agtige", "type", "slags"}


def _indeholder(tekst: str, ord_: str, allergi: bool = False) -> bool:
    """Allergi/undgå: fanger også sammensatte ord (løg -> rødløg, løgpulver). Ved allergier også kun det sidste ord
    ("rød peberfrugt" -> peberfrugt) - aldrig ved undgå ("mexicansk mad" må ikke ramme "madlavningsfløde"), og aldrig
    et alment ord som "mad" eller "køkken"."""
    ord_ = ord_.strip().lower()
    if not ord_:
        return False
    if _har_ord(tekst, ord_):
        return True
    sidste = ord_.split()[-1]
    return allergi and " " in ord_ and len(sidste) >= 3 and sidste not in _GENERELLE and _har_ord(tekst, sidste)


# Korte ord står inde i mange andre ord. De tæller kun først eller sidst i et ord (ost: hytteost, ostesauce - ikke
# rostbøf), og disse ord tæller ikke ("is" er ikke ris eller issalat). "te" tæller kun som helt ord.
_KORTE_UNDTAG = {
    "is": ["ris", "pris", "issalat", "isbjerg", "iskold", "isterning", "ishavsrejer"],
    "and": ["vand", "sand", "rand", "land"],
    "ost": ["frost", "kost", "most", "post"],
    "æg": ["ægte", "væg"],
    "øl": ["køl", "søl"],
}
_KUN_HELE = {"te"}


def _har_ord(tekst: str, ord_: str) -> bool:
    if " " in ord_ or len(ord_) > 3:
        return ord_ in tekst
    for u in _KORTE_UNDTAG.get(ord_, []):
        tekst = re.sub(rf"\w*{re.escape(u)}\w*", " ", tekst)
    o = re.escape(ord_)
    if ord_ in _KUN_HELE:
        return re.search(rf"(?<!\w){o}(?!\w)", tekst) is not None
    return re.search(rf"(?<!\w){o}|{o}(?!\w)", tekst) is not None


def _linjer(tekst: str) -> list[str]:
    """Én ting pr. linje; punkttegn og numre ("1.", "-", "•") fjernes."""
    return [l for l in (re.sub(r"^\s*(?:[-*•–]|\d+[.)])\s*", "", x).strip() for x in str(tekst or "").splitlines()) if l]


def _stamme(ord_: str) -> str:
    """'tacos' -> 'taco', 'frikadeller' -> 'frikadell', så ental og flertal passer sammen."""
    for hale in ("erne", "ene", "er", "es", "e", "s", "r"):
        if ord_.endswith(hale) and len(ord_) - len(hale) >= 3:
            return ord_[: -len(hale)]
    return ord_


def _ret_slags(ret: dict) -> None:
    """Retter AI'ens vegetar/fisk ud fra varerne - en svag AI kalder fx en ret med bacon vegetar."""
    ing = [str(x.get("navn", "")) for x in ret.get("ingredienser", []) if isinstance(x, dict)]
    if not ing:
        return
    koed = any(allergener.er_koed(v) for v in ing)
    fisk_smag = any(allergener.er_fisk(v, smag_taeller=True) for v in ing)
    ret["vegetar"] = not koed and not fisk_smag
    # Fiskeret: fisk/skaldyr som vare (ikke kun fiskesauce), og ikke en kødret med lidt rejer på.
    hoved = " ".join([str(ret.get("hovedvare") or ""), ing[0]])
    fisk = any(allergener.er_fisk(v) for v in ing)
    ret["fisk"] = fisk and (not koed or bool(allergener.er_fisk(hoved)))


def _rettype(ret: dict) -> str | None:
    """Rettens hovedprotein/-type ud fra navnet (og ellers hovedingrediensen)."""
    for kilde in (str(ret.get("navn", "")).lower(), str((ret.get("ingredienser") or [{}])[0].get("navn", "")).lower()):
        for t, (ord_, undtag) in RETTYPER.items():
            if allergener.find(kilde, ord_, undtag):
                return t
    return None


def _rettype_uge(ret: dict) -> str | None:
    """Som _rettype, men pasta tæller også, når den kun står i varerne ("Carbonara med laks" er en pastaret)."""
    if t := _rettype(ret):
        return t
    ord_, undtag = RETTYPER["pasta"]
    if any(not i.get("basis") and allergener.find(str(i.get("navn") or "").lower(), ord_, undtag)
           for i in ret.get("ingredienser") or []):
        return "pasta"
    return None


def beholdning_vare(linje: Any) -> str:
    """"10 kg hakket oksekød" / "hakket oksekød, 10 kg" -> "hakket oksekød"."""
    t = re.sub(r"\s+", " ", str(linje or "")).strip().lower()
    t = re.sub(r"^(?:ca\.?\s*)?\d+(?:[.,]\d+)?\s*(?:kg|g|l|dl|ml|stk\.?|pakker?|poser?|bakker?|dåser?)?\s+", "", t)
    t = re.sub(r"[,(]?\s*(?:ca\.?\s*)?\d+(?:[.,]\d+)?\s*(?:kg|g|l|dl|ml|stk\.?|pakker?|poser?|bakker?|dåser?)?\)?$", "", t)
    return t.strip(" ,")


_DYR = (("kylling", "kylling"), ("høn", "kylling"), ("kalkun", "kalkun"), ("okse", "okse"), ("kalv", "okse"),
        ("bøf", "okse"), ("svin", "gris"), ("gris", "gris"), ("flæsk", "gris"), ("bacon", "gris"), ("skinke", "gris"),
        ("lam", "lam"), ("and", "and"), ("laks", "fisk"), ("torsk", "fisk"), ("fisk", "fisk"), ("rejer", "fisk"),
        ("tun", "fisk"))


def _kerne(navn: str) -> str:
    """Varen uden ord som "hakket", "i tern", "frossen" - de siger ikke, hvad det er."""
    ord_ = [o for o in str(navn).split() if o not in ("hakket", "hakkede", "i", "tern", "fersk", "friske", "frisk",
                                                        "frossen", "frosne", "skiver", "strimler", "af", "med")]
    return " ".join(ord_) or str(navn)


_KORT = {"and": ("and", "ande", "andebryst", "andelår", "andesteg"), "tun": ("tun", "tunfisk"), "lam": ("lam", "lammekød",
         "lammekølle", "lammeculotte", "lammekoteletter", "lammefars")}


def _dyr(navn: str) -> str | None:
    """Hvilket kød/fisk en vare er ("hakket kyllingekød" -> "kylling"), så beholdningen ikke blander dem."""
    for o in re.findall(r"\w+", str(navn or "").lower()):
        for stamme, dyr in _DYR:
            if o.startswith(stamme) and (stamme not in _KORT or o in _KORT[stamme]):
                return dyr
    return None


_ENHED = {"g": (1, "g"), "kg": (1000, "g"), "ml": (1, "ml"), "dl": (100, "ml"), "l": (1000, "ml"), "stk": (1, "stk"),
          "stk.": (1, "stk")}


def beholdning_maengde(linje: Any) -> tuple[float, str] | None:
    """"10 kg hakket oksekød" / "kyllingekød, 1 kg" -> (10000.0, "g"); uden mængde: None (så bruges det frit)."""
    t = re.sub(r"\s+", " ", str(linje or "")).strip().lower()
    m = re.search(r"(?:^|[\s,(])(\d+(?:[.,]\d+)?)\s*(kg|g|l|dl|ml|stk\.?)(?=$|[\s,)])", t)
    if not m:
        return None
    f, base = _ENHED[m.group(2)]
    return float(m.group(1).replace(",", ".")) * f, base


def _i_enhed(mgd: float, enhed: str, base: str) -> float | None:
    """En opskrifts mængde i beholdningens enhed (g/ml/stk), eller None når de ikke kan sammenlignes."""
    e = _ENHED.get(str(enhed or "").strip().lower())
    return mgd * e[0] if e and e[1] == base else None


def _soege_noegle(vare: Any) -> str:
    """'S:Hakkede Tomater ' -> 'S:hakkede tomater', så samme søgeord kun slås op én gang."""
    v = str(vare or "").strip()
    return "S:" + v[2:].strip().lower() if v[:2].upper() == "S:" else v


def _rest(antal: int, f: dict) -> dict | None:
    """Det, der er tilovers af pakkerne: fx {andel: 0.8, maengde: 600, enhed: "g", vaerdi: 32}."""
    pakke = f.get("pakke")
    if not pakke or f.get("basis"):
        return None
    andel = round(antal - f.get("andel", 0.0), 2)
    if andel < 0.15:
        return None
    mgd = andel * pakke
    return {"andel": andel, "maengde": int(round(mgd, -1)) if mgd >= 50 else round(mgd, 1), "enhed": f.get("enhed", ""),
            "vaerdi": round(andel * f.get("pris", 0.0), 2)}


# Anslåede priser (kr pr. kg/l eller stk), når butikken ikke har varen under det navn
_SKOEN = [
    (r"laks|torsk|fisk|rejer|sej|rødspætte|tun", 160), (r"kød|fars|hak|okse|gris|svin|kalv|lam|kylling|kalkun|bacon|pølse|skinke", 110),
    (r"tofu|plante|halloumi|ost|parmesan|feta", 90), (r"syltetøj|tyttebær|sauce|pesto|dressing|paste|pasta", 50),
]


_PORTIONER = [
    (re.compile(r"kylling|okse|svin|gris|kalv|lam|hakket|laks|torsk|sej|rejer|fisk|kalkun|bøf|filet|mørbrad|nakke|koteletter", re.I), (100, 150)),
    (re.compile(r"\bris\b|jasminris|basmati|risottoris|sushiris", re.I), (60, 80)),
    (re.compile(r"pasta|spaghetti|penne|fusilli|makaroni|linguine|tagliatelle|lasagneplader", re.I), (75, 100)),
    (re.compile(r"^(nye )?kartofler$", re.I), (200, 300)),
]


def _normal_portion(navn: str) -> tuple[int, int] | None:
    """Normal mængde pr. person i gram for de vigtigste varetyper - ellers None (så rettes mængden ikke)."""
    n = (navn or "").strip()
    return next((g for m, g in _PORTIONER if m.search(n)), None)


def _usandsynlig(f: dict, antal: int, personer: int) -> bool:
    """Er antallet en fejl? Med en kendt pakke er det ugens summerede behov - kun absurde mængder pr. person (over
    4 kg/l eller 25 stk om ugen) er en fejl. Uden kendt pakke (1 pr. ret) gælder grænsen altid."""
    pakke = f.get("pakke")
    if not pakke or f.get("_ukendt_n"):
        return True
    pr_person = antal * float(pakke) / max(1, personer)
    return pr_person > (25 if f.get("enhed") == "stk" else 4000)


def _skoen(navn: str, mgd: dict[str, float]) -> float | None:
    """Et forsigtigt skøn over ugens forbrug af en vare uden pris (mindst 10 kr)."""
    n = (navn or "").lower()
    pr_kg = next((kr for m, kr in _SKOEN if re.search(m, n)), 30)
    kr = mgd.get("g", 0) / 1000 * pr_kg + mgd.get("ml", 0) / 1000 * 25 + mgd.get("stk", 0) * 8
    return round(max(10.0, kr)) if mgd else None


def pris_tekst(v: dict, decimaler: int = 2) -> str:
    if v.get("ukendt") and v.get("skoen") and v.get("pris"):
        return f"ca. {v['pris']:.{decimaler}f} kr (anslået)"
    if v.get("ukendt"):
        return "pris ukendt"
    return f"{'ca. ' if v.get('anslaaet') else ''}{v['pris']:.{decimaler}f} kr"


def _parse_json(tekst: Any) -> dict:
    if isinstance(tekst, dict):
        return tekst
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(tekst).strip())
    return json.loads(t[t.find("{") : t.rfind("}") + 1])


def _kostplan_tal(v: Any, maksimum: int) -> int | None:
    try:
        tal = float(v)
        if not isinstance(v, bool) and 0 <= tal <= maksimum:
            return round(tal)
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def _kostplan_maengde(v: Any) -> float | None:
    """En mængde fra AI'en: et tal, eller tekst som "100", "100 g" eller "2,5" - ellers None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", str(v or ""))
    return float(m.group(1).replace(",", ".")) if m else None


def _aftensmad_tal(ret: dict, felt: str) -> int | None:
    return 0 if ret.get("fjernet") else _kostplan_tal(ret.get(felt), 10000)


def _parse_kostplan(svar: dict, personer: list, dage: dict, antal: int) -> list[list[dict]]:
    """Validér svaret før det bruges til visning eller indkøb. En enkelt fejl fra AI'en vælter ikke hele ugen (#363):
    et dårligt måltid springes over, og en person-dag, der mangler eller peger på et dårligt måltid, står tom (så
    rækkefølgen morgenmad/frokost/snack aldrig forskydes). Kun når intet er brugbart, afvises svaret."""
    maaltider = {}
    fejl = "Ufuldstændig kostplan fra AI"
    if not isinstance(svar.get("maaltider"), list) or not isinstance(svar.get("dage"), list):
        raise ValueError(fejl)
    for m in svar["maaltider"]:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or "")
        navn, kort = m.get("navn"), m.get("kort")
        kcal, protein = _kostplan_tal(m.get("kcal"), 4000), _kostplan_tal(m.get("protein"), 300)
        if (not mid or mid in maaltider or not isinstance(navn, str) or not navn.strip()
                or kcal is None or protein is None or not isinstance(m.get("ingredienser"), list)):
            continue
        ingredienser = []
        for ing in m["ingredienser"]:
            # En enkelt dårlig ingrediens fra AI'en (uden navn, "100 g" som tekst) springes over (#329).
            if not isinstance(ing, dict) or not isinstance(ing.get("navn"), str) or not ing["navn"].strip():
                continue
            mgd = _kostplan_maengde(ing.get("pr_person"))
            enhed = str(ing.get("enhed") or "").strip().lower()
            if mgd is None or not 0 < mgd <= 5000 or enhed not in ("g", "ml", "stk"):
                continue
            vare = str(ing.get("vare") or "")
            if not vare.startswith(("S:", "T:")) or vare.startswith("T:madspild-"):
                vare = f"S:{ing['navn']}"
            ingredienser.append({"navn": ing["navn"].strip(), "pr_person": mgd, "enhed": enhed,
                                 "vare": vare, "basis": ing.get("basis") is True})
        if not ingredienser:
            continue
        kort = kort if isinstance(kort, str) else ""
        maaltider[mid] = {"navn": navn.strip()[:100], "kort": " ".join(kort.split())[:240],
                         "kcal": kcal, "protein": protein, "ingredienser": ingredienser}
    ventet = {(dag, p) for dag in dage for p in range(1, len(personer) + 1)}
    fundet = {}
    for raekke in svar["dage"]:
        if not isinstance(raekke, dict):
            continue
        dag, person = _kostplan_tal(raekke.get("dag"), 1000), _kostplan_tal(raekke.get("person"), 1000)
        noegle = (dag, person)
        ids = raekke.get("maaltider")
        if (noegle not in ventet or noegle in fundet or not isinstance(ids, list)
                or not 3 <= len(ids) <= 4 or any(str(mid) not in maaltider for mid in ids)):
            continue
        fundet[noegle] = [deepcopy(maaltider[str(mid)]) for mid in ids]
    if not fundet:
        raise ValueError(fejl)
    return [[{**p, "maaltider": fundet.get((i, nr), [])} for nr, p in enumerate(personer, 1)]
            if i in dage else [] for i in range(1, antal + 1)]


# Råvarer og krydderier, en opskrift tit nævner i trinene. Findes de ikke i ingredienslisten, mangler de.
RAAVARER = (
    "løg", "rødløg", "skalotteløg", "forårsløg", "porre", "hvidløg", "ingefær", "chili", "spidskommen", "gurkemeje",
    "karry", "garam masala", "paprika", "kanel", "oregano", "timian", "rosmarin", "basilikum", "persille",
    "koriander", "dild", "citron", "lime", "tomatpuré", "hakkede tomater", "kokosmælk", "fløde", "mælk", "smør",
    "olie", "æg", "parmesan", "soja", "honning", "sukker", "mel", "bouillon", "ris", "pasta", "kartofler",
    "gulerødder", "selleri", "squash", "peberfrugt",
)
_VAGT = re.compile(r"\bkrydderi(?:er|erne)?\b", re.I)


# Kød og fisk som rettens hovedprotein: under ca. 100 g pr. person bliver ingen mætte (400 g oksekød til 8).
_KOED = re.compile(r"kød|kylling|flæsk|medister|bacon|pølse|frikadel|karbonade|kotelet|steg|filet|laks|torsk|sej|"
                   r"rødspætte|fisk|rejer|tun\b|skinke|kalkun|lam|and\b|bøf|schnitzel|mørbrad|ribben", re.I)
_KOED_IKKE = re.compile(r"bouillon|fond|sauce|krydderi|fars\s*krydderi", re.I)
MIN_KOED_G = 100
# Retter, der tager lang tid, uanset hvad AI'en skriver: flæskesteg på "60 min".
_LANGSOM = ((re.compile(r"flæskesteg|ribbensteg|helstegt|hel kylling|langtidsstegt|pulled|oksesteg|lammesteg|"
                        r"kalvesteg|andesteg|svinesteg|gryderet med oksekød|oksegryde", re.I), 90),)
# Ord i navnet, der ikke er en vare ("Laks med salat" af tomat og agurk, "Kylling i ovnen").
_IKKE_VARE = {"salat", "sovs", "sauce", "dressing", "grønt", "grøntsager", "tilbehør", "fyld", "ovnen", "ovn", "wok",
              "fad", "pande", "gryde", "folie", "mild", "stærk", "cremet", "sprød", "sprøde", "hjemmelavet",
              "hjemmelavede", "hjemmerørt", "bagt", "bagte", "stegt", "stegte", "kogt", "kogte", "familiens"}
# Varenavne, butikken ikke kan finde: skriv hvad det er.
_UKLAR = {"creme", "sauce", "krydderier", "tørrede krydderier", "krydderiblanding", "dressing", "grønt", "fyld"}


def ret_problemer(ret: dict) -> list[str]:
    """Det, der er galt med en ret fra AI'en, som tekst til den - tom liste når retten hænger sammen."""
    ud = [(f"'{m}' nævnes i trinene, men står ikke på ingredienslisten" if m != "krydderier"
           else "trinene siger bare 'krydderier' - nævn hvert krydderi") for m in opskrift_mangler(ret)]
    ing = [i for i in ret.get("ingredienser") or [] if isinstance(i, dict)]
    navne = " ".join(str(i.get("navn", "")) for i in ing).lower()
    navn = str(ret.get("navn") or "").lower()
    # Navnet lover noget, der ikke er i retten ("Karbonader med ærter" uden ærter).
    for ord_ in re.findall(r"\b(?:med|og|i)\s+([a-zæøå]{4,})", navn):
        stamme = _stamme(ord_)
        if ord_ not in _FYLDORD and ord_ not in _IKKE_VARE and stamme[:5] not in navne and ord_[:5] not in navne:
            ud.append(f"navnet nævner '{ord_}', men det er ikke på ingredienslisten")
    # For lidt kød/fisk pr. person.
    koed = 0.0
    for i in ing:
        if i.get("enhed") == "g" and _KOED.search(str(i.get("navn", ""))) and not _KOED_IKKE.search(str(i.get("navn", ""))):
            try:
                koed += float(i.get("pr_person") or 0)
            except (TypeError, ValueError):
                pass
    if 0 < koed < MIN_KOED_G and not ret.get("vegetar"):
        ud.append(f"kun {round(koed)} g kød/fisk pr. person - brug 125-175 g (steg med ben/svær ca. 250 g)")
    for moenster, minut in _LANGSOM:
        if moenster.search(navn) and int(ret.get("tid_min") or 0) < minut:
            ud.append(f"'tid_min' er {ret.get('tid_min')}, men retten tager mindst {minut} min - vælg en hurtigere "
                      "ret, hvis tiden ikke rækker")
    uklare = [str(i.get("navn")) for i in ing if str(i.get("navn", "")).strip().lower() in _UKLAR]
    if uklare:
        ud.append("skriv præcist hvilken vare: " + ", ".join(f"'{u}'" for u in uklare) + " (fx 'Creme fraiche 18%')")
    return ud


_STR_BAGTIL = re.compile(r"[,(]?\s*\d+(?:[.,]\d+)?\s*(?:g|kg|ml|cl|dl|l|stk)\.?\)?\s*$", re.I)
_MGD_I_TRIN = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:g|kg|ml|cl|dl|l)\b\.?(?:\s+pr\.?\s*person)?\s*", re.I)


def rens_ret(ret: dict, slaa_op: Any = None) -> None:
    """AI'ens navne som en person skriver dem: uden 'S:'-id, uden størrelse ("tomater, 400 g") og aldrig tomme -
    og trinene uden mængder (de passer kun til ét antal personer; listen regnes om)."""
    for ing in ret.get("ingredienser") or []:
        if not isinstance(ing, dict):
            continue
        navn = re.sub(r"^[STRNH]:", "", str(ing.get("navn") or "")).strip()
        navn = _STR_BAGTIL.sub("", navn).strip(" ,")
        v = str(ing.get("vare") or "")
        if navn and slaa_op:
            # AI'en skriver af og til varens id som navn ("9J6SDCIVEVPUWof3Xbh-L"): så varens rigtige navn.
            for kandidat in ([v] if v[1:2] == ":" and v[2:].strip() == navn else []) + ["T:" + navn]:
                if (fundet := slaa_op(kandidat)) and fundet.get("navn"):
                    navn = str(fundet["navn"])
                    break
        if not navn:
            fundet = slaa_op(v) if slaa_op and v[1:2] == ":" else None
            navn = (fundet or {}).get("navn") or (v[2:] if v[1:2] == ":" else v)
        ing["navn"] = navn
    trin = []
    for t in ret.get("trin") or []:
        ny = _MGD_I_TRIN.sub("", str(t))
        if ny != str(t):
            ny = re.sub(r"\s+pr\.?\s*person\b", "", ny)  # "175 g kylling pr. person" - mængden er væk
        ny = re.sub(r"\s{2,}", " ", ny).strip()
        trin.append(ny[:1].upper() + ny[1:] if ny else ny)
    if trin:
        ret["trin"] = trin


def opskrift_mangler(ret: dict) -> list[str]:
    """Det, trinene nævner, som ikke står på ingredienslisten - og "krydderier" uden navn."""
    trin = " ".join(str(t) for t in ret.get("trin") or []).lower()
    if not trin:
        return []
    navne = " ".join(str(i.get("navn", "")) for i in ret.get("ingredienser") or []).lower()
    # Hele ord med danske endelser: "løget", "olien", "æggene" - men ikke "mellemtiden" for mel.
    mangler = [v for v in RAAVARER if re.search(rf"\b{re.escape(v)}(?:en|et|ene|er|erne|ne|s|e|get|gene)?\b", trin)
               and v not in navne]
    if _VAGT.search(trin) and not _VAGT.search(navne):
        mangler.append("krydderier")
    return mangler


_NOEDDER = re.compile(r"nød|mandel|mandler|peanut|jordnød|cashew|hassel|valnød|pistacie|nutella|pecan")


def _parse_madpakker(svar: dict, personer: list, dage: dict, antal: int) -> list[list[dict]]:
    """Hele svaret valideres, før det bruges: én madpakke pr. person pr. valgt dag. Indeks = planens dag (0 = første);
    AI'ens "dag" er 1-baseret."""
    fejl = "Ufuldstændige madpakker fra AI"
    if not isinstance(svar.get("madpakker"), list) or not isinstance(svar.get("dage"), list):
        raise ValueError(fejl)
    pakker: dict[str, dict] = {}
    for m in svar["madpakker"]:
        if not isinstance(m, dict):
            raise ValueError(fejl)
        mid, navn, kort = str(m.get("id") or ""), m.get("navn"), m.get("kort")
        if not mid or mid in pakker or not isinstance(navn, str) or not navn.strip() or not isinstance(m.get("ingredienser"), list):
            raise ValueError(fejl)
        ing = []
        for x in m["ingredienser"]:
            if not isinstance(x, dict) or not isinstance(x.get("navn"), str) or not x["navn"].strip():
                raise ValueError(fejl)
            mgd = float(x.get("pr_person") or 0)
            if not 0 < mgd <= 2000 or x.get("enhed") not in ("g", "ml", "stk"):
                raise ValueError(fejl)
            vare = str(x.get("vare") or "")
            if not vare.startswith(("S:", "T:")) or vare.startswith("T:madspild-"):
                vare = f"S:{x['navn']}"
            ing.append({"navn": x["navn"].strip(), "pr_person": mgd, "enhed": x["enhed"], "vare": vare,
                        "basis": x.get("basis") is True})
        if not ing:
            raise ValueError(fejl)
        pakker[mid] = {"navn": navn.strip()[:100], "kort": " ".join(str(kort or "").split())[:240], "ingredienser": ing,
                       "_madpakke": True}
    ud: list[list[dict]] = [[] for _ in range(antal)]
    ventet = {(i + 1, p) for i in dage for p in range(1, len(personer) + 1)}
    fundet = set()
    for r in svar["dage"]:
        try:
            noegle = (int(str(r.get("dag"))), int(str(r.get("person"))))
        except (TypeError, ValueError, AttributeError):
            raise ValueError(fejl) from None
        mid = str(r.get("madpakke") or "")
        if noegle not in ventet or noegle in fundet or mid not in pakker:
            raise ValueError(fejl)
        fundet.add(noegle)
        p = personer[noegle[1] - 1]
        ud[noegle[0] - 1].append({"navn": p.get("navn"), "type": p.get("type", "barn"), "madpakke": deepcopy(pakker[mid])})
    if fundet != ventet:
        raise ValueError(fejl)
    navne = [q.get("navn") for q in personer]
    for dag in ud:
        dag.sort(key=lambda x: navne.index(x["navn"]))
    return ud


def _madpakke_brud(pakker: list[list[dict]], personer: list[dict]) -> dict[int, list[int]]:
    """Personer (indeks) og plan-dage, hvor madpakken har noget, personen ikke vil have - også i sammensatte ord
    ("leverpostejmad")."""
    brud: dict[int, list[int]] = {}
    navne = [p.get("navn") for p in personer]
    for i, dag in enumerate(pakker):
        for q in dag:
            p_i = navne.index(q["navn"]) if q["navn"] in navne else None
            undgaa = (personer[p_i].get("undgaa") or []) if p_i is not None else []
            if not undgaa:
                continue
            m = q["madpakke"]
            tekst = " ".join([m["navn"], m.get("kort", ""), *(x["navn"] for x in m["ingredienser"])]).lower()
            if any(_indeholder(tekst, o.lower()) for o in undgaa):
                brud.setdefault(p_i, []).append(i)
    return brud
