// "Free - Support": one quiet line with a small Ko-fi pill, the same in each of Clahen86's apps (keep the copies alike).
// <clahen86-kofi name="Update Guard" lang="da"> - never a pop-up or a notification.
const KOFI = { da: ["{n} er gratis", "Støt"], en: ["{n} is free", "Support"], de: ["{n} ist kostenlos", "Unterstützen"],
  fr: ["{n} est gratuit", "Soutenir"], nl: ["{n} is gratis", "Steun"], sv: ["{n} är gratis", "Stöd"], nb: ["{n} er gratis", "Støtt"],
  pl: ["{n} jest darmowy", "Wesprzyj"], it: ["{n} è gratuito", "Sostieni"] };
if (!customElements.get("clahen86-kofi")) {
  customElements.define("clahen86-kofi", class extends HTMLElement {
    static get observedAttributes() { return ["name", "lang"]; }
    connectedCallback() { this.render(); }
    attributeChangedCallback() { this.render(); }
    render() {
      const l = String(this.getAttribute("lang") || document.documentElement.lang || navigator.language || "en").slice(0, 2).toLowerCase();
      const [t, b] = KOFI[l] || KOFI.en, n = this.getAttribute("name") || "";
      const e = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
      if (!this.shadowRoot) this.attachShadow({ mode: "open" });
      this.shadowRoot.innerHTML = `<style>
        :host{display:flex;justify-content:center;align-items:center;gap:10px;margin:14px 0 4px;font-size:12.5px;color:var(--secondary-text-color,var(--muted,#888))}
        a{display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:999px;border:1px solid var(--divider-color,var(--line2,rgba(127,127,127,.35)));
          color:var(--primary-text-color,var(--text,inherit));text-decoration:none;font-weight:600;transition:border-color .2s,transform .2s}
        a:hover{border-color:var(--primary-color,var(--accent,#03a9f4));transform:translateY(-1px)}svg{color:#ff6b8a}</style>
        <span>${e(n ? t.replace("{n}", n) : t.replace("{n} ", ""))}</span><a href="https://ko-fi.com/clahen86" target="_blank" rel="noopener"><svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 5 6.4 5c2 0 3.3 1 4.1 2.3h3C14.3 6 15.6 5 17.6 5 21 5 23.1 8.4 21.6 11.8 19.5 16.4 12 21 12 21z"/></svg>${e(b)}</a>`;
    }
  });
}
/* Madplan-kort: ugens retter, opskrifter og indkøbsliste – for én eller flere butikker. */

const DAGE = ["Søndag", "Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag"];
const KORT = ["Søn", "Man", "Tir", "Ons", "Tor", "Fre", "Lør"];

// Appen fra et link (uden login): kun at se planen og krydse varer af. Serveren tillader heller ikke andet.
const APP_TILLADT = new Set(["butik", "dag", "aabn", "side", "forrige", "naeste", "fane", "hjemme", "koebt", "vare", "husknap", "udfskift", "print"]);
const APP_SIDER = ["uge", "ret", "madpakker", "indkob"];
// Et voksen-link må også styre ugens plan og bruge "Én ret" (serveren tjekker hvert kald).
const STYR_TILLADT = new Set(["ny", "kostplanigen", "madpakkerigen", "rester", "flytvis", "flyt", "handler", "fridag", "plus", "minus", "byt", "udfoerlig", "fjern", "send", "sendrema",
  "dpers", "dagmail", "toemkurv", "eplus", "eminus", "fjernbehov", "kladdefjern", "findbehov", "findpriser", "hveruge",
  "harfjern", "enpers", "findret", "envaelg", "enslet", "enmail", "enliste", "enrema", "enbyt", "enudf", "engem", "enantal"]);
const STYR_SIDER = [...APP_SIDER, "enret"];
const PROFIL_TILLADT = new Set(["autoplan", "kostplanfjern", "mppstil", "mpuslet", "mptoggle", "mpfjern", "mpdag", "mpstil", "ekstrabutik", "rstep", "rvalg", "rtoggle", "rfjern",
  "gemmin", "maktiv", "mdage", "mport", "mslet", "maaben", "profilbutikfjern"]);
const PROFIL_SIDER = [...STYR_SIDER, "regler"];
const undtagen = (h) => [...h].map((x) => `:not([data-h="${x}"])`).join("");

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const kr = (v) => `${Math.round(Number(v) || 0).toLocaleString("da-DK")} kr`;

function idagIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Mørk tekst på lyse kædefarver (fx Netto-gul), ellers hvid. */
function tekstPaa(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return "#fff";
  const n = parseInt(m[1], 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.62 ? "#1c1c1c" : "#fff";
}

class MadplanCard extends HTMLElement {
  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._cfg = { titel: "Ugens madplan", vis_indkob: true, ...config };
    this._varer = [];
    this._ekstra = [];
    this._inputs = this._inputs || {};
    this._kladde = this._kladde || [];
    this._fane = this._fane || "ing";
    this._visHjemme = false;
    this._bekraeft = null;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (ev) => this._klik(ev));
      // Det, man er ved at skrive, overlever, når kortet tegnes igen.
      this.shadowRoot.addEventListener("input", (ev) => {
        if (ev.target.name) this._inputs[ev.target.name] = ev.target.value;
      });
      this.shadowRoot.addEventListener("change", (ev) => this._aendret(ev));
      this.shadowRoot.addEventListener("submit", (ev) => {
        ev.preventDefault();
        this._indsend(ev.target);
      });
    }
    this._sidst = null;
  }

  set hass(hass) {
    this._hass = hass;
    if (this._udseende === undefined) this._hentUdseende();
    const planer = this._planer();
    if (!this._valgt || !planer.includes(this._valgt)) {
      // Den butik, man sidst så på, også når Madplan åbnes igen.
      let sidst = null;
      try {
        sidst = localStorage.getItem("madplan_butik");
      } catch (e) {
        /* privat vindue */
      }
      this._valgt = planer.includes(sidst) ? sidst : planer[0];
    }
    const p = hass.states[this._valgt];
    if (this._cfg.vis_indkob && p && this._listeNoegle(p.attributes) !== this._lister) this._abonner(p.attributes);
    // Tegn kun igen, når madplanens egne enheder ændrer sig.
    const ids = [...planer];
    if (p) ids.push(p.attributes.personer_entitet, ...(p.attributes.dag_entiteter || []));
    const noegle = ids.map((id) => hass.states[id]);
    if (this._sidst && noegle.length === this._sidst.length && noegle.every((s, i) => s === this._sidst[i])) return;
    this._sidst = noegle;
    this._tegn();
  }

  connectedCallback() {
    const p = this._hass?.states[this._valgt];
    if (p && this._cfg?.vis_indkob && !this._unsubs?.length) this._abonner(p.attributes);
  }

  disconnectedCallback() {
    this._afmeld();
  }

  getCardSize() {
    return 14;
  }

  getGridOptions() {
    return { columns: "full" };
  }

  _planer() {
    // Appen fra et link får kun sin egen profils planer.
    if (this._app) return Object.keys(this._hass.states).filter((e) => Array.isArray(this._hass.states[e].attributes.dag_entiteter)).sort();
    if (this._cfg.entities) return this._cfg.entities.filter((e) => this._hass.states[e]);
    if (this._cfg.entity) return [this._cfg.entity];
    const alle = Object.keys(this._hass.states)
      .filter((e) => e.startsWith("sensor.") && Array.isArray(this._hass.states[e].attributes.dag_entiteter))
      .sort();
    // Kun den profil, den indloggede bruger hører til ("" = hovedprofilen). En administrator kan se en anden.
    const profil = this._profil(alle);
    const mine = alle.filter((e) => (this._hass.states[e].attributes.profil || "") === profil);
    return mine.length ? mine : alle.filter((e) => !this._hass.states[e].attributes.profil);
  }

  /** Profilen, kortet viser: den, brugeren er sat på - eller den, en administrator har valgt at se. */
  _profil(alle) {
    const profiler = (alle.length && this._hass.states[alle[0]].attributes.profiler) || [];
    const ids = profiler.map((p) => (p.id === "hoved" ? "" : p.id));
    if (this._hass.user?.is_admin) {
      let vis = this._profilVis;
      if (vis === undefined) {
        try {
          vis = localStorage.getItem("madplan_profil");
        } catch (e) {
          vis = null;
        }
      }
      if (vis !== null && vis !== undefined && ids.includes(vis)) return vis;
    }
    const uid = this._hass.user?.id;
    const p = profiler.find((x) => x.id !== "hoved" && (x.brugere || []).includes(uid));
    return p ? p.id : "";
  }

  _listeNoegle(a) {
    return `${a.varer_entitet}|${a.ekstra_entitet}`;
  }

  _afmeld() {
    for (const u of this._unsubs || []) u.then((f) => f()).catch(() => {});
    this._unsubs = [];
  }

  /** Lyt på butikkens to lister: aftensmadens varer og ekstra varer. */
  _abonner(a) {
    this._afmeld();
    this._lister = this._listeNoegle(a);
    this._varerId = a.varer_entitet;
    this._ekstraId = a.ekstra_entitet;
    this._varer = [];
    this._ekstra = [];
    if (!this.isConnected) return;
    for (const [id, felt] of [
      [this._varerId, "_varer"],
      [this._ekstraId, "_ekstra"],
    ]) {
      if (!id) continue;
      this._unsubs.push(
        this._hass.connection
          .subscribeMessage(
            (msg) => {
              this[felt] = msg.items || [];
              this._tegn();
            },
            { type: "todo/item/subscribe", entity_id: id },
          )
          .catch(() => () => {}),
      );
    }
  }

  _besked(tekst) {
    this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message: tekst }, bubbles: true, composed: true }));
  }

  _kald(domain, service, data = {}) {
    return this._hass.callService(domain, service, data);
  }

  _klik(ev) {
    const el = ev.target.closest("[data-h]");
    if (!el) return;
    const h = el.dataset.h;
    if (this._app) {
      const sider = this._profilStyr ? PROFIL_SIDER : this._styr ? STYR_SIDER : APP_SIDER;
      if (!(APP_TILLADT.has(h) || (this._styr && STYR_TILLADT.has(h)) || (this._profilStyr && PROFIL_TILLADT.has(h)))) return;
      if (h === "side" && !sider.includes(el.dataset.side)) return;
    }
    const dag = Number(el.dataset.dag || 0);
    const id = `${h}-${dag}`;
    // Den første madplan laves med det samme - der er ingen plan at miste, så intet "Tryk igen"
    const foerste = h === "ny" && !this._hass.states[this._valgt]?.attributes?.antal_retter;
    if (!foerste && ["ny", "byt", "fjern", "send", "fjernbehov", "toemkurv", "enslet", "mslet", "enbyt"].includes(h) && this._bekraeft !== id) {
      this._bekraeft = id;
      clearTimeout(this._timer);
      this._timer = setTimeout(() => {
        this._bekraeft = null;
        this._tegn();
      }, 4000);
      this._tegn();
      return;
    }
    this._bekraeft = null;
    const plan = this._valgt;
    const a = this._hass.states[plan]?.attributes || {};
    const n = Number(this._hass.states[a.personer_entitet]?.state || 0);
    switch (h) {
      case "butik":
        this._valgt = el.dataset.id;
        try {
          localStorage.setItem("madplan_butik", this._valgt);
        } catch (e) {
          /* privat vindue: huskes ikke */
        }
        this._dagValgt = null;
        if (this._hass.states[this._valgt]) this._abonner(this._hass.states[this._valgt].attributes);
        break;
      case "dag":
        this._dagValgt = dag - 1;
        break;
      case "aabn":
        this._dagValgt = dag - 1;
        this._side = "ret";
        this._tilTop = true;
        break;
      case "side":
        this._side = el.dataset.side;
        this._tilTop = true;
        if (this._side === "hjaelp" && !this._hjStatus) this._hjHent();
        break;
      case "opdsenere":
        this._hjKald("opdatering_senere").then((r) => { if (r) this._hjStatus = { ...(this._hjStatus || {}), ...r }; this._tegn(); }).catch(() => {});
        break;
      case "hjtjek":
        this._hjTjek = "tjekker";
        this._tegn();
        this._hjKald("tjek").then((r) => (this._hjTjek = r?.resultat || [])).catch(() => (this._hjTjek = null)).finally(() => this._tegn());
        break;
      case "hjsend":
        this._hjSvar = "sender";
        this._tegn();
        this._hjKald("faa_hjaelp", { besked: this._hjBesked || "", billeder: (this._hjBilleder || []).map((b) => ({ name: b.name, data: b.url.split(",")[1] })) })
          .then((r) => { this._hjSvar = r?.ok ? { id: r.id } : "fejl"; if (r?.ok) { this._hjBesked = ""; this._hjBilleder = []; this._hjHent(); } })
          .catch(() => (this._hjSvar = "fejl")).finally(() => this._tegn());
        break;
      case "hjfjern":
        this._hjBilleder.splice(Number(el.dataset.i), 1);
        break;
      case "hjdel":
        this._hjStatus = { ...(this._hjStatus || {}), del: !(this._hjStatus?.del ?? true) };
        this._hass.callService("madplan", "del_anonymt", { til: this._hjStatus.del });
        break;
      case "hjny":
        this._hjSvar = null;
        break;
      case "appny": {
        const navn = (this._inputs.app_navn || "").trim();
        if (navn) this._appLinks({ opret: { navn, profil: a.profil || "", rolle: this._appRolle || "boern" } });
        this._inputs.app_navn = "";
        break;
      }
      case "approlle":
        this._appRolle = el.dataset.v;
        break;
      case "appslet":
        if (confirm(`Slette linket "${el.dataset.navn}"? Appen holder op med at virke.`)) this._appLinks({ slet: el.dataset.id });
        break;
      case "appkopi":
        navigator.clipboard?.writeText(el.dataset.u).then(() => { el.querySelector("span").textContent = "Kopieret"; }).catch(() => prompt("", el.dataset.u));
        return;
      case "appdel":
        navigator.share?.({ title: "Madplan", url: el.dataset.u }).catch(() => {});
        return;
      case "appqr":
        this._appQr = this._appQr === el.dataset.id ? null : el.dataset.id;
        if (this._appQr && !this._qrSvg) {
          import(`/madplan/qr.js${new URL(import.meta.url).search}`).then((m) => { this._qrSvg = m.qrSvg; this._tegn(); }).catch(() => {});
        }
        break;
      case "hjluk":
        this._hjKald("skjul_svar", { noegle: el.dataset.id }).then((r) => { if (r) this._hjStatus = r; }).catch(() => {}).finally(() => this._tegn());
        break;
      case "hjtilbage": {
        const tekst = (this._hjTilbage || "").trim();
        if (!tekst) break;
        this._hjTilbageStatus = "sender";
        this._tegn();
        this._hjKald("skriv_tilbage", { id: el.dataset.id, tekst })
          .then((r) => { this._hjTilbageStatus = r?.ok ? "sendt" : "fejl"; if (r?.ok) { this._hjTilbage = ""; this._hjStatus = r; } })
          .catch(() => (this._hjTilbageStatus = "fejl")).finally(() => this._tegn());
        break;
      }
      case "forrige":
      case "naeste":
        this._dagValgt = (this._dagValgt + (h === "naeste" ? 1 : 6)) % 7;
        this._tilTop = true;
        break;
      case "fane":
        this._fane = el.dataset.fane;
        break;
      case "ny":
        this._kald("madplan", "ny_plan", { entity_id: plan, handler: this._handler || a.handler_standard || "i_dag" });
        this._handler = null;
        break;
      case "rester": {
        // På restedagen (eller en dobbeltportion) fortrydes; ellers laves dagens ret til 2 dage.
        const da = this._hass.states[(a.dag_entiteter || [])[dag - 1]]?.attributes || {};
        this._kald("madplan", "rester", { entity_id: plan, dag, til: !da.dobbelt }).catch(() => {});
        break;
      }
      case "profilvis": {
        // Kun for administratoren: se (og ret) en anden profils madplan på denne enhed.
        this._profilVis = el.dataset.id === "hoved" ? "" : el.dataset.id;
        try {
          localStorage.setItem("madplan_profil", this._profilVis);
        } catch (e) {
          /* privat vindue */
        }
        this._valgt = null;
        this._sidst = null;
        this.hass = this._hass;
        break;
      }
      case "profilbruger": {
        const p = (a.profiler || []).find((x) => x.id === el.dataset.id);
        if (!p) break;
        const b = new Set(p.brugere || []);
        b.has(el.dataset.u) ? b.delete(el.dataset.u) : b.add(el.dataset.u);
        this._kald("madplan", "gem_profil", { entity_id: plan, id: p.id, navn: p.navn, brugere: [...b] });
        break;
      }
      case "profilbutik": {
        const p = (a.profiler || []).find((x) => x.id === el.dataset.id);
        const butik = this.shadowRoot.querySelector(`select[name="pb_${el.dataset.id}"]`)?.value;
        if (p && butik) this._kald("madplan", "gem_profil", { entity_id: plan, id: p.id, navn: p.navn, brugere: p.brugere || [], butik });
        break;
      }
      case "profilslet": {
        const p = (a.profiler || []).find((x) => x.id === el.dataset.id);
        if (p && confirm(`Slet profilen "${p.navn}" med dens planer, regler og retter?`)) {
          if (this._profilVis === p.id) this._profilVis = "";
          this._kald("madplan", "slet_profil", { entity_id: plan, id: p.id });
        }
        break;
      }
      case "profilbutikfjern":
        if (confirm(`Fjern ${el.dataset.navn} og dens madplan?`)) {
          window.MADPLAN_APP.butik("fjern", el.dataset.k);
        }
        break;
      case "autoplan":
        this._kald("madplan", "auto_plan", { entity_id: el.dataset.id, til: el.dataset.til !== "1" });
        break;
      case "ekstrabutik": {
        const valgt = new Set(a.ekstra_butikker || []);
        const k = el.dataset.k;
        if (valgt.has(k)) valgt.delete(k);
        else if (valgt.size < 2) valgt.add(k);
        this._kald("madplan", "ekstra_butikker", { entity_id: plan, butikker: [...valgt] });
        break;
      }
      case "fridag": {
        const fri = new Set((a.regler || {}).fri_dage || []);
        const i = Number(el.dataset.i);
        if (fri.has(i)) fri.delete(i);
        else if (fri.size < 6) fri.add(i);
        this._gemRegler({ fri_dage: [...fri].sort() });
        break;
      }
      case "handler":
        this._handler = el.dataset.v;
        break;
      // Mine retter: familiens egne opskrifter, fælles for alle butikker.
      case "gemmin": {
        // Planens ret gemmes med de ingredienser og trin, den har nu - så kan den rettes til bagefter.
        const da = this._hass.states[(a.dag_entiteter || [])[dag - 1]];
        if (!da) break;
        const x = da.attributes;
        this._minRet({
          navn: da.state.slice(0, 60),
          dage: x.dobbelt ? 2 : 1,
          portioner: Math.min(30, Math.max(1, Number(x.personer || this._personer() || 4) * (x.dobbelt ? 2 : 1))),
          ingredienser: (x.ingredienser || []).join("\n").slice(0, 2000),
          fremgangsmaade: (x.trin || []).join("\n").slice(0, 4000),
        });
        break;
      }
      case "maktiv":
      case "mdage":
      case "mport": {
        const m = (a.mine_retter || []).find((x) => x.id === el.dataset.id);
        if (!m) break;
        if (h === "maktiv") this._minRet({ id: m.id, aktiv: !m.aktiv });
        else if (h === "mdage") this._minRet({ id: m.id, dage: m.dage === 2 ? 1 : 2 });
        else {
          const d = this._mineData[m.id];
          const n = Math.min(30, Math.max(1, Number(d?.portioner || 4) + Number(el.dataset.d)));
          if (d) d.portioner = n;
          this._minRet({ id: m.id, portioner: n });
        }
        break;
      }
      case "mslet": {
        const m = (a.mine_retter || [])[dag - 1];
        if (!m) break;
        this._kald("madplan", "slet_min_ret", { entity_id: this._valgt, id: m.id });
        this._mineAaben = null;
        break;
      }
      case "maaben": {
        const id = el.dataset.id;
        this._mineAaben = this._mineAaben === id ? null : id;
        if (this._mineAaben) this._hentMinRet(id);
        break;
      }
      case "byt":
        this._kald("madplan", "byt_ret", { entity_id: plan, dag });
        break;
      case "flytvis":
        this._flytAaben = this._flytAaben === dag ? null : dag;
        break;
      case "flyt":
        this._flytAaben = null;
        this._kald("madplan", "flyt_ret", { entity_id: plan, dag, til: Number(el.dataset.til) }).catch(() => {});
        break;
      case "udfskift": {
        const k = el.dataset.k;
        this._simpel = this._simpel || new Set();
        if (this._simpel.has(k)) this._simpel.delete(k);
        else this._simpel.add(k);
        break;
      }
      case "udfoerlig":
        this._kald("madplan", "udfoerlig_opskrift", { entity_id: plan, dag });
        break;
      case "print":
        this._print(this._hass.states[(a.dag_entiteter || [])[dag - 1]]);
        break;
      case "fjern":
        this._kald("madplan", "fjern_ret", { entity_id: plan, dag });
        break;
      case "send":
      case "sendrema":
        // Said either way: before, a refused call only showed in the browser's console - it looked as if nothing happened
        this._kald("madplan", "overfoer", { entity_id: plan, til: h === "send" ? "liste" : "rema" })
          // The plan's status says where it went ("✅ Sendt til Indkøbsliste (12 varer)") - shown once it has arrived
          .then(() => setTimeout(() => {
            const st = String(this._hass.states[plan]?.attributes?.status || "");
            this._besked(st.startsWith("✅") ? st.slice(2) : h === "send" ? "Indkøbslisten er sendt" : "Sendt til REMA-appen");
          }, 400))
          .catch((e) => this._besked(`Kunne ikke sende: ${e?.message || e}`));
        break;
      case "opsvalg": {
        // Første gang: "Noget I ikke spiser?" gemmes med det samme som allergi eller "vil ikke have"
        const felt = el.dataset.felt, v = el.dataset.v, r = a.regler || {};
        const liste = new Set(r[felt] || []);
        liste.has(v) ? liste.delete(v) : liste.add(v);
        this._kald("madplan", "gem_regler", { entity_id: plan, [felt]: [...liste] }).catch((e) => this._besked(`Kunne ikke gemme: ${e?.message || e}`));
        break;
      }
      case "plus":
      case "minus":
        this._kald("number", "set_value", {
          entity_id: a.personer_entitet,
          value: Math.min(12, Math.max(1, n + (h === "plus" ? 1 : -1))),
        });
        break;
      case "hjemme":
        this._visHjemme = !this._visHjemme;
        break;
      case "koebt": {
        this._visKoebt = this._visKoebt || new Set();
        const k = el.dataset.k;
        this._visKoebt.has(k) ? this._visKoebt.delete(k) : this._visKoebt.add(k);
        break;
      }
      case "vare": {
        // Tryk = i kurven (eller tilbage på listen). En vare, I har hjemme, kommer tilbage på listen.
        const t = el.dataset.tilstand;
        this._kald("madplan", "marker", {
          entity_id: plan,
          liste: el.dataset.liste,
          uid: el.dataset.uid,
          felt: t === "hjemme" ? "hjemme" : "kurv",
          vaerdi: t === "",
        });
        break;
      }
      case "husknap":
        this._kald("madplan", "marker", {
          entity_id: plan,
          liste: el.dataset.liste,
          uid: el.dataset.uid,
          felt: "hjemme",
          vaerdi: !el.classList.contains("til"),
        });
        break;
      case "dpers": {
        const da = this._hass.states[(a.dag_entiteter || [])[dag - 1]]?.attributes || {};
        const d = Number(el.dataset.d);
        const ny = d === 0 ? 0 : Math.min(30, Math.max(1, Number(da.personer || n) + d));
        this._kald("madplan", "dag_personer", { entity_id: plan, dag, personer: ny === n ? 0 : ny });
        break;
      }
      case "design":
        this._gemUdseende({ design: el.dataset.v });
        break;
      case "farve":
        this._gemUdseende({ farve: el.dataset.v || null });
        break;
      case "harfjern":
        this._har.splice(Number(el.dataset.i), 1);
        break;
      case "enpers":
        this._enPers = Math.min(30, Math.max(1, (this._enPers ?? Math.round(n || a.personer || 4)) + Number(el.dataset.d)));
        break;
      case "findret": {
        // Det, der står i feltet, kommer også med.
        const har = [...(this._har || []), (this._inputs.har || "").trim()].filter(Boolean);
        this._kald("madplan", "en_ret", {
          entity_id: plan,
          har,
          personer: this._enPers ?? Math.round(n || a.personer || 4),
          oenske: (this._inputs.oenske || "").trim(),
        });
        this._har = har;
        this._inputs.har = "";
        this._enValgt = null;
        break;
      }
      case "envaelg":
        this._enValgt = el.dataset.id;
        this._tilTop = true;
        break;
      case "enslet": {
        const r = this._enRet(a);
        if (r) this._kald("madplan", "slet_en_ret", { entity_id: plan, id: r.id });
        this._enValgt = null;
        break;
      }
      case "enbyt": {
        const r = this._enRet(a);
        if (r) this._kald("madplan", "en_ret_byt", { entity_id: plan, id: r.id }).catch(() => {});
        this._enValgt = null;
        this._tilTop = true;
        break;
      }
      case "enudf":
      case "engem":
      case "enrema": {
        const r = this._enRet(a);
        const tjeneste = { enudf: "en_ret_udfoerlig", engem: "en_ret_gem", enrema: "en_ret_rema" }[h];
        if (r) this._kald("madplan", tjeneste, { entity_id: plan, id: r.id }).catch(() => {});
        break;
      }
      case "enantal": {
        const r = this._enRet(a);
        const ny = r && Math.min(30, Math.max(1, Number(r.personer) + Number(el.dataset.d)));
        if (ny && ny !== r.personer) this._kald("madplan", "en_ret_personer", { entity_id: plan, id: r.id, personer: ny }).catch(() => {});
        break;
      }
      case "dagmail":
        this._kald("madplan", "dag_mail", { entity_id: plan, dag }).catch(() => {});
        break;
      case "enmail": {
        const r = this._enRet(a);
        if (r) this._kald("madplan", "en_ret_mail", { entity_id: plan, id: r.id }).catch(() => {});
        break;
      }
      case "enliste": {
        const r = this._enRet(a);
        if (r) this._kald("madplan", "en_ret_paa_listen", { entity_id: plan, id: r.id }).catch(() => {});
        break;
      }
      case "toemkurv":
        this._kald("madplan", "toem_kurv", { entity_id: plan });
        break;
      case "mdbutikker":
        // "Handler i en anden butik i dag": kædens butikker nær hjemmet.
        if (this._mdButikker) {
          this._mdButikker = null;
          this._tegn();
          break;
        }
        this._mdButikker = "henter";
        this._tegn();
        this._hass.connection
          .sendMessagePromise({ type: "call_service", domain: "madplan", service: "madspild_butikker", service_data: { entity_id: plan }, return_response: true })
          .then((r) => (this._mdButikker = r?.response?.butikker || []))
          .catch(() => (this._mdButikker = []))
          .finally(() => this._tegn());
        break;
      case "mdskift":
        this._mdButikker = "skifter";
        this._tegn();
        this._kald("madplan", "skift_madspild_butik", { entity_id: plan, butik_id: el.dataset.id, navn: el.dataset.navn })
          .finally(() => {
            this._mdButikker = null;
            this._tegn();
          });
        break;
      case "slet":
        ev.stopPropagation();
        this._kald("todo", "remove_item", { entity_id: this._ekstraId, item: el.dataset.uid });
        break;
      case "eplus":
      case "eminus": {
        const nu = Number(el.dataset.antal || 1);
        const ny = h === "eplus" ? nu + 1 : nu - 1;
        if (ny >= 1) this._kald("madplan", "ekstra_antal", { entity_id: plan, uid: el.dataset.uid, antal: ny });
        break;
      }
      case "findpriser":
        this._kald("madplan", "find_priser", { entity_id: plan });
        break;
      case "hveruge":
        ev.stopPropagation();
        this._kald("madplan", "hver_uge", { entity_id: plan, uid: el.dataset.uid, til: el.dataset.til === "1" });
        break;
      case "fjernbehov":
        this._kald("madplan", "fjern_behov", { entity_id: plan, tekst: el.dataset.tekst });
        break;
      case "kladdefjern":
        this._kladde.splice(Number(el.dataset.i), 1);
        break;
      case "findbehov": {
        // Alt i kladden (og det, der står i feltet) løses i ét AI-kald.
        const tekst = [...this._kladde, (this._inputs.behov || "").trim()].filter((t) => t.length >= 2);
        if (tekst.length) this._kald("madplan", "tilfoej_behov", { entity_id: plan, tekst });
        this._kladde = [];
        this._inputs.behov = "";
        break;
      }
      case "madpakkerigen":
        this._kald("madplan", "lav_madpakker", { entity_id: plan }).catch((e) => this._besked(e.message));
        break;
      case "mptoggle": {
        const mp = (a.regler || {}).madpakker || {};
        const felt = el.dataset.felt;
        this._gemMadpakker({ [felt]: !(felt === "besked" ? mp.besked !== false : mp[felt]) });
        break;
      }
      case "mpfjern":
        this._gemMadpakker({ personer: ((a.regler || {}).madpakker?.personer || []).filter((_, i) => i !== Number(el.dataset.i)) });
        break;
      case "mpdag": {
        const d = new Set((a.regler || {}).madpakker?.dage ?? [0, 1, 2, 3, 4]);
        const i = Number(el.dataset.i);
        d.has(i) ? d.delete(i) : d.add(i);
        this._gemMadpakker({ dage: [...d].sort() });
        break;
      }
      case "mpstil":
        this._gemMadpakker({ stil: el.dataset.v });
        break;
      case "mppstil":
      case "mpuslet": {
        const personer = ((a.regler || {}).madpakker?.personer || []).map((p) => ({ ...p }));
        const p = personer[Number(el.dataset.i)];
        if (!p) break;
        if (el.dataset.h === "mppstil") p.stil = el.dataset.v;
        else p.undgaa = (p.undgaa || []).filter((_, j) => j !== Number(el.dataset.j));
        this._gemMadpakker({ personer });
        break;
      }
      case "kostplanigen":
        this._kald("madplan", "lav_kostplan", { entity_id: plan }).catch((e) => this._besked(e.message));
        break;
      case "kostplanfjern":
        this._gemKostplan((a.regler.kostplan || []).filter((_, i) => i !== Number(el.dataset.i)));
        break;
      case "rstep": {
        const r = a.regler || {};
        const felt = el.dataset.felt;
        const [min, max, trin] = {
          vegetar: [0, 7, 1], fisk: [0, 7, 1], max_tid: [15, 120, 5], max_tid_weekend: [15, 240, 15], min_varer_ekstra: [1, 5, 1],
          gentag_uger: [2, 12, 1],
        }[felt];
        const [nedre, oevre] = this._profilStyr
          ? ({ max_tid: [10, 180], max_tid_weekend: [10, 300] }[felt] || [min, max])
          : [min, max];
        const ny = Math.min(oevre, Math.max(nedre, Number(r[felt] ?? ({ min_varer_ekstra: 3, gentag_uger: 5 }[felt] ?? 0)) + Number(el.dataset.d) * trin));
        this._gemRegler({ [felt]: ny });
        break;
      }
      case "rvalg":
        this._gemRegler({ [el.dataset.felt]: el.dataset.v });
        break;
      case "aitjek":
        this._gemRegler({ ai_tjek: !a.ai_tjek_til });
        break;
      case "kilde":
        // Valget af, hvordan retterne vælges - gemmes med det samme (også fra forsidens kort og første opstart)
        this._gemRegler({ kilde: el.dataset.v, kilde_senere: false });
        break;
      case "kildesenere":
        this._gemRegler({ kilde_senere: true });
        break;
      case "rtoggle":
        this._gemRegler({ [el.dataset.felt]: !(a.regler || {})[el.dataset.felt] });
        break;
      case "rfjern": {
        const liste = [...((a.regler || {})[el.dataset.felt] || [])];
        liste.splice(Number(el.dataset.i), 1);
        this._gemRegler({ [el.dataset.felt]: liste });
        break;
      }
    }
    this._tegn();
  }

  /** Enter i et felt: et behov i kladden eller en ny ting på en af reglernes lister. */
  _indsend(form) {
    const a = this._hass.states[this._valgt]?.attributes || {};
    const r = a.regler || {};
    if (form.dataset.form === "egen") {
      const tekst = (this._inputs.egen || "").trim();
      if (tekst) this._kald("madplan", "egen_vare", { entity_id: this._valgt, tekst });
      this._inputs.egen = "";
    } else if (form.dataset.form === "behov") {
      const tekst = (this._inputs.behov || "").trim();
      if (tekst.length >= 2 && !this._kladde.some((k) => k.toLowerCase() === tekst.toLowerCase())) this._kladde.push(tekst);
      this._inputs.behov = "";
    } else if (form.dataset.form === "har") {
      const tekst = (this._inputs.har || "").trim();
      this._har = this._har || [];
      if (tekst && !this._har.some((k) => k.toLowerCase() === tekst.toLowerCase())) this._har.push(tekst);
      this._inputs.har = "";
    } else if (form.dataset.form === "mpundgaa" && (!this._app || this._profilStyr)) {
      const i = Number(form.dataset.i);
      const tekst = String(new FormData(form).get(`mp_u_${i}`) || "").trim().slice(0, 40);
      const personer = ((r.madpakker || {}).personer || []).map((p) => ({ ...p }));
      if (tekst && personer[i] && !(personer[i].undgaa || []).some((u) => u.toLowerCase() === tekst.toLowerCase())) {
        personer[i].undgaa = [...(personer[i].undgaa || []), tekst];
        this._gemMadpakker({ personer });
      }
      this._inputs[`mp_u_${i}`] = "";
    } else if (form.dataset.form === "mpperson" && (!this._app || this._profilStyr)) {
      const navn = String(new FormData(form).get("mp_navn") || "").trim().slice(0, 30);
      const type = String(new FormData(form).get("mp_type") || "barn");
      if (navn) this._gemMadpakker({ personer: [...((r.madpakker || {}).personer || []), { navn, type }] });
      this._inputs.mp_navn = "";
    } else if (form.dataset.form === "kostplan" && (!this._app || this._profilStyr)) {
      const i = Number(form.dataset.i);
      const data = new FormData(form);
      const navn = String(data.get(`kost_navn_${i}`) || "").trim();
      if (!navn) return;
      const person = { navn, kcal: Number(data.get(`kost_kcal_${i}`)) };
      const protein = data.get(`kost_protein_${i}`);
      if (protein !== "") person.protein = Number(protein);
      const liste = [...(r.kostplan || [])];
      liste[i] = person;
      this._gemKostplan(liste);
    } else if (form.dataset.form === "rliste") {
      const felt = form.dataset.felt;
      const tekst = (this._inputs[`r_${felt}`] || "").trim();
      const liste = r[felt] || [];
      if (tekst && !liste.some((x) => x.toLowerCase() === tekst.toLowerCase())) this._gemRegler({ [felt]: [...liste, tekst] });
      this._inputs[`r_${felt}`] = "";
    } else if (form.dataset.form === "mny") {
      const navn = (this._inputs.m_navn || "").trim().slice(0, 60);
      // Den nye ret åbnes med det samme, så man kan skrive opskriften ind.
      if (navn)
        this._minRet({ navn }).then((id) => {
          if (!id) return;
          this._mineAaben = id;
          this._hentMinRet(id);
        });
      this._inputs.m_navn = "";
    } else if (form.dataset.form === "profilbutiktilfoej" && this._profilStyr) {
      const butik = form.querySelector("select").value;
      if (butik) window.MADPLAN_APP.butik("tilfoej", butik);
    } else if (form.dataset.form === "nyprofil") {
      const navn = (this._inputs.p_navn || "").trim();
      const butik = form.querySelector("select")?.value;
      if (navn) this._kald("madplan", "gem_profil", { entity_id: this._valgt, navn, brugere: [], butik });
      this._inputs.p_navn = "";
    } else if (form.dataset.form === "rfast") {
      const dag = Number(form.querySelector("select").value);
      const ret = (this._inputs.r_fast || "").trim();
      if (ret) this._gemRegler({ faste_dage: [...(r.faste_dage || []).filter((f) => f.dag !== dag), { dag, ret }] });
      this._inputs.r_fast = "";
    }
    this._fokusNavn = form.querySelector("input")?.name;
    this._tegn();
  }

  /** Felter, der gemmes, når man forlader dem (budget og andre krav). */
  _aendret(ev) {
    const navn = ev.target.name;
    if (/^kok_\d$/.test(navn)) {
      // "Hvem laver mad?": en person, ingen - eller "Andet …", som åbner et felt til et navn.
      const dag = Number(navn.slice(4));
      if (ev.target.value === "_andet") {
        this._kokAndet = dag;
        this._fokusNavn = `koktekst_${dag}`;
        this._tegn();
      } else {
        this._kokAndet = null;
        this._kald("madplan", "dag_kok", { entity_id: this._valgt, dag, kok: ev.target.value }).catch(() => {});
      }
    } else if (/^koktekst_\d$/.test(navn)) {
      const kok = ev.target.value.trim().slice(0, 60);
      delete this._inputs[navn];
      this._kokAndet = null;
      if (kok) this._kald("madplan", "dag_kok", { entity_id: this._valgt, dag: Number(navn.slice(9)), kok }).catch(() => {});
      else this._tegn();
    } else if (navn === "r_budget") {
      const v = ev.target.value.trim();
      this._gemRegler({ budget: v ? Math.max(0, Math.round(Number(v))) : null });
    } else if (navn === "r_kcal" || navn === "r_protein") {
      const [min, max] = navn === "r_kcal" ? [200, 2000] : [5, 150];
      const v = ev.target.value.trim();
      this._gemRegler({ [navn.slice(2)]: v ? Math.min(max, Math.max(min, Math.round(Number(v)))) : null });
      delete this._inputs[navn];
    } else if (navn === "r_krav") {
      this._gemRegler({ krav: ev.target.value.trim() });
    } else if (/^m_(navn|link|noter|ingredienser|fremgangsmaade)_\w+$/.test(navn)) {
      const [, felt, id] = navn.split("_");
      let v = ev.target.value.trim();
      if (felt === "link" && v && !/^https?:\/\//i.test(v)) v = `https://${v}`;
      if (felt === "navn" && !v) {
        ev.target.value = this._mineData[id]?.navn || "";
        delete this._inputs[navn];
        return;
      }
      v = v.slice(0, { navn: 60, link: 300, noter: 400, ingredienser: 2000, fremgangsmaade: 4000 }[felt]);
      if (this._mineData[id]) this._mineData[id][felt] = v;
      delete this._inputs[navn];
      this._minRet({ id, [felt]: v });
    }
  }

  _gemKostplan(kostplan) {
    this._kald("madplan", "gem_regler", { entity_id: this._valgt, kostplan })
      .then(() => {
        for (const navn of Object.keys(this._inputs)) {
          if (navn.startsWith("kost_")) delete this._inputs[navn];
        }
        this._tegn();
      })
      .catch((e) => this._besked(e.message));
  }

  _gemRegler(aendring) {
    this._kald("madplan", "gem_regler", { entity_id: this._valgt, ...aendring });
  }

  /** Gemmer en egen opskrift og giver dens id tilbage. */
  _minRet(data) {
    return this._hass.connection
      .sendMessagePromise({ type: "call_service", domain: "madplan", service: "gem_min_ret", service_data: { entity_id: this._valgt, ...data }, return_response: true })
      .then((r) => r?.response?.id)
      .catch(() => null);
  }

  /** Hele opskriften hentes først, når den åbnes - sensoren har kun overblikket. */
  _hentMinRet(id) {
    this._mineData = this._mineData || {};
    this._hass.connection
      .sendMessagePromise({ type: "call_service", domain: "madplan", service: "hent_min_ret", service_data: { entity_id: this._valgt, id }, return_response: true })
      .then((r) => {
        if (r?.response) this._mineData[id] = r.response;
        this._tegn();
      })
      .catch(() => {});
  }

  _fokuser(navn) {
    const i = navn && this.shadowRoot.querySelector(`[name="${navn}"]`);
    if (i) {
      i.focus();
      if (i.setSelectionRange && i.type !== "number") i.setSelectionRange(i.value.length, i.value.length);
    }
  }

  /** Design og farve gemmes på HA-brugeren, så valget følger med på alle enheder. */
  _hentUdseende() {
    this._udseende = {};
    this._hass.connection
      .sendMessagePromise({ type: "frontend/get_user_data", key: "madplan_udseende" })
      .then((r) => {
        this._udseende = r?.value || {};
        this._tegn();
      })
      .catch(() => {});
  }

  _gemUdseende(aendring) {
    this._udseende = { ...this._udseende, ...aendring };
    this._hass.connection
      .sendMessagePromise({ type: "frontend/set_user_data", key: "madplan_udseende", value: this._udseende })
      .catch(() => {});
  }

  _farve(a) {
    return this._udseende?.farve || a.butik_farve || "#3f51b5";
  }

  /** "Lav til 2 dage": dobbelt portion i dag, rester i morgen - eller fortryd. */
  /** "Flyt dag": retten (med evt. restedag) bytter plads med en anden dag - samme retter, samme indkøb. */
  _flytKnap(a, dag) {
    if (a.rester_fra) return "";
    return this._knap("flytvis", "Flyt dag", "mdi:calendar-arrow-right", "graa", dag);
  }

  _flytValg(a, dag) {
    if (this._flytAaben !== dag || a.rester_fra) return "";
    const dage = this._hass.states[this._valgt]?.attributes.dag_entiteter || [];
    const n = a.dobbelt ? 2 : 1;
    const knapper = dage.map((e, j) => {
      const d = this._hass.states[e]?.attributes || {};
      if (j === dag - 1 || d.forbi || j + n > dage.length) return "";
      return `<button data-h="flyt" data-dag="${dag}" data-til="${j + 1}" title="${DAGE[j]}">${KORT[j]}</button>`;
    }).join("");
    return `<div class="flytvalg"><span>Flyt til</span><div>${knapper}</div></div>`;
  }

  _resterKnap(a, i, dage) {
    if (a.rester_fra) return this._knap("rester", "Fortryd rester", "mdi:undo", "graa", i);
    if (a.dobbelt) return this._knap("rester", "Kun 1 dag", "mdi:undo", "graa", i + 1);
    const naeste = dage[i + 1]?.attributes;
    if (i >= 6 || !naeste || naeste.forbi || naeste.rester_fra) return "";
    return this._knap("rester", "Lav til 2 dage", "mdi:pot-mix-outline", "graa", i + 1);
  }

  /** Hvilke dage næste plan skal lave aftensmad til (fx ikke onsdag, hvor I spiser ude). Huskes. */
  _dageValg(a) {
    const fri = new Set((a.regler || {}).fri_dage || []);
    return `<div class="dagevalg"><span>Planen laves for</span><div>${KORT.map(
      (k, i) => `<button class="${fri.has(i) ? "" : "til"}" data-h="fridag" data-i="${i}" aria-pressed="${!fri.has(i)}" title="${DAGE[i]}">${k.slice(0, 2)}</button>`,
    ).join("")}</div></div>`;
  }

  /** Hvornår der handles: tilbuddene i den nye plan skal gælde den dag. */
  _handlerValg(a) {
    const v = this._handler || a.handler_standard || "i_dag";
    return `<div class="handler" role="group" aria-label="Jeg handler">
      <span>Jeg handler</span>
      <button class="${v === "i_dag" ? "valgt" : ""}" data-h="handler" data-v="i_dag">I dag</button>
      <button class="${v === "i_morgen" ? "valgt" : ""}" data-h="handler" data-v="i_morgen">I morgen</button></div>`;
  }

  /** Antal personer én dag - fx når der kommer gæster. */
  _dagPersoner(a, dag) {
    if (this._app && !this._styr) {
      return `${a.gaester ? `<div class="dagpers gaester"><ha-icon icon="mdi:account-group"></ha-icon><span class="dptekst">Gæster i dag · ${esc(a.personer)} personer</span></div>` : ""}${this._dagKok(a, dag)}`;
    }
    return `${this._dagKok(a, dag)}<div class="dagpers ${a.gaester ? "gaester" : ""}"><ha-icon icon="mdi:account-group"></ha-icon>
      <span class="dptekst">${a.gaester ? "Gæster i dag" : "Personer i dag"}</span>
      <div class="stepper"><button data-h="dpers" data-dag="${dag}" data-d="-1" aria-label="Færre">−</button>
        <span>${esc(a.personer ?? this._personer())}</span><button data-h="dpers" data-dag="${dag}" data-d="1" aria-label="Flere">+</button></div>
      ${a.gaester ? `<button class="nulstil" data-h="dpers" data-dag="${dag}" data-d="0">Som resten af ugen</button>` : ""}</div>`;
  }

  /** Hvem laver mad? En person fra Home Assistant eller et navn. Gemmes med planen. */
  _dagKok(a, dag) {
    if (a.fjernet || a.forbi || !a.dato) return "";
    if (this._app && !this._styr) {
      return a.kok ? `<div class="dagpers kok"><ha-icon icon="mdi:chef-hat"></ha-icon><span class="dptekst">${esc(a.kok_navn || a.kok)} laver mad</span></div>` : "";
    }
    const personer = Object.keys(this._hass.states)
      .filter((e) => e.startsWith("person."))
      .map((e) => [e, this._hass.states[e].attributes.friendly_name || e.slice(7)])
      .sort((x, y) => x[1].localeCompare(y[1], "da"));
    const fri = a.kok && !a.kok.startsWith("person.");
    const valg = [["", "Ingen valgt"], ...personer, ...(fri ? [[a.kok, a.kok]] : []), ["_andet", "Andet …"]];
    const andet = this._kokAndet === dag;
    return `<div class="dagpers kok ${a.kok ? "valgt" : ""}"><ha-icon icon="mdi:chef-hat"></ha-icon>
      <span class="dptekst">Hvem laver mad?</span>
      <select name="kok_${dag}" aria-label="Hvem laver mad?">${valg
        .map(([v, t]) => `<option value="${esc(v)}" ${(andet ? v === "_andet" : v === (a.kok || "")) ? "selected" : ""}>${esc(t)}</option>`)
        .join("")}</select>
      ${andet ? `<input name="koktekst_${dag}" maxlength="60" autocomplete="off" enterkeyhint="done" placeholder="Navn, fx Mormor" value="${esc(this._inputs[`koktekst_${dag}`] || "")}">` : ""}</div>`;
  }

  _personer() {
    const a = this._hass.states[this._valgt]?.attributes || {};
    return Math.round(Number(this._hass.states[a.personer_entitet]?.state || a.personer || 0));
  }

  /** Print the recipe on a clean page: name, ingredients and steps - no menus or buttons (#187). */
  _print(d) {
    if (!d) return;
    const a = d.attributes, u = a.udfoerlig;
    const trin = (u?.trin || []).length ? u.trin : a.trin || [];
    const tips = u?.tips || [];
    const fakta = [a.tid ? `${a.tid} min` : "", `${a.personer ?? this._personer()} personer`, a.kcal ? `ca. ${a.kcal} kcal pr. portion` : ""].filter(Boolean).join(" · ");
    const html = `<!doctype html><html lang="da"><head><meta charset="utf-8"><title>${esc(d.state)}</title><style>
      body { font: 12pt/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; color: #111; margin: 18mm; }
      h1 { font-size: 20pt; margin: 0 0 4pt; } .kort { margin: 0 0 4pt; color: #333; } .fakta { color: #555; margin: 0 0 14pt; }
      h2 { font-size: 13pt; margin: 16pt 0 6pt; border-bottom: 1px solid #ccc; padding-bottom: 3pt; }
      ul, ol { margin: 0; padding-left: 18pt; } li { margin: 0 0 4pt; } ol li { margin-bottom: 7pt; }
      .noter { white-space: pre-wrap; } @page { margin: 0; }
    </style></head><body>
      <h1>${esc(d.state)}</h1>${a.kort ? `<p class="kort">${esc(a.kort)}</p>` : ""}<p class="fakta">${esc(fakta)}</p>
      <h2>Ingredienser</h2><ul>${(a.ingredienser || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <h2>Sådan gør du</h2><ol>${trin.map((x) => `<li>${esc(x)}</li>`).join("")}</ol>
      ${tips.length ? `<h2>Tips</h2><ul>${tips.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${a.noter ? `<h2>Jeres noter</h2><p class="noter">${esc(a.noter)}</p>` : ""}
    </body></html>`;
    // A hidden frame outside the card: the browser prints only that page, not Home Assistant around it.
    const f = document.createElement("iframe");
    f.setAttribute("aria-hidden", "true");
    f.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
    document.body.appendChild(f);
    f.onload = () => {
      try {
        f.contentWindow.focus();
        f.contentWindow.print();
      } catch (e) {
        this._besked("Kunne ikke åbne udskrift her – prøv i en browser");
      }
      setTimeout(() => f.remove(), 60000);
    };
    f.srcdoc = html;
  }

  _knap(h, tekst, ikon, klasse = "", dag = 0) {
    const b = this._bekraeft === `${h}-${dag}`;
    return `<button class="knap ${klasse} ${b ? "bekraeft" : ""}" data-h="${h}" data-dag="${dag}">
      <ha-icon icon="${b ? "mdi:check-bold" : ikon}"></ha-icon><span>${b ? "Tryk igen" : tekst}</span></button>`;
  }

  // ------------------------------------------------------------------ dele

  _butikker(planer) {
    if (planer.length < 2) return "";
    const totaler = planer
      .map((e) => this._hass.states[e])
      .filter((s) => s.attributes.antal_retter)
      .map((s) => s.attributes.total_alle);
    const min = totaler.length > 1 ? Math.min(...totaler) : null;
    return `<div class="butikker">${planer
      .map((e) => {
        const a = this._hass.states[e].attributes;
        const billigst = min !== null && a.antal_retter && a.total_alle === min;
        return `<button class="butik ${e === this._valgt ? "valgt" : ""}" data-h="butik" data-id="${esc(e)}"
            style="--b:${esc(a.butik_farve || "var(--primary-color)")}">
          ${a.butik_logo ? `<img src="${esc(a.butik_logo)}" alt="">` : `<ha-icon icon="mdi:store"></ha-icon>`}
          <span class="bnavn">${esc(a.butik)}</span>
          <span class="btotal">${a.antal_retter ? `${a.total_alle_ca ? "ca. " : ""}${kr(a.total_alle)}<i class="hu">hele ugen</i>` : "–"}</span>
          ${billigst ? `<span class="billigst">Billigst</span>` : ""}
        </button>`;
      })
      .join("")}</div>`;
  }

  _top(s, n) {
    const a = s.attributes;
    const status = a.status && a.status !== "Klar" ? a.status : "";
    const arbejder = status.endsWith("…");
    return `<div class="top">
      <div class="top-linje">
        ${a.butik_logo ? `<div class="logo"><img src="${esc(a.butik_logo)}" alt="${esc(a.butik)}"></div>` : ""}
        <div class="top-tekst">
          <div class="titel">${esc(this._cfg.titel)}</div>
          <div class="under">${esc(a.butik)}${a.uge ? ` · uge ${esc(a.uge)}` : ""}${a.periode ? ` · ${esc(a.periode)}` : ""}</div>
        </div>
      </div>
      <div class="tal">
        <div class="stor"><b>${a.pris_ca ? "ca. " : ""}${kr(s.state)}</b><small>at købe</small></div>
        <div><b>${esc(String(a.pr_kuvert || 0).replace(".", ","))} kr</b><small>pr. kuvert</small></div>
        ${a.sparet ? `<div><b>${kr(a.sparet)}</b><small>har I hjemme</small></div>` : ""}
      </div>
      ${this._spar(a)}
      ${this._fordeling(a)}
      ${a.handl_senest ? `<div class="senest"><ha-icon icon="mdi:calendar-clock"></ha-icon>Tilbuddene gælder til ${esc(this._dato(a.handl_senest))}</div>` : ""}
      ${arbejder ? `<div class="arbejder"><div class="streg"></div></div>` : ""}
      ${status ? `<div class="status ${arbejder ? "" : "fejl"}"><ha-icon icon="${arbejder ? "mdi:chef-hat" : "mdi:information-outline"}"></ha-icon>${esc(status)}</div>` : ""}
      <div class="handlinger">
        ${
          n !== undefined
            ? `<div class="personer"><button class="rund" data-h="minus" aria-label="Færre">−</button>
               <span><ha-icon icon="mdi:account-group"></ha-icon>${esc(Math.round(Number(n)))}</span>
               <button class="rund" data-h="plus" aria-label="Flere">+</button></div>`
            : ""
        }
        ${this._knap("ny", "Ny madplan", "mdi:auto-fix", "lys")}
      </div>
    </div>`;
  }

  _dato(iso) {
    const d = new Date(`${iso}T12:00:00`);
    return isNaN(d) ? iso : `${KORT[d.getDay()].toLowerCase()} ${d.getDate()}/${d.getMonth() + 1}`;
  }

  /** Hvor meget af prisen der er butikkens egne priser, og hvor meget der er cirkapriser. */
  _fordeling(a) {
    if (!a.pris_ca) return "";
    const ialt = (a.pris_praecis || 0) + a.pris_ca;
    const pct = ialt ? Math.round(((a.pris_praecis || 0) / ialt) * 100) : 0;
    return `<div class="fordeling">
      <div class="fbar"><div style="width:${pct}%"></div></div>
      <div class="ftekst"><span><i class="prik fuld"></i>${kr(a.pris_praecis)} tilbudspriser</span>
        <span><i class="prik"></i>ca. ${kr(a.pris_ca)} anslået</span></div>
    </div>`;
  }

  _uge(dage, valgt) {
    const idag = idagIso();
    return `<div class="uge">${dage
      .map((d, i) => {
        if (!d) return "";
        const a = d.attributes;
        return `<button class="pille ${i === valgt ? "valgt" : ""} ${a.dato === idag ? "idag" : ""} ${a.fjernet ? "fjernet" : ""}"
            data-h="dag" data-dag="${i + 1}">
          <span class="pdag">${a.dato === idag ? "I dag" : KORT[i]}</span>
          <span class="pdato">${esc(a.dato_kort || "")}</span>
          <span class="pbillede">${
            a.fjernet
              ? `<ha-icon icon="mdi:silverware-variant"></ha-icon>`
              : a.billede
                ? `<img src="${esc(a.billede)}" alt="" loading="lazy">`
                : `<ha-icon icon="mdi:food"></ha-icon>`
          }</span>
          <span class="pnavn">${a.forbi ? "–" : a.fjernet ? "Ingen" : esc(d.state)}</span>
        </button>`;
      })
      .join("")}</div>`;
  }

  /** "Sådan gør du": the short steps with a button for the detailed recipe - or the detailed recipe itself. */
  _trin(a, dag, h = "udfoerlig") {
    const u = a.udfoerlig, st = a.udfoerlig_status || "";
    // Den udførlige er gemt: man kan skifte tilbage til de korte trin og frem igen uden at spørge AI'en.
    const noegle = `${h}:${dag}:${a.dato || a.id || a.navn || ""}`;
    const simpel = u && (this._simpel || (this._simpel = new Set())).has(noegle);
    const skift = (tekst, ikon) => `<button class="udf-knap" data-h="udfskift" data-k="${esc(noegle)}"><ha-icon icon="${ikon}"></ha-icon>${tekst}</button>`;
    // Noget i retten, der aldrig har stået på indkøbslisten: sagt før trinene, ikke midt i madlavningen.
    const mangler = (a.ikke_paa_listen || []).length
      ? `<div class="ikkelist"><ha-icon icon="mdi:cart-off"></ha-icon><span>Ikke på din indkøbsliste: <b>${esc(a.ikke_paa_listen.join(", "))}</b></span></div>` : "";
    return mangler + (u && !simpel
      ? `<div class="udf-mark"><ha-icon icon="mdi:book-open-variant"></ha-icon>Udførlig opskrift</div>
         <ol class="trin">${(u.trin || []).map((x) => `<li><span>${esc(x)}</span></li>`).join("")}</ol>
         ${(u.tips || []).length ? `<div class="udf-tips"><b>Tips</b><ul>${u.tips.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
         ${skift("Vis kort opskrift", "mdi:format-list-numbered")}`
      : `<ol class="trin">${(a.trin || []).map((x) => `<li><span>${esc(x)}</span></li>`).join("")}</ol>
         ${simpel ? skift("Vis udførlig opskrift", "mdi:book-open-variant")
           : st === "laver" ? `<div class="udf-knap venter"><ha-icon icon="mdi:loading"></ha-icon>Skriver den udførlige opskrift …</div>`
           : `<button class="udf-knap" data-h="${h}" data-dag="${dag}"><ha-icon icon="mdi:book-open-variant"></ha-icon>Vis udførlig opskrift</button>
              ${st.startsWith("fejl") ? `<div class="udf-fejl">Det lykkedes ikke – prøv igen om lidt.</div>` : ""}`}`);
  }

  _kostplanStatus(a) {
    if (!(a.regler?.kostplan || []).length || !a.periode) return "";
    const knap = (!this._app || this._styr) && !a.kostplan_optaget
      ? this._knap("kostplanigen", "Lav kostplan igen", "mdi:refresh", "graa lille") : "";
    return a.kostplan_status || knap
      ? `<div class="kostplan-status">${a.kostplan_status ? `<span role="status">${esc(a.kostplan_status)}</span>` : ""}${knap}</div>`
      : "";
  }

  _kostplanDag(a) {
    if (a.forbi) return "";
    const navne = ["Morgenmad", "Frokost", "Snack", "Snack"];
    return (a.kostplan || []).map((p) => `<section class="detalje kostplan">
      <div class="overskrift">Kostplan · ${esc(p.navn)}</div>
      ${p.maaltider.map((m, i) => `<div class="kostplan-maaltid">
        <b>${navne[i]} · ${esc(m.navn)}</b>
        <small>${esc(m.kcal)} kcal · ${esc(m.protein)} g protein</small>
        <small>${(m._linjer || []).map(esc).join(" · ")}</small>
        <small>${esc(m.kort)}</small>
      </div>`).join("")}
      ${p.maaltider.length ? "" : `<small>Mangler i denne kostplan – tryk Lav kostplan igen.</small>`}
      <small><b>I alt ${p.aftensmad ? "inkl. aftensmad" : "uden aftensmad"}</b> ·
        ${esc(p.total.kcal ?? "ukendt")} / ${esc(p.kcal)} kcal ·
        ${esc(p.total.protein ?? "ukendt")}${p.protein == null ? "" : ` / ${esc(p.protein)}`} g protein</small>
    </section>`).join("") + this._kostplanStatus(this._hass.states[this._valgt]?.attributes || {});
  }

  _madpakkeDag(a) {
    const pakker = a.madpakker || [];
    const top = this._hass.states[this._valgt]?.attributes || {};
    if (!pakker.length) return "";
    return `<section class="detalje kostplan">
      <div class="overskrift">🥪 Madpakker</div>
      ${pakker.map((p) => `<div class="kostplan-maaltid"><b>${esc(p.navn)} · ${esc(p.madpakke.navn)}</b>
        ${p.madpakke.kort ? `<small>${esc(p.madpakke.kort)}</small>` : ""}
        <small>${(p.madpakke._linjer || []).map(esc).join(" · ")}</small></div>`).join("")}
      ${this._madpakkeStatus(top)}
    </section>`;
  }

  /** Fanen "Madpakker": hele ugens madpakker, dag for dag, med hver persons madpakke. */
  _madpakkeSide(dage, a) {
    const idag = idagIso();
    const ugedag = (iso) => { const t = new Date(`${iso}T12:00`).toLocaleDateString("da-DK", { weekday: "long" }); return t.charAt(0).toUpperCase() + t.slice(1); };
    const rk = dage.map((d) => d && (d.attributes.madpakker || []).length ? d : null).filter(Boolean);
    const dagsliste = rk.map((d) => {
      const da = d.attributes;
      return `<section class="detalje kostplan ${da.dato === idag ? "idag" : ""}">
        <div class="overskrift">${esc(da.dato === idag ? "I dag" : ugedag(da.dato))}${da.dato_kort ? ` · ${esc(da.dato_kort)}` : ""}</div>
        ${da.madpakker.map((p) => `<div class="kostplan-maaltid"><b>${esc(p.navn)} · ${esc(p.madpakke.navn)}</b>
          ${p.madpakke.kort ? `<small>${esc(p.madpakke.kort)}</small>` : ""}
          <small>${(p.madpakke._linjer || []).map(esc).join(" · ")}</small></div>`).join("")}
      </section>`;
    }).join("");
    return `<h2>🥪 Madpakker</h2>${dagsliste || `<div class="velkommen"><ha-icon icon="mdi:food-takeout-box-outline"></ha-icon>
      <p>${a.madpakker_optaget ? "Laver ugens madpakker …" : "Ingen madpakker endnu. De laves sammen med næste madplan – eller tryk herunder."}</p></div>`}
      ${this._madpakkeStatus(a)}`;
  }

  _madpakkeStatus(a) {
    if (!a.regler?.madpakker?.til || !a.periode) return "";
    const knap = (!this._app || this._styr) && !a.madpakker_optaget
      ? this._knap("madpakkerigen", "Lav madpakker igen", "mdi:refresh", "graa lille") : "";
    return a.madpakker_status || knap
      ? `<div class="kostplan-status">${a.madpakker_status ? `<span role="status">${esc(a.madpakker_status)}</span>` : ""}${knap}</div>` : "";
  }

  _madpakkeRegler(a) {
    if (this._app && !this._profilStyr) return "";
    const mp = { til: false, personer: [], dage: [0, 1, 2, 3, 4], stil: "blandet", noeddefri: false, rester: false, besked: true, sod_en: true, ...(a.regler?.madpakker || {}) };
    const kontakt = (felt, label) => `<button class="kontakt ${mp[felt] ? "til" : ""}" data-h="mptoggle" data-felt="${felt}" role="switch" aria-checked="${mp[felt] ? "true" : "false"}" aria-label="${label}"><span></span></button>`;
    const UGE = ["Man", "Tir", "Ons", "Tor", "Fre", "Lør", "Søn"];
    const stile = [["blandet", "Blandet"], ["rugbroed", "Rugbrød"], ["wraps", "Wraps"], ["salat", "Salat"]];
    return `<section class="rkort">
      <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:food-takeout-box-outline"></ha-icon></span>
        <span><b>Madpakker</b><small>En ugeplan med frokost – for sig, uden at ændre aftensmaden. Varerne kommer på indkøbslisten.</small></span>${kontakt("til", "Madpakker")}</div>
      ${mp.til ? `
        ${mp.personer.map((p, i) => `<div class="profil"><div class="rlinje"><span class="rnavn2"><b>${esc(p.navn)}</b><small>${p.type === "voksen" ? "Voksen" : "Barn"}</small></span>
          <button class="ikonknap" data-h="mpfjern" data-i="${i}" aria-label="Fjern"><ha-icon icon="mdi:close"></ha-icon></button></div>
          <div class="handler">${[["", "Som alle"], ...stile].map(([v, t]) => `<button class="${(p.stil || "") === v ? "valgt" : ""}" data-h="mppstil" data-i="${i}" data-v="${v}">${t}</button>`).join("")}</div>
          <div class="chips">${(p.undgaa || []).map((u, j) => `<button class="rchip" data-h="mpuslet" data-i="${i}" data-j="${j}"><span>Ikke ${esc(u)}</span><ha-icon icon="mdi:close"></ha-icon></button>`).join("")}</div>
          ${(p.undgaa || []).length < 10 ? `<form class="behov-form" data-form="mpundgaa" data-i="${i}"><input name="mp_u_${i}" autocomplete="off" maxlength="40" placeholder="Vil ikke have, fx leverpostej" value="${esc(this._inputs[`mp_u_${i}`] || "")}">
            <button type="submit" class="plusknap" aria-label="Tilføj"><ha-icon icon="mdi:plus"></ha-icon></button></form>` : ""}</div>`).join("")}
        ${mp.personer.length < 6 ? `<form class="behov-form" data-form="mpperson"><input name="mp_navn" autocomplete="off" maxlength="30" placeholder="Navn, fx Oscar" value="${esc(this._inputs.mp_navn || "")}">
          <select name="mp_type"><option value="barn">Barn</option><option value="voksen">Voksen</option></select>
          <button type="submit" class="plusknap" aria-label="Tilføj"><ha-icon icon="mdi:plus"></ha-icon></button></form>` : ""}
        <div class="chips">${UGE.map((d, i) => `<button class="rchip ${mp.dage.includes(i) ? "valgt" : ""}" data-h="mpdag" data-i="${i}">${d}</button>`).join("")}</div>
        <div class="handler">${stile.map(([v, t]) => `<button class="${mp.stil === v ? "valgt" : ""}" data-h="mpstil" data-v="${v}">${t}</button>`).join("")}</div>
        <div class="rlinje"><span class="rnavn2"><b>Nøddefri</b><small>Mange skoler og institutioner kræver det</small></span>${kontakt("noeddefri", "Nøddefri")}</div>
        <div class="rlinje"><span class="rnavn2"><b>Brug rester</b><small>Lidt af aftensmaden dagen før, fx kylling i en wrap</small></span>${kontakt("rester", "Brug rester")}</div>
        <div class="rlinje"><span class="rnavn2"><b>Højst én sød snack om dagen</b><small>Fx müslibar, frugtmos eller rosiner</small></span>${kontakt("sod_en", "Højst én sød snack om dagen")}</div>
        <div class="rlinje"><span class="rnavn2"><b>Besked om aftenen</b><small>Kl. 18: hvad der skal i morgendagens madpakker</small></span>${kontakt("besked", "Besked om aftenen")}</div>
        ${this._madpakkeStatus(a)}` : ""}
    </section>`;
  }

  _gemMadpakker(aendring) {
    const a = this._hass.states[this._valgt]?.attributes || {};
    const mp = { til: false, personer: [], dage: [0, 1, 2, 3, 4], stil: "blandet", noeddefri: false, rester: false, besked: true, sod_en: true, ...(a.regler?.madpakker || {}), ...aendring };
    this._kald("madplan", "gem_regler", { entity_id: this._valgt, madpakker: mp }).catch((e) => this._besked(e.message));
  }

  _kostplanRegler(a) {
    if (this._app && !this._profilStyr) return "";
    const liste = a.regler?.kostplan || [];
    const felter = (person, i) => {
      const navn = `kost_navn_${i}`, kcal = `kost_kcal_${i}`, protein = `kost_protein_${i}`;
      return `<form class="kostplan-form" data-form="kostplan" data-i="${i}">
        <label>Navn<input name="${navn}" required maxlength="30" value="${esc(this._inputs[navn] ?? person.navn ?? "")}"></label>
        <label>kcal pr. dag<input name="${kcal}" type="number" min="1000" max="4000" required value="${esc(this._inputs[kcal] ?? person.kcal ?? "")}"></label>
        <label>Protein (g, valgfrit)<input name="${protein}" type="number" min="0" max="300" value="${esc(this._inputs[protein] ?? person.protein ?? "")}"></label>
        <div class="knapper">
          <button type="submit" class="knap graa lille">${i < liste.length ? "Gem" : "Tilføj person"}</button>
          ${i < liste.length ? `<button type="button" class="knap graa lille" data-h="kostplanfjern" data-i="${i}">Fjern</button>` : ""}
        </div>
      </form>`;
    };
    return `<section class="rkort">
      <div class="rtitel"><span class="rikon groen"><ha-icon icon="mdi:food-apple-outline"></ha-icon></span>
        <span><b>Kostplan</b><small>Morgenmad, frokost og snacks ud fra dagsmål med aftensmad regnet med.</small></span></div>
      ${liste.map(felter).join("")}${liste.length < 4 ? felter({}, liste.length) : ""}
      ${this._kostplanStatus(a)}
    </section>`;
  }

  _dag(d, i) {
    if (!d) return "";
    const a = d.attributes;
    const dag = i + 1;
    if (a.fjernet) {
      return `<div class="detalje tom-dag">
        <ha-icon icon="mdi:silverware-variant"></ha-icon>
        <div><b>${DAGE[i]}: ${a.forbi ? "før planen" : "ingen aftensmad"}</b><br><small>${
          a.forbi ? "Planen blev lavet senere på ugen. Tryk &quot;Byt ret&quot;, hvis I vil have en ret alligevel." : "Tryk &quot;Byt ret&quot; for at få en ret igen."
        }</small></div>
        <div class="knapper">${this._knap("byt", "Byt ret", "mdi:swap-horizontal", "", dag)}</div>
      </div>${this._kostplanDag(a)}${this._madpakkeDag(a)}`;
    }
    const ing = `<ul class="ing">${(a.ingredienser || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
    const trin = this._trin(a, dag);
    // I panelet er der plads til både ingredienser og fremgangsmåde; i kortet bruges faner.
    const liste = this._fuld
      ? `${this._dagPersoner(a, dag)}<div class="overskrift">Ingredienser · ${esc(a.personer ?? this._personer())} personer</div>${ing}
         <div class="overskrift">Sådan gør du</div>${trin}`
      : `${this._dagPersoner(a, dag)}<div class="faner">
          <button class="${this._fane === "ing" ? "aktiv" : ""}" data-h="fane" data-fane="ing">Ingredienser</button>
          <button class="${this._fane === "trin" ? "aktiv" : ""}" data-h="fane" data-fane="trin">Sådan gør du</button>
        </div>${this._fane === "ing" ? ing : trin}`;
    return `<div class="detalje">
      <div class="hero">${a.billede ? `<img src="${esc(a.billede)}" alt="">` : `<ha-icon icon="mdi:food"></ha-icon>`}
        <span class="dagmaerke">${DAGE[i]} ${esc(a.dato_kort || "")}</span></div>
      <div class="info">
        <div class="navn">${esc(d.state)}</div>
        ${a.kort ? `<div class="kort">${esc(a.kort)}</div>` : ""}
        <div class="fakta">
          <span><ha-icon icon="mdi:timer-outline"></ha-icon>${esc(a.tid ?? "?")} min</span>
          <span><ha-icon icon="mdi:cash"></ha-icon>${kr(a.pris)}</span>
          <span><ha-icon icon="mdi:account"></ha-icon>${esc(String(a.pr_person ?? "?").replace(".", ","))} kr/pers.</span>
        </div>
        ${a.sundhed ? `<div class="sundhed"><ha-icon icon="mdi:leaf"></ha-icon>${esc(a.sundhed)}</div>` : ""}
        ${liste}
        <div class="knapper">
          ${this._knap("byt", "Byt ret", "mdi:swap-horizontal", "", dag)}
          ${this._flytKnap(a, dag)}
          ${this._knap("fjern", "Spiser ude", "mdi:close", "graa", dag)}
          ${this._knap("print", "Print", "mdi:printer-outline", "graa", dag)}
        </div>${this._flytValg(a, dag)}
      </div>
    </div>${this._kostplanDag(a)}${this._madpakkeDag(a)}`;
  }

  /** "kurv" = lagt i kurven, "hjemme" = har det hjemme, "" = skal købes. Afkrydset i to-do-listen er en af de to første. */
  _tilstand(v) {
    if (v.status !== "completed") return "";
    const kurv = this._hass.states[this._valgt]?.attributes.kurv || [];
    return kurv.includes(v.uid) ? "kurv" : "hjemme";
  }

  _indkob(s) {
    if (!this._cfg.vis_indkob || !this._varerId) return "";
    const alle = [...this._varer, ...this._ekstra];
    const tilKoeb = alle.filter((v) => this._tilstand(v) === "").length;
    const iKurv = alle.filter((v) => this._tilstand(v) === "kurv").length;
    const pct = tilKoeb + iKurv ? Math.round((iKurv / (tilKoeb + iKurv)) * 100) : 0;
    const varer = this._varer;
    const linje = (v) => this._vareLinje(v, "varer");
    const koeb = varer.filter((v) => this._tilstand(v) === "");
    const kurv = varer.filter((v) => this._tilstand(v) === "kurv");
    const hjemme = varer.filter((v) => this._tilstand(v) === "hjemme");
    return `<div class="indkob">
      <div class="sektion"><ha-icon icon="mdi:silverware-fork-knife"></ha-icon><span>Aftensmad</span>
        <span class="mangler">${koeb.length + kurv.length} varer${hjemme.length ? ` · ${hjemme.length} har I` : ""} · ${kr(s.state)}</span></div>
      ${this._regnerMed(s, hjemme)}
      <div class="hjaelp">Tryk på en vare, når den er i kurven. Har I den allerede, så tryk på <ha-icon icon="mdi:home-outline"></ha-icon>, så trækkes den fra.${
        s.attributes.anslaaede_priser ? ` Priser med "ca." er anslået; tilbudspriser er ${esc(s.attributes.butik)}s egne.` : ""
      }</div>${this._madspildInfo(s.attributes)}${this._madspildButik(s.attributes)}
      <div class="kurvstatus"><span><ha-icon icon="mdi:cart-check"></ha-icon><b>${iKurv}</b> af ${tilKoeb + iKurv} i kurven</span>
        ${iKurv ? this._knap("toemkurv", "Tøm kurven", "mdi:cart-remove", "graa lille") : ""}</div>
      <div class="fremdrift"><div style="width:${pct}%"></div></div>
      ${this._perButik(koeb, linje)}
      ${this._koebt(kurv, linje)}
      ${
        hjemme.length
          ? `<button class="vis-hjemme" data-h="hjemme"><ha-icon icon="${this._visHjemme ? "mdi:chevron-up" : "mdi:chevron-down"}"></ha-icon>Har hjemme (${hjemme.length})</button>
             ${this._visHjemme ? hjemme.map(linje).join("") : ""}`
          : ""
      }
      ${this._ekstraSektion(s)}
      <div class="knapper">${s.attributes.har_rema ? this._knap("sendrema", "Send til REMA-appen", "mdi:cellphone-arrow-down", "fuld") : ""}
        ${this._knap("send", "Send indkøbsliste", "mdi:send", s.attributes.har_rema ? "fuld graa" : "fuld")}</div>
    </div>`;
  }

  /** Det, planen selv regner med, I har hjemme - synligt øverst, så man opdager det, man mangler. */
  _regnerMed(s, hjemme) {
    const auto = new Set(s.attributes.auto_hjemme || []);
    const tjek = new Set(s.attributes.tjek || []);
    const varer = hjemme.filter((v) => auto.has(v.uid))
      .sort((a, b) => Number(tjek.has(b.uid)) - Number(tjek.has(a.uid)));
    if (!varer.length) return "";
    // Kun navnet: uden tilbudsmærke, antal og størrelse ("🏷️ 2 × Løg (750 g)" -> "Løg").
    const navn = (v) => esc(String(v.summary || "").replace(/\s*\(.*\)\s*$/, "").replace(/^[^\p{L}\d]+/u, "").replace(/^\d+\s*×\s*/, ""));
    return `<div class="regnermed"><div class="rm-top"><ha-icon icon="mdi:fridge-outline"></ha-icon>
      <span>Vi regner med, I har det her. <b>Tryk på det, I mangler</b>, så kommer det på listen.</span></div>
      <div class="rm-chips">${varer.map((v) => `<button class="rm-chip til ${tjek.has(v.uid) ? "rm-tjek" : ""}" data-h="husknap" data-liste="varer" data-uid="${esc(v.uid)}">${tjek.has(v.uid) ? `<ha-icon icon="mdi:alert-circle-outline"></ha-icon>` : ""}${navn(v)}${tjek.has(v.uid) ? `<small>Tjek</small>` : ""}</button>`).join("")}</div></div>`;
  }

  /** Hovedbutikkens varer først, så "Fra Netto" osv. for varer fra andre kæder. */
  _perButik(varer, linje) {
    const butik = (v) => (v.description || "").split(" · ")[1] || "";
    const andre = [...new Set(varer.map(butik).filter(Boolean))];
    return (
      varer.filter((v) => !butik(v)).map(linje).join("") +
      andre
        .map((b) => `<div class="gruppe"><ha-icon icon="mdi:storefront-outline"></ha-icon> Fra ${esc(b)}</div>${varer.filter((v) => butik(v) === b).map(linje).join("")}`)
        .join("")
    );
  }

  _mdBrug(md) {
    // Bruges den i dag eller i morgen: "Brug i dag". Senere (kun kød og fisk): "Frys samme dag".
    if (!md.brug) return "";
    const dage = Math.round((new Date(`${md.brug}T12:00`) - new Date(new Date().toDateString() + " 12:00")) / 86400000);
    if (dage > 1 && md.fryses) return `<span class="mdtag frys"><ha-icon icon="mdi:snowflake"></ha-icon>Frys samme dag – til ${esc(new Date(`${md.brug}T12:00`).toLocaleDateString("da-DK", { weekday: "long" }))}</span>`;
    const naar = dage <= 0 ? "i dag" : dage === 1 ? "i morgen" : new Date(`${md.brug}T12:00`).toLocaleDateString("da-DK", { weekday: "long" });
    return `<span class="mdtag"><ha-icon icon="mdi:silverware-fork-knife"></ha-icon>Bruges ${esc(naar)}</span>`;
  }

  _madspildButik(a) {
    // Madspild gælder kun én butik. Handler man et andet sted i dag, tjekkes den butik i stedet.
    const har = Object.keys(a.madspild || {}).length || (a.madspild_udsolgt || []).length || a.madspild_anden_butik;
    if (!a.kan_madspild || !har) return "";
    const b = this._mdButikker;
    const liste = b === "henter" || b === "skifter"
      ? `<div class="mdliste"><span class="hjaelp">${b === "henter" ? "Henter butikker …" : "Tjekker madspild i butikken …"}</span></div>`
      : Array.isArray(b)
        ? `<div class="mdliste">${b.length ? b.map((x) => `<button class="mdvalg ${x.valgt ? "valgt" : ""}" data-h="mdskift" data-id="${esc(x.id)}" data-navn="${esc(x.navn)}">
              <span>${esc(x.navn)}${x.egen ? " <small>(din butik)</small>" : ""}</span><small>${typeof x.km === "number" ? `${x.km.toFixed(1).replace(".", ",")} km` : ""}</small></button>`).join("")
            : `<span class="hjaelp">Kunne ikke hente butikkerne.</span>`}
            <span class="hjaelp">Varer, den butik ikke har, byttes til den almindelige vare og pris – og kommer tilbage, hvis de dukker op igen. Retterne er de samme.</span></div>`
        : "";
    return `<div class="mdbutik"><ha-icon icon="mdi:storefront-outline"></ha-icon><span>Madspild fra <b>${esc(a.madspild_butik || "")}</b></span>
        <button class="mdskiftknap" data-h="mdbutikker">${b ? "Luk" : "Handler et andet sted?"}</button></div>${liste}`;
  }

  _madspildInfo(a) {
    // Hvorfor der ingen madspild-varer er på listen, når reglen er slået til.
    if (!a.kan_madspild || !(a.regler || {}).madspild || Object.keys(a.madspild || {}).length) return "";
    const f = a.madspild_fundet;
    const tekst = f == null
      ? "Madspild bruges kun, når der handles i dag eller i morgen – lav en ny plan med handel i dag."
      : f === 0
        ? `Ingen nedsatte madvarer i ${esc(a.salling_butik || a.butik)} lige nu. Prøv igen om formiddagen, hvor der oftest er flest.`
        : `Der var ${f} nedsatte varer, men ingen passede til ugens retter.`;
    return `<div class="hjaelp"><ha-icon icon="mdi:clock-fast"></ha-icon> ${tekst}</div>`;
  }

  _vareLinje(v, liste) {
    const t = this._tilstand(v);
    const tilbud = v.summary.startsWith("🏷️");
    const kostplan = liste === "varer" && v.summary.endsWith(" · Kostplan");
    const madpakke = liste === "varer" && v.summary.endsWith(" · Madpakke");
    const tekst = kostplan ? v.summary.slice(0, -" · Kostplan".length) : madpakke ? v.summary.slice(0, -" · Madpakke".length) : v.summary;
    // "2 × REMA 1000 Hakket oksekød (400 g)" -> antal, navn og størrelse hver for sig, så navnet får plads.
    const [, antal, raa, str] = /^(?:(\d+) × )?(.*?)(?: \(([^()]*)\))?$/.exec(tekst.replace(/^🏷️\s*/, ""));
    // Et tilbud på flere ting: "Kikærter, bønner eller tomater → tomater" - hvilken der skal tages, som eget mærke.
    const [fuldt, tagVariant] = raa.split(" → ");
    const navn = fuldt.replace(/^REMA 1000 /i, "");
    const pris = (v.description || "").split(" · ")[0].replace(".00", "").replace(/(\d)\.(\d)/, "$1,$2");
    // Varer fra en anden kæde (fx Netto) har butikken efter prisen: "12.00 kr · Netto".
    const butik = liste === "varer" ? (v.description || "").split(" · ")[1] : "";
    // Madspild: ekstra nedsat i dag og kan blive udsolgt. Reserven er den almindelige vare.
    const pa = (this._hass.states[this._valgt] || {}).attributes || {};
    const md = liste === "varer" ? (pa.madspild || {})[v.uid] : null;
    const byttet = liste === "varer" && (pa.madspild_udsolgt || []).includes(v.uid);
    const rest = liste === "varer" && (pa.madspild_rest || []).includes(v.uid);
    // Brugt flere dage, og hvad der er tilovers af pakken - fx "Man · Ons" og "Rest ca. 600 g".
    const bu = liste === "varer" ? (pa.brug || {})[v.uid] : null;
    const brugTekst = bu
      ? `${(bu.dage || []).length > 1 ? `<span class="mdtag graa"><ha-icon icon="mdi:calendar-multiple"></ha-icon>${esc(bu.dage.join(" · "))}</span>` : ""}${
          bu.rest ? `<span class="mdtag graa"><ha-icon icon="mdi:fridge-outline"></ha-icon>Rest ca. ${esc(bu.rest)}</span>` : ""}`
      : "";
    const mdTekst = rest
      ? `<span class="mdtag graa"><ha-icon icon="mdi:cart-plus"></ha-icon>Resten – almindelig pris</span>`
      : byttet
      ? `<span class="mdtag ud"><ha-icon icon="mdi:swap-horizontal"></ha-icon>Madspild udsolgt – almindelig pris</span>`
      : md
      ? md.udsolgt
        ? `<span class="mdtag ud"><ha-icon icon="mdi:close-circle-outline"></ha-icon>Udsolgt – køb den almindelige</span>`
        : `<span class="mdtag"><ha-icon icon="mdi:clock-fast"></ha-icon>Madspild${md.pct ? ` −${esc(md.pct)} %` : ""}</span><span class="mdtag graa">${esc(md.stk)} stk${md.tjekket ? ` kl. ${esc(md.tjekket)}` : ""}</span>${
          Number(antal || 1) > Number(md.stk) ? `<span class="mdtag ud"><ha-icon icon="mdi:alert-outline"></ha-icon>Kun ${esc(md.stk)} stk – køb resten almindelig</span>` : ""
        }${this._mdBrug(md)}`
      : "";
    // På ekstra-listen vises antallet i knapperne i stedet for i navnet.
    // En egen vare, hvis pris er slået op: hvilken vare prisen er for.
    const fundet = liste === "ekstra" ? (pa.egne_fundet || {})[v.uid] : "";
    const meta = [antal && liste !== "ekstra" ? `<b>${esc(antal)} ×</b>` : "",
      [fundet ? esc(fundet.replace(/^REMA 1000 /i, "")) : "", str ? esc(str) : ""].filter(Boolean).join(" · ")].filter(Boolean).join(" ")
      + (butik ? ` <span class="butiktag">${esc(butik)}</span>` : "");
    return `<div class="vare ${t}" data-h="vare" data-liste="${liste}" data-uid="${esc(v.uid)}" data-tilstand="${t}">
      <span class="tjek">${t === "kurv" ? '<ha-icon icon="mdi:check"></ha-icon>' : t === "hjemme" ? '<ha-icon icon="mdi:home"></ha-icon>' : ""}</span>
      <span class="vtekst"><span class="vnavn">${esc(navn)}</span>
        ${tagVariant ? `<span class="vmeta"><span class="tag tagvalg"><ha-icon icon="mdi:hand-pointing-right"></ha-icon>Tag: ${esc(tagVariant)}</span></span>` : ""}
        ${meta || tilbud || butik || kostplan || madpakke ? `<span class="vmeta">${meta}${tilbud && !md ? `<span class="tag">Tilbud</span>` : ""}${kostplan ? `<span class="butiktag">Kostplan</span>` : ""}${madpakke ? `<span class="butiktag">Madpakke</span>` : ""}</span>` : ""}
        ${mdTekst || brugTekst ? `<span class="vmeta mdmeta">${mdTekst}${brugTekst}</span>` : ""}</span>
      <span class="vhoejre"><span class="vpris">${esc(pris)}</span>
        ${liste === "ekstra" && t !== "hjemme" ? this._antalKnapper(v) : ""}${liste === "ekstra" ? this._hverUgeKnap(v, pa) : ""}</span>
      ${
        t === "kurv"
          ? ""
          : `<button class="husknap ${t === "hjemme" ? "til" : ""}" data-h="husknap" data-liste="${liste}" data-uid="${esc(v.uid)}"
              aria-label="${t === "hjemme" ? "Skal alligevel købes" : "Har det hjemme"}"><ha-icon icon="${t === "hjemme" ? "mdi:home" : "mdi:home-outline"}"></ha-icon></button>`
      }
    </div>`;
  }

  /** ↻ = kommer med hver uge, også i en ny plan. Kun egne varer. */
  _hverUgeKnap(v, pa) {
    if (!(pa.egne || []).includes(v.uid)) return "";
    const til = (pa.hver_uge || []).includes(v.uid);
    return `<button class="hveruge ${til ? "til" : ""}" data-h="hveruge" data-uid="${esc(v.uid)}" data-til="${til ? "0" : "1"}"
      aria-label="${til ? "Kun denne uge" : "Hver uge"}" title="${til ? "Kommer hver uge – tryk for kun denne uge" : "Kun denne uge – tryk for hver uge"}"><ha-icon icon="mdi:repeat"></ha-icon></button>`;
  }

  _antalKnapper(v) {
    const antal = Number((/^(?:🏷️\s*)?(\d+) × /.exec(v.summary) || [])[1] || 1);
    const uid = esc(v.uid);
    return `<span class="antal" data-h="ingen">
      ${
        antal > 1
          ? `<button data-h="eminus" data-uid="${uid}" data-antal="${antal}" aria-label="Færre">−</button>`
          : `<button data-h="slet" data-uid="${uid}" aria-label="Fjern"><ha-icon icon="mdi:delete-outline"></ha-icon></button>`
      }
      <b>${antal}</b>
      <button data-h="eplus" data-uid="${uid}" data-antal="${antal}" aria-label="Flere">+</button></span>`;
  }

  /** Ekstra varer ud over aftensmaden: man skriver et behov, og AI finder tilbud. */
  /** Egne varer: det, man selv skriver på - adskilt fra aftensmaden, med pris kun når man beder om den. */
  _ekstraSektion(s) {
    if (!this._ekstraId) return "";
    const a = s.attributes;
    const raekke = { "": 0, kurv: 1, hjemme: 2 };
    const varer = [...this._ekstra].sort((x, y) => raekke[this._tilstand(x)] - raekke[this._tilstand(y)]);
    const ekLinje = (v) => this._vareLinje(v, "ekstra");
    const mangler = varer.filter((v) => this._tilstand(v) !== "hjemme");
    const finder = (a.status || "").startsWith("Finder priser");
    const ca = a.ekstra_uden_pris || a.ekstra_ca ? "ca. " : "";
    return `<div class="ekstra">
      <div class="sektion"><ha-icon icon="mdi:basket-plus-outline"></ha-icon><span>Øvrige indkøb</span>
        ${varer.length ? `<span class="mangler">${mangler.length} varer${a.ekstra_total ? ` · ${ca}${kr(a.ekstra_total)}` : ""}</span>` : ""}</div>
      <form class="behov-form" data-form="egen"><input name="egen" autocomplete="off" enterkeyhint="done" maxlength="80"
          placeholder="Tilføj vare, fx toiletpapir" value="${esc(this._inputs.egen || "")}"><button type="submit" class="plusknap" aria-label="Tilføj"><ha-icon icon="mdi:plus"></ha-icon></button></form>
      ${varer.filter((v) => this._tilstand(v) !== "kurv").map(ekLinje).join("")}
      ${this._koebt(varer.filter((v) => this._tilstand(v) === "kurv"), ekLinje, "Forsvinder 2 timer efter, de er købt.")}
      ${varer.length ? `<button class="knap findknap" data-h="findpriser" ${finder ? "disabled" : ""}>
          <ha-icon icon="${finder ? "mdi:timer-sand" : "mdi:tag-search-outline"}"></ha-icon>${finder ? "Finder priser …" : "Find priser"}</button>` : ""}
    </div>${this._ialt(s)}`;
  }

  /** Købte varer foldet sammen, så kun det, der mangler, fylder. "Tøm kurven" fjerner dem helt. */
  _koebt(varer, linje, note = "") {
    if (!varer.length) return "";
    this._visKoebt = this._visKoebt || new Set();
    const id = note ? "ekstra" : "varer";
    const aaben = this._visKoebt.has(id);
    return `<button class="vis-hjemme" data-h="koebt" data-k="${id}"><ha-icon icon="${aaben ? "mdi:chevron-up" : "mdi:chevron-down"}"></ha-icon>Købt (${varer.length})</button>
      ${aaben ? `${note ? `<div class="hjaelp">${note}</div>` : ""}${varer.map(linje).join("")}` : ""}`;
  }

  /** Aftensmad og øvrige indkøb tilsammen - kun når begge har noget. */
  _ialt(s) {
    const a = s.attributes;
    const mad = Number(s.state) || 0, egne = Number(a.ekstra_total) || 0;
    if (!mad || !egne) return "";
    const ca = a.ekstra_uden_pris || a.ekstra_ca || a.total_ca ? "ca. " : "";
    return `<div class="ialt"><span>I alt</span><b>${ca}${kr(mad + egne)}</b></div>`;
  }

  // ------------------------------------------------------------------ tegning

  _tegn() {
    if (!this._hass || !this.shadowRoot) return;
    const planer = this._planer();
    const s = this._hass.states[this._valgt];
    if (!s) {
      this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card><div class="tom">
        <ha-icon icon="mdi:silverware-fork-knife"></ha-icon><div>Madplan er ikke sat op endnu.<br>
        <small>Tilføj integrationen under Indstillinger → Enheder og tjenester.</small></div></div></ha-card>`;
      return;
    }
    const a = s.attributes;
    const farve = this._farve(a);
    const n = this._hass.states[a.personer_entitet]?.state;
    const dage = (a.dag_entiteter || []).map((e) => this._hass.states[e]);
    const idag = idagIso();
    if (this._dagValgt == null) {
      const i = dage.findIndex((d) => d?.attributes.dato === idag);
      this._dagValgt = i >= 0 ? i : 0;
    }
    const harPlan = a.antal_retter > 0 || dage.some((d) => d && d.state !== "–");
    const uge = this.shadowRoot.querySelector(".uge");
    const rul = uge ? uge.scrollLeft : null;
    const butRul = this.shadowRoot.querySelector(".butikker")?.scrollLeft || 0;
    const fokus = this._fokusNavn || this.shadowRoot.activeElement?.name;
    this._fokusNavn = null;
    this.shadowRoot.innerHTML = `<style>${CSS}</style>
      <ha-card style="--brand:${esc(farve)};--brand-tekst:${tekstPaa(farve)}">
        ${this._butikker(planer)}
        ${this._top(s, n)}
        ${
          harPlan
            ? `${this._uge(dage, this._dagValgt)}${this._dag(dage[this._dagValgt], this._dagValgt)}${this._indkob(s)}`
            : this._opstart(a, n)
        }
      </ha-card>`;
    if (fokus) this._fokuser(fokus);
    const nyUge = this.shadowRoot.querySelector(".uge");
    if (nyUge) {
      if (rul !== null) nyUge.scrollLeft = rul;
      else nyUge.querySelector(".valgt")?.scrollIntoView({ block: "nearest", inline: "center" });
    }
    const nyeButikker = this.shadowRoot.querySelector(".butikker");
    if (nyeButikker) nyeButikker.scrollLeft = butRul;
  }

  // Første gang (ingen madplan endnu): tre ting på én skærm - butikken, hvor mange I er, og hvad I ikke spiser -
  // og så "Lav min madplan". Alt andet har gode standardvalg og findes under Regler.
  _opstart(a, n) {
    const r = a.regler || {};
    const valg = [["Gluten", "allergier", "gluten"], ["Laktose", "allergier", "laktose"], ["Nødder", "allergier", "nødder"],
      ["Fisk", "allergier", "fisk"], ["Skaldyr", "allergier", "skaldyr"], ["Svinekød", "undgaa", "svinekød"], ["Svampe", "undgaa", "svampe"],
      ["Kød", "undgaa", "kød"]];
    const til = (felt, v) => (r[felt] || []).some((x) => String(x).toLowerCase() === v);
    const status = a.status && a.status !== "Klar" ? a.status : "";
    return `<section class="opstart">
      <h2>Lad os lave jeres første madplan</h2>
      <div class="ops-trin"><span class="nr">1</span><div><b>Butik</b><small>I handler i ${esc(a.butik)} - skift under Konfigurer</small></div></div>
      <div class="ops-trin"><span class="nr">2</span><div><b>Hvor mange er I?</b>
        <div class="ops-pers"><button data-h="minus" aria-label="Færre">−</button><span>${esc(n || 4)} ${n === 1 ? "person" : "personer"}</span><button data-h="plus" aria-label="Flere">+</button></div></div></div>
      <div class="ops-trin"><span class="nr">3</span><div><b>Noget I ikke spiser?</b>
        <div class="ops-chips">${valg.map(([navn, felt, v]) => `<button class="chip ${til(felt, v) ? "til" : ""}" data-h="opsvalg" data-felt="${felt}" data-v="${esc(v)}" aria-pressed="${til(felt, v)}">${esc(navn)}</button>`).join("")}</div></div></div>
      <div class="ops-trin"><span class="nr">4</span><div><b>Hvordan skal retterne vælges?</b>
        ${this._kildeValg(a)}</div></div>
      <button class="ops-lav" data-h="ny" ${status.endsWith("…") ? "disabled" : ""}><ha-icon icon="mdi:auto-fix"></ha-icon>${status.endsWith("…") ? esc(status) : "Lav min madplan"}</button>
      ${status && !status.endsWith("…") ? `<div class="ops-fejl">${esc(status)}</div>` : ""}
      <p class="ops-note">Retterne bygges på ugens tilbud. I kan altid skifte under Regler.</p>
    </section>`;
  }

  // Sparet på tilbud (avisens førpris minus tilbudsprisen) - denne uge og i alt i måneden; en lille linje, intet nyt felt
  _spar(a) {
    if (!a.sparet_tilbud && !a.sparet_maaned) return "";
    const maaned = new Date().toLocaleDateString("da-DK", { month: "long" });
    return `<div class="spar"><ha-icon icon="mdi:tag-heart-outline"></ha-icon><span>Sparet på tilbud: <b>${kr(a.sparet_tilbud || 0)}</b> denne uge${
      a.sparet_maaned > (a.sparet_tilbud || 0) ? ` · ${kr(a.sparet_maaned)} i ${esc(maaned)}` : ""}</span></div>`;
  }

  _hjKald(service, data = {}) {
    return this._hass.connection
      .sendMessagePromise({ type: "call_service", domain: "madplan", service, service_data: data, return_response: true })
      .then((r) => r?.response);
  }

  _hjHent() {
    this._hjKald("hjaelp_status").then((r) => { this._hjStatus = r || {}; if (r?.tjek?.resultat && !this._hjTjek) this._hjTjek = r.tjek.resultat; this._tegn(); }).catch(() => {});
  }

  _appLinks(aendring = {}) {
    this._appData = this._appData || null;
    this._hass
      .callWS({ type: "madplan/app_links", ...aendring })
      .then((d) => { this._appData = d; this._tegn(); })
      .catch(() => {});
  }

  _enRet(a) {
    const liste = a.en_ret || [];
    return liste.find((r) => r.id === this._enValgt) || liste[0];
  }

  _kildeValg(a) {
    const valgt = a.kilde || (a.har_ai ? "blandet" : "uden");
    const valg = [
      ["uden", "Uden AI", "Gratis og stabilt – retter fra samlingen og jeres egne"],
      ["blandet", "Blandet", "Kendte retter med sikre priser plus to nye fra AI'en hver uge", "Anbefalet med AI"],
      ["ai", "Kun AI", "Nye retter hver gang, men lidt mere usikre varer og priser"],
    ];
    return `<div class="kilder">${valg.map(([v, t, tekst, maerke]) => {
      const kan = v === "uden" || a.har_ai;
      return `<button class="kilde ${valgt === v ? "valgt" : ""}" data-h="kilde" data-v="${v}" aria-pressed="${valgt === v}" ${kan ? "" : "disabled"}>
        <span class="ktop"><b>${t}</b>${maerke && a.har_ai ? `<em>${maerke}</em>` : ""}</span><small>${tekst}</small></button>`;
    }).join("")}</div>
      ${a.har_ai ? "" : `<small class="khjaelp"><ha-icon icon="mdi:robot-outline"></ha-icon>Blandet og Kun AI kræver en AI: Indstillinger › Enheder og tjenester › Madplan › Konfigurer › vælg en AI (fx Google Gemini eller OpenAI).</small>`}`;
  }
}

