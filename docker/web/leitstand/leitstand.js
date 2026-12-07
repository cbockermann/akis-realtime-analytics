// Leitstand der Ruhrplatine AG -- digitaler Zwilling der Linien, live über MQTT.
//
// Empfängt (QoS 0, nur kleine Nachrichten -- keine AOI-Bilder):
//   <firma>/<werk>/<linie>/rfid/<station>   Platine an Station gelesen -> Platine bewegen
//   <firma>/<werk>/<linie>/status/<station> Gerät online/offline
//   <firma>/<werk>/<linie>/kpi/<name>       Kennzahlen der Operatoren (wip, dlz, aoi_...)
//   <firma>/<werk>/<linie>/aoi/ergebnis     AOI-Ergebnis vom Edge-Knoten
//   <firma>/<werk>/<linie>/sim/state        Zustand einer simulierten Linie (retained)
// Sendet:
//   <firma>/<werk>/<linie>/sim/set          {"kalibrieren": true}, {"not_aus": true}, ...
//
// URL-Parameter: ?werk=bochum  ?broker=ws://host:9001  ?grafana=http://host:3000
// Standard: alles über dieselbe Adresse wie die Seite (nginx: /mqtt und /grafana)

const P = new URLSearchParams(location.search);
const BROKER = P.get("broker") || `${location.protocol === "https:" ? "wss" : "ws"}://${location.host || "localhost:8081"}/mqtt`;
const GRAFANA = (P.get("grafana") || "/grafana") + "/d/akis-linie";
const FIRMA = P.get("firma") || "ruhrplatine";
const TOLERANZ = 1.5;                                  // mm, wie aoi_auswertung.py
const STANDARD_STATIONEN = { r1: 0, r2: 3, r3: 6, r4: 8 };
const BEKANNTE_WERKE = ["bochum", "brno", "timisoara", "guadalajara", "penang", "suzhou"];

let aktuellesWerk = P.get("werk") || "bochum";
const werke = new Map();                               // werk -> Map(linie -> Zustand)

// ===========================================================================
// Hilfsfunktionen
// ===========================================================================
const $ = (s, e = document) => e.querySelector(s);
const el = (tag, attrs = {}, html = "") => Object.assign(document.createElement(tag), attrs, { innerHTML: html });
const jetzt = () => performance.now() / 1000;
const uhrzeit = () => new Date().toLocaleTimeString("de-DE");
const fmt = (v, n = 1) => v.toFixed(n).replace(".", ",");
const name = l => l.id.replace(/^linie/, "Linie ");
const gross = w => w[0].toUpperCase() + w.slice(1);
const esc = s => String(s).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

function linie(werk, id) {
  if (!werke.has(werk)) { werke.set(werk, new Map()); werkeZeichnen(); }
  const w = werke.get(werk);
  if (!w.has(id)) {
    w.set(id, {
      werk, id, sim: false, state: null, stationen: { ...STANDARD_STATIONEN }, aoi: { nach: "r3", versatz: 1 },
      platinen: new Map(), geraete: {}, blitz: {}, wip: 0, dlz: [], nio: [], abw: new Map(),
      fertig: [], nioZeiten: [], zuletzt: 0, haltSeit: null, gewarnt: false, nioMeldung: 0,
    });
    if (werk === aktuellesWerk) karteAnlegen(w.get(id));
    werkeZeichnen();
  }
  return w.get(id);
}

// ===========================================================================
// MQTT
// ===========================================================================
const client = new MqttWs(BROKER, {
  onStatus: (ok) => {
    $("#conn").innerHTML = `<span class="dot ${ok ? "" : "err"}"></span> MQTT ${esc(BROKER)} ` +
      (ok ? "" : `<span style="color:var(--err)">(getrennt – verbinde neu …)</span>`);
    if (ok) meldung("info", `Verbunden mit ${esc(BROKER)}`);
  },
  onMessage: nachricht,
});
client.subscribe(["rfid/+", "status/+", "kpi/+", "aoi/ergebnis", "sim/state"]
  .map(t => `${FIRMA}/+/+/${t}`));

