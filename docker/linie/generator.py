#!/usr/bin/env python3
"""Demo-Generator: simulierte Linien der Ruhrplatine AG, Station für Station.

Jede RFID-Station verhält sich wie ein eigenes M5Stack-Core2-Modul:
eigene Geräte-ID, eigene MQTT-Verbindung, Statusmeldung mit Last Will.

    Topic     <firma>/<werk>/<linie>/rfid/<station>
    Payload   {"time": 1796663112, "uuid": "04A3F2B1", "station_id": "r2"}
    Status    <firma>/<werk>/<linie>/status/<station>   (retained)
              {"device": "m5core2-…", "station_id": "r2", "online": true}

Dazu pro Linie eine AOI-Kamera (Raspberry Pi, eigene MQTT-Verbindung), die
nach Station r3 die Palette mit den drei Steinen fotografiert. Drei Modi
(aoi_modus, auch live umschaltbar):

  zentral  das ganze Bild geht über MQTT (PNG, ca. 6 MB), ausgewertet wird zentral
    Topic     <firma>/<werk>/<linie>/aoi/bild
    Payload   {"time": ..., "uuid": "04A3F2B1", "station_id": "aoi",
               "format": "png", "bild": "<base64>"}
  edge     der Pi wertet selbst aus, über MQTT geht nur das Ergebnis
    Topic     <firma>/<werk>/<linie>/aoi/ergebnis
    Payload   {"time": ..., "uuid": ..., "station_id": "aoi", "io": false,
               "gruende": ["gelb fehlt"], "steine": {"gruen": {"dx_mm": ...}, ...}}
  hybrid   wie edge; bei NIO und als Stichprobe (aoi_stichprobe) landet das Bild
           zusätzlich in der Bildablage (S3), das Ergebnis enthält den
           Verweis: "bild": "s3://aoi/bochum/linie2/1796663112_04A3F2B1.png"
           (Claim-Check-Muster)

Pro Linie meldet der Generator alle 10 s die Datenmenge der Kamera:
    <...>/kpi/aoi_datenrate  (Byte/s über MQTT)
    <...>/kpi/aoi_ablagerate (Byte/s in die Bildablage)

    Wahrheit  <firma>/<werk>/<linie>/sim/aoi   (nur Simulation: tatsächliche
              Abweichung je Stein in mm/Grad -- zum Prüfen einer Auswertung)

Die Steine streuen zufällig (aoi_jitter, aoi_rot) und wandern mit jeder
Platine seit der letzten Kalibrierung systematisch weg (aoi_drift).

Welche Werke, Linien und Stationen es gibt, steht in einer YAML-Datei
(siehe generator/fabrik.yaml).

Steuerung zur Laufzeit über MQTT -- JSON an <firma>/<werk>/<linie>/sim/set:

    {"takt": 6}                          Parameter ändern (takt, jitter, dup,
    {"drift": 0.002}                     miss, late, late_delay, stau,
                                         stau_dauer, drift, aoi_jitter, aoi_rot,
                                         aoi_drift, aoi_fehlt, aoi_stichprobe,
                                         aoi_aufloesung)
    {"aoi_modus": "edge"}                zentral | edge | hybrid
    {"kalibrieren": true}                Drift-Zähler zurücksetzen (Takt und
                                         Bestückung); die Linie steht dafür
                                         kalibrier_dauer Sekunden still
    {"not_aus": true} / {"not_aus": false}
                                         Band steht sofort (alle Platinen bleiben,
                                         wo sie sind) / Freigabe nach Quittieren
    {"stau_jetzt": {"station": "r3", "dauer": 30}}
                                         Station r3 hält alle Platinen 30 s fest
    {"offline": {"station": "r2", "dauer": 20, "puffern": true}}
                                         Modul r2 verliert 20 s das WLAN; mit
                                         puffern kommen die Lesungen danach
                                         gesammelt (verspätet) an, sonst fehlen sie
    {"pause": true} / {"pause": false}   keine neuen Platinen / weiter
    {"start": true}                      Linie neu anlegen (Parameter aus "standard")
    {"stop": true}                       Linie entfernen (Module gehen offline)

Der aktuelle Zustand jeder Linie steht retained unter <...>/sim/state.

    mosquitto_pub -t ruhrplatine/bochum/linie2/sim/set -m '{"drift": 0.003}'
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import itertools
import json
import os
import random
import sys
import threading
import time

PARAMETER = {"takt", "jitter", "dup", "miss", "late", "late_delay",
             "stau", "stau_dauer", "drift",
             "aoi_jitter", "aoi_rot", "aoi_drift", "aoi_fehlt",
             "aoi_stichprobe", "aoi_aufloesung", "kalibrier_dauer"}
TEXT_PARAMETER = {"aoi_modus": ("zentral", "edge", "hybrid"), "aoi_format": ("png", "jpeg")}

STANDARD = {
    "takt": 8.0,            # s zwischen zwei Platinen am Einlauf
    "jitter": 0.2,          # Streuung je Abschnitt in s
    "stationen": {"r1": 0, "r2": 3, "r3": 6, "r4": 8},   # Fahrzeit ab Einlauf in s
    "dup": 0.03,            # Anteil Doppellesungen
    "miss": 0.01,           # Anteil fehlender Lesungen
    "late": 0.01,           # Anteil verspätet zugestellter Nachrichten
    "late_delay": 10.0,     # mittlere Verspätung in s
    "stau": 0.0,            # Anteil Platinen, die an einer Station hängen bleiben
    "stau_dauer": 15.0,     # mittlere Staudauer in s
    "drift": 0.0,           # Verlangsamung pro Platine (0.001 = +0,1 % je Platine)
    # AOI-Kamera
    "aoi": {"nach": "r3", "versatz": 1.0},   # Bild 1 s nach Station r3; false = keine
    "aoi_jitter": 0.3,      # zufällige Streuung der Steinposition in mm
    "aoi_rot": 1.5,         # zufällige Verdrehung in Grad
    "aoi_drift": 0.0,       # systematische Wanderung in mm pro Platine seit Kalibrierung
    "aoi_fehlt": 0.01,      # Wahrscheinlichkeit, dass ein Stein fehlt (je Stein)
    "aoi_modus": "zentral", # zentral | edge | hybrid
    "aoi_format": "png",    # Bildformat beim Verschicken / Ablegen
    "aoi_aufloesung": 2.5,  # Faktor zur Grundauflösung 790x685 (2,5 -> ca. 6 MB als PNG)
    "aoi_stichprobe": 0.01, # hybrid: Anteil IO-Bilder, die trotzdem abgelegt werden
    "kalibrier_dauer": 10.0,  # s Stillstand der Linie beim Kalibrieren
}

_mqtt = None


def mqtt():
    global _mqtt
    if _mqtt is None:
        try:
            import paho.mqtt.client as m
        except ImportError:
            sys.exit("paho-mqtt fehlt: pip install -r linie/requirements.txt")
        _mqtt = m
    return _mqtt


def geraete_id(schluessel: str, typ: str = "m5core2") -> str:
    """Stabile, MAC-artige ID pro Station -- wie ein echtes Modul nach Neustart."""
    h = hashlib.sha1(schluessel.encode()).hexdigest()[:12].upper()
    return f"{typ}-{h}"


# ---------------------------------------------------------------------------
# Ablaufsteuerung: ein Zeitplan für alles (Wanduhr)
# ---------------------------------------------------------------------------

class Zeitplan:
    def __init__(self):
        self.heap: list = []
        self.nr = itertools.count()
        self.lock = threading.RLock()

    def am(self, t: float, aktion):
        with self.lock:
            heapq.heappush(self.heap, (t, next(self.nr), aktion))

    def laufen(self):
        while True:
            with self.lock:
                faellig = self.heap and self.heap[0][0] <= time.time()
                if faellig:
                    _, _, aktion = heapq.heappop(self.heap)
                    aktion()
                    continue
                warten = self.heap[0][0] - time.time() if self.heap else 0.2
            time.sleep(min(0.2, max(0.0, warten)))


# ---------------------------------------------------------------------------
# Station = ein M5Stack-Modul mit RFID-Unit
# ---------------------------------------------------------------------------

class Station:
    def __init__(self, gen: "Generator", linie: "Linie", name: str,
                 typ: str = "m5core2", topic: str | None = None):
        self.gen = gen
        self.name = name
        self.id = geraete_id(f"{linie.prefix}/{name}", typ)
        self.topic = topic or f"{linie.prefix}/rfid/{name}"
        self.status_topic = f"{linie.prefix}/status/{name}"
        self.online = False
        self.puffer: list[dict] | None = None    # None = nicht offline
        self.puffern = True
        self.blockiert_bis = 0.0                 # Stau an dieser Station
        self.freigabe = 0.0                      # Warteschlange nach dem Stau
        self.bytes = 0                           # gesendete Nutzdaten (für Datenrate)

        m = mqtt()
        self.client = m.Client(m.CallbackAPIVersion.VERSION2, client_id=self.id)
        if gen.args.user:
            self.client.username_pw_set(gen.args.user, gen.args.password)
        self.client.will_set(self.status_topic, self._status(False), qos=1, retain=True)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self._verbinden()

    def _status(self, online: bool) -> str:
        return json.dumps({"device": self.id, "station_id": self.name, "online": online})

    def _verbinden(self):
        self.client.connect_async(self.gen.args.broker, self.gen.args.port)
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"{self.id}: Verbindung fehlgeschlagen: {reason_code}", file=sys.stderr)
            return
        self.online = True
        client.publish(self.status_topic, self._status(True), qos=1, retain=True)
        self.gen.log(f"{self.id} online ({self.topic})")

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.online = False

    def lesung(self, payload: dict, topic: str | None = None):
        topic = topic or self.topic
        if self.puffer is not None:              # WLAN weg
            if self.puffern:
                self.puffer.append((topic, payload))
            return
        daten = json.dumps(payload)
        self.client.publish(topic, daten, qos=1)
        self.bytes += len(daten)
        self.gen.zaehler += 1
        if self.gen.args.verbose:
            print(topic, daten[:200], flush=True)

    def offline(self, dauer: float, puffern: bool):
        if self.puffer is not None:
            return
        self.puffern = puffern
        self.puffer = []
        # Ein echtes Modul verschwindet einfach; der Broker merkt das erst nach
        # dem Keepalive. Für die Demo melden wir den Status sofort.
        self.client.publish(self.status_topic, self._status(False), qos=1, retain=True)
        self.client.disconnect()
        self.client.loop_stop()
        self.gen.log(f"{self.id} offline für {dauer:.0f} s (puffern={puffern})")
        self.gen.plan.am(time.time() + dauer, self.wieder_online)

    def wieder_online(self):
        puffer, self.puffer = self.puffer or [], None
        self._verbinden()
        for topic, p in puffer:                  # gesammelt nachliefern
            self.client.publish(topic, json.dumps(p), qos=1)
        self.gen.log(f"{self.id} wieder da, {len(puffer)} Lesungen nachgeliefert")

    def beenden(self):
        self.client.publish(self.status_topic, self._status(False), qos=1, retain=True)
        self.client.disconnect()
        self.client.loop_stop()


# ---------------------------------------------------------------------------
# Linie: erzeugt Platinen und lässt sie über die Stationen laufen
# ---------------------------------------------------------------------------

class Linie:
    def __init__(self, gen: "Generator", werk: str, name: str, p: dict):
        self.gen = gen
        self.werk, self.name = werk, name
        self.prefix = f"{gen.firma}/{werk}/{name}"
        self.p = {k: v for k, v in p.items() if k in PARAMETER or k in TEXT_PARAMETER}
        self.ablage_bytes = 0
        self.strecke = sorted(((str(s), float(t)) for s, t in p["stationen"].items()),
                              key=lambda x: x[1])
        self.stationen = {s: Station(gen, self, s) for s, _ in self.strecke}
        self.aoi = p.get("aoi") or None
        self.kamera = None
        if self.aoi and gen.aoi_kamera():
            self.kamera = Station(gen, self, "aoi", typ="raspi-aoi",
                                  topic=f"{self.prefix}/aoi/bild")
        self.platinen_seit_kalibrierung = 0
        self.platinen = 0
        self.pause = False
        self.aktiv = True
        # Stillstand (Not-Aus, Kalibrierung): alle Ereignisse der Linie warten
        self.halt_gruende: set[str] = set()
        self.halt_seit = None
        self.verschiebung = 0.0                  # Summe aller Stillstände in s
        self.wartend: list = []
        self.kal_bis = None
        self.rng = random.Random(f"{gen.args.seed}/{self.prefix}")
        self.neue_richtungen()
        if self.kamera:
            gen.plan.am(time.time() + 10, self.datenrate)
        # versetzt starten, damit nicht alle Linien im Gleichtakt laufen
        self.am(time.time() + 2 + self.rng.uniform(0, self.p["takt"]), lambda tt: self.einlauf())
        self.zustand_melden()

    # --- Zeitplan der Linie: hält bei Stillstand an ------------------------

    def am(self, t: float, aktion):
        """aktion(t_tatsaechlich) zum Zeitpunkt t -- verschoben um jeden Stillstand."""
        v = self.verschiebung
        self.gen.plan.am(t, lambda: self._ausfuehren(t, aktion, v))

    def _ausfuehren(self, t: float, aktion, v: float):
        if not self.aktiv:
            return
        if self.halt_gruende:                    # Linie steht: Ereignis zurückstellen
            self.wartend.append((t, aktion, v))
            return
        if v != self.verschiebung:               # seit der Planung gab es Stillstand
            tn, vn = t + (self.verschiebung - v), self.verschiebung
            self.gen.plan.am(tn, lambda: self._ausfuehren(tn, aktion, vn))
            return
        aktion(t)

    def anhalten(self, grund: str):
        if not self.halt_gruende:
            self.halt_seit = time.time()
        self.halt_gruende.add(grund)

    def freigeben(self, grund: str):
        self.halt_gruende.discard(grund)
        if self.halt_gruende or self.halt_seit is None:
            return
        self.verschiebung += time.time() - self.halt_seit
        self.halt_seit = None
        wartend, self.wartend = self.wartend, []
        for t, aktion, v in wartend:
            tn, vn = t + (self.verschiebung - v), self.verschiebung
            self.gen.plan.am(tn, lambda tn=tn, a=aktion, vn=vn: self._ausfuehren(tn, a, vn))

    # --- Ablauf ------------------------------------------------------------

    def einlauf(self):
        if not self.aktiv:
            return
        p, rng = self.p, self.rng
        if not self.pause:
            tag = f"{rng.getrandbits(32):08X}"
            tempo = 1.0 + p["drift"] * self.platinen_seit_kalibrierung
            self.platinen += 1
            self.platinen_seit_kalibrierung += 1
            stau_bei = rng.randrange(1, len(self.strecke)) \
                if len(self.strecke) > 1 and rng.random() < p["stau"] else None
            self.ankunft(tag, 0, time.time(), tempo, stau_bei)
        abstand = max(0.5, rng.gauss(p["takt"], p["takt"] * 0.05))
        self.am(time.time() + abstand, lambda tt: self.einlauf())

    def ankunft(self, tag: str, i: int, t: float, tempo: float, stau_bei,
                gewartet: bool = False):
        """Platine `tag` erreicht Station i zum Zeitpunkt t (Wanduhr)."""
        if not self.aktiv:
            return
        name, _ = self.strecke[i]
        station = self.stationen[name]
        if not gewartet and station.blockiert_bis > t:     # Stau per Steuerbefehl
            # Platinen stauen sich und laufen nach der Freigabe nacheinander weiter
            station.freigabe = max(station.freigabe, station.blockiert_bis) \
                + self.rng.uniform(0.5, 1.0)
            tf = station.freigabe
            self.am(tf, lambda tt: self.ankunft(tag, i, tt, tempo, stau_bei, True))
            return
        if i == stau_bei:
            stau_bei = None
            t += self.p["stau_dauer"] * self.rng.uniform(0.5, 1.5)
            self.am(t, lambda tt: self.ankunft(tag, i, tt, tempo, stau_bei))
            return

        self.lesen(station, tag, t)
        if self.kamera and name == self.aoi.get("nach"):
            t_k = t + float(self.aoi.get("versatz", 1.0))
            n = self.platinen_seit_kalibrierung
            self.am(t_k, lambda tt: self.pruefen(tag, tt, n))

        if i + 1 < len(self.strecke):
            abschnitt = (self.strecke[i + 1][1] - self.strecke[i][1]) * tempo
            t_next = t + max(0.1, abschnitt + self.rng.gauss(0, self.p["jitter"]))
            self.am(t_next, lambda tt: self.ankunft(tag, i + 1, tt, tempo, stau_bei))

    def lesen(self, station: Station, tag: str, t: float):
        p, rng = self.p, self.rng
        if rng.random() < p["miss"]:
            return
        lesungen = 1 + (rng.randint(1, 3) if rng.random() < p["dup"] else 0)
        t_lesung = t
        for _ in range(lesungen):
            # Format der M5Stack-Module: Unix-Zeit in ganzen Sekunden (NTP)
            payload = {"time": int(t_lesung), "uuid": tag, "station_id": station.name}
            zustellung = t_lesung + rng.uniform(0.005, 0.05)
            if rng.random() < p["late"]:
                zustellung += p["late_delay"] * rng.uniform(0.5, 1.5)
            self.am(zustellung, lambda tt, pl=payload: station.lesung(pl))
            t_lesung += rng.uniform(0.1, 0.4)

    # --- AOI-Kamera ----------------------------------------------------------

    def neue_richtungen(self):
        """Jeder Stein wandert in eine eigene Richtung -- neu nach jeder Kalibrierung."""
        import math
        self.richtung = {}
        for farbe in ("gruen", "gelb", "blau"):
            w = self.rng.uniform(0, 2 * math.pi)
            self.richtung[farbe] = (math.cos(w), math.sin(w), self.rng.choice((-1, 1)))

    def pruefen(self, tag: str, t: float, n: int):
        if not self.aktiv or self.kamera is None:
            return
        import base64
        p, rng = self.p, self.rng
        lage = {}
        for farbe, (rx, ry, rw) in self.richtung.items():
            if rng.random() < p["aoi_fehlt"]:
                lage[farbe] = None
                continue
            bias = p["aoi_drift"] * n
            lage[farbe] = (round(bias * rx + rng.gauss(0, p["aoi_jitter"]), 2),
                           round(bias * ry + rng.gauss(0, p["aoi_jitter"]), 2),
                           round(bias * rw * 3 + rng.gauss(0, p["aoi_rot"]), 1))
        kamera = self.gen.aoi_kamera()
        bild = kamera.rendern(lage)
        basis = {"time": int(t), "uuid": tag, "station_id": "aoi"}
        fmt = p["aoi_format"]

        if p["aoi_modus"] == "zentral":          # alles zur Zentrale
            daten = kamera.kodieren(bild, fmt, p["aoi_aufloesung"])
            self.kamera.lesung({**basis, "format": fmt,
                                "bild": base64.b64encode(daten).decode()})
        else:                                    # Edge: auf dem Pi auswerten
            r = self.gen.aoi_auswertung().bewerten(bild)
            msg = {**basis, "io": r["io"], "gruende": r["gruende"], "steine": r["steine"]}
            if p["aoi_modus"] == "hybrid" and \
                    (not r["io"] or rng.random() < p["aoi_stichprobe"]):
                daten = kamera.kodieren(bild, fmt, p["aoi_aufloesung"])
                schluessel = f"{self.werk}/{self.name}/{int(t)}_{tag}.{fmt}"
                try:
                    msg["bild"] = self.gen.ablage.speichern(schluessel, daten, f"image/{fmt}")
                    self.ablage_bytes += len(daten)
                except Exception as err:          # Ablage weg: Ergebnis trotzdem senden
                    self.gen.log(f"Bildablage: {err}")
            self.kamera.lesung(msg, topic=f"{self.prefix}/aoi/ergebnis")

        wahr = {f: (None if v is None else {"dx_mm": v[0], "dy_mm": v[1], "winkel": v[2]})
                for f, v in lage.items()}
        self.gen.steuerung.publish(f"{self.prefix}/sim/aoi", json.dumps(
            {"time": int(t), "uuid": tag, "platinen_seit_kalibrierung": n, "lage": wahr}), qos=0)

    def datenrate(self):
        if not self.aktiv or not self.kamera:
            return
        for name, wert in (("aoi_datenrate", self.kamera.bytes),
                           ("aoi_ablagerate", self.ablage_bytes)):
            self.gen.steuerung.publish(f"{self.prefix}/kpi/{name}", json.dumps(
                {"value": round(wert / 10.0), "modus": self.p["aoi_modus"]}))
        self.kamera.bytes = self.ablage_bytes = 0
        self.gen.plan.am(time.time() + 10, self.datenrate)

    # --- Steuerung ----------------------------------------------------------

    def befehl(self, cmd: dict):
        for k, v in cmd.items():
            if k in PARAMETER:
                self.p[k] = float(v)
            elif k in TEXT_PARAMETER:
                if v in TEXT_PARAMETER[k]:
                    self.p[k] = v
                else:
                    self.gen.log(f"{self.prefix}: {k} muss {TEXT_PARAMETER[k]} sein")
            elif k == "kalibrieren" and v:
                self.platinen_seit_kalibrierung = 0
                self.neue_richtungen()
                dauer = self.p["kalibrier_dauer"]
                if dauer > 0 and "kalibrierung" not in self.halt_gruende:
                    self.anhalten("kalibrierung")
                    self.kal_bis = time.time() + dauer
                    self.gen.plan.am(self.kal_bis, self._kalibrierung_fertig)
            elif k == "not_aus":
                if v:
                    self.anhalten("not_aus")
                    self.gen.log(f"{self.prefix}: NOT-AUS")
                else:
                    self.freigeben("not_aus")
            elif k == "pause":
                self.pause = bool(v)
            elif k == "stau_jetzt":
                st = self.stationen.get(str(v.get("station")))
                if st:
                    st.blockiert_bis = time.time() + float(v.get("dauer", 30))
            elif k == "offline":
                st = self.stationen.get(str(v.get("station")))
                if st:
                    st.offline(float(v.get("dauer", 20)), bool(v.get("puffern", True)))
            elif k in ("start", "stop"):
                pass                              # erledigt der Generator
            else:
                self.gen.log(f"{self.prefix}: unbekannter Befehl {k!r}")
        self.gen.log(f"{self.prefix}: {json.dumps(cmd)}")
        self.zustand_melden()

    def _kalibrierung_fertig(self):
        self.kal_bis = None
        self.freigeben("kalibrierung")
        self.gen.log(f"{self.prefix}: Kalibrierung abgeschlossen")
        self.zustand_melden()

    def zustand(self) -> dict:
        return {**self.p, "stationen": dict(self.strecke), "pause": self.pause,
                "not_aus": "not_aus" in self.halt_gruende,
                "kalibrierung_bis": self.kal_bis,
                "platinen": self.platinen,
                "platinen_seit_kalibrierung": self.platinen_seit_kalibrierung,
                "aoi": self.aoi if self.kamera else False,
                "geraete": {s: st.id for s, st in
                            [*self.stationen.items(), ("aoi", self.kamera)] if st}}

    def zustand_melden(self):
        self.gen.steuerung.publish(f"{self.prefix}/sim/state",
                                   json.dumps(self.zustand()), qos=1, retain=True)

    def beenden(self):
        self.aktiv = False
        for st in [*self.stationen.values(), self.kamera]:
            if st:
                st.beenden()
        self.gen.steuerung.publish(f"{self.prefix}/sim/state", b"", retain=True)


# ---------------------------------------------------------------------------
# Generator: liest die Fabrik-Konfiguration, verwaltet Linien und Steuerung
# ---------------------------------------------------------------------------

def lade_fabrik(pfad: str) -> dict:
    try:
        import yaml
    except ImportError:
        sys.exit("PyYAML fehlt: pip install -r linie/requirements.txt")
    with open(pfad, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def linien_aus(fabrik: dict):
    """-> [(werk, linie, parameter)] mit Vererbung standard -> werk -> linie."""
    standard = {**STANDARD, **(fabrik.get("standard") or {})}
    for werk, wd in (fabrik.get("werke") or {}).items():
        wd = wd or {}
        werk_p = {**standard, **{k: v for k, v in wd.items() if k != "linien"}}
        linien = wd.get("linien", 1)
        if isinstance(linien, int):
            linien = {f"linie{i}": {} for i in range(1, linien + 1)}
        elif isinstance(linien, list):
            linien = {str(n): {} for n in linien}
        for name, ld in linien.items():
            yield str(werk), str(name), {**werk_p, **(ld or {})}


class Generator:
    def __init__(self, args, fabrik: dict):
        self.args = args
        self.firma = fabrik.get("firma", "ruhrplatine")
        self.standard = {**STANDARD, **(fabrik.get("standard") or {})}
        self.plan = Zeitplan()
        self.linien: dict[str, Linie] = {}
        self.zaehler = 0
        self._kamera = None
        self._auswertung = None
        from bildablage import ablage_aus
        self.ablage = ablage_aus(args)

        m = mqtt()
        self.steuerung = m.Client(m.CallbackAPIVersion.VERSION2, client_id="akis-generator")
        if args.user:
            self.steuerung.username_pw_set(args.user, args.password)
        self.steuerung.on_connect = self._on_connect
        self.steuerung.on_message = self._on_message
        self.steuerung.connect_async(args.broker, args.port)
        self.steuerung.loop_start()

        with self.plan.lock:
            for werk, name, p in linien_aus(fabrik):
                self.neue_linie(werk, name, p)

    def aoi_kamera(self):
        """Gemeinsamer Bildgenerator (lazy); None, wenn Pillow fehlt."""
        if self._kamera is None:
            try:
                from aoi_bild import AOIKamera
                self._kamera = AOIKamera(random.Random(self.args.seed))
            except ImportError as err:
                self.log(f"keine AOI-Bilder ({err}) -- pip install Pillow")
                self._kamera = False
        return self._kamera

    def aoi_auswertung(self):
        """Edge-Auswertung -- derselbe Code wie im zentralen Dienst aoi_auswertung.py."""
        if self._auswertung is None:
            from aoi_auswertung import Auswertung
            self._auswertung = Auswertung(self.args.toleranz, self.args.toleranz_winkel)
        return self._auswertung

    def log(self, text: str):
        if not self.args.quiet:
            print(text, file=sys.stderr, flush=True)

    def neue_linie(self, werk: str, name: str, p: dict):
        key = f"{werk}/{name}"
        if key in self.linien:
            return
        linie = self.linien[key] = Linie(self, werk, name, p)
        self.log(f"Linie {linie.prefix}: {len(linie.stationen)} Stationen, "
                 f"Takt {linie.p['takt']} s")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"Steuerung: Verbindung fehlgeschlagen: {reason_code}", file=sys.stderr)
            return
        client.subscribe(f"{self.firma}/+/+/sim/set", qos=1)
        self.log(f"Steuerung: {self.firma}/<werk>/<linie>/sim/set")
        with self.plan.lock:
            for l in self.linien.values():
                l.zustand_melden()

    def _on_message(self, client, userdata, msg):
        try:
            cmd = json.loads(msg.payload)
            assert isinstance(cmd, dict)
        except (ValueError, AssertionError):
            self.log(f"Steuerung: kein JSON-Objekt auf {msg.topic}")
            return
        _, werk, name, _, _ = msg.topic.split("/")
        key = f"{werk}/{name}"
        with self.plan.lock:
            if cmd.get("stop"):
                linie = self.linien.pop(key, None)
                if linie:
                    linie.beenden()
                    self.log(f"Linie {key} entfernt")
                return
            if cmd.get("start") and key not in self.linien:
                self.neue_linie(werk, name, {**self.standard,
                                             **{k: v for k, v in cmd.items() if k in PARAMETER}})
                return
            linie = self.linien.get(key)
            if linie is None:
                self.log(f"Steuerung: Linie {key} gibt es nicht (anlegen mit {{\"start\": true}})")
                return
            linie.befehl(cmd)

    def statistik(self):
        self.log(f"{len(self.linien)} Linien, {self.zaehler} Lesungen gesendet")
        self.plan.am(time.time() + 60, self.statistik)

    def laufen(self):
        self.plan.am(time.time() + 60, self.statistik)
        try:
            self.plan.laufen()
        except KeyboardInterrupt:
            pass
        finally:
            with self.plan.lock:
                for l in self.linien.values():
                    l.beenden()
            self.steuerung.disconnect()
            self.steuerung.loop_stop()


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(__doc__.splitlines()[2:]))
    p.add_argument("--config", default=os.environ.get("FABRIK", "fabrik.yaml"),
                   help="YAML-Datei mit Werken, Linien und Stationen")
    p.add_argument("--broker", default=os.environ.get("BROKER", "localhost"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "1883")))
    p.add_argument("--user", default=os.environ.get("MQTT_USER"))
    p.add_argument("--password", default=os.environ.get("MQTT_PASSWORD"))
    p.add_argument("--seed", default=os.environ.get("SEED", "1"),
                   help="Zufallsstartwert (gleiche Geräte-IDs bleiben ohnehin gleich)")
    p.add_argument("--s3", default=os.environ.get("S3"),
                   help="Bildablage S3 host:port (Zugang: S3_USER, S3_PASSWORD)")
    p.add_argument("--ablage", default=os.environ.get("ABLAGE", "daten/aoi_bilder"),
                   help="Bildablage als Ordner, falls kein --s3")
    p.add_argument("--toleranz", type=float, default=1.5, help="Edge-Auswertung: mm")
    p.add_argument("--toleranz-winkel", type=float, default=10.0, help="Edge-Auswertung: Grad")
    p.add_argument("--liste", action="store_true", help="nur Linien anzeigen, nicht senden")
    p.add_argument("-v", "--verbose", action="store_true", help="jede Lesung ausgeben")
    p.add_argument("-q", "--quiet", action="store_true", help="keine Statusmeldungen")
    args = p.parse_args()

    fabrik = lade_fabrik(args.config)
    if args.liste:
        firma = fabrik.get("firma", "ruhrplatine")
        for werk, name, par in linien_aus(fabrik):
            st = ", ".join(f"{s}@{t}s" for s, t in par["stationen"].items())
            extra = {k: par[k] for k in [*PARAMETER, *TEXT_PARAMETER]
                     if par[k] != STANDARD[k] and k != "takt"}
            print(f"{firma}/{werk}/{name}  Takt {par['takt']} s  [{st}]"
                  + (f"  {extra}" if extra else ""))
        return

    gen = Generator(args, fabrik)
    gen.laufen()


if __name__ == "__main__":
    main()