const CSS = `
  .kostplan { padding: 14px; margin-top: 12px; }
  .kostplan-maaltid { display: grid; gap: 2px; margin: 8px 0; }
  .kostplan-status { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; }
  .kostplan-form { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 8px; margin-top: 10px; }
  .kostplan-form label { display: grid; gap: 3px; font-size: .85em; }
  .kostplan-form input { width: 100%; min-width: 0; box-sizing: border-box; padding: 6px; border: 1px solid var(--divider-color);
    border-radius: 6px; color: var(--primary-text-color); background: var(--card-background-color); }
  .kostplan-form .knapper { grid-column: 1 / -1; margin: 0; }

  :host { --radius: 16px; }
  ha-card { overflow: hidden; container-type: inline-size; }
  ha-icon { --mdc-icon-size: 18px; flex: none; }
  button { font: inherit; color: inherit; }
  small { color: var(--secondary-text-color); }

  /* Butiksvælger */
  .butikker { display: flex; gap: 8px; padding: 12px 12px 0; overflow-x: auto; scrollbar-width: none;
    overscroll-behavior-x: contain; }
  .uge { overscroll-behavior-x: contain; }
  .butik { position: relative; display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 12px;
    border: 1px solid var(--divider-color); background: var(--card-background-color); cursor: pointer; flex: none; }
  .butik img { height: 24px; width: 40px; object-fit: contain; background: #fff; border-radius: 6px; padding: 2px; }
  .butik.valgt { border: 2px solid var(--b); box-shadow: 0 2px 8px rgba(0,0,0,.12); }
  .bnavn { font-weight: 500; }
  .btotal { color: var(--secondary-text-color); font-size: 13px; }
  .billigst { position: absolute; top: -7px; right: 6px; font-size: 10px; font-weight: 700; padding: 1px 6px;
    border-radius: 6px; background: #2e7d32; color: #fff; text-transform: uppercase; letter-spacing: .4px; }

  /* Top */
  .top { margin: 12px; padding: 16px; border-radius: var(--radius); color: var(--brand-tekst);
    background: linear-gradient(135deg, var(--brand), color-mix(in srgb, var(--brand) 70%, #000)); }
  .top-linje { display: flex; align-items: center; gap: 12px; }
  .logo { background: #fff; border-radius: 12px; padding: 6px; width: 44px; height: 44px; display: grid; place-items: center; flex: none; }
  .logo img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .titel { font-size: 22px; font-weight: 600; line-height: 1.2; }
  .under { opacity: .85; font-size: 14px; }
  .tal { display: flex; gap: 22px; margin: 16px 0 4px; flex-wrap: wrap; align-items: flex-end; }
  .tal div { display: flex; flex-direction: column; }
  .tal b { font-size: 18px; }
  .tal .stor b { font-size: 30px; line-height: 1.1; }
  .tal small { color: inherit; opacity: .8; }
  .fordeling { margin-top: 10px; font-size: 13px; }
  .fbar { height: 6px; border-radius: 3px; background: rgba(255,255,255,.3); overflow: hidden; }
  .fbar div { height: 100%; background: var(--brand-tekst); border-radius: 3px; }
  .ftekst { display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-top: 4px; opacity: .9; }
  .ftekst span { display: inline-flex; align-items: center; gap: 5px; }
  .prik { width: 8px; height: 8px; border-radius: 50%; background: rgba(255,255,255,.4); display: inline-block; }
  .prik.fuld { background: var(--brand-tekst); }
  .opstart { padding: 18px 16px 20px; display: grid; gap: 14px; }
  .opstart h2 { margin: 0; font-size: 20px; }
  .ops-trin { display: flex; gap: 12px; align-items: flex-start; }
  .ops-trin .nr { flex: none; width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; font-weight: 700; font-size: 13px;
    background: var(--brand, #1c4fb8); color: var(--brand-tekst, #fff); }
  .ops-trin b { display: block; font-size: 15px; } .ops-trin small { opacity: .75; font-size: 13px; }
  .ops-pers { display: flex; align-items: center; gap: 14px; margin-top: 8px; }
  .ops-pers button { width: 36px; height: 36px; border-radius: 50%; border: 1px solid var(--divider-color, #ccd); background: none; font-size: 20px; color: inherit; cursor: pointer; }
  .ops-pers span { font-weight: 700; font-size: 16px; min-width: 92px; text-align: center; }
  .ops-chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
  .ops-chips .chip { border: 1px solid var(--divider-color, #ccd); background: none; color: inherit; border-radius: 99px; padding: 7px 13px; font: inherit; font-size: 14px; cursor: pointer; }
  .ops-chips .chip.til { background: var(--brand, #1c4fb8); color: var(--brand-tekst, #fff); border-color: transparent; }
  .ops-lav { display: flex; align-items: center; justify-content: center; gap: 8px; border: 0; border-radius: 16px; padding: 14px; font: inherit;
    font-size: 16px; font-weight: 700; cursor: pointer; background: var(--brand, #1c4fb8); color: var(--brand-tekst, #fff); }
  .ops-lav[disabled] { opacity: .7; cursor: default; }
  .ops-fejl { color: var(--error-color, #c62828); font-size: 13px; } .ops-note { margin: 0; font-size: 13px; opacity: .75; line-height: 1.4; }
  .spar { display: flex; align-items: center; gap: 6px; margin-top: 8px; font-size: 13px; color: #1b8a4b; }
  .kilder { display: grid; gap: 8px; margin-top: 8px; }
  .kilde { display: grid; gap: 2px; text-align: left; border: 1px solid var(--divider-color, #ccd); background: none; color: inherit;
    border-radius: 14px; padding: 10px 12px; font: inherit; cursor: pointer; }
  .kilde .ktop { display: flex; align-items: center; gap: 8px; }
  .kilde em { font-style: normal; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 99px;
    background: rgba(27,138,75,.14); color: #1b8a4b; }
  .kilde small { color: var(--secondary-text-color); font-size: 13px; }
  .kilde.valgt { border-color: var(--brand, #1c4fb8); box-shadow: inset 0 0 0 1px var(--brand, #1c4fb8); background: rgba(28,79,184,.07); }
  .kilde[disabled] { opacity: .5; cursor: default; }
  .khjaelp { display: flex; gap: 6px; align-items: flex-start; margin-top: 8px; color: var(--secondary-text-color); font-size: 12px; }
  .khjaelp ha-icon { --mdc-icon-size: 16px; flex: none; }
  .nytkort { margin-top: 12px; padding: 12px; border-radius: 16px; background: rgba(28,79,184,.08); }
  .nytkort .ntop { display: flex; gap: 8px; align-items: flex-start; }
  .nytkort .ntop ha-icon { color: var(--brand, #1c4fb8); flex: none; }
  .nytkort .senere { margin-top: 8px; border: none; background: none; color: var(--secondary-text-color); font: inherit; font-size: 14px;
    cursor: pointer; padding: 6px 4px; }
  .aitjek { display: flex; gap: 8px; align-items: flex-start; margin-top: 8px; font-size: 13px; }
  .aitjek span { display: flex; flex-direction: column; gap: 2px; }
  .aitjek small { color: var(--secondary-text-color); }
  .aitjek.ok { color: #1b8a4b; align-items: center; }
  .aitjek ha-icon { --mdc-icon-size: 18px; flex: none; }
  .spar ha-icon { --mdc-icon-size: 17px; } .spar b { font-weight: 700; }
  .senest { display: flex; align-items: center; gap: 6px; margin-top: 8px; font-size: 13px; opacity: .9; }
  .arbejder { height: 4px; border-radius: 2px; background: rgba(255,255,255,.3); overflow: hidden; margin-top: 10px; }
  .streg { height: 100%; width: 40%; background: var(--brand-tekst); border-radius: 2px; animation: glid 1.4s ease-in-out infinite; }
  @keyframes glid { from { transform: translateX(-100%); } to { transform: translateX(250%); } }
  .status { display: flex; gap: 8px; align-items: center; margin-top: 10px; font-size: 14px; }
  .status.fejl { background: rgba(0,0,0,.2); padding: 8px 10px; border-radius: 10px; }
  .handlinger { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-top: 14px; flex-wrap: wrap; }
  .personer { display: inline-flex; align-items: center; gap: 6px; background: rgba(255,255,255,.18); border-radius: 22px; padding: 4px; }
  .personer span { display: inline-flex; align-items: center; gap: 4px; padding: 0 6px; font-weight: 600; }
  .rund { width: 32px; height: 32px; border-radius: 50%; border: none; background: rgba(255,255,255,.25);
    color: var(--brand-tekst); font-size: 20px; line-height: 1; cursor: pointer; }

  /* Knapper */
  .knapper { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
  .knap { display: inline-flex; align-items: center; justify-content: center; gap: 6px; border: none; border-radius: 22px;
    padding: 9px 16px; cursor: pointer; font-weight: 500; background: var(--brand); color: var(--brand-tekst); transition: transform .1s; }
  .knap:active { transform: scale(.96); }
  .knap.lys { background: #fff; color: #1c1c1c; }
  .knap.graa { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .knap.fuld { width: 100%; padding: 12px; }
  .flytvalg { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 10px; font-size: 13px; }
  .flytvalg > span { color: var(--secondary-text-color); }
  .flytvalg > div { display: flex; gap: 6px; flex-wrap: wrap; }
  .flytvalg button { min-width: 44px; height: 36px; padding: 0 10px; border-radius: 18px; border: 1px solid var(--divider-color);
    background: none; color: var(--primary-text-color); font: inherit; cursor: pointer; }
  .flytvalg button:active { background: var(--brand); border-color: var(--brand); color: var(--brand-tekst); }
  .knap.bekraeft { background: #ef6c00 !important; color: #fff !important; }

  /* Ugestribe */
  .uge { display: grid; grid-template-columns: repeat(7, minmax(84px, 1fr)); gap: 8px; padding: 4px 12px 8px;
    overflow-x: auto; scrollbar-width: none; scroll-snap-type: x mandatory; }
  .uge::-webkit-scrollbar, .butikker::-webkit-scrollbar { display: none; }
  .pille { display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 10px 6px; border-radius: 14px;
    border: 1px solid var(--divider-color); background: var(--card-background-color); cursor: pointer; scroll-snap-align: center; }
  .pille.valgt { border: 2px solid var(--brand); background: color-mix(in srgb, var(--brand) 10%, var(--card-background-color)); }
  .pille.idag .pdag { background: var(--brand); color: var(--brand-tekst); padding: 0 8px; border-radius: 8px; }
  .pille.fjernet { opacity: .55; }
  .pdag { font-weight: 700; font-size: 13px; }
  .pdato { font-size: 12px; color: var(--secondary-text-color); }
  .pbillede { width: 48px; height: 48px; border-radius: 50%; background: #fff; display: grid; place-items: center;
    overflow: hidden; margin: 4px 0; border: 1px solid var(--divider-color); color: #9e9e9e; }
  .pbillede img { width: 100%; height: 100%; object-fit: contain; }
  .pnavn { font-size: 11px; line-height: 1.25; text-align: center; display: -webkit-box; -webkit-line-clamp: 2;
    -webkit-box-orient: vertical; overflow: hidden; min-height: 2.5em; }

  /* Dagens ret */
  .detalje { margin: 4px 12px 12px; border-radius: var(--radius); border: 1px solid var(--divider-color); overflow: hidden; }
  .hero { position: relative; background: #fff; height: 170px; display: grid; place-items: center; color: #bdbdbd; }
  .hero img { max-height: 150px; max-width: 80%; object-fit: contain; }
  .hero ha-icon { --mdc-icon-size: 64px; }
  .dagmaerke { position: absolute; left: 12px; top: 12px; background: var(--brand); color: var(--brand-tekst);
    padding: 4px 10px; border-radius: 10px; font-size: 13px; font-weight: 600; }
  .info { padding: 14px 16px 16px; }
  .navn { font-size: 20px; font-weight: 600; line-height: 1.25; }
  .kort { color: var(--secondary-text-color); margin-top: 4px; }
  .fakta { display: flex; gap: 8px; flex-wrap: wrap; margin: 12px 0 8px; }
  .fakta span { display: inline-flex; align-items: center; gap: 5px; padding: 5px 10px; border-radius: 16px;
    background: var(--secondary-background-color); font-size: 13px; font-weight: 500; }
  .sundhed { display: flex; align-items: center; gap: 6px; color: #2e7d32; font-size: 14px; }
  .faner { display: flex; gap: 4px; margin: 14px 0 6px; background: var(--secondary-background-color); border-radius: 12px; padding: 3px; }
  .faner button { flex: 1; border: none; background: none; padding: 8px; border-radius: 10px; cursor: pointer;
    font-weight: 500; color: var(--secondary-text-color); }
  .faner button.aktiv { background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 1px 3px rgba(0,0,0,.15); }
  .ing { list-style: none; padding: 0; margin: 8px 0 0; columns: 2 200px; column-gap: 20px; }
  .ing li { padding: 6px 0; border-bottom: 1px dashed var(--divider-color); break-inside: avoid; }
  .udf-knap { display: inline-flex; align-items: center; gap: 6px; margin-top: 10px; padding: 8px 14px; border-radius: 18px;
    border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); font: inherit; cursor: pointer; }
  .udf-knap.venter { cursor: default; color: var(--secondary-text-color); }
  .udf-knap.venter ha-icon { animation: udfspin 1s linear infinite; }
  @keyframes udfspin { to { transform: rotate(360deg); } }
  .udf-mark { display: flex; align-items: center; gap: 6px; margin-top: 8px; font-size: 13px; font-weight: 700; color: var(--brand); }
  .udf-tips { margin-top: 10px; padding: 10px 12px; border-radius: 12px; background: var(--secondary-background-color); font-size: 14px; }
  .udf-tips ul { margin: 6px 0 0; padding-left: 18px; }
  .udf-fejl { margin-top: 6px; font-size: 13px; color: var(--error-color, #c62828); }
  .trin { list-style: none; padding: 0; margin: 8px 0 0; counter-reset: t; }
  .trin li { display: flex; gap: 10px; padding: 6px 0; counter-increment: t; }
  .trin li::before { content: counter(t); flex: none; width: 24px; height: 24px; border-radius: 50%; background: var(--brand);
    color: var(--brand-tekst); display: grid; place-items: center; font-size: 13px; font-weight: 700; }
  .overskrift { font-weight: 600; font-size: 15px; margin: 18px 0 4px; }
  .tom-dag { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; padding: 16px; }
  .tom-dag > ha-icon { --mdc-icon-size: 36px; color: var(--secondary-text-color); }
  .tom-dag .knapper { margin: 0 0 0 auto; }
  @container (min-width: 640px) {
    .detalje:not(.tom-dag) { display: grid; grid-template-columns: 280px 1fr; }
    .hero { height: auto; min-height: 220px; }
  }

  /* Indkøb */
  .indkob { margin: 0 12px 16px; padding: 16px; border-radius: var(--radius); background: var(--secondary-background-color); }
  .sektion { display: flex; align-items: center; gap: 8px; font-size: 18px; font-weight: 600; }
  .sektion ha-icon { --mdc-icon-size: 22px; }
  .mangler { margin-left: auto; font-size: 14px; font-weight: 500; color: var(--secondary-text-color); }
  .hjaelp { font-size: 13px; color: var(--secondary-text-color); margin: 4px 0 10px; }
  .fremdrift { height: 6px; border-radius: 3px; background: var(--divider-color); overflow: hidden; margin-bottom: 8px; }
  .fremdrift div { height: 100%; background: #2e7d32; border-radius: 3px; transition: width .3s; }
  .vare { display: flex; align-items: center; gap: 10px; padding: 10px 2px; border-bottom: 1px solid var(--divider-color); cursor: pointer; }
  .tjek { width: 22px; height: 22px; border-radius: 50%; border: 2px solid var(--secondary-text-color); flex: none;
    display: grid; place-items: center; }
  .tjek ha-icon { --mdc-icon-size: 15px; }
  .vtekst { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .vnavn { line-height: 1.3; overflow-wrap: anywhere; }
  .vmeta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12px; color: var(--secondary-text-color); }
  .vmeta b { color: var(--primary-text-color); font-weight: 700; }
  .vmeta .tag { margin-left: 0; }
  .vhoejre { display: flex; flex-direction: column; align-items: flex-end; gap: 4px; flex: none; }
  .vare.hjemme .vnavn, .vare.kurv .vnavn { text-decoration: line-through; color: var(--secondary-text-color); }
  .vare.kurv .tjek { background: #2e7d32; border-color: #2e7d32; color: #fff; }
  .vare.hjemme .tjek { background: var(--secondary-background-color); border-color: var(--divider-color); color: var(--secondary-text-color); }
  .vare.kurv, .vare.hjemme { opacity: .75; }
  .husknap { width: 34px; height: 34px; flex: none; border-radius: 50%; border: none; cursor: pointer; display: grid; place-items: center;
    background: none; color: var(--secondary-text-color); }
  .husknap ha-icon { --mdc-icon-size: 20px; }
  .husknap.til { color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .hjaelp ha-icon { --mdc-icon-size: 15px; vertical-align: -2px; }
  .kurvstatus { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 8px 0 6px; font-size: 14px; min-height: 34px; }
  .kurvstatus > span { display: inline-flex; align-items: center; gap: 6px; }
  .kurvstatus ha-icon { --mdc-icon-size: 18px; color: #2e7d32; }
  .knap.lille { padding: 6px 12px; font-size: 13px; }
  .dagpers { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 12px 0 4px; padding: 8px 10px; border-radius: 18px;
    background: var(--secondary-background-color); }
  .dagpers > ha-icon { color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .dagpers .dptekst { flex: 1; font-weight: 600; }
  .dagpers.gaester { background: color-mix(in srgb, var(--brand) 14%, transparent); }
  .dagpers .stepper { display: inline-flex; align-items: center; gap: 4px; padding: 3px; border-radius: 20px; background: var(--card-background-color); }
  .dagpers .stepper button { width: 30px; height: 30px; border-radius: 50%; border: none; cursor: pointer; font-size: 18px;
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .dagpers .stepper span { min-width: 24px; text-align: center; font-weight: 800; }
  .dagpers.kok.valgt { background: color-mix(in srgb, var(--brand) 14%, transparent); }
  .dagpers select, .dagpers input { padding: 6px 10px; border-radius: 18px; border: 1px solid var(--divider-color); font: inherit; outline: none;
    background: var(--card-background-color); color: var(--primary-text-color); max-width: 100%; }
  .dagpers input { flex-basis: 100%; box-sizing: border-box; }
  .dagpers .nulstil { flex-basis: 100%; border: none; background: none; color: var(--secondary-text-color); font: inherit; font-size: 13px;
    text-align: right; cursor: pointer; text-decoration: underline; padding: 0; }
  .gaest { display: inline-flex; align-items: center; gap: 2px; color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .gaest ha-icon { --mdc-icon-size: 14px; }
  .tag { font-size: 11px; font-weight: 700; padding: 1px 6px; border-radius: 6px; background: var(--brand);
    color: var(--brand-tekst); vertical-align: middle; margin-left: 4px; }
  .ikkelist { display: flex; gap: 8px; align-items: flex-start; margin: 8px 0; padding: 8px 12px; border-radius: 12px;
    background: rgba(245, 158, 11, 0.15); color: var(--primary-text-color); font-size: 14px; }
  .ikkelist ha-icon { --mdc-icon-size: 18px; color: #f59e0b; flex: none; }
  .tag.tagvalg { background: #f59e0b; color: #1f1300; margin-left: 0; display: inline-flex; align-items: center; gap: 3px; font-size: 12px; }
  .tag.tagvalg ha-icon { --mdc-icon-size: 13px; }
  .vpris { color: var(--secondary-text-color); white-space: nowrap; font-size: 14px; }
  .ekstra { margin-top: 22px; padding-top: 16px; border-top: 2px solid var(--divider-color); }
  .behov-form { display: flex; gap: 8px; margin: 8px 0; }
  .behov-form input { flex: 1; min-width: 0; padding: 10px 14px; border-radius: 22px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); color: var(--primary-text-color); font: inherit; outline: none; }
  .behov-form input:focus { border-color: var(--brand); }
  .behov-form button { display: inline-flex; align-items: center; gap: 6px; border: none; border-radius: 22px; padding: 0 14px;
    background: var(--brand); color: var(--brand-tekst); font: inherit; font-weight: 500; cursor: pointer; white-space: nowrap; }
  .behov-form button[disabled] { opacity: .6; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin: 4px 0 6px; }
  .chip-behov { display: inline-flex; align-items: center; gap: 4px; padding: 5px 8px 5px 12px; border-radius: 16px;
    border: 1px solid var(--divider-color); background: var(--card-background-color); cursor: pointer; font-size: 13px; }
  .chip-behov ha-icon { --mdc-icon-size: 14px; opacity: .6; }
  .chip-behov.bekraeft { background: #ef6c00; color: #fff; border-color: #ef6c00; }
  .mdmeta { flex-wrap: wrap; gap: 4px; margin-top: 2px; }
  .mdbutik { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 8px 0; padding: 10px 12px; border-radius: 12px;
    background: rgba(245, 158, 11, 0.12); font-size: 14px; }
  .mdbutik ha-icon { --mdc-icon-size: 20px; color: #b45309; }
  .mdbutik > span { flex: 1; min-width: 140px; }
  .mdskiftknap { border: 0; background: none; color: #b45309; font: inherit; font-weight: 700; cursor: pointer; padding: 6px 4px; }
  .mdliste { display: flex; flex-direction: column; gap: 6px; margin-bottom: 10px; }
  .mdvalg { display: flex; justify-content: space-between; align-items: center; gap: 8px; text-align: left; min-height: 44px; padding: 8px 12px;
    border-radius: 10px; border: 1px solid var(--divider-color, #ddd); background: var(--card-background-color, #fff); color: var(--primary-text-color); font: inherit; cursor: pointer; }
  .mdvalg.valgt { border: 2px solid #f59e0b; font-weight: 700; }
  .mdvalg small { color: var(--secondary-text-color); font-weight: 400; }
  .mdtag { display: inline-flex; align-items: center; gap: 3px; font-size: 11px; font-weight: 700; padding: 1px 6px; border-radius: 6px;
    background: rgba(245, 158, 11, 0.16); color: #b45309; }
  .mdtag ha-icon { --mdc-icon-size: 13px; }
  .mdtag { white-space: nowrap; }
  .mdtag.graa { background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .mdtag.ud { background: rgba(217, 45, 32, 0.14); color: #b42318; }
  .mdtag.frys { background: rgba(56, 152, 214, 0.15); color: #0b5f8a; }
  .kontakt:disabled { opacity: 0.4; cursor: default; }
  .butiktag { font-size: 11px; font-weight: 700; padding: 1px 6px; border-radius: 6px; background: var(--secondary-background-color);
    color: var(--primary-text-color); border: 1px solid var(--divider-color); }
  .gruppe ha-icon { --mdc-icon-size: 16px; vertical-align: -3px; }
  .gemt { font-size: 12px; color: var(--secondary-text-color); margin: 10px 2px 2px; }
  .behov-form .plusknap { width: 42px; padding: 0; justify-content: center; flex: none; }
  .behov-form .plusknap ha-icon { --mdc-icon-size: 22px; }
  .chip-kladde { display: inline-flex; align-items: center; gap: 4px; padding: 6px 8px 6px 12px; border-radius: 16px; border: none;
    background: color-mix(in srgb, var(--brand) 16%, transparent); color: var(--primary-text-color); cursor: pointer; font: inherit;
    font-size: 14px; font-weight: 600; animation: ind .15s ease-out; }
  .chip-kladde ha-icon { --mdc-icon-size: 15px; opacity: .6; }
  @keyframes ind { from { transform: scale(.8); opacity: 0; } }
  .findknap { width: 100%; padding: 12px; margin: 4px 0 8px; font-weight: 700; }
  .findknap[disabled] { opacity: .6; }
  .gruppe { margin: 14px 0 2px; font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: .4px;
    color: var(--secondary-text-color); }
  .hveruge { width: 30px; height: 30px; border-radius: 50%; border: none; background: none; cursor: pointer; padding: 0;
    display: inline-flex; align-items: center; justify-content: center; color: var(--disabled-text-color, #bbb); }
  .hveruge ha-icon { --mdc-icon-size: 18px; }
  .hveruge.til { color: var(--brand); }
  .ialt { display: flex; justify-content: space-between; align-items: baseline; margin-top: 16px; padding-top: 12px;
    border-top: 2px solid var(--divider-color); font-size: 16px; font-weight: 600; }
  .antal { display: inline-flex; align-items: center; gap: 2px; border: 1px solid var(--divider-color); border-radius: 18px;
    padding: 2px; flex: none; }
  .antal button { width: 28px; height: 28px; border-radius: 50%; border: none; background: none; cursor: pointer;
    font-size: 18px; line-height: 1; display: grid; place-items: center; color: var(--primary-text-color); }
  .antal button ha-icon { --mdc-icon-size: 16px; color: var(--secondary-text-color); }
  .antal b { min-width: 18px; text-align: center; font-size: 14px; }
  .mp { display: flex; align-items: center; gap: 8px; margin: 10px 0 4px; font-size: 14px; }
  .mp span:first-of-type { flex: 1; }
  .slet { border: none; background: none; cursor: pointer; color: var(--secondary-text-color); padding: 4px; display: grid; }
  .slet ha-icon { --mdc-icon-size: 16px; }
  .regnermed { margin: 10px 0; padding: 12px; border-radius: 14px; background: var(--secondary-background-color); }
  .rm-top { display: flex; gap: 8px; align-items: flex-start; font-size: 13.5px; line-height: 1.4; }
  .rm-top ha-icon { --mdc-icon-size: 20px; color: var(--primary-color); flex: none; }
  .rm-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
  .rm-chip { display: inline-flex; align-items: center; gap: 4px; border: 1px solid var(--divider-color); border-radius: 16px;
    padding: 6px 11px; background: var(--card-background-color); color: var(--primary-text-color); font: inherit; font-size: 13px; cursor: pointer; }
  .rm-chip.rm-tjek { border-color: var(--warning-color, #f59e0b); }
  .rm-chip.rm-tjek ha-icon { --mdc-icon-size: 16px; color: var(--warning-color, #f59e0b); }
  .rm-chip small { font-size: 11px; font-weight: 700; color: var(--warning-color, #f59e0b); }
  .vis-hjemme { display: flex; align-items: center; gap: 4px; border: none; background: none; padding: 12px 0 4px;
    cursor: pointer; color: var(--secondary-text-color); font-weight: 500; }

  .tom { display: flex; gap: 14px; align-items: center; padding: 20px; }
  .tom > ha-icon { --mdc-icon-size: 40px; color: var(--brand, var(--primary-color)); }
`;