function senden(l, befehl) {
  const topic = `${FIRMA}/${l.werk}/${l.id}/sim/set`;
  const ok = client.publish(topic, JSON.stringify(befehl));
  mqttLog("s", topic, JSON.stringify(befehl) + (ok ? "" : "  (nicht verbunden!)"));
}

function nachricht(topic, text, retained) {
  const teile = topic.split("/");
  if (teile.length < 5) return;
  const [, werk, id, art, rest] = teile;
  if (art === "sim" && rest === "state" && text === "") {          // Linie entfernt
    const w = werke.get(werk);
    if (w?.has(id)) { w.get(id).karte?.remove(); w.delete(id); werkeZeichnen(); }
    return;
  }
  let d;
  try { d = JSON.parse(text); } catch { return; }
  const l = linie(werk, id);
  l.zuletzt = jetzt();
  if (werk === aktuellesWerk && !(art === "kpi" && rest.startsWith("aoi_")))
    mqttLog("r", topic, text, retained);

  if (art === "rfid") rfid(l, d.uuid, d.station_id || rest);
  else if (art === "status") status(l, rest, d.online, retained);
  else if (art === "kpi") kpi(l, rest, d);
  else if (art === "aoi" && rest === "ergebnis") aoiErgebnis(l, d.uuid, d.io);
  else if (art === "sim" && rest === "state") simState(l, d);
}

// ===========================================================================
// Zwilling: Zustand aus den Nachrichten
// ===========================================================================
function strecke(l) {                                  // Stationen sortiert nach Fahrzeit
  return Object.entries(l.stationen).map(([id, t]) => ({ id, t: +t })).sort((a, b) => a.t - b.t);
}

function rfid(l, uuid, station) {
  const st = strecke(l), i = st.findIndex(s => s.id === station);
  if (i < 0 || !uuid) return;
  l.blitz[station] = jetzt();
  let p = l.platinen.get(uuid);
  if (!p) { p = { st: -1, io: null }; l.platinen.set(uuid, p); }
  if (i <= p.st) return;                               // Doppellesung / verspätet
  p.st = i; p.tSt = jetzt(); p.zuletzt = jetzt();
  if (i === st.length - 1) p.fertig = jetzt();
}

function status(l, station, online, retained) {
  const vorher = l.geraete[station];
  l.geraete[station] = !!online;
  if (!retained && vorher !== undefined && vorher !== !!online)
    meldung(online ? "info" : "err", `${name(l)}: ${station === "aoi" ? "AOI-Kamera" : "Station " + station} ${online ? "wieder online" : "offline"}`, l);
}

function kpi(l, k, d) {
  const v = +d.value;
  if (k === "wip") l.wip = v;
  else if (k === "dlz") {
    l.dlz.push(v); if (l.dlz.length > 30) l.dlz.shift();
    l.fertig.push(Date.now());
  } else if (k === "aoi_nio") {
    l.nio.push(v); if (l.nio.length > 20) l.nio.shift();
    if (d.uuid && l.platinen.has(d.uuid)) l.platinen.get(d.uuid).io = !v;
    if (v) {
      l.nioZeiten.push(Date.now());
      if (jetzt() - l.nioMeldung > 30) {
        l.nioMeldung = jetzt();
        meldung("warn", `${name(l)}: NIO ${esc(d.uuid || "")} – ${esc(d.grund || "")}`, l);
      }
    }
  } else if (k === "aoi_abweichung" && d.uuid) {
    l.abw.set(d.uuid, Math.max(l.abw.get(d.uuid) || 0, v));
    while (l.abw.size > 5) l.abw.delete(l.abw.keys().next().value);
  }
}

function aoiErgebnis(l, uuid, io) {
  const p = l.platinen.get(uuid);
  if (p) p.io = !!io;
}

function simState(l, s) {
  const vorher = l.state || {};
  l.sim = true;
  l.state = s;
  if (s.stationen) l.stationen = s.stationen;
  if (s.aoi) l.aoi = s.aoi;
  const steht = s.not_aus || !!s.kalibrierung_bis;
  if (steht && l.haltSeit === null) l.haltSeit = jetzt();
  if (!steht && l.haltSeit !== null) {                 // Platinen um den Stillstand verschieben
    const d = jetzt() - l.haltSeit;
    for (const p of l.platinen.values()) if (p.tSt) p.tSt += d;
    l.haltSeit = null;
  }
  if (s.not_aus && !vorher.not_aus) meldung("err", `${name(l)}: NOT-AUS ausgelöst`, l);
  if (!s.not_aus && vorher.not_aus) meldung("info", `${name(l)}: Not-Aus quittiert, Linie läuft`, l);
  if (s.kalibrierung_bis && !vorher.kalibrierung_bis) meldung("info", `${name(l)}: Kalibrierung läuft`, l);
  if (!s.kalibrierung_bis && vorher.kalibrierung_bis) meldung("info", `${name(l)}: Kalibrierung abgeschlossen`, l);
  if (l.karte) karteAktualisieren(l);
}

// ===========================================================================
// Oberfläche: Werke
// ===========================================================================
function werkeZeichnen() {
  const alle = [...new Set([...BEKANNTE_WERKE, ...werke.keys()])];
  $("#werke").replaceChildren(...alle.map(w => {
    const n = werke.get(w)?.size || 0;
    const aktiv = [...(werke.get(w)?.values() || [])].some(l => jetzt() - l.zuletzt < 30);
    const b = el("button", { className: "werk" + (w === aktuellesWerk ? " aktiv" : "") },
      `<span class="dot ${aktiv ? "" : "aus"}"></span>${gross(w)} <small>${n ? n + " Linien" : "keine Daten"}</small>`);
    b.onclick = () => werkWaehlen(w);
    return b;
  }));
}

function werkWaehlen(w) {
  aktuellesWerk = w;
  history.replaceState(null, "", "?" + new URLSearchParams({ ...Object.fromEntries(P), werk: w }));
  $("#linien").replaceChildren();
  $("#mqtt").replaceChildren();
  $("#werkTitel").textContent = `Werk ${gross(w)} · letzte Stunde`;
  for (const l of [...(werke.get(w)?.values() || [])].sort((a, b) => a.id.localeCompare(b.id, "de", { numeric: true })))
    karteAnlegen(l);
  leerHinweis();
  werkeZeichnen();
}

function leerHinweis() {
  if (!$("#linien").querySelector(".linie"))
    $("#linien").replaceChildren(el("div", { className: "leer" },
      `Noch keine Daten aus Werk ${gross(aktuellesWerk)}.<br><small>Läuft der Generator (<code>make stack-demo</code>) oder die LEGO-Linie?</small>`));
  else $("#linien .leer")?.remove();
}

// ===========================================================================
// Oberfläche: Linien
// ===========================================================================
const X0 = 70, X1 = 690;