/** Sidepanel: Madplan som en app med faner i toppen. Registreres automatisk af integrationen. */
class MadplanPanel extends MadplanCard {
  constructor() {
    super();
    this.setConfig({});
    this._side = "uge";
    this._fuld = true;
    this._app = !!window.MADPLAN_APP;  // åbnet fra et link uden login
    this._styr = this._app && !!window.MADPLAN_APP.voksen;  // voksen-link: må styre ugens plan
    this._profilStyr = this._styr && !!window.MADPLAN_APP.profilStyr;
  }

  set narrow(v) {
    this._narrow = v;
    const m = this.shadowRoot?.querySelector("ha-menu-button");
    if (m) m.narrow = v;
  }

  set panel(_v) {}

  set route(_v) {}

  set hass(hass) {
    super.hass = hass;
    const m = this.shadowRoot?.querySelector("ha-menu-button");
    if (m) m.hass = hass;
  }

  _billede(a, klasse) {
    return `<span class="${klasse}">${
      a.fjernet
        ? `<ha-icon icon="mdi:silverware-variant"></ha-icon>`
        : a.billede
          ? `<img src="${esc(a.billede)}" alt="" loading="lazy">`
          : `<ha-icon icon="mdi:food"></ha-icon>`
    }</span>`;
  }


  /** De tre måder at vælge retter på. Uden en AI kan kun "Uden AI" vælges - med et tip om, hvordan man tilføjer en. */

  /** Én gang for dem, der havde Madplan før: vælg, hvordan retterne skal vælges - eller "Senere". */
  _kildeKort(a) {
    if (a.kilde_valgt || !a.retter?.length) return "";
    return `<section class="nytkort"><div class="ntop"><ha-icon icon="mdi:creation-outline"></ha-icon>
      <b>Nyt: Madplan kan nu lave planer uden AI eller blande AI og faste retter</b></div>
      ${this._kildeValg(a)}
      <button class="senere" data-h="kildesenere">Senere</button></section>`;
  }

  /** AI'ens tjek af den færdige plan: "✓ Tjekket af AI" eller fundene (det sikre er rettet af Madplan selv). */
  _aiTjek(a) {
    const t = a.ai_tjek;
    if (!t) return "";
    if (t.fejl) return `<div class="info"><ha-icon icon="mdi:robot-outline"></ha-icon>${esc(t.fejl)}</div>`;
    const r = t.rettet || [];
    if (!r.length) return `<div class="aitjek ok"><ha-icon icon="mdi:check-decagram-outline"></ha-icon>Tjekket af AI</div>`;
    const n = t.antal || r.length;
    return `<div class="aitjek ok"><ha-icon icon="mdi:robot-outline"></ha-icon><span>AI rettede ${n} ting: ${esc(r.join(", "))}</span></div>`;
  }



  _overblik(s, n) {
    const a = s.attributes;
    const status = a.status && a.status !== "Klar" ? a.status : "";
    const arbejder = status.endsWith("…");
    return `<section class="overblik">
      <div class="tiles">
        <div class="tile hoved"><span class="ikon"><ha-icon icon="mdi:cart"></ha-icon></span>
          <b>${kr(s.state)}</b><small>${a.pris_ca ? "ca. pris at købe" : "at købe"}</small></div>
        <div class="tile"><span class="ikon"><ha-icon icon="mdi:silverware-fork-knife"></ha-icon></span>
          <b>${esc(String(a.pr_kuvert || 0).replace(".", ","))} kr</b><small>pr. kuvert</small></div>
        <div class="tile"><span class="ikon"><ha-icon icon="mdi:home-heart"></ha-icon></span>
          <b>${kr(a.sparet || 0)}</b><small>har I hjemme</small></div>
      </div>
      ${this._spar(a)}
      ${this._aiTjek(a)}
      ${this._kildeKort(a)}
      ${
        a.pris_ca
          ? `<div class="andel"><div class="abar"><div style="width:${Math.round(((a.pris_praecis || 0) / ((a.pris_praecis || 0) + a.pris_ca)) * 100)}%"></div></div>
             <div class="atekst"><span>${kr(a.pris_praecis)} tilbudspriser</span><span>ca. ${kr(a.pris_ca)} anslået</span></div></div>`
          : ""
      }
      ${a.ai_reserve ? `<div class="info"><ha-icon icon="mdi:robot-outline"></ha-icon>Lavet med ${esc(a.ai_reserve)}, fordi den valgte AI ikke svarede</div>` : ""}
      ${a.handl_senest ? `<div class="info"><ha-icon icon="mdi:calendar-clock"></ha-icon>${a.handledag ? `Handles ${esc(this._dato(a.handledag))} · ` : ""}tilbuddene gælder til ${esc(this._dato(a.handl_senest))}</div>` : ""}
      ${
        (a.advarsler || []).length
          ? `<button class="advarsler" data-h="side" data-side="regler"><ha-icon icon="mdi:alert-outline"></ha-icon>
              <span><b>Planen bryder ${a.advarsler.length === 1 ? "en af jeres regler" : `${a.advarsler.length} af jeres regler`}</b>
              ${a.advarsler.map((x) => `<small>${esc(x)}</small>`).join("")}</span></button>`
          : ""
      }
      ${
        status
          ? `<div class="statuspille ${arbejder ? "" : status.startsWith("✅") ? "ok" : "fejl"}">${arbejder ? '<span class="prik-puls"></span>' : '<ha-icon icon="mdi:information-outline"></ha-icon>'}${esc(status)}</div>`
          : ""
      }
      <div class="styring">
        ${
          n !== undefined
            ? `<div class="stepper"><button data-h="minus" aria-label="Færre">−</button>
               <span><ha-icon icon="mdi:account-group"></ha-icon>${esc(Math.round(Number(n)))} pers.</span>
               <button data-h="plus" aria-label="Flere">+</button></div>`
            : ""
        }
        ${this._dageValg(a)}
        ${this._handlerValg(a)}
        ${this._knap("ny", "Ny madplan", "mdi:auto-fix", "stor")}
      </div>
    </section>`;
  }

  _ugeSide(s, n, dage) {
    const idag = idagIso();
    const iAften = dage.findIndex((d) => d?.attributes.dato === idag);
    let html = this._overblik(s, n);
    if (iAften >= 0 && !dage[iAften].attributes.fjernet) {
      const d = dage[iAften];
      const a = d.attributes;
      html += `<button class="aften" data-h="aabn" data-dag="${iAften + 1}">
        ${this._billede(a, "abillede")}
        <span class="atekst2"><span class="etiket"><ha-icon icon="mdi:star-four-points"></ha-icon>I aften</span>
          <span class="anavn">${esc(d.state)}</span>
          <span class="ameta"><span><ha-icon icon="mdi:timer-outline"></ha-icon>${esc(a.tid ?? "?")} min</span>
            <span><ha-icon icon="mdi:cash"></ha-icon>${kr(a.pris)}</span>${a.gaester ? `<span><ha-icon icon="mdi:account-group"></ha-icon>${esc(a.personer)} pers.</span>` : ""}</span></span>
        <ha-icon class="pil" icon="mdi:arrow-right"></ha-icon></button>`;
    }
    html += `<div class="afsnit">Ugens retter</div><div class="dagliste">${dage
      .map((d, i) => {
        if (!d || i === iAften) return "";
        const a = d.attributes;
        const dato = (a.dato_kort || "").split("/")[0];
        return `<button class="dagrad ${a.fjernet ? "fjernet" : ""} ${a.dato && a.dato < idag ? "forbi" : ""}" data-h="aabn" data-dag="${i + 1}">
          <span class="datoblok"><small>${KORT[i]}</small><b>${esc(dato)}</b></span>
          <span class="rtekst"><span class="rnavn">${a.forbi ? "Før planen" : a.fjernet ? esc(d.state || "Ingen aftensmad") : esc(d.state)}</span>
            ${a.forbi ? `<span class="rinfo">Planen blev lavet senere</span>` : a.fjernet ? `<span class="rinfo">Spiser ude</span>` : a.rester_fra ? `<span class="rinfo">Rester fra ${esc(a.rester_fra.toLowerCase())} · intet at købe</span>` : `<span class="rinfo">${esc(a.tid ?? "?")} min · ${kr(a.pris)}${a.gaester ? ` · <b class="gaest"><ha-icon icon="mdi:account-group"></ha-icon>${esc(a.personer)}</b>` : ""}${a.dobbelt ? ` · <b class="gaest">2 dage</b>` : ""}</span>`}</span>
          ${this._billede(a, "rbillede")}
        </button>`;
      })
      .join("")}</div>`;
    return html;
  }

  _retSide(dage) {
    const i = this._dagValgt;
    const d = dage[i];
    const a = d?.attributes || {};
    const nav = `<div class="retnav">
        <button data-h="forrige" aria-label="Forrige dag"><ha-icon icon="mdi:chevron-left"></ha-icon></button>
        <span>${DAGE[i]} <small>${esc(a.dato_kort || "")}</small></span>
        <button data-h="naeste" aria-label="Næste dag"><ha-icon icon="mdi:chevron-right"></ha-icon></button></div>`;
    if (!d || a.fjernet || d.state === "–") return nav + this._dag(d, i);
    return `${nav}<article class="ret">
      <div class="retbillede">${a.billede ? `<img src="${esc(a.billede)}" alt="">` : `<ha-icon icon="mdi:food"></ha-icon>`}</div>
      ${a.min_ret ? `<span class="minmaerke"><ha-icon icon="mdi:heart"></ha-icon>Min ret</span>` : ""}
      <h1>${esc(d.state)}</h1>
      ${a.kort ? `<p class="kort">${esc(a.kort)}</p>` : ""}
      <div class="fakta">
        <span><ha-icon icon="mdi:timer-outline"></ha-icon>${esc(a.tid ?? "?")} min</span>
        <span><ha-icon icon="mdi:cash"></ha-icon>${kr(a.pris)}</span>
        <span><ha-icon icon="mdi:account"></ha-icon>${esc(String(a.pr_person ?? "?").replace(".", ","))} kr/pers.</span>
        ${a.kcal ? `<span title="AI'ens skøn pr. voksen portion"><ha-icon icon="mdi:fire"></ha-icon>ca. ${esc(a.kcal)} kcal</span>` : ""}
        ${a.protein ? `<span title="AI'ens skøn pr. voksen portion"><ha-icon icon="mdi:arm-flex-outline"></ha-icon>ca. ${esc(a.protein)} g protein</span>` : ""}
      </div>
      ${a.sundhed ? `<div class="sundhed"><ha-icon icon="mdi:leaf"></ha-icon>${esc(a.sundhed)}</div>` : ""}
      ${this._dagPersoner(a, i + 1)}
      <div class="kasse"><div class="overskrift"><ha-icon icon="mdi:basket-outline"></ha-icon>Ingredienser
          <small>${esc(a.personer ?? this._personer())} personer${a.dobbelt ? " · 2 dage" : ""}</small></div>
        <ul class="ing">${(a.ingredienser || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
      ${
        a.noter || /^https?:\/\//i.test(a.link || "")
          ? `<div class="kasse"><div class="overskrift"><ha-icon icon="mdi:heart-outline"></ha-icon>Jeres noter</div>
            ${a.noter ? `<p class="mnoter">${esc(a.noter)}</p>` : ""}
            ${/^https?:\/\//i.test(a.link || "") ? `<a class="mlink" href="${esc(a.link)}" target="_blank" rel="noopener noreferrer"><ha-icon icon="mdi:open-in-new"></ha-icon>Åbn jeres opskrift</a>` : ""}</div>`
          : ""
      }
      <div class="kasse"><div class="overskrift"><ha-icon icon="mdi:chef-hat"></ha-icon>Sådan gør du</div>
        ${this._trin(a, i + 1)}</div>
      <div class="knapper">
        ${this._knap("byt", "Byt ret", "mdi:swap-horizontal", "", i + 1)}
        ${this._flytKnap(a, i + 1)}
        ${this._knap("fjern", "Spiser ude", "mdi:close", "graa", i + 1)}
        ${this._resterKnap(a, i, dage)}
        ${a.min_ret || a.rester_fra ? "" : this._knap("gemmin", "Gem som min ret", "mdi:heart-plus-outline", "graa", i + 1)}
        ${this._hass.states[this._valgt]?.attributes.har_mail ? this._knap("dagmail", "Send på mail", "mdi:email-outline", "graa", i + 1) : ""}
        ${this._knap("print", "Print", "mdi:printer-outline", "graa", i + 1)}
      </div>${this._flytValg(a, i + 1)}
    </article>${this._kostplanDag(a)}${this._madpakkeDag(a)}`;
  }

  /** Mine retter: familiens egne opskrifter. Fælles for alle butikker; hver kan slås til og fra. */

  // Kortet om en ny version: små rettelser efter 7 dage, nye funktioner efter 2 dage, med det samme når ens egen fejl er rettet.
  _opdKort() {
    if (!this._hjStatus && !this._opdHentet && this._hass?.user?.is_admin) { this._opdHentet = true; this._hjHent(); }
    const u = this._hjStatus?.opdatering;
    if (!u || !u.due || !this._hass?.user?.is_admin) return "";
    const [ejer, repo] = String(u.repo || "Clahen86/ha-madplan").split("/");
    const url = `https://my.home-assistant.io/redirect/hacs_repository/?owner=${encodeURIComponent(ejer)}&repository=${encodeURIComponent(repo)}&category=integration`;
    return `<section class="kort opdkort"><div class="opdi">${u.fixed?.length ? "✅" : "⬆️"}</div><div class="opdt"><b>Ny version ${esc(u.version)}</b>${u.important ? ` <span class="opdv">Vigtig rettelse</span>` : ""}
      ${u.fixed?.length ? `<div class="opdr">Fejlen, du havde, er rettet: ${u.fixed.map((f) => esc(f.error)).join(" · ")}</div>` : ""}
      ${u.note ? `<div class="opdn">${esc(u.note)}</div>` : ""}<div class="opdn">Du har ${esc(u.current)}</div></div>
      <div class="opdb"><a href="${url}" target="_blank" rel="noopener">Opdater</a>${u.fixed?.length ? "" : `<button data-h="opdsenere">Senere</button>`}</div></section>`;
  }


  _hjSkrump(fil) {
    // Et billede gøres mindre i browseren: højst 1600 px som JPEG (et telefonbillede bliver ca. 300 kB).
    return new Promise((ok) => {
      const img = new Image(), url = URL.createObjectURL(fil);
      img.onload = () => {
        const k = Math.min(1, 1600 / Math.max(img.width, img.height)), c = document.createElement("canvas");
        c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
        ok({ name: fil.name, url: c.toDataURL("image/jpeg", 0.8) });
      };
      img.onerror = () => { URL.revokeObjectURL(url); ok(null); };
      img.src = url;
    });
  }

  _forslag() {  // "Passer også til dit hjem" og "Fra samme udvikler" under Hjælp (fælles fil i alle Clahen86's apps)
    const pladser = [["mp-forslag", "card"], ["mp-flere", "list"]].map(([id, mode]) => [this.shadowRoot.getElementById(id), mode]).filter(([e]) => e);
    if (!pladser.length) return;
    import(`/madplan/suggest.js${new URL(import.meta.url).search}`)  // same version as the card, never an old copy
    .then(({ defineSuggest }) => {
      for (const [e, mode] of pladser) {
        const k = `_sg_${mode}`;
        if (mode === "card" && !this._hass.user?.is_admin) continue;  // kun admins kan installere
        if (!this[k]) { this[k] = document.createElement(defineSuggest("madplan")); this[k].setAttribute("mode", mode); }
        this[k].hass = this._hass;
        if (e.isConnected) e.appendChild(this[k]);
      }
    }).catch(() => {});
  }