function bandSvg(l) {
  const st = strecke(l), T = Math.max(1, st.at(-1).t);
  const x = t => X0 + (X1 - X0) * t / T;
  const teile = [];
  if (st.length >= 2) {                                // Bestücker zwischen 1. und 2. Station
    const xm = x((st[0].t + st[1].t) / 2);
    teile.push(`<g><rect x="${xm - 24}" y="6" width="48" height="22" rx="3" fill="#1d2633" stroke="#3a4859"/>
      <text x="${xm}" y="21" text-anchor="middle" font-size="10" fill="#9fb0c2">Bestücker</text>
      <line x1="${xm}" y1="28" x2="${xm}" y2="38" stroke="#3a4859" stroke-dasharray="2 2"/></g>`);
  }
  const tA = (l.stationen[l.aoi?.nach] ?? null);
  if (tA !== null) {
    const xa = x(+tA + +(l.aoi.versatz ?? 1));
    teile.push(`<g data-st="aoi"><rect x="${xa - 18}" y="6" width="36" height="22" rx="3" fill="#1d2633" stroke="#3a4859" class="geraet"/>
      <text x="${xa}" y="21" text-anchor="middle" font-size="10" fill="#9fb0c2">AOI</text>
      <path d="M${xa - 8} 28 L${xa} 40 L${xa + 8} 28" class="kegel"/></g>`);
  }
  for (const s of st) teile.push(`<g data-st="${s.id}">
      <circle cx="${x(s.t)}" cy="68" r="7" fill="#0b0f14" stroke="#3fb950" stroke-width="2" class="geraet"/>
      <text x="${x(s.t)}" y="88" text-anchor="middle" font-size="10" fill="#7d8a99">${esc(s.id)}</text></g>`);
  return `<svg class="band" viewBox="0 0 760 92" preserveAspectRatio="xMidYMid meet">
    <rect x="${X0 - 30}" y="40" width="${X1 - X0 + 60}" height="18" rx="9" fill="#1a222d" stroke="#2c3949"/>
    <g class="rollen">${Array.from({ length: 24 }, (_, i) =>
      `<circle cx="${X0 - 20 + i * 28}" cy="49" r="2" fill="#2c3949"/>`).join("")}</g>
    <text x="${X0 - 34}" y="53" text-anchor="end" font-size="10" fill="#7d8a99">Einlauf</text>
    <text x="${X1 + 34}" y="53" font-size="10" fill="#7d8a99">Auslauf</text>
    ${teile.join("")}<g class="platinen"></g></svg>`;
}

function karteAnlegen(l) {
  $("#linien .leer")?.remove();
  const k = el("div", { className: "linie", id: `l-${l.id}` }, `
    <div class="kopf">
      <h2>${name(l)}</h2>
      <span class="badge" data-k="art"></span>
      <span class="zustand ok">● läuft</span>
      <span class="badge" data-k="takt"></span>
      <div class="spacer"></div>
      <a href="${GRAFANA}?var-werk=${l.werk}&var-linie=${l.id}" target="_blank">Deep Dive in Grafana ↗</a>
    </div>
    <div class="koerper">
      <div data-k="band"></div>
      <div class="kpis">
        <div class="kpi"><div class="t">Bestand</div><div class="v" data-k="wip">–</div></div>
        <div class="kpi"><div class="t">Durchlaufzeit</div><div class="v" data-k="dlz">–</div><svg data-k="spark" viewBox="0 0 100 16" preserveAspectRatio="none"></svg></div>
        <div class="kpi"><div class="t" title="Anteil NIO der letzten 20 Platinen">NIO</div><div class="v" data-k="nio">–</div></div>
        <div class="kpi"><div class="t" title="Abweichung der Bauteil-Positionen (AOI), Mittel der letzten 5 Platinen">AOI Δ</div><div class="v" data-k="abw">–</div><div class="bar"><i data-k="abwbar"></i><b title="Toleranz ${TOLERANZ} mm"></b></div></div>
      </div>
    </div>
    <div class="knoepfe">
      <button class="knopf kal" data-a="kalibrieren">⟲ Linie kalibrieren</button>
      <button class="knopf" data-a="pause">❚❚ Einlauf stoppen</button>
      <span class="seg-label">AOI:</span>
      <span class="seg">${["zentral", "edge", "hybrid"].map(m => `<button data-m="${m}">${m}</button>`).join("")}</span>
      <button class="knopf notaus" data-a="notaus">■ NOT-AUS</button>
    </div>
    <div class="overlay err" data-o="notaus">NOT-AUS AUSGELÖST — Linie steht
      <button data-a="quittieren">Quittieren &amp; freigeben</button></div>
    <div class="overlay kal" data-o="kal">KALIBRIERUNG LÄUFT <span data-k="kalrest"></span></div>`);
  l.karte = k;
  l.bandSig = "";
  k.addEventListener("click", e => aktion(l, e.target.closest("[data-a],[data-m]")));
  // sortiert einfügen
  const nach = [...$("#linien").children].find(c => c.id.slice(2).localeCompare(l.id, "de", { numeric: true }) > 0);
  $("#linien").insertBefore(k, nach || null);
  karteAktualisieren(l);
}

function karteAktualisieren(l) {
  const k = l.karte, s = l.state || {};
  const sig = JSON.stringify([l.stationen, l.aoi]);
  if (sig !== l.bandSig) { k.querySelector('[data-k="band"]').innerHTML = bandSvg(l); l.bandSig = sig; }
  const art = k.querySelector('[data-k="art"]');
  art.className = "badge" + (l.sim ? "" : " lego");
  art.textContent = l.sim ? "simuliert" : "echte Linie · nur Anzeige";
  art.title = l.sim ? "" : "Keine sim/state-Nachricht: diese Linie lässt sich nicht über sim/set steuern";
  k.querySelector('[data-k="takt"]').textContent = s.takt ? `Takt ${fmt(+s.takt, 0)} s` : "";
  k.querySelector('[data-k="takt"]').style.display = s.takt ? "" : "none";
  k.querySelectorAll("button[data-a]:not([data-a=quittieren]), .seg button").forEach(b => b.disabled = !l.sim);
  k.querySelector('[data-a="pause"]').textContent = s.pause ? "▶ Einlauf starten" : "❚❚ Einlauf stoppen";
  k.querySelectorAll(".seg button").forEach(b => b.classList.toggle("an", b.dataset.m === s.aoi_modus));
}

function aktion(l, ziel) {
  if (!ziel || ziel.disabled) return;
  const a = ziel.dataset.a, m = ziel.dataset.m, s = l.state || {};
  if (m) senden(l, { aoi_modus: m });
  else if (a === "kalibrieren") senden(l, { kalibrieren: true });
  else if (a === "pause") senden(l, { pause: !s.pause });
  else if (a === "notaus") senden(l, { not_aus: true });
  else if (a === "quittieren") senden(l, { not_aus: false });
}

$("#notausWerk").addEventListener("click", () => {
  const linien = [...(werke.get(aktuellesWerk)?.values() || [])].filter(l => l.sim);
  const an = !linien.some(l => l.state?.not_aus);
  linien.forEach(l => senden(l, { not_aus: an }));
});

// ===========================================================================
// Meldungen und MQTT-Protokoll
// ===========================================================================
function meldung(art, html, l = null) {
  if (l && l.werk !== aktuellesWerk) return;
  const m = el("div", { className: "alarm " + art }, `<span class="zeit">${uhrzeit()}</span> ${html}`);
  $("#alarme").prepend(m);
  while ($("#alarme").children.length > 40) $("#alarme").lastChild.remove();
  return m;
}

let logPuffer = [];
function mqttLog(richtung, topic, text, retained = false) {
  logPuffer.push([richtung, topic, text, retained]);
}
setInterval(() => {                                    // gebündelt ins DOM, max. 20/Takt
  if (!logPuffer.length) return;
  const neu = logPuffer.slice(-20); logPuffer = [];
  for (const [r, topic, text, retained] of neu) {
    const pfeil = r === "s" ? `<span class="s">→</span>` : `<span class="r">←</span>`;
    $("#mqtt").prepend(el("div", { className: "msg", title: text },
      `${pfeil} <span class="tp">${esc(topic)}</span> ${esc(text.length > 160 ? text.slice(0, 160) + "…" : text)}${retained ? ' <span class="ret">retained</span>' : ""}`));
  }
  while ($("#mqtt").children.length > 80) $("#mqtt").lastChild.remove();
}, 250);