  _hjaelpSide() {
    const t = this._hjTjek, svar = this._hjSvar, del = this._hjStatus?.del ?? true, bil = this._hjBilleder || [];
    const tjek = t === "tjekker"
      ? `<p class="hjgraa">Tjekker tilbud, Salling, AI og beskeder …</p>`
      : Array.isArray(t)
        ? `<ul class="hjliste">${t.map((x) => `<li class="${x.ok ? "ok" : "fejl"}"><span>${x.ok ? "✅" : "❌"}</span><div><b>${esc(x.del)}</b><small>${esc(x.tekst)}</small></div></li>`).join("")}</ul>`
        : "";
    const hjaelp = svar && svar.id
      ? `<p class="hjok">Sendt ✓ – dit nummer er ${esc(svar.id)}. Nævn det, hvis du skriver til udvikleren.</p><button class="knap" data-h="hjny">Skriv en ny</button>`
      : `<p class="hjgraa">Skriv hvad der er galt, og vedhæft gerne billeder. Udvikleren får også tjekket og en kort beskrivelse af opsætningen – aldrig allergier, regler, opskrifter eller indkøbslister.</p>
        <textarea name="hjbesked" class="hjtekst" placeholder="Hvad er der galt? (valgfrit)">${esc(this._hjBesked || "")}</textarea>
        <div class="hjbilleder">${bil.map((b, i) => `<span><img src="${b.url}" alt=""><button data-h="hjfjern" data-i="${i}" aria-label="Fjern">✕</button></span>`).join("")}</div>
        ${bil.length < 3 ? `<label class="knap hjvedhaeft"><ha-icon icon="mdi:camera-outline"></ha-icon>Vedhæft billeder<input type="file" accept="image/*" multiple data-hjfil hidden></label>` : `<p class="hjgraa">Højst 3 billeder</p>`}
        ${svar === "fejl" ? `<p class="hjfejl">Kunne ikke sende lige nu. Prøv igen om lidt.</p>` : ""}
        <button class="knap stor" data-h="hjsend" ${svar === "sender" ? "disabled" : ""}><ha-icon icon="mdi:send"></ha-icon>${svar === "sender" ? "Sender …" : "Send"}</button>`;
    const sidst = this._hjStatus?.seneste_hjaelp?.id;
    const traade = (this._hjStatus?.svar?.reports || []).filter((r) => r.msgs?.length || r.id === sidst);
    const svarKort = traade.map((r, n) => `<section class="kort hjkort">${r.key && r.msgs?.length ? `<button class="knap" style="float:right;padding:2px 10px" data-h="hjluk" data-id="${esc(r.key)}">Luk</button>` : ""}<h2><ha-icon icon="mdi:message-reply-text-outline"></ha-icon>Svar fra udvikleren <small class="hjgraa">${esc(r.id)}</small></h2>
        ${r.msgs?.length ? r.msgs.map((m) => `<p class="${m.from === "dev" ? "hjok" : "hjgraa"}" style="white-space:pre-wrap"><b>${m.from === "dev" ? "Udvikleren" : "Dig"}:</b> ${esc(m.text)}</p>`).join("")
          : `<p class="hjgraa">Venter på svar – du får besked i Home Assistant, når udvikleren svarer.</p>`}
        ${n === 0 && r.msgs?.some((m) => m.from === "dev") ? `<textarea name="hjtilbage" class="hjtekst" placeholder="Skriv tilbage …">${esc(this._hjTilbage || "")}</textarea>
          ${this._hjTilbageStatus === "sendt" ? `<p class="hjok">Sendt ✓</p>` : this._hjTilbageStatus === "fejl" ? `<p class="hjfejl">Kunne ikke sende lige nu.</p>` : ""}
          <button class="knap" data-h="hjtilbage" data-id="${esc(r.id)}" ${this._hjTilbageStatus === "sender" ? "disabled" : ""}><ha-icon icon="mdi:reply"></ha-icon>${this._hjTilbageStatus === "sender" ? "Sender …" : "Send svar"}</button>` : ""}</section>`).join("");
    const noter = (this._hjStatus?.svar?.notes || []).filter((x) => x.msgs?.length).map((x) => `<section class="kort hjkort"><button class="knap" style="float:right;padding:2px 10px" data-h="hjluk" data-id="${esc(x.key)}">Luk</button><h2><ha-icon icon="mdi:message-alert-outline"></ha-icon>Besked fra udvikleren om en fejl</h2>
        ${x.msgs.map((m) => `<p class="hjok" style="white-space:pre-wrap">${esc(m.text)}</p>`).join("")}</section>`).join("");
    return `${noter}${svarKort}<section class="kort hjkort"><h2><ha-icon icon="mdi:clipboard-check-outline"></ha-icon>Tjek madplan</h2>
        <p class="hjgraa">Tjekker at tilbuddene hentes fra dine butikker, at Salling-nøglen og AI'en virker, og at beskederne kan sendes.</p>
        ${tjek}<button class="knap" data-h="hjtjek" ${t === "tjekker" ? "disabled" : ""}><ha-icon icon="mdi:play"></ha-icon>${Array.isArray(t) ? "Tjek igen" : "Tjek nu"}</button></section>
      <section class="kort hjkort"><h2><ha-icon icon="mdi:lifebuoy"></ha-icon>Få hjælp</h2>${hjaelp}</section>
      <section class="kort hjkort"><div class="hjdel"><div><b>Del anonymt, hvad der virker</b>
        <small>Hjælper alle: hvilke kæder der giver tilbud, varer søgningen ikke fandt, og fejl i appen. Aldrig allergier, regler, opskrifter, indkøbslister eller navne.</small></div>
        <button class="hjkontakt ${del ? "til" : ""}" data-h="hjdel" aria-pressed="${del}" aria-label="Del anonymt"></button></div></section>
      <div id="mp-forslag"></div><div id="mp-flere"></div>`;
  }

  _mineSide(a) {
    const r = a.regler || {};
    const mine = a.mine_retter || [];
    const hyp = r.mine_hyppighed || "nogle";
    this._mineData = this._mineData || {};
    const felt = (titel, f, id, v, pladsholder, raekker, max) =>
      `<label class="mfelt"><span>${titel}</span><textarea name="m_${f}_${esc(id)}" rows="${raekker}" maxlength="${max}"
        placeholder="${pladsholder}">${esc(v)}</textarea></label>`;
    const rk = mine
      .map((m, i) => {
        const nr = i + 1;
        const aaben = this._mineAaben === m.id;
        const d = this._mineData[m.id];
        const inp = (f) => this._inputs[`m_${f}_${m.id}`] ?? d?.[f] ?? "";
        const info = [m.aktiv ? "" : "Slået fra", m.har_opskrift ? "Egen opskrift" : "", m.dage === 2 ? "2 dage" : "", m.link ? "Link" : ""]
          .filter(Boolean)
          .join(" · ");
        return `<section class="rkort mret ${m.aktiv ? "" : "fra"}">
          <div class="mrad"><button class="mnavn" data-h="maaben" data-id="${esc(m.id)}"><b>${esc(m.navn)}</b><small>${info || "Tryk for at skrive opskriften"}</small></button>
            <button class="kontakt ${m.aktiv ? "til" : ""}" data-h="maktiv" data-id="${esc(m.id)}" role="switch" aria-checked="${m.aktiv}" aria-label="${esc(m.navn)} med i planen"><span></span></button></div>
          ${
            !aaben
              ? ""
              : !d
                ? `<div class="mdetaljer"><small class="mhjaelp">Henter opskriften …</small></div>`
                : `<div class="mdetaljer">
                ${this._profilStyr ? `<label class="mfelt"><span>Navn</span><input name="m_navn_${esc(m.id)}" maxlength="60" value="${esc(inp("navn") || m.navn)}"></label>` : ""}
                <div class="rlinje"><span class="rnavn2"><b>Portioner</b><small>Opskriften er til</small></span>
                  <div class="stepper"><button data-h="mport" data-id="${esc(m.id)}" data-d="-1" aria-label="Færre">−</button><span>${esc(d.portioner || 4)} pers.</span>
                  <button data-h="mport" data-id="${esc(m.id)}" data-d="1" aria-label="Flere">+</button></div></div>
                ${felt("Ingredienser", "ingredienser", m.id, inp("ingredienser"), "Én pr. linje, fx&#10;500 g hakket oksekød&#10;1 dåse hakkede tomater", 6, 2000)}
                ${felt("Fremgangsmåde", "fremgangsmaade", m.id, inp("fremgangsmaade"), "Ét trin pr. linje – vises præcis som I skriver det", 7, 4000)}
                ${felt("Noter til AI'en", "noter", m.id, inp("noter"), "Valgfrit, fx ingen chili, eller server med ris", 2, 400)}
                <input name="m_link_${esc(m.id)}" type="url" inputmode="url" autocomplete="off" placeholder="Link til opskriften (valgfrit)" value="${esc(inp("link"))}">
                <div class="rlinje"><span class="rnavn2"><b>Rækker til 2 dage</b><small>Dagen efter bliver rester</small></span>
                  <button class="kontakt ${m.dage === 2 ? "til" : ""}" data-h="mdage" data-id="${esc(m.id)}" role="switch" aria-checked="${m.dage === 2}" aria-label="Rækker til 2 dage"><span></span></button></div>
                <small class="mhjaelp">Gemmes, når du trykker udenfor feltet. AI'en finder varerne i tilbuddene og regner mængderne om til jer.</small>
                <div class="knapper">${/^https?:\/\//i.test(m.link || "") ? `<a class="knap graa" href="${esc(m.link)}" target="_blank" rel="noopener noreferrer"><ha-icon icon="mdi:open-in-new"></ha-icon><span>Åbn link</span></a>` : ""}
                  ${this._knap("mslet", "Slet opskriften", "mdi:delete-outline", "graa", nr)}</div></div>`
          }
        </section>`;
      })
      .join("");
    const aktive = mine.filter((m) => m.aktiv).length;
    return `<div class="rintro"><ha-icon icon="mdi:information-outline"></ha-icon>Jeres egne opskrifter. Dem, der er slået til, tager AI'en med i ugeplanen, når tilbuddene passer. De gælder alle butikker.</div>
      <section class="rkort">
        <div class="rlinje bred"><span class="rikon lyseroed"><ha-icon icon="mdi:heart-outline"></ha-icon></span><span class="rnavn2"><b>Hvor tit</b><small>${{ aldrig: "AI'en bruger dem ikke", nogle: "Cirka 1 om ugen", ofte: "2–3 om ugen" }[hyp]}${mine.length ? ` · ${aktive} af ${mine.length} slået til` : ""}</small></span>
          <div class="handler">${[["aldrig", "Aldrig"], ["nogle", "Nogle gange"], ["ofte", "Ofte"]]
            .map(([v, t]) => `<button class="${hyp === v ? "valgt" : ""}" data-h="rvalg" data-felt="mine_hyppighed" data-v="${v}">${t}</button>`)
            .join("")}</div></div>
        <form class="behov-form" data-form="mny"><input name="m_navn" autocomplete="off" enterkeyhint="done" maxlength="60"
          placeholder="Ny opskrift, fx lasagne" value="${esc(this._inputs.m_navn || "")}"><button type="submit" class="plusknap" aria-label="Tilføj"><ha-icon icon="mdi:plus"></ha-icon></button></form>
      </section>
      ${rk || `<div class="mtom"><ha-icon icon="mdi:heart-plus-outline"></ha-icon>Ingen opskrifter endnu. Skriv et navn ovenfor, eller tryk "Gem som min ret" under en opskrift i planen.</div>`}`;
  }

  /** Familiens regler: fælles for alle butikker og bruges fra næste plan. Koster ingen ekstra AI-kald. */
  _reglerSide(a) {
    const r = a.regler || {};
    const stepper = (felt, enhed) => `<div class="stepper"><button data-h="rstep" data-felt="${felt}" data-d="-1" aria-label="Færre">−</button>
        <span>${esc(r[felt] ?? 0)}${enhed}</span><button data-h="rstep" data-felt="${felt}" data-d="1" aria-label="Flere">+</button></div>`;
    const liste = (felt, ikon, titel, hjaelp, eksempel, klasse = "") => `<section class="rkort">
        <div class="rtitel"><span class="rikon ${klasse}"><ha-icon icon="${ikon}"></ha-icon></span><span><b>${titel}</b><small>${hjaelp}</small></span></div>
        ${
          (r[felt] || []).length
            ? `<div class="chips">${r[felt]
                .map((x, i) => `<button class="rchip ${klasse}" data-h="rfjern" data-felt="${felt}" data-i="${i}">${esc(x)}<ha-icon icon="mdi:close"></ha-icon></button>`)
                .join("")}</div>`
            : ""
        }
        <form class="behov-form" data-form="rliste" data-felt="${felt}"><input name="r_${felt}" autocomplete="off" enterkeyhint="done"
          placeholder="${eksempel}" value="${esc(this._inputs[`r_${felt}`] || "")}"><button type="submit" class="plusknap" aria-label="Tilføj"><ha-icon icon="mdi:plus"></ha-icon></button></form>
      </section>`;
    const faste = (r.faste_dage || []).slice().sort((x, y) => x.dag - y.dag);
    return `<div class="rintro"><ha-icon icon="mdi:information-outline"></ha-icon>Reglerne gælder alle butikker. Når du ændrer dagsmålene, opdateres kostplanen for den eksisterende uge.</div>
      ${this._profilStyr ? `<section class="rkort">${this._dageValg(a)}</section>` : ""}
      <section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:chef-hat"></ha-icon></span><span><b>Hvordan skal retterne vælges?</b><small>Gælder fra næste plan</small></span></div>
        ${this._kildeValg(a)}
        ${a.har_ai ? `<div class="rlinje"><span class="rikon"><ha-icon icon="mdi:robot-outline"></ha-icon></span><span class="rnavn2"><b>AI tjekker planen</b><small>Et ekstra blik på varer, mængder og allergier – Madplan retter kun det sikre</small></span>
          <button class="kontakt ${a.ai_tjek_til ? "til" : ""}" data-h="aitjek" role="switch" aria-checked="${a.ai_tjek_til ? "true" : "false"}" aria-label="AI tjekker planen"><span></span></button></div>` : ""}
        <div class="rlinje"><span class="rikon"><ha-icon icon="mdi:calendar-refresh-outline"></ha-icon></span><span class="rnavn2"><b>Samme ret igen</b><small>Tidligst efter så mange uger (Mine retter på "Ofte" må gerne før)</small></span>
          <div class="stepper"><button data-h="rstep" data-felt="gentag_uger" data-d="-1" aria-label="Færre">−</button><span>${esc(r.gentag_uger ?? 5)} uger</span><button data-h="rstep" data-felt="gentag_uger" data-d="1" aria-label="Flere">+</button></div></div>
      </section>
      ${this._kostplanRegler(a)}
      ${this._madpakkeRegler(a)}
      <section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:wallet-outline"></ha-icon></span><span><b>Budget</b><small>Hele ugens aftensmad</small></span></div>
        <label class="budget"><input name="r_budget" type="number" inputmode="numeric" min="0" step="50" placeholder="Intet budget"
          value="${esc(this._inputs.r_budget ?? r.budget ?? "")}"><span>kr. pr. uge</span></label>
      </section>
      <section class="rkort">
        <div class="rtitel"><span class="rikon groen"><ha-icon icon="mdi:scale-balance"></ha-icon></span><span><b>Mål pr. portion</b><small>Valgfrit – regnet ud fra Fødevaredatabanken (DTU), ellers et skøn</small></span></div>
        <div class="makro">
          <label class="budget"><input name="r_kcal" type="number" inputmode="numeric" min="200" max="2000" step="50" placeholder="Kcal"
            value="${esc(this._inputs.r_kcal ?? r.kcal ?? "")}"><span>kcal</span></label>
          <label class="budget"><input name="r_protein" type="number" inputmode="numeric" min="5" max="150" step="5" placeholder="Protein"
            value="${esc(this._inputs.r_protein ?? r.protein ?? "")}"><span>g protein</span></label>
        </div>
      </section>
      <section class="rkort">
        <div class="rlinje bred"><span class="rikon"><ha-icon icon="mdi:silverware-variant"></ha-icon></span><span class="rnavn2"><b>Niveau</b><small>${{ hverdag: "Billigt og nemt", hygge: "Lidt festligere", gourmet: "Spændende retter" }[r.niveau || "hverdag"]}</small></span>
          <div class="handler">${[["hverdag", "Hverdag"], ["hygge", "Hygge"], ["gourmet", "Gourmet"]]
            .map(([v, t]) => `<button class="${(r.niveau || "hverdag") === v ? "valgt" : ""}" data-h="rvalg" data-felt="niveau" data-v="${v}">${t}</button>`)
            .join("")}</div></div>
        <div class="rlinje"><span class="rikon"><ha-icon icon="mdi:account-group-outline"></ha-icon></span><span class="rnavn2"><b>Husstand</b><small>Børnevenlige retter?</small></span>
          <div class="handler">${[["boernefamilie", "Børn"], ["voksne", "Voksne"]]
            .map(([v, t]) => `<button class="${(r.husstand || "boernefamilie") === v ? "valgt" : ""}" data-h="rvalg" data-felt="husstand" data-v="${v}">${t}</button>`)
            .join("")}</div></div>
        <div class="rlinje"><span class="rikon"><ha-icon icon="mdi:timer-outline"></ha-icon></span><span class="rnavn2"><b>Maks tid</b><small>På hverdage</small></span>${stepper("max_tid", " min")}</div>
        <div class="rlinje"><span class="rikon"><ha-icon icon="mdi:pot-steam-outline"></ha-icon></span><span class="rnavn2"><b>Maks tid weekend</b><small>Plads til gryderetter</small></span>${stepper("max_tid_weekend", " min")}</div>
        <div class="rlinje"><span class="rikon groen"><ha-icon icon="mdi:sprout"></ha-icon></span><span class="rnavn2"><b>Vegetarretter</b><small>Mindst pr. uge</small></span>${stepper("vegetar", "")}</div>
        <div class="rlinje"><span class="rikon blaa"><ha-icon icon="mdi:fish"></ha-icon></span><span class="rnavn2"><b>Fiskeretter</b><small>Mindst pr. uge</small></span>${stepper("fisk", "")}</div>
        <div class="rlinje"><span class="rikon groen"><ha-icon icon="mdi:leaf"></ha-icon></span><span class="rnavn2"><b>Økologi</b><small>Når prisforskellen er lille</small></span>
          <button class="kontakt ${r.oeko ? "til" : ""}" data-h="rtoggle" data-felt="oeko" role="switch" aria-checked="${r.oeko ? "true" : "false"}" aria-label="Økologi"><span></span></button></div>
        <div class="rlinje"><span class="rikon"><ha-icon icon="mdi:clock-fast"></ha-icon></span><span class="rnavn2"><b>Madspild</b><small>${
          a.kan_madspild
            ? "Ekstra nedsatte varer i de første 2 dage – kan blive udsolgt, så der er altid en almindelig reserve"
            : this._profilStyr ? "Bruges i butikker med madspildstilbud"
            : 'Kun Netto, føtex og Bilka. Kræver gratis Salling-nøgle – se <a href="https://github.com/Clahen86/ha-madplan/blob/main/docs/guide-salling.md" target="_blank" rel="noopener">guiden</a>'
        }</small></span>
          <button class="kontakt ${r.madspild ? "til" : ""}" data-h="rtoggle" data-felt="madspild" role="switch" aria-checked="${r.madspild ? "true" : "false"}" aria-label="Madspild" ${a.kan_madspild || this._profilStyr ? "" : "disabled"}><span></span></button></div>
        <div class="rlinje"><span class="rikon blaa"><ha-icon icon="mdi:snowflake-melt"></ha-icon></span><span class="rnavn2"><b>Tø op-påmindelse</b><small>Kl. 18: besked når morgendagens ret bruger kød eller fisk fra fryseren (Det har vi)</small></span>
          <button class="kontakt ${r.toe_op ? "til" : ""}" data-h="rtoggle" data-felt="toe_op" role="switch" aria-checked="${r.toe_op ? "true" : "false"}" aria-label="Tø op-påmindelse"><span></span></button></div>
      </section>
      ${liste("allergier", "mdi:alert-octagon-outline", "Allergier", "Må aldrig indgå. Madplan fanger de fleste varer, men tjek altid varedeklarationen ved alvorlig allergi.", "Fx gluten, laktose, nødder", "roed")}
      ${liste("undgaa", "mdi:thumb-down-outline", "Undgå", "Det vil I ikke have", "Fx svampe eller lever")}
      ${liste("koekkener", "mdi:earth", "Yndlingskøkkener", "Ugen varieres mellem dem", "Fx italiensk, asiatisk")}
      ${liste("beholdning", "mdi:fridge-outline", "Det har vi", "Fryser og skab – planen bruger det gerne, og det kommer ikke på listen", "Fx 10 kg hakket oksekød")}
      <section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:calendar-star"></ha-icon></span><span><b>Faste dage</b><small>Fx fredag er pizzadag</small></span></div>
        ${faste
          .map((f) => `<div class="fastrad"><span class="fdag">${DAGE[f.dag]}</span><span class="fret">${esc(f.ret)}</span>
            <button class="ikonknap" data-h="rfjern" data-felt="faste_dage" data-i="${(r.faste_dage || []).indexOf(f)}" aria-label="Fjern"><ha-icon icon="mdi:close"></ha-icon></button></div>`)
          .join("")}
        <form class="behov-form" data-form="rfast"><select name="r_dag">${DAGE.map((d, i) => `<option value="${i}" ${i === 5 ? "selected" : ""}>${d}</option>`).join("")}</select>
          <input name="r_fast" autocomplete="off" enterkeyhint="done" placeholder="Fx pizza" value="${esc(this._inputs.r_fast || "")}">
          <button type="submit" class="plusknap" aria-label="Tilføj"><ha-icon icon="mdi:plus"></ha-icon></button></form>
      </section>
      <section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:text-box-outline"></ha-icon></span><span><b>Andre krav</b><small>Gemmes, når du trykker udenfor</small></span></div>
        <textarea name="r_krav" rows="3" placeholder="Fx frilandsæg og økologisk mælk. Børnene kan ikke lide stærk mad.">${esc(this._inputs.r_krav ?? r.krav ?? "")}</textarea>
      </section>
      ${this._butikkerKort(a)}
      ${this._profilStyr ? `${this._profilButikkerKort()}<h2>Mine retter</h2>${this._mineSide(a)}` : ""}
      ${this._app ? "" : `${this._profilKort(a)}${this._appKort(a)}${this._udseendeKort(a)}`}`;
  }

  /** Profiler (kun administratorer): fx en datter, der bor ude, med egne regler, retter og planer. */
  _profilKort(a) {
    if (!this._hass.user?.is_admin) return "";
    if (this._brugere === undefined) {
      this._brugere = [];
      this._hass
        .callWS({ type: "config/auth/list" })
        .then((l) => {
          this._brugere = l.filter((u) => !u.system_generated && u.is_active).map((u) => ({ id: u.id, navn: u.name }));
          this._tegn();
        })
        .catch(() => {});
    }
    const profiler = a.profiler || [{ id: "hoved", navn: "Hjem", brugere: [] }];
    const nu = a.profil || "hoved";
    const navn = (id) => this._brugere.find((u) => u.id === id)?.navn || "?";
    const andre = new Set(profiler.flatMap((p) => p.brugere || []));
    const kaeder = [[a.butik_noegle, a.butik], ...(a.kaeder || [])].filter(([k]) => k);
    const vaelg = (navnAttr) => `<select name="${navnAttr}">${kaeder.map(([k, n]) => `<option value="${esc(k)}">${esc(n)}</option>`).join("")}</select>`;
    return `<section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:account-group-outline"></ha-icon></span>
          <span><b>Profiler</b><small>Hver profil har egne regler, retter og planer. Man ser den profil, ens bruger hører til.</small></span></div>
        ${profiler
          .map((p) => {
            const hoved = p.id === "hoved";
            const hvem = hoved
              ? "Alle andre brugere"
              : (p.brugere || []).length ? (p.brugere || []).map(navn).join(", ") : "Ingen brugere endnu";
            return `<div class="profil"><div class="rlinje"><span class="rnavn2"><b>${esc(p.navn)}</b><small>${esc(hvem)}</small></span>
                ${p.id === nu ? `<span class="pnu">Vises nu</span>` : `<button class="rchip" data-h="profilvis" data-id="${esc(p.id)}">Vis</button>`}
                ${hoved ? "" : `<button class="ikonknap" data-h="profilslet" data-id="${esc(p.id)}" aria-label="Slet profil"><ha-icon icon="mdi:delete-outline"></ha-icon></button>`}</div>
              ${hoved ? "" : `<div class="chips">${this._brugere
                .map((u) => {
                  const her = (p.brugere || []).includes(u.id);
                  return `<button class="rchip ${her ? "valgt" : "fra"}" data-h="profilbruger" data-id="${esc(p.id)}" data-u="${esc(u.id)}" ${!her && andre.has(u.id) ? 'title="Flyttes fra sin anden profil"' : ""}>${esc(u.navn)}${her ? '<ha-icon icon="mdi:check"></ha-icon>' : ""}</button>`;
                })
                .join("")}</div>
              ${p.id === nu ? "" : `<div class="pbutik">${vaelg(`pb_${p.id}`)}<button class="rchip" data-h="profilbutik" data-id="${esc(p.id)}">+ Butik</button></div>`}`}</div>`;
          })
          .join("")}
        <form class="behov-form pform" data-form="nyprofil">
          <input name="p_navn" autocomplete="off" enterkeyhint="done" placeholder="Ny profil, fx Datter" value="${esc(this._inputs.p_navn || "")}">
          ${vaelg("p_butik")}
          <button type="submit" class="plusknap" aria-label="Opret profil"><ha-icon icon="mdi:plus"></ha-icon></button></form>
        <small class="phjaelp">Den nye profil får sin egen plan i den valgte butik med samme AI som jeres – men ikke jeres mail, indkøbsliste eller REMA-login (sæt dem under Indstillinger → Madplan → Konfigurer).</small>
      </section>`;
  }

  /** Madplan som app uden login (kun administratorer): et link med et navn, som åbner planen, opskrifterne og indkøbslisten. */
  _appKort(a) {
    if (!this._hass.user?.is_admin) return "";
    if (this._appData === undefined) this._appLinks();
    const d = this._appData;
    const profil = a.profil || "";
    const links = (d?.links || []).filter((x) => (x.profil || "") === profil);
    return `<section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:cellphone-link"></ha-icon></span>
          <span><b>App uden login</b><small>Et link, der åbner ugens madplan, opskrifterne og indkøbslisten – uden Home Assistant-login. Et børnelink kan kun se planen og krydse varer af. Et voksenlink kan også lave en ny plan, bytte retter, vælge dage, personer og hvem der laver mad. Regler og indstillinger ændres kun her.</small></span></div>
        ${d && !d.ude ? `<small class="phjaelp" style="color:var(--warning-color)">Linket virker kun hjemme. Slå Nabu Casa eller en ekstern adresse til, så det virker overalt.</small>` : ""}
        ${links
          .map((x) => `<div class="profil"><div class="rlinje"><span class="rnavn2"><b>${esc(x.navn)}</b><small>${x.rolle === "voksen" ? "Voksen · må styre" : "Børn · kun se"}${a.profil_navn ? ` · ${esc(a.profil_navn)}` : ""}</small></span>
              <button class="ikonknap" data-h="appslet" data-id="${esc(x.id)}" data-navn="${esc(x.navn)}" aria-label="Slet link"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div>
            <div class="chips"><button class="rchip" data-h="appkopi" data-u="${esc(x.url)}"><ha-icon icon="mdi:content-copy"></ha-icon><span>Kopiér</span></button>
              <button class="rchip ${this._appQr === x.id ? "valgt" : ""}" data-h="appqr" data-id="${esc(x.id)}"><ha-icon icon="mdi:qrcode"></ha-icon><span>QR-kode</span></button>
              ${navigator.share ? `<button class="rchip" data-h="appdel" data-u="${esc(x.url)}"><ha-icon icon="mdi:share-variant"></ha-icon><span>Del</span></button>` : ""}</div>
            ${this._appQr === x.id ? `<div class="appqr"><div>${this._qrSvg ? this._qrSvg(x.url) : ""}</div>
              <small class="phjaelp">Scan koden med telefonens kamera</small><small class="phjaelp appurl">${esc(x.url)}</small></div>` : ""}</div>`)
          .join("")}
        <div class="chips"><button class="rchip ${(this._appRolle || "boern") === "boern" ? "valgt" : ""}" data-h="approlle" data-v="boern"><ha-icon icon="mdi:eye-outline"></ha-icon><span>Børn · kun se</span></button>
          <button class="rchip ${this._appRolle === "voksen" ? "valgt" : ""}" data-h="approlle" data-v="voksen"><ha-icon icon="mdi:account-cog-outline"></ha-icon><span>Voksen · må styre</span></button></div>
        <div class="behov-form"><input name="app_navn" autocomplete="off" maxlength="40" placeholder="${this._appRolle === "voksen" ? "Navn, fx Mor eller Far" : "Navn, fx Køkkenet eller Oscar"}" value="${esc(this._inputs.app_navn || "")}">
          <button class="plusknap" data-h="appny" aria-label="Lav link"><ha-icon icon="mdi:plus"></ha-icon></button></div>
        <small class="phjaelp">Sådan bliver det en app: Åbn linket på telefonen og tryk »Installer«. På iPhone: tryk på Del og vælg »Føj til hjemmeskærm«.</small>
      </section>`;
  }


  _profilButikkerKort() {
    const butikker = this._hass.madplanButikker || [];
    const egne = this._hass.madplanProfilbutikker || [];
    const ledige = butikker.filter(([k]) => !egne.includes(k));
    return `<section class="rkort">
      <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:storefront-outline"></ha-icon></span>
        <span><b>Mine butikker</b><small>Vælg, hvilke butikker du vil have en madplan for</small></span></div>
      ${butikker.filter(([k]) => egne.includes(k)).map(([k, navn]) => `<div class="rlinje"><span class="rnavn2"><b>${esc(navn)}</b></span>
        <button class="rchip" data-h="profilbutikfjern" data-k="${esc(k)}" data-navn="${esc(navn)}" ${egne.length <= 1 ? "disabled" : ""}>Fjern</button></div>`).join("")}
      ${ledige.length ? `<form class="behov-form" data-form="profilbutiktilfoej">
        <select aria-label="Butik at tilføje">${ledige.map(([k, navn]) => `<option value="${esc(k)}">${esc(navn)}</option>`).join("")}</select>
        <button type="submit" class="rchip">Tilføj butik</button></form>` : ""}
    </section>`;
  }

  /** Andre kæder, man også handler i - kun for den valgte butik. */
  _butikkerKort(a) {
    const valgt = a.ekstra_butikker || [];
    const min = (a.regler || {}).min_varer_ekstra ?? 3;
    const autoPlaner = this._profilStyr ? this._planer().map((id) => {
      const attrs = this._hass.states[id].attributes;
      return [id, attrs.butik, !!attrs.auto_plan];
    }) : (a.auto_planer || []);
    return `<section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:calendar-sync-outline"></ha-icon></span>
          <span><b>Automatisk plan</b><small>Ny plan hver lørdag – hver butik koster ét AI-kald</small></span></div>
        ${autoPlaner
          .map(([id, navn, til]) => `<div class="rlinje"><span class="rnavn2"><b>${esc(navn)}</b><small>${til ? "Laver plan lørdag" : "Kun når du trykker"}</small></span>
            <button class="kontakt ${til ? "til" : ""}" data-h="autoplan" data-id="${esc(id)}" data-til="${til ? 1 : 0}" role="switch" aria-checked="${til}" aria-label="Automatisk plan ${esc(navn)}"><span></span></button></div>`)
          .join("")}
      </section>
      <section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:store-plus-outline"></ha-icon></span>
          <span><b>Handler også i</b><small>Op til 2 kæder ud over ${esc(a.butik)} – kun deres tilbud bruges</small></span></div>
        <div class="chips">${(a.kaeder || [])
          .map(([k, navn]) => `<button class="rchip ${valgt.includes(k) ? "valgt" : "fra"}" data-h="ekstrabutik" data-k="${esc(k)}">${esc(navn)}${valgt.includes(k) ? '<ha-icon icon="mdi:check"></ha-icon>' : ""}</button>`)
          .join("")}</div>
        ${
          valgt.length
            ? `<div class="rlinje"><span class="rnavn2"><b>Mindst varer pr. butik</b><small>${min === 1 ? "Ingen grænse" : `Færre end ${min} købes i ${esc(a.butik)}`}</small></span>
                <div class="stepper"><button data-h="rstep" data-felt="min_varer_ekstra" data-d="-1" aria-label="Færre">−</button>
                <span>${esc(min)}</span><button data-h="rstep" data-felt="min_varer_ekstra" data-d="1" aria-label="Flere">+</button></div></div>`
            : ""
        }
      </section>`;
  }

  /** Én ret ud fra køleskabet - helt adskilt fra ugeplanen og dens indkøbsliste. */
  /** Den ret, man kigger på under "Én ret": den valgte, ellers den nyeste. */

  _enRetSide(a, n) {
    const liste = a.en_ret || [];
    const status = a.en_ret_status || "";
    const arbejder = status.endsWith("…");
    const valgt = this._enRet(a);
    const pers = this._enPers ?? Math.round(Number(n || a.personer || 4));
    const har = this._har || [];
    let html = `<section class="rkort">
      <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:fridge-outline"></ha-icon></span>
        <span><b>Hvad har I i køleskabet?</b><small>Én ret til i dag – påvirker ikke ugeplanen</small></span></div>
      ${har.length ? `<div class="chips">${har.map((h, i) => `<button class="chip-kladde" data-h="harfjern" data-i="${i}">${esc(h)}<ha-icon icon="mdi:close"></ha-icon></button>`).join("")}</div>` : ""}
      <form class="behov-form" data-form="har"><input name="har" autocomplete="off" enterkeyhint="done" placeholder="Fx kylling, ris, peberfrugt"
        value="${esc(this._inputs.har || "")}"><button type="submit" class="plusknap" aria-label="Tilføj"><ha-icon icon="mdi:plus"></ha-icon></button></form>
      <input class="enoenske" name="oenske" autocomplete="off" enterkeyhint="done" placeholder="Ønske (valgfrit), fx noget asiatisk" value="${esc(this._inputs.oenske || "")}">
      <div class="styring">
        <div class="stepper"><button data-h="enpers" data-d="-1" aria-label="Færre">−</button>
          <span><ha-icon icon="mdi:account-group"></ha-icon>${esc(pers)}</span><button data-h="enpers" data-d="1" aria-label="Flere">+</button></div>
        <button class="knap stor" data-h="findret" ${arbejder ? "disabled" : ""}><ha-icon icon="${arbejder ? "mdi:timer-sand" : "mdi:star-four-points"}"></ha-icon>${arbejder ? "Finder …" : "Find en ret"}</button>
      </div>
      ${status && !arbejder ? `<div class="statuspille ${status.startsWith("✅") ? "ok" : "fejl"}"><ha-icon icon="mdi:information-outline"></ha-icon>${esc(status)}</div>` : ""}
    </section>`;
    if (!valgt) return html + `<div class="velkommen"><ha-icon icon="mdi:chef-hat"></ha-icon><h2>Ingen ret endnu</h2><p>Skriv hvad I har, og tryk "Find en ret".</p></div>`;
    html += `<article class="ret">
      ${valgt.billede ? `<div class="retbillede"><img src="${esc(valgt.billede)}" alt=""></div>` : ""}
      <h1>${esc(valgt.navn)}</h1>
      ${valgt.kort ? `<p class="kort">${esc(valgt.kort)}</p>` : ""}
      <div class="fakta"><span><ha-icon icon="mdi:timer-outline"></ha-icon>${esc(valgt.tid ?? "?")} min</span>
        <span><ha-icon icon="mdi:cart-outline"></ha-icon>${valgt.koeb.length ? `${valgt.koeb_ca ? "ca. " : ""}${kr(valgt.koeb_total)}` : "Intet at købe"}</span>
        ${valgt.koeb.length && valgt.pr_person != null ? `<span><ha-icon icon="mdi:account"></ha-icon>${esc(String(valgt.pr_person).replace(".", ","))} kr/pers.</span>` : ""}
        ${valgt.kcal ? `<span title="AI'ens skøn pr. voksen portion"><ha-icon icon="mdi:fire"></ha-icon>ca. ${esc(valgt.kcal)} kcal</span>` : ""}
        ${valgt.protein ? `<span title="AI'ens skøn pr. voksen portion"><ha-icon icon="mdi:arm-flex-outline"></ha-icon>ca. ${esc(valgt.protein)} g protein</span>` : ""}</div>
      ${valgt.sundhed ? `<div class="sundhed"><ha-icon icon="mdi:leaf"></ha-icon>${esc(valgt.sundhed)}</div>` : ""}
      ${valgt.min_ret ? `<span class="minmaerke"><ha-icon icon="mdi:heart"></ha-icon>Gemt som min ret</span>` : ""}
      <div class="dagpers"><ha-icon icon="mdi:account-group"></ha-icon><span class="dptekst">Personer</span>
        ${valgt.kan_personer ? `<div class="stepper"><button data-h="enantal" data-d="-1" aria-label="Færre">−</button>
          <span>${esc(valgt.personer)}</span><button data-h="enantal" data-d="1" aria-label="Flere">+</button></div>` : `<b>${esc(valgt.personer)}</b>`}</div>
      ${valgt.har.length ? `<div class="harliste"><ha-icon icon="mdi:fridge-outline"></ha-icon><span>${valgt.har.map(esc).join(", ")}</span></div>` : ""}
      ${
        valgt.koeb.length
          ? `<div class="kasse"><div class="overskrift"><ha-icon icon="mdi:cart-outline"></ha-icon>Skal købes<small>${valgt.koeb_ca ? "ca. " : ""}${kr(valgt.koeb_total)}</small></div>
              ${valgt.koeb.map((v) => `<div class="koebrad"><span>${esc(v.tekst.replace(/^🏷️\s*/, ""))}${v.tilbud ? ` <span class="tag">Tilbud</span>` : ""}</span><b>${esc(v.pris)}</b></div>`).join("")}
              <div class="enknapper">${a.har_indkobsliste ? this._knap("enliste", "Til listen", "mdi:playlist-plus", "lille") : ""}
                ${a.har_rema ? this._knap("enrema", "REMA-appen", "mdi:cellphone-arrow-down", "lille") : ""}
                ${a.har_mail ? this._knap("enmail", "Send på mail", "mdi:email-outline", "lille") : ""}</div></div>`
          : ""
      }
      <div class="kasse"><div class="overskrift"><ha-icon icon="mdi:basket-outline"></ha-icon>Ingredienser<small>${esc(valgt.personer)} personer</small></div>
        <ul class="ing">${valgt.ingredienser.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
      <div class="kasse"><div class="overskrift"><ha-icon icon="mdi:chef-hat"></ha-icon>Sådan gør du</div>
        ${this._trin(valgt, 0, "enudf")}</div>
      <div class="knapper">${arbejder ? "" : this._knap("enbyt", "Byt ret", "mdi:swap-horizontal", "")}
        ${valgt.min_ret ? "" : this._knap("engem", "Gem som min ret", "mdi:heart-plus-outline", "graa")}
        ${this._knap("enslet", "Slet retten", "mdi:delete-outline", "graa")}</div>
    </article>`;
    const andre = liste.filter((r) => r !== valgt);
    if (andre.length)
      html += `<div class="afsnit">Tidligere retter</div><div class="dagliste">${andre
        .map((r) => `<button class="dagrad" data-h="envaelg" data-id="${esc(r.id)}">
            <span class="datoblok"><small>${esc((r.lavet || "").slice(8, 10))}/${esc(String(Number((r.lavet || "").slice(5, 7))))}</small><ha-icon icon="mdi:fridge-outline"></ha-icon></span>
            <span class="rtekst"><span class="rnavn">${esc(r.navn)}</span><span class="rinfo">${esc(r.tid ?? "?")} min · ${r.koeb.length} at købe</span></span></button>`)
        .join("")}</div>`;
    return html;
  }

  /** Udseende: kun for den, der er logget ind - ikke en del af familiens regler. */
  _udseendeKort(a) {
    const u = this._udseende || {};
    const design = u.design || "farverig";
    const farver = [
      ["#2e7d32", "Grøn"],
      ["#1565c0", "Blå"],
      ["#6a1b9a", "Lilla"],
      ["#ef6c00", "Orange"],
      ["#c2185b", "Pink"],
      ["#00897b", "Petrol"],
      ["#37474f", "Grafit"],
    ];
    const designs = [
      ["farverig", "Farverig"],
      ["lys", "Lys"],
      ["moerk", "Mørk"],
    ];
    return `<section class="rkort">
        <div class="rtitel"><span class="rikon"><ha-icon icon="mdi:palette-outline"></ha-icon></span><span><b>Udseende</b><small>Kun for dig – følger din bruger</small></span></div>
        <div class="designs">${designs
          .map(([v, navn]) => `<button class="dvalg dv-${v} ${design === v ? "valgt" : ""}" data-h="design" data-v="${v}" aria-pressed="${design === v}">
              <span class="dmini"><span class="dtop"><i></i><i></i></span><span class="dkrop"><i></i><i></i></span></span><span>${navn}</span></button>`)
          .join("")}</div>
        <div class="farver">
          <button class="fvalg butik ${!u.farve ? "valgt" : ""}" data-h="farve" data-v="" style="--f:${esc(a.butik_farve || "#3f51b5")}" aria-label="Butikkens farve">
            ${a.butik_logo ? `<img src="${esc(a.butik_logo)}" alt="">` : ""}</button>
          ${farver
            .map(([f, navn]) => `<button class="fvalg ${u.farve === f ? "valgt" : ""}" data-h="farve" data-v="${f}" style="--f:${f}" aria-label="${navn}"></button>`)
            .join("")}
        </div>
        <div class="fhjaelp">${u.farve ? "Egen farve" : "Butikkens egen farve"}</div>
      </section>`;
  }

  // (not "_fane": that name is the recipe tab chosen, a text - set on a tap, it hid this one and the panel stopped drawing)
  _navFane(side, tekst, ikon, antal = 0) {
    return `<button class="${this._side === side ? "aktiv" : ""}" data-h="side" data-side="${side}">
      <ha-icon icon="${ikon}"></ha-icon><span>${tekst}</span>${antal ? `<span class="badge">${antal}</span>` : ""}</button>`;
  }

  _butikChips(planer) {
    if (planer.length < 2) return "";
    const totaler = planer
      .map((e) => this._hass.states[e])
      .filter((s) => s.attributes.antal_retter)
      .map((s) => s.attributes.total_alle);
    const min = totaler.length > 1 ? Math.min(...totaler) : null;
    return `<div class="bchips">${planer
      .map((e) => {
        const a = this._hass.states[e].attributes;
        const billigst = min !== null && a.antal_retter && a.total_alle === min;
        return `<button class="bchip ${e === this._valgt ? "valgt" : ""}" data-h="butik" data-id="${esc(e)}">
          ${a.butik_logo ? `<img src="${esc(a.butik_logo)}" alt="">` : ""}<span>${esc(a.butik)}</span>
          <small>${a.antal_retter ? `${a.total_alle_ca ? "ca. " : ""}${kr(a.total_alle)}<i class="hu">hele ugen</i>` : "–"}</small>
          ${billigst ? `<em>Billigst</em>` : ""}</button>`;
      })
      .join("")}</div>`;
  }

  _tegn() {
    if (!this._hass || !this.shadowRoot) return;
    const planer = this._planer();
    const s = this._hass.states[this._valgt];
    const gammel = this.shadowRoot.querySelector(".indhold");
    const rul = gammel && !this._tilTop ? gammel.scrollTop : 0;
    // Butikslinjen og fanerne beholder deres vandrette position, når siden tegnes igen.
    const sidelaens = [".bchips", ".topfaner"].map((v) => this.shadowRoot.querySelector(v)?.scrollLeft || 0);
    this._tilTop = false;
    const fokus = this._fokusNavn || this.shadowRoot.activeElement?.name;
    this._fokusNavn = null;
    const tilfoejUrl = "/config/integrations/dashboard/add?domain=madplan";
    let farve = "#3f51b5";
    let krop;
    let under = "";
    let logo = "";
    if (!s && this._app) {
      krop = `<div class="velkommen"><ha-icon icon="mdi:chef-hat"></ha-icon><h2>Ingen madplan endnu</h2><p>Prøv igen om lidt.</p></div>`;
    } else if (!s) {
      krop = `<div class="velkommen"><ha-icon icon="mdi:storefront-outline"></ha-icon><h2>Vælg din første butik</h2>
        <p>Madplanen laves ud fra ugens tilbud i den butik, du vælger.</p>
        <a class="knap stor" href="${tilfoejUrl}"><ha-icon icon="mdi:plus"></ha-icon>Tilføj butik</a></div>`;
    } else {
      const a = s.attributes;
      farve = this._farve(a);
      logo = a.butik_logo ? `<span class="hlogo"><img src="${esc(a.butik_logo)}" alt=""></span>` : "";
      under = `${esc(a.salling_butik || a.butik)}${a.uge ? ` · uge ${esc(a.uge)}` : ""}${a.periode ? ` · ${esc(a.periode)}` : ""}`;
      const n = this._hass.states[a.personer_entitet]?.state;
      const dage = (a.dag_entiteter || []).map((e) => this._hass.states[e]);
      if (this._dagValgt == null) {
        const i = dage.findIndex((d) => d?.attributes.dato === idagIso());
        this._dagValgt = i >= 0 ? i : 0;
      }
      const harPlan = a.antal_retter > 0 || dage.some((d) => d && d.state !== "–");
      if (this._side === "hjaelp") {
        krop = this._hjaelpSide();
      } else if (this._side === "mine") {
        krop = this._mineSide(a);
      } else if (!harPlan && this._side === "regler") {
        krop = this._reglerSide(a);
      } else if (!harPlan && this._side === "enret") {
        krop = this._enRetSide(a, n);
      } else if (!harPlan) {
        krop = this._opstart(a, n);
      } else if (this._side === "ret") {
        krop = this._retSide(dage);
      } else if (this._side === "madpakker") {
        krop = this._madpakkeSide(dage, s.attributes);
      } else if (this._side === "indkob") {
        krop = this._indkob(s);
      } else if (this._side === "regler") {
        krop = this._reglerSide(a);
      } else if (this._side === "enret") {
        krop = this._enRetSide(a, n);
      } else {
        // Nederst på ugen: den lille "gratis – støt"-linje (kun administratorer, ikke i appen uden login)
        krop = this._ugeSide(s, n, dage) + (this._hass.user?.is_admin && !this._app
          ? `<clahen86-kofi name="Madplan" lang="${esc(String(this._hass.language || "da").slice(0, 2))}"></clahen86-kofi>` : "");
      }
    }
    const mangler = [...this._varer, ...this._ekstra].filter((v) => v.status !== "completed").length;
    this.shadowRoot.innerHTML = `<style>${CSS}${PANEL_CSS}</style>
      <div class="app ${this._app ? "applink" : ""} ${this._styr ? "appstyr" : ""} ${this._profilStyr ? "appprofil" : ""} design-${esc(this._udseende?.design || "farverig")}" style="--brand:${esc(farve)};--brand-tekst:${tekstPaa(farve)}">
        <header class="hero">
          <div class="hrad">
            <ha-menu-button></ha-menu-button>${logo}
            <div class="htekst"><div class="htitel">Madplan</div>${under ? `<div class="hunder">${under}</div>` : ""}</div>
            ${s ? `<button class="hhjaelp ${this._side === "hjaelp" ? "aktiv" : ""}" data-h="side" data-side="hjaelp" title="Hjælp og tjek"><ha-icon icon="mdi:lifebuoy"></ha-icon><span>Hjælp</span></button>` : ""}
            <a class="hplus" href="${tilfoejUrl}" title="Tilføj butik"><ha-icon icon="mdi:storefront-plus-outline"></ha-icon></a>
          </div>
          ${s ? this._butikChips(planer) : ""}
          ${
            s
              ? `<nav class="topfaner">${this._navFane("uge", "Uge", "mdi:calendar-week")}${this._navFane("ret", "Opskrift", "mdi:chef-hat")}${this._navFane(
                  "indkob",
                  "Indkøb",
                  "mdi:cart-outline",
                  mangler,
                )}${s.attributes.regler?.madpakker?.til ? this._navFane("madpakker", "Madpakker", "mdi:food-takeout-box-outline") : ""}${this._styr ? this._navFane("enret", "Én ret", "mdi:fridge-outline") : ""}${this._profilStyr ? this._navFane("regler", "Regler", "mdi:tune-variant") : ""}${this._app ? "" : `${this._navFane("enret", "Én ret", "mdi:fridge-outline")}${this._navFane("mine", "Mine retter", "mdi:heart-outline")}${this._navFane(
                  "regler",
                  "Regler",
                  "mdi:tune-variant",
                )}`}</nav>`
              : ""
          }
        </header>
        <main class="indhold"><div class="ramme">${this._side === "uge" ? this._opdKort() : ""}${krop}</div></main>
      </div>`;
    const m = this.shadowRoot.querySelector("ha-menu-button");
    if (m) {
      m.hass = this._hass;
      m.narrow = this._narrow;
    }
    this._forslag();
    this.shadowRoot.querySelector(".indhold").scrollTop = rul;
    [".bchips", ".topfaner"].forEach((v, i) => {
      const e = this.shadowRoot.querySelector(v);
      if (e) e.scrollLeft = sidelaens[i];
    });
    // Den valgte fane ruller frem, og kanterne toner ud, når der er flere faner at rulle hen til.
    const tf = this.shadowRoot.querySelector(".topfaner");
    const b = tf?.querySelector("button.aktiv");
    // Kun når man skifter fane - ellers ville rækken hoppe tilbage, mens man selv ruller i den.
    if (b && this._centreret !== this._side) {
      this._centreret = this._side;
      tf.scrollLeft = b.offsetLeft - (tf.clientWidth - b.offsetWidth) / 2;
    }
    if (tf) {
      const kanter = () => {
        tf.classList.toggle("mere-v", tf.scrollLeft > 2);
        tf.classList.toggle("mere-h", tf.scrollLeft + tf.clientWidth < tf.scrollWidth - 2);
      };
      kanter();
      tf.addEventListener("scroll", kanter, { passive: true });
    }
    const fil = this.shadowRoot.querySelector("[data-hjfil]");
    fil?.addEventListener("change", async (e) => {
      this._hjBilleder = this._hjBilleder || [];
      for (const f of [...e.target.files].slice(0, 3 - this._hjBilleder.length)) { const b = await this._hjSkrump(f); if (b) this._hjBilleder.push(b); }
      this._tegn();
    });
    this.shadowRoot.querySelector("textarea[name=hjbesked]")?.addEventListener("input", (e) => (this._hjBesked = e.target.value));
    this.shadowRoot.querySelector("textarea[name=hjtilbage]")?.addEventListener("input", (e) => (this._hjTilbage = e.target.value));
    if (fokus) this._fokuser(fokus);
  }
}

const PANEL_CSS = `
  .opdkort { display:flex; gap:12px; align-items:flex-start; }
  .opdi { font-size:22px; line-height:1; } .opdt { flex:1; min-width:0; } .opdt b { font-size:15px; }
  .opdn { font-size:13px; color:var(--secondary-text-color); margin-top:2px; } .opdr { font-size:13px; color:var(--success-color, #2e7d32); margin-top:4px; }
  .opdv { font-size:11px; font-weight:700; color:#fff; background:#e5484d; border-radius:99px; padding:2px 8px; }
  .opdb { display:flex; flex-direction:column; gap:6px; } .opdb a { text-decoration:none; text-align:center; font-size:13px; font-weight:700; color:var(--brand-tekst, #fff); background:var(--brand, var(--primary-color)); border-radius:99px; padding:7px 14px; }
  .opdb button { font:inherit; font-size:12px; border:0; background:none; color:var(--secondary-text-color); cursor:pointer; }

  .hhjaelp { display: inline-flex; align-items: center; gap: 5px; height: 34px; padding: 0 12px 0 9px; margin-right: 6px; border-radius: 17px;
    border: 1px solid color-mix(in srgb, var(--brand-tekst, #fff) 45%, transparent); background: color-mix(in srgb, var(--brand-tekst, #fff) 16%, transparent);
    color: var(--brand-tekst, #fff); font: inherit; font-size: 13.5px; font-weight: 650; cursor: pointer; flex: none; }
  .hhjaelp ha-icon { --mdc-icon-size: 19px; } .hhjaelp.aktiv { background: color-mix(in srgb, var(--brand-tekst, #fff) 30%, transparent); }
  .hjkort { padding: 16px; } .hjkort h2 { display: flex; gap: 8px; align-items: center; font-size: 17px; margin: 0 0 6px; }
  .hjgraa { color: var(--secondary-text-color); font-size: 13.5px; margin: 4px 0 10px; }
  .hjok { color: var(--success-color, #2e7d32); font-weight: 600; } .hjfejl { color: var(--error-color, #c62828); }
  .hjliste { list-style: none; padding: 0; margin: 8px 0 12px; display: flex; flex-direction: column; gap: 6px; }
  .hjliste li { display: flex; gap: 10px; align-items: flex-start; padding: 9px 11px; border-radius: 12px; background: var(--secondary-background-color); }
  .hjliste li.fejl { outline: 1px solid color-mix(in srgb, var(--error-color, #c62828) 40%, transparent); }
  .hjliste b { display: block; } .hjliste small { color: var(--secondary-text-color); }
  .hjtekst { width: 100%; box-sizing: border-box; min-height: 80px; border-radius: 12px; border: 1px solid var(--divider-color); padding: 10px;
    background: var(--card-background-color); color: var(--primary-text-color); font: inherit; }
  .hjbilleder { display: flex; gap: 8px; flex-wrap: wrap; margin: 8px 0; }
  .hjbilleder span { position: relative; width: 72px; height: 72px; border-radius: 10px; overflow: hidden; }
  .hjbilleder img { width: 100%; height: 100%; object-fit: cover; }
  .hjbilleder button { position: absolute; top: 3px; right: 3px; width: 22px; height: 22px; border-radius: 50%; border: 0; background: rgba(0,0,0,.6); color: #fff; cursor: pointer; }
  .hjvedhaeft { display: inline-flex; margin: 4px 0 10px; cursor: pointer; }
  .hjdel { display: flex; gap: 12px; align-items: center; } .hjdel > div { flex: 1; } .hjdel small { display: block; color: var(--secondary-text-color); margin-top: 3px; }
  .hjkontakt { width: 46px; height: 28px; border-radius: 14px; border: 0; background: var(--divider-color); position: relative; cursor: pointer; flex: none; }
  .hjkontakt::after { content: ""; position: absolute; top: 3px; left: 3px; width: 22px; height: 22px; border-radius: 50%; background: #fff; transition: left .15s; }
  .hjkontakt.til { background: var(--brand, #3f51b5); } .hjkontakt.til::after { left: 21px; }
  :host { display: block; height: 100%; background: var(--primary-background-color); color: var(--primary-text-color); }
  .app { display: flex; flex-direction: column; height: 100%; container-type: inline-size; overflow-x: clip; }
  /* Butikslinjen og fanerne ruller selv sidelæns, uden at bevægelsen skubber hele siden. */


  /* Top med kædens farver, butiksvalg og faner */
  .hero { flex: none; color: var(--brand-tekst); padding: 0 12px 14px; border-radius: 0 0 28px 28px;
    background:
      radial-gradient(circle at 85% -20%, rgba(255,255,255,.28), transparent 45%),
      radial-gradient(circle at 0% 120%, rgba(0,0,0,.25), transparent 50%),
      linear-gradient(140deg, var(--brand), color-mix(in srgb, var(--brand) 62%, #000));
    box-shadow: 0 6px 20px color-mix(in srgb, var(--brand) 35%, transparent); z-index: 1; }
  /* Toppen og alt i den holder sig inden for skærmens bredde. */
  .hero { box-sizing: border-box; min-width: 0; max-width: 100%; display: block; height: auto; overflow: visible; }
  .hero > * { min-width: 0; max-width: 100%; box-sizing: border-box; }
  .hrad { display: flex; align-items: center; gap: 10px; height: 60px; }
  .hlogo { width: 40px; height: 40px; border-radius: 12px; background: #fff; display: grid; place-items: center;
    padding: 4px; box-sizing: border-box; flex: none; box-shadow: 0 2px 6px rgba(0,0,0,.2); }
  .hlogo img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .htekst { flex: 1; min-width: 0; }
  .htitel { font-size: 22px; font-weight: 800; letter-spacing: -.3px; line-height: 1.1; }
  .hunder { font-size: 13px; opacity: .85; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .hplus { width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; color: inherit;
    background: rgba(255,255,255,.18); flex: none; }
  .hplus ha-icon { --mdc-icon-size: 22px; }
  /* Butikkerne bryder over på flere linjer i stedet for at skulle rulles sidelæns (virker på alle telefoner). */
  .bchips { display: flex; flex-wrap: wrap; gap: 8px; padding: 6px 0 10px; }
  .bchips::-webkit-scrollbar { display: none; }
  .bchip { position: relative; display: flex; align-items: center; gap: 6px; flex: none; padding: 6px 12px 6px 6px;
    border-radius: 20px; border: none; cursor: pointer; background: rgba(255,255,255,.18); color: inherit; }
  .bchip img { width: 28px; height: 28px; border-radius: 50%; background: #fff; object-fit: contain; padding: 2px; box-sizing: border-box; }
  .bchip span { font-weight: 600; }
  .bchip small { opacity: .8; color: inherit; }
  .hu { display: block; font-style: normal; font-size: 9px; line-height: 1; opacity: .75; }
  .bchip.valgt { background: #fff; color: #1c1c1c; box-shadow: 0 2px 8px rgba(0,0,0,.2); }
  .bchip em { position: absolute; top: -8px; right: 4px; font-style: normal; font-size: 9px; font-weight: 800; letter-spacing: .5px;
    text-transform: uppercase; background: #2e7d32; color: #fff; border-radius: 6px; padding: 1px 5px; }
  /* Fanerne deler bredden, når der er plads; på telefonen ruller rækken selv sidelæns (kun den - ikke siden).
     Ingen touch-action her: det låste rulningen i HA-appen. */
  .topfaner { position: relative; display: flex; width: 100%; box-sizing: border-box; gap: 6px; padding: 4px; border-radius: 18px;
    background: rgba(0,0,0,.2); overflow-x: auto; overflow-y: hidden; overscroll-behavior-x: contain; scrollbar-width: none;
    -webkit-overflow-scrolling: touch; }
  .topfaner::-webkit-scrollbar { display: none; }
  .topfaner.mere-h { -webkit-mask-image: linear-gradient(to right, #000 82%, transparent); mask-image: linear-gradient(to right, #000 82%, transparent); }
  .topfaner.mere-v { -webkit-mask-image: linear-gradient(to left, #000 82%, transparent); mask-image: linear-gradient(to left, #000 82%, transparent); }
  .topfaner.mere-v.mere-h { -webkit-mask-image: linear-gradient(to right, transparent, #000 14%, #000 86%, transparent);
    mask-image: linear-gradient(to right, transparent, #000 14%, #000 86%, transparent); }
  .topfaner button { position: relative; flex: 1 0 auto; min-width: 84px; display: flex; align-items: center; justify-content: center; gap: 6px;
    padding: 10px 14px; border: none; border-radius: 14px; background: none; color: inherit; opacity: .85; white-space: nowrap;
    font-weight: 600; font-size: 14px; cursor: pointer; transition: background .2s; }
  .topfaner button.aktiv { background: #fff; color: #1c1c1c; opacity: 1; box-shadow: 0 2px 8px rgba(0,0,0,.18); }
  .topfaner ha-icon { --mdc-icon-size: 20px; }
  .badge { background: #e53935; color: #fff; font-size: 11px; font-weight: 800; border-radius: 10px; padding: 1px 6px; }

  .indhold { flex: 1; overflow-y: auto; overflow-x: clip; -webkit-overflow-scrolling: touch; }
  .ramme { max-width: 920px; margin: 0 auto; padding: 16px 14px 28px; }

  /* Overblik */
  .overblik { background: var(--card-background-color); border-radius: 24px; padding: 14px;
    box-shadow: 0 4px 18px rgba(0,0,0,.07); }
  .tiles { display: grid; grid-template-columns: 1.3fr 1fr 1fr; gap: 8px; }
  .tile { display: flex; flex-direction: column; gap: 2px; padding: 12px; border-radius: 18px;
    background: var(--secondary-background-color); min-width: 0; }
  .tile .ikon { width: 30px; height: 30px; border-radius: 10px; display: grid; place-items: center; margin-bottom: 6px;
    background: color-mix(in srgb, var(--brand) 18%, transparent); color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .tile.hoved { background: linear-gradient(140deg, var(--brand), color-mix(in srgb, var(--brand) 70%, #000)); color: var(--brand-tekst); }
  .tile.hoved .ikon { background: rgba(255,255,255,.22); color: inherit; }
  .tile b { font-size: 19px; font-weight: 800; letter-spacing: -.3px; white-space: nowrap; }
  .tile.hoved b { font-size: 22px; }
  .tile small { font-size: 12px; opacity: .75; color: inherit; }
  .andel { margin-top: 12px; }
  .abar { height: 8px; border-radius: 4px; background: var(--secondary-background-color); overflow: hidden; }
  .abar div { height: 100%; border-radius: 4px; background: linear-gradient(90deg, var(--brand), color-mix(in srgb, var(--brand) 60%, #fff)); }
  .atekst { display: flex; justify-content: space-between; font-size: 12px; color: var(--secondary-text-color); margin-top: 4px; }
  .info { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--secondary-text-color); margin-top: 10px; }
  .statuspille { display: flex; align-items: center; gap: 8px; margin-top: 10px; padding: 8px 12px; border-radius: 14px; font-size: 14px;
    background: color-mix(in srgb, var(--brand) 12%, transparent); }
  .statuspille.ok { background: rgba(46,125,50,.12); color: #2e7d32; }
  .statuspille.fejl { background: rgba(229,57,53,.12); color: #c62828; }
  .prik-puls { width: 10px; height: 10px; border-radius: 50%; background: var(--brand); animation: puls 1.2s ease-in-out infinite; flex: none; }
  @keyframes puls { 0%,100% { transform: scale(.7); opacity: .5; } 50% { transform: scale(1.15); opacity: 1; } }
  .styring { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
  .stepper { display: inline-flex; align-items: center; gap: 4px; padding: 4px; border-radius: 22px; background: var(--secondary-background-color); }
  .stepper button { width: 34px; height: 34px; border-radius: 50%; border: none; background: var(--card-background-color);
    font-size: 20px; cursor: pointer; box-shadow: 0 1px 3px rgba(0,0,0,.12); color: var(--primary-text-color); }
  .stepper span { display: inline-flex; align-items: center; gap: 5px; padding: 0 8px; font-weight: 700; }
  .knap.stor { padding: 12px 20px; font-weight: 700; box-shadow: 0 4px 12px color-mix(in srgb, var(--brand) 40%, transparent); text-decoration: none; }

  /* I aften */
  .aften { display: flex; align-items: center; gap: 14px; width: 100%; margin-top: 16px; padding: 14px; border: none;
    border-radius: 24px; text-align: left; cursor: pointer; color: var(--brand-tekst);
    background: radial-gradient(circle at 100% 0%, rgba(255,255,255,.25), transparent 40%),
      linear-gradient(140deg, var(--brand), color-mix(in srgb, var(--brand) 65%, #000));
    box-shadow: 0 8px 24px color-mix(in srgb, var(--brand) 35%, transparent); }
  .abillede { width: 92px; height: 92px; border-radius: 22px; background: #fff; display: grid; place-items: center;
    overflow: hidden; flex: none; color: #bdbdbd; box-shadow: 0 4px 12px rgba(0,0,0,.2); }
  .abillede img { width: 100%; height: 100%; object-fit: contain; }
  .atekst2 { flex: 1; display: flex; flex-direction: column; gap: 4px; min-width: 0; }
  .etiket { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; font-weight: 800; letter-spacing: .6px;
    text-transform: uppercase; opacity: .9; }
  .etiket ha-icon { --mdc-icon-size: 14px; }
  .anavn { font-size: 20px; font-weight: 800; line-height: 1.2; letter-spacing: -.2px; }
  .ameta { display: flex; gap: 12px; font-size: 13px; opacity: .9; }
  .ameta span { display: inline-flex; align-items: center; gap: 4px; }
  .ameta ha-icon { --mdc-icon-size: 15px; }
  .pil { --mdc-icon-size: 22px; opacity: .8; }

  /* Ugens retter */
  .afsnit { font-size: 13px; font-weight: 800; text-transform: uppercase; letter-spacing: .6px; color: var(--secondary-text-color);
    margin: 22px 4px 10px; }
  .dagliste { display: grid; gap: 10px; }
  @container (min-width: 720px) { .dagliste { grid-template-columns: 1fr 1fr; } }
  .dagrad { display: flex; align-items: center; gap: 12px; width: 100%; padding: 10px; border: none; border-radius: 20px;
    text-align: left; cursor: pointer; background: var(--card-background-color); color: var(--primary-text-color);
    box-shadow: 0 2px 10px rgba(0,0,0,.06); transition: transform .1s; }
  .dagrad:active, .aften:active { transform: scale(.98); }
  .dagrad.fjernet, .dagrad.forbi { opacity: .55; }
  .datoblok { width: 50px; height: 56px; border-radius: 16px; flex: none; display: flex; flex-direction: column; align-items: center;
    justify-content: center; background: color-mix(in srgb, var(--brand) 14%, transparent);
    color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .datoblok small { font-size: 11px; font-weight: 800; text-transform: uppercase; color: inherit; }
  .datoblok b { font-size: 20px; font-weight: 800; line-height: 1; }
  .rtekst { flex: 1; display: flex; flex-direction: column; gap: 3px; min-width: 0; }
  .rnavn { font-weight: 700; font-size: 15px; line-height: 1.25; }
  .rinfo { font-size: 13px; color: var(--secondary-text-color); }
  .rbillede { width: 60px; height: 60px; border-radius: 16px; background: #fff; display: grid; place-items: center;
    overflow: hidden; flex: none; color: #bdbdbd; border: 1px solid var(--divider-color); }
  .rbillede img { width: 100%; height: 100%; object-fit: contain; }

  /* Opskrift */
  .retnav { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; font-weight: 800; font-size: 18px; }
  .retnav small { font-weight: 500; color: var(--secondary-text-color); font-size: 14px; }
  .retnav button { width: 42px; height: 42px; border-radius: 50%; border: none; background: var(--card-background-color);
    box-shadow: 0 2px 8px rgba(0,0,0,.1); cursor: pointer; display: grid; place-items: center; color: var(--primary-text-color); }
  .retnav ha-icon { --mdc-icon-size: 24px; }
  .ret { background: var(--card-background-color); border-radius: 26px; padding: 16px; box-shadow: 0 4px 18px rgba(0,0,0,.07); }
  .retbillede { height: 190px; border-radius: 20px; display: grid; place-items: center; color: #bdbdbd;
    background: radial-gradient(circle, #fff 55%, color-mix(in srgb, var(--brand) 15%, #fff)); }
  .retbillede img { max-height: 170px; max-width: 85%; object-fit: contain; }
  .retbillede ha-icon { --mdc-icon-size: 64px; }
  .ret h1 { font-size: 24px; font-weight: 800; letter-spacing: -.4px; line-height: 1.2; margin: 16px 0 4px; }
  .ret .kort { margin: 0; color: var(--secondary-text-color); }
  .ret .fakta span { background: color-mix(in srgb, var(--brand) 12%, transparent); }
  .ret .fakta ha-icon { color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .kasse { margin-top: 16px; padding: 14px; border-radius: 20px; background: var(--secondary-background-color); }
  .kasse .overskrift { display: flex; align-items: center; gap: 8px; margin: 0 0 6px; font-size: 16px; font-weight: 800; }
  .kasse .overskrift small { margin-left: auto; font-weight: 500; }
  .kasse .overskrift ha-icon { color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); --mdc-icon-size: 20px; }
  .kasse .ing li { border-bottom-color: var(--divider-color); }
  .kasse .trin li { padding: 8px 0; }

  /* Indkøb */
  .ramme .indkob { margin: 0; border-radius: 26px; background: var(--card-background-color); box-shadow: 0 4px 18px rgba(0,0,0,.07); }
  .ramme .sektion { font-size: 20px; font-weight: 800; }
  .ramme .fremdrift { height: 8px; border-radius: 4px; }
  .ramme .detalje { background: var(--card-background-color); margin: 0; border: none; border-radius: 24px; box-shadow: 0 4px 18px rgba(0,0,0,.07); }

  /* Advarsler på ugesiden */
  .advarsler { display: flex; gap: 10px; width: 100%; margin-top: 10px; padding: 10px 12px; border: none; border-radius: 16px; text-align: left;
    cursor: pointer; font: inherit; background: rgba(239,108,0,.12); color: var(--primary-text-color); }
  .advarsler > ha-icon { color: #ef6c00; flex: none; }
  .advarsler span { display: flex; flex-direction: column; gap: 2px; }
  .advarsler small { color: var(--secondary-text-color); }

  /* Regler */
  .rintro { display: flex; gap: 8px; align-items: flex-start; font-size: 13px; color: var(--secondary-text-color); margin: 0 4px 12px; }
  .rintro ha-icon { --mdc-icon-size: 18px; flex: none; }
  /* Mine retter */
  .mret { padding: 10px 10px 10px 14px; }
  .mrad { display: flex; align-items: center; gap: 6px; }
  .mnavn { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; text-align: left;
    border: none; background: none; color: inherit; font: inherit; padding: 4px 0; cursor: pointer; }
  .mnavn b { font-size: 16px; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mnavn small { color: var(--secondary-text-color); font-size: 12.5px; }
  .mret .ikonknap { width: 36px; height: 36px; flex: none; text-decoration: none; }
  .mret.fra .mnavn b { opacity: .55; }
  .mfelt { display: flex; flex-direction: column; gap: 4px; }
  .mfelt span { font-size: 13px; font-weight: 700; }
  .mfelt textarea { width: 100%; box-sizing: border-box; padding: 10px 14px; border-radius: 16px; border: 1px solid var(--divider-color);
    font: inherit; font-size: 14px; resize: vertical; outline: none; background: var(--card-background-color); color: var(--primary-text-color); }
  .mfelt textarea:focus { border-color: var(--brand); }
  .mdetaljer .knapper { margin-top: 2px; }
  .mdetaljer a.knap { text-decoration: none; }
  .mdetaljer { display: flex; flex-direction: column; gap: 10px; margin-top: 8px; padding-top: 10px; border-top: 1px solid var(--divider-color); }
  .mdetaljer input { width: 100%; box-sizing: border-box; padding: 10px 14px; border-radius: 22px; border: 1px solid var(--divider-color);
    font: inherit; outline: none; background: var(--card-background-color); color: var(--primary-text-color); }
  .mdetaljer input:focus { border-color: var(--brand); }
  .mhjaelp { color: var(--secondary-text-color); font-size: 12px; }
  .mtom { display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center; padding: 24px 16px;
    color: var(--secondary-text-color); font-size: 14px; }
  .mtom ha-icon { --mdc-icon-size: 40px; opacity: .6; }
  .minmaerke { display: inline-flex; align-items: center; gap: 4px; margin-top: 14px; padding: 3px 10px; border-radius: 12px;
    font-size: 12px; font-weight: 700; background: #fce4ec; color: #ad1457; }
  .minmaerke ha-icon { --mdc-icon-size: 14px; }
  .minmaerke + h1 { margin-top: 6px; }
  .mnoter { margin: 4px 0 8px; white-space: pre-line; }
  .mlink { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .mlink ha-icon { --mdc-icon-size: 18px; }
  .rkort { background: var(--card-background-color); border-radius: 24px; padding: 14px; margin-bottom: 12px;
    box-shadow: 0 4px 18px rgba(0,0,0,.07); }
  .rtitel { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; }
  .rtitel > span:last-child, .rnavn2 { display: flex; flex-direction: column; min-width: 0; }
  .rtitel small, .rnavn2 small { color: var(--secondary-text-color); font-size: 13px; }
  .rtitel b, .rnavn2 b { font-size: 16px; }
  .rikon { width: 40px; height: 40px; border-radius: 14px; display: grid; place-items: center; flex: none;
    background: color-mix(in srgb, var(--brand) 16%, transparent); color: color-mix(in srgb, var(--brand) 70%, var(--primary-text-color)); }
  .rikon.groen { background: rgba(46,125,50,.14); color: #2e7d32; }
  .rikon.blaa { background: rgba(21,101,192,.14); color: #1565c0; }
  .rikon.roed { background: rgba(198,40,40,.14); color: #c62828; }
  .rikon.lyseroed { background: rgba(216,27,96,.14); color: #d81b60; }
  .rlinje { display: flex; align-items: center; gap: 12px; padding: 8px 0; }
  .rlinje + .rlinje { border-top: 1px solid var(--divider-color); }
  /* Niveau: knapperne på egen linje, så teksten ikke bliver klemt på en telefon. */
  .rlinje.bred { flex-wrap: wrap; }
  .rlinje.bred .handler { flex-basis: 100%; display: flex; }
  .rlinje.bred .handler button { flex: 1; }
  .rnavn2 { flex: 1; }
  .profil { padding: 4px 0 8px; } .profil + .profil { border-top: 1px solid var(--divider-color); }
  .pnu { font-size: 12px; font-weight: 600; color: var(--primary-color); white-space: nowrap; }
  .pbutik { display: flex; gap: 8px; align-items: center; } .pbutik select { flex: 1; min-width: 0; }
  .pform { flex-wrap: wrap; } .pform input { flex: 1 1 100%; } .pform select { flex: 1; min-width: 0; }
  .appqr { text-align: center; margin-top: 10px; } .appqr > div { display: inline-block; width: 220px; max-width: 70vw; padding: 10px; background: #fff; border-radius: 14px; line-height: 0; }
  .appurl { word-break: break-all; user-select: all; }
  .applink .hhjaelp, .applink .hplus, .applink ha-menu-button, .applink .advarsler,
  .applink:not(.appstyr) .styring, .applink:not(.appstyr) form, .applink:not(.appstyr) .ekstra > .hjaelp, .applink:not(.appstyr) .chips.kladde,
  .applink:not(.appstyr) [data-h]:not([data-h="butik"]):not([data-h="dag"]):not([data-h="aabn"]):not([data-h="side"]):not([data-h="forrige"]):not([data-h="naeste"]):not([data-h="fane"]):not([data-h="hjemme"]):not([data-h="vare"]):not([data-h="husknap"]),
  .appstyr form:not([data-form="behov"]):not([data-form="har"]):not([data-form="egen"]):not([data-form="rliste"]):not([data-form="rfast"]):not([data-form="mny"]):not([data-form="profilbutiktilfoej"]):not([data-form="kostplan"]),
  .appstyr:not(.appprofil) form[data-form="kostplan"],
  .appstyr:not(.appprofil) [data-h]${undtagen(APP_TILLADT)}${undtagen(STYR_TILLADT)},
  .appprofil [data-h]${undtagen(APP_TILLADT)}${undtagen(STYR_TILLADT)}${undtagen(PROFIL_TILLADT)} { display: none !important; }
  .phjaelp { display: block; color: var(--secondary-text-color); font-size: 12px; margin-top: 6px; line-height: 1.4; }
  .rlinje .stepper span { min-width: 54px; justify-content: center; }
  .rchip { display: inline-flex; align-items: center; gap: 4px; padding: 7px 9px 7px 13px; border-radius: 18px; border: none; cursor: pointer;
    font: inherit; font-size: 14px; font-weight: 600; background: color-mix(in srgb, var(--brand) 14%, transparent); color: var(--primary-text-color); }
  .rchip.roed { background: rgba(198,40,40,.12); }
  .rchip.lyseroed { background: rgba(216,27,96,.12); }
  .rchip ha-icon { --mdc-icon-size: 15px; opacity: .6; }
  .rchip.fra { background: var(--secondary-background-color); color: var(--secondary-text-color); font-weight: 500; }
  .rchip.valgt { background: var(--brand); color: var(--brand-tekst); }
  .rchip.valgt ha-icon { opacity: 1; }
  .kontakt { width: 52px; height: 32px; border-radius: 16px; border: none; padding: 3px; cursor: pointer; flex: none;
    background: var(--divider-color); transition: background .2s; }
  .kontakt span { display: block; width: 26px; height: 26px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.3);
    transition: transform .2s; }
  .kontakt.til { background: #2e7d32; }
  .kontakt.til span { transform: translateX(20px); }
  .budget { display: flex; align-items: center; gap: 10px; }
  .budget input { width: 140px; padding: 10px 14px; border-radius: 22px; border: 1px solid var(--divider-color); font: inherit;
    font-size: 18px; font-weight: 700; background: var(--card-background-color); color: var(--primary-text-color); outline: none; }
  .budget input:focus, .rkort textarea:focus, .rkort select:focus { border-color: var(--brand); }
  .budget span { color: var(--secondary-text-color); }
  .makro { display: flex; flex-wrap: wrap; gap: 10px; }
  .makro .budget input { width: 110px; }
  .fastrad { display: flex; align-items: center; gap: 10px; padding: 8px 4px; border-bottom: 1px solid var(--divider-color); }
  .fdag { font-weight: 800; width: 76px; flex: none; }
  .fret { flex: 1; }
  .ikonknap { width: 32px; height: 32px; border-radius: 50%; border: none; cursor: pointer; display: grid; place-items: center;
    background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .ikonknap ha-icon { --mdc-icon-size: 16px; }
  .rkort select { padding: 0 10px; border-radius: 22px; border: 1px solid var(--divider-color); font: inherit; outline: none;
    background: var(--card-background-color); color: var(--primary-text-color); }
  .rkort textarea { width: 100%; box-sizing: border-box; padding: 12px 14px; border-radius: 18px; border: 1px solid var(--divider-color);
    font: inherit; resize: vertical; outline: none; background: var(--card-background-color); color: var(--primary-text-color); }
  /* Smal telefon: ikon over tekst i fanerne, mindre tællere under Regler */
  @container (max-width: 420px) {
    .topfaner button { flex-direction: column; gap: 3px; min-width: 74px; padding: 8px 12px; font-size: 12.5px; }
    .bchips { gap: 6px; }
    .bchip { padding: 4px 10px 4px 4px; gap: 5px; }
    .bchip img { width: 24px; height: 24px; }
    .bchip span { font-size: 14px; }
    .bchip small { font-size: 12px; }
    .topfaner ha-icon { --mdc-icon-size: 20px; }
    .topfaner .badge { position: absolute; top: 3px; right: calc(50% - 24px); font-size: 10px; padding: 0 5px; }
    .rlinje { gap: 10px; }
    .rikon { width: 34px; height: 34px; border-radius: 12px; }
    .rtitel b, .rnavn2 b { font-size: 15px; }
    .rtitel small, .rnavn2 small { font-size: 12px; }
    .rlinje .stepper button { width: 30px; height: 30px; font-size: 18px; }
    .rlinje .stepper span { min-width: 40px; padding: 0 4px; }
    .ramme { padding: 12px 10px 24px; }
    .tiles { gap: 6px; }
    .tile { padding: 10px; }
    .tile b { font-size: 16px; }
    .tile.hoved b { font-size: 18px; }
  }

  /* Én ret */
  .enoenske { width: 100%; box-sizing: border-box; margin: 2px 0 4px; padding: 10px 14px; border-radius: 22px; font: inherit;
    border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); outline: none; }
  .enoenske:focus { border-color: var(--brand); }
  .rkort .styring .knap.stor[disabled] { opacity: .6; }
  @container (max-width: 420px) { .rkort .styring .knap.stor { flex: 1; justify-content: center; } }
  .harliste { display: flex; gap: 8px; align-items: flex-start; margin-top: 12px; padding: 10px 12px; border-radius: 16px;
    background: rgba(46,125,50,.12); color: var(--primary-text-color); font-size: 14px; }
  .harliste ha-icon { color: #2e7d32; --mdc-icon-size: 18px; flex: none; }
  .koebrad { display: flex; justify-content: space-between; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--divider-color); font-size: 14px; }
  .koebrad b { white-space: nowrap; font-weight: 600; }
  .enknapper { display: flex; gap: 8px; margin-top: 10px; }
  .dagevalg { flex-basis: 100%; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 13px; }
  .dagevalg > span { color: var(--secondary-text-color); }
  .dagevalg > div { display: flex; gap: 4px; }
  .dagevalg button { width: 34px; height: 34px; border-radius: 50%; border: 1px solid var(--divider-color); cursor: pointer; font: inherit;
    font-size: 12px; font-weight: 700; background: var(--card-background-color); color: var(--secondary-text-color); text-decoration: line-through; }
  .dagevalg button.til { background: var(--brand); border-color: var(--brand); color: var(--brand-tekst); text-decoration: none; }
  .handler { display: inline-flex; align-items: center; gap: 2px; padding: 3px; border-radius: 20px; background: var(--secondary-background-color);
    font-size: 13px; }
  .handler span { padding: 0 8px 0 6px; color: var(--secondary-text-color); }
  .handler button { border: none; border-radius: 16px; padding: 6px 10px; background: none; cursor: pointer; font: inherit;
    font-weight: 600; color: var(--primary-text-color); }
  .handler button.valgt { background: var(--brand); color: var(--brand-tekst); }
  .enknapper .knap { flex: 1; justify-content: center; }
  .datoblok ha-icon { --mdc-icon-size: 18px; }

  /* Udseende */
  .designs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .dvalg { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 8px; border-radius: 18px; cursor: pointer;
    border: 2px solid transparent; background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; font-weight: 600; }
  .dvalg.valgt { border-color: var(--brand); }
  .dmini { width: 100%; height: 64px; border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; background: var(--primary-background-color); }
  .dtop { height: 26px; display: flex; gap: 4px; align-items: center; padding: 0 6px;
    background: linear-gradient(140deg, var(--brand), color-mix(in srgb, var(--brand) 62%, #000)); }
  .dtop i { height: 8px; flex: 1; border-radius: 4px; background: rgba(255,255,255,.5); }
  .dtop i:first-child { background: #fff; }
  .dkrop { flex: 1; display: flex; flex-direction: column; gap: 4px; padding: 6px; }
  .dkrop i { height: 10px; border-radius: 4px; background: var(--card-background-color); }
  .dv-lys .dtop { background: var(--card-background-color); border-bottom: 1px solid var(--divider-color); }
  .dv-lys .dtop i { background: var(--secondary-background-color); }
  .dv-lys .dtop i:first-child { background: var(--brand); }
  .dv-moerk .dtop { background: #18181b; }
  .dv-moerk .dtop i { background: #3a3a40; }
  .dv-moerk .dtop i:first-child { background: var(--brand); }
  .farver { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
  .fvalg { width: 40px; height: 40px; border-radius: 50%; border: 3px solid var(--card-background-color); cursor: pointer; padding: 0;
    background: var(--f); box-shadow: 0 0 0 2px transparent; display: grid; place-items: center; overflow: hidden; }
  .fvalg.valgt { box-shadow: 0 0 0 2px var(--f); }
  .fvalg.butik { background: #fff; box-shadow: 0 0 0 1px var(--divider-color); }
  .fvalg.butik.valgt { box-shadow: 0 0 0 2px var(--f); }
  .fvalg img { width: 80%; height: 80%; object-fit: contain; }
  .fhjaelp { font-size: 13px; color: var(--secondary-text-color); margin-top: 8px; }

  /* Design: Lys - hvid top, farven kun som accent */
  .design-lys .hero { background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 2px 14px rgba(0,0,0,.06); }
  .design-lys .hplus, .design-lys .bchip { background: var(--secondary-background-color); }
  .design-lys .bchip.valgt, .design-lys .topfaner button.aktiv { background: var(--brand); color: var(--brand-tekst); }
  .design-lys .topfaner { background: var(--secondary-background-color); }
  .design-lys .hlogo { box-shadow: 0 0 0 1px var(--divider-color); }
  /* Design: Mørk - mørk top med farven i faner og knapper */
  .design-moerk .hero { background: radial-gradient(circle at 85% -20%, color-mix(in srgb, var(--brand) 45%, transparent), transparent 55%),
      linear-gradient(160deg, #222226, #0e0e11); color: #fff; box-shadow: 0 6px 20px rgba(0,0,0,.3); }
  .design-moerk .bchip.valgt, .design-moerk .topfaner button.aktiv { background: var(--brand); color: var(--brand-tekst); }
  .design-moerk .topfaner { background: rgba(255,255,255,.08); }

  .velkommen { text-align: center; padding: 40px 20px; }
  .velkommen > ha-icon { --mdc-icon-size: 56px; color: var(--brand); }
  .velkommen h2 { margin: 12px 0 4px; font-weight: 800; }
  .velkommen p { color: var(--secondary-text-color); margin: 0 0 18px; }
`;

if (!customElements.get("madplan-card")) {
  customElements.define("madplan-card", MadplanCard);
  customElements.define("madplan-panel", MadplanPanel);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "madplan-card",
    name: "Madplan",
    description: "Ugens madplan med opskrifter og indkøbsliste – for én eller flere butikker.",
    preview: false,
  });
}