// ===========================================================================
// Darstellung (20x pro Sekunde)
// ===========================================================================
function zeichnen() {
  const t = jetzt(), stunde = Date.now() - 3600e3;
  let gef = 0, nio = 0, dlzS = 0, dlzN = 0, online = 0, geraete = 0;
  for (const l of werke.get(aktuellesWerk)?.values() || []) {
    const k = l.karte; if (!k) continue;
    const q = s => k.querySelector(`[data-k="${s}"]`);
    const st = strecke(l), T = Math.max(1, st.at(-1).t);
    const x = tt => X0 + (X1 - X0) * tt / T;
    const s = l.state || {};
    const steht = s.not_aus || !!s.kalibrierung_bis;
    const tRef = steht && l.haltSeit !== null ? l.haltSeit : t;

    // Platinen: von der zuletzt gelesenen Station Richtung nächste Station fahren
    const svg = [];
    for (const [uuid, p] of l.platinen) {
      if (t - p.zuletzt > 120 || (p.fertig && t - p.fertig > 1.5)) { l.platinen.delete(uuid); continue; }
      const von = st[p.st], nach = st[p.st + 1];
      let pos = von.t + Math.max(0, tRef - p.tSt);
      pos = nach ? Math.min(pos, nach.t - 0.15) : Math.min(pos, T + 1);
      const farbe = p.io === null ? "#c9d4df" : p.io ? "#3fb950" : "#f85149";
      svg.push(`<g transform="translate(${x(pos) - 9},41)"><title>${esc(uuid)}</title><rect width="18" height="16" rx="2" fill="${farbe}"/>
        <rect x="3" y="4" width="3" height="7" fill="#58a6ff" opacity=".8"/><rect x="8" y="6" width="3" height="7" fill="#e3a81b" opacity=".8"/>
        <rect x="12" y="4" width="3" height="7" fill="#3fb950" opacity=".8"/></g>`);
    }
    const g = k.querySelector(".platinen"); if (g) g.innerHTML = svg.join("");

    // Geräte: online/offline und Lese-Blitz
    k.querySelectorAll("[data-st]").forEach(gr => {
      const id = gr.dataset.st, an = l.geraete[id] !== false, blitz = t - (l.blitz[id] || 0) < 0.3;
      const f = gr.querySelector(".geraet");
      if (id === "aoi") {
        f.setAttribute("stroke", an ? "#3a4859" : "#4a5666");
        gr.querySelector(".kegel").setAttribute("fill", an ? "rgba(88,166,255,.25)" : "none");
      } else {
        f.setAttribute("stroke", !an ? "#4a5666" : blitz ? "#ffffff" : "#3fb950");
        f.setAttribute("fill", blitz && an ? "#3fb950" : "#0b0f14");
      }
      if (l.geraete[id] !== undefined) { geraete++; if (an) online++; }
    });
    k.querySelector(".rollen").style.opacity = steht ? .3 : 1;

    // Kennzahlen
    const dlz = l.dlz.length ? l.dlz.reduce((a, b) => a + b) / l.dlz.length : 0;
    q("wip").textContent = l.wip;
    q("dlz").innerHTML = dlz ? `${fmt(l.dlz.at(-1))} <small>s</small>` : "–";
    const mx = Math.max(...l.dlz, 1), mn = Math.min(...l.dlz, mx - 1);
    q("spark").innerHTML = l.dlz.length > 1 ? `<polyline fill="none" stroke="#58a6ff" stroke-width="1.5"
      points="${l.dlz.map((v, i) => `${i * 100 / 29},${15 - (v - mn) / (mx - mn || 1) * 14}`).join(" ")}"/>` : "";
    const nq = l.nio.length ? l.nio.reduce((a, b) => a + b) / l.nio.length : null;
    q("nio").innerHTML = nq === null ? "–" : `${Math.round(nq * 100)} <small>%</small>`;
    q("nio").style.color = nq > .1 ? "var(--err)" : nq > .03 ? "var(--warn)" : "";
    const aw = [...l.abw.values()], abw = aw.length ? aw.reduce((a, b) => a + b) / aw.length : null;
    q("abw").innerHTML = abw === null ? "–" : `${fmt(abw, 2)} <small>mm</small>`;
    const bar = q("abwbar");
    bar.style.width = Math.min(100, (abw || 0) / (2 * TOLERANZ) * 100) + "%";
    bar.style.background = abw > TOLERANZ ? "var(--err)" : abw > .8 * TOLERANZ ? "var(--warn)" : "var(--ok)";

    // Warnung, bevor die Toleranz erreicht ist
    if (abw > .8 * TOLERANZ && !l.gewarnt) {
      l.gewarnt = true;
      const m = meldung("warn", `${name(l)}: AOI-Abweichung ${fmt(abw)} mm – Toleranz ${fmt(TOLERANZ)} mm fast erreicht`
        + (l.sim ? `<br><button class="knopf" style="margin-top:4px">Jetzt kalibrieren</button>` : ""), l);
      m?.querySelector("button")?.addEventListener("click", () => senden(l, { kalibrieren: true }));
    }
    if (abw !== null && abw < .6 * TOLERANZ) l.gewarnt = false;

    // Zustand
    const kalRest = s.kalibrierung_bis ? Math.max(0, Math.ceil(s.kalibrierung_bis - Date.now() / 1000)) : 0;
    const veraltet = t - l.zuletzt > 20;
    const [cls, txt] = veraltet ? ["err", "● keine Daten"] : s.not_aus ? ["err", "■ Not-Aus"]
      : s.kalibrierung_bis ? ["warn", "⟲ Kalibrierung"] : s.pause ? ["warn", "❚❚ Einlauf gestoppt"]
      : abw > TOLERANZ ? ["err", "● läuft · AOI außer Toleranz"]
      : abw > .8 * TOLERANZ ? ["warn", "● läuft · Kalibrierung bald nötig"] : ["ok", "● läuft"];
    const z = k.querySelector(".zustand"); z.className = "zustand " + cls; z.textContent = txt;
    k.classList.toggle("stoerung", !!s.not_aus);
    k.querySelector('[data-o="notaus"]').classList.toggle("zeigen", !!s.not_aus);
    k.querySelector('[data-o="kal"]').classList.toggle("zeigen", !!s.kalibrierung_bis && !s.not_aus);
    q("kalrest").textContent = kalRest ? `— noch ${kalRest} s` : "";
    k.querySelector('[data-a="kalibrieren"]').classList.toggle("empfohlen", l.sim && abw > .8 * TOLERANZ && !s.kalibrierung_bis);

    // Werkzahlen
    l.fertig = l.fertig.filter(z => z > stunde); l.nioZeiten = l.nioZeiten.filter(z => z > stunde);
    gef += l.fertig.length; nio += l.nioZeiten.length;
    if (dlz) { dlzS += dlz; dlzN++; }
  }
  $("#wGefertigt").textContent = gef;
  $("#wNio").textContent = `${nio} (${gef ? Math.round(nio / gef * 100) : 0} %)`;
  $("#wDlz").textContent = dlzN ? `${fmt(dlzS / dlzN)} s` : "–";
  $("#wGeraete").textContent = geraete ? `${online} / ${geraete}` : "–";
  $("#uhr").textContent = uhrzeit();
  const alleSteht = [...(werke.get(aktuellesWerk)?.values() || [])].filter(l => l.sim);
  const werkNotaus = alleSteht.length && alleSteht.every(l => l.state?.not_aus);
  $("#notausWerk").classList.toggle("aktiv", !!werkNotaus);
  $("#notausWerk").textContent = werkNotaus ? "WERK FREIGEBEN" : "NOT-AUS WERK";
}

setInterval(zeichnen, 50);              // fester Takt: läuft auch im Hintergrund
setInterval(werkeZeichnen, 5000);
werkWaehlen(aktuellesWerk);
