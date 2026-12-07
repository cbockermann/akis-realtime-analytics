#!/usr/bin/env python3
"""Simulator der LEGO-Produktionsstraße: erzeugt RFID- und Kamera-Ereignisse.

Zwei Betriebsarten:

  live (Default)   Ereignisse in Echtzeit an den MQTT-Broker senden --
                   Ersatz für die echte Linie (Test, Übung, Projekte).
  --out DATEI      Datensatz als JSONL-Datei schreiben, ohne zu warten.
                   Zeilenformat: {"topic": ..., "payload": {...}}
                   Reihenfolge = Ankunftsreihenfolge (verspätete Ereignisse
                   stehen also auch in der Datei zu spät).

Eingebaute Störungen (alle per Option einstellbar):
  --dup    Doppellesungen: Tag bleibt im Feld, wird mehrfach gelesen
  --miss   fehlende Lesungen: Reader erkennt den Tag nicht
  --late   verspätete Zustellung: Event-Zeit stimmt, Ankunft kommt später
  --stau   Platine bleibt an einer Station hängen
  --drift  Linie wird schleichend langsamer (relativ pro Platine)

Mehrere Werke und Linien gleichzeitig (Rahmenhandlung Ruhrplatine AG):

  simulator.py --prefix ruhrplatine --werke bochum:4,brno:8 \\
               --drift-bei brno/linie3=0.002

  erzeugt Linien ruhrplatine/bochum/linie1 ... ruhrplatine/brno/linie8;
  nur Linie 3 in Brno driftet.
  --fehler Anteil der Platinen, die die Kamera-Prüfung nicht bestehen
"""

from __future__ import annotations

import argparse
import heapq
import json
import os
import random
import sys
import time

from linie import iso, parse_ts


def parse_strecke(s: str) -> list[tuple[str, float]]:
    """'r1:0,r2:3,r3:6,r4:8' -> [('r1', 0.0), ('r2', 3.0), ...]"""
    aus = []
    for teil in s.split(","):
        name, _, t = teil.partition(":")
        aus.append((name.strip(), float(t)))
    return aus


class Linie:
    def __init__(self, args, rng: random.Random, prefix: str | None = None,
                 drift: float | None = None):
        self.a = args
        self.rng = rng
        self.prefix = prefix or args.prefix
        self.drift = args.drift if drift is None else drift
        self.strecke = parse_strecke(args.strecke)
        self.queue: list[tuple[float, int, str, dict]] = []   # (ankunft, nr, topic, payload)
        self.nr = 0
        self.platine = 0

    def _senden(self, ankunft: float, topic: str, payload: dict):
        heapq.heappush(self.queue, (ankunft, self.nr, topic, payload))
        self.nr += 1

    def _zustellung(self, t: float) -> float:
        """Ankunftszeit eines Ereignisses mit Event-Zeit t."""
        verzoegerung = self.rng.uniform(0.005, 0.05)          # normales Netz
        if self.rng.random() < self.a.late:
            verzoegerung += self.a.late_delay * self.rng.uniform(0.5, 1.5)
        return t + verzoegerung

    def platine_erzeugen(self, t_start: float):
        """Plant alle Ereignisse einer Platine, die bei t_start einläuft."""
        a, rng = self.a, self.rng
        tag = f"{rng.getrandbits(32):08X}"
        tempo = 1.0 + self.drift * self.platine          # >1 = langsamer
        self.platine += 1

        stau_bei = None
        if rng.random() < a.stau and len(self.strecke) > 2:
            stau_bei = rng.randrange(1, len(self.strecke))
        stau_dauer = a.stau_dauer * rng.uniform(0.5, 1.5)

        t, t_vorher_offset = t_start, 0.0
        for i, (reader, offset) in enumerate(self.strecke):
            abschnitt = (offset - t_vorher_offset) * tempo
            t_vorher_offset = offset
            if i > 0:
                t += max(0.1, abschnitt + rng.gauss(0, a.jitter))
            if i == stau_bei:
                t += stau_dauer

            if rng.random() >= a.miss:
                lesungen = 1
                if rng.random() < a.dup:
                    lesungen += rng.randint(1, 3)
                for k in range(lesungen):
                    t_lesung = t + k * rng.uniform(0.1, 0.4)
                    # Format der M5Stack-Module: Unix-Zeit in ganzen Sekunden
                    payload = {"time": int(t_lesung), "uuid": tag, "station_id": reader}
                    self._senden(self._zustellung(t_lesung),
                                 f"{self.prefix}/rfid/{reader}", payload)

        # Kamera prüft am Auslauf
        if a.kamera:
            t_kamera = t + 0.5
            ok = rng.random() >= a.fehler
            payload = {"uuid": tag, "ok": ok,
                       "fehler": [] if ok else [f"pos_{rng.randint(1, 6)}"],
                       "time": int(t_kamera)}
            self._senden(self._zustellung(t_kamera), f"{self.prefix}/kamera/ergebnis", payload)

    def ereignisse(self, t0: float):
        """Liefert (ankunft, topic, payload) in Ankunftsreihenfolge -- endlos oder bis --platinen."""
        a, rng = self.a, self.rng
        naechster_start = t0
        erzeugt = 0
        while True:
            # Platinen nachschieben, solange sie vor dem nächsten fälligen Ereignis starten
            while (a.platinen == 0 or erzeugt < a.platinen) and \
                    (not self.queue or self.queue[0][0] >= naechster_start):
                self.platine_erzeugen(naechster_start)
                erzeugt += 1
                naechster_start += a.takt * rng.uniform(0.85, 1.15)
            if not self.queue:
                return
            ankunft, _, topic, payload = heapq.heappop(self.queue)
            yield ankunft, topic, payload


class Mehrere:
    """Eine oder viele Linien; Ereignisse aller Linien nach Ankunftszeit gemischt."""

    def __init__(self, args, rng: random.Random):
        drift_bei = {}
        for eintrag in args.drift_bei:
            name, _, wert = eintrag.partition("=")
            drift_bei[name.strip("/")] = float(wert)

        if not args.werke:
            self.linien = [Linie(args, rng)]
            return
        self.linien = []
        for teil in args.werke.split(","):
            werk, _, n = teil.partition(":")
            for i in range(1, int(n or 1) + 1):
                name = f"{werk.strip()}/linie{i}"
                self.linien.append(Linie(args, random.Random(rng.getrandbits(64)),
                                         prefix=f"{args.prefix}/{name}",
                                         drift=drift_bei.get(name)))

    def ereignisse(self, t0: float):
        # Linien starten leicht versetzt, damit nicht alle im Gleichtakt laufen
        quellen = [l.ereignisse(t0 + i * 0.37) for i, l in enumerate(self.linien)]
        return heapq.merge(*quellen, key=lambda x: x[0])


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(__doc__.splitlines()[2:]))
    p.add_argument("--broker", default=os.environ.get("BROKER", "localhost"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "1883")))
    p.add_argument("--user", default=os.environ.get("MQTT_USER"))
    p.add_argument("--password", default=os.environ.get("MQTT_PASSWORD"))
    p.add_argument("--prefix", default=os.environ.get("PREFIX", "ruhrplatine/bochum/linie3"),
                   help="Topic-Präfix der Linie (mit --werke: Präfix des Unternehmens)")
    p.add_argument("--werke", metavar="WERK:N,...",
                   help="mehrere Werke/Linien simulieren, z.B. bochum:4,brno:8")
    p.add_argument("--drift-bei", metavar="WERK/LINIE=WERT", action="append", default=[],
                   help="Drift nur für eine Linie, z.B. brno/linie3=0.002 (mehrfach möglich)")
    p.add_argument("--out", metavar="DATEI", help="JSONL-Datei schreiben statt live senden")
    p.add_argument("--platinen", type=int, default=0,
                   help="Anzahl Platinen (0 = endlos; mit --out Default 500)")
    p.add_argument("--strecke", default="r1:0,r2:3,r3:6,r4:8",
                   help="Reader und Fahrzeit ab Einlauf in s (Default: r1:0,r2:3,r3:6,r4:8)")
    p.add_argument("--takt", type=float, default=4.0, help="s zwischen zwei Platinen")
    p.add_argument("--jitter", type=float, default=0.2, help="Streuung je Abschnitt in s")
    p.add_argument("--dup", type=float, default=0.05, help="Anteil Doppellesungen")
    p.add_argument("--miss", type=float, default=0.01, help="Anteil fehlender Lesungen")
    p.add_argument("--late", type=float, default=0.02, help="Anteil verspäteter Nachrichten")
    p.add_argument("--late-delay", type=float, default=10.0, help="mittlere Verspätung in s")
    p.add_argument("--stau", type=float, default=0.01, help="Anteil Platinen mit Stau")
    p.add_argument("--stau-dauer", type=float, default=15.0, help="mittlere Staudauer in s")
    p.add_argument("--drift", type=float, default=0.0,
                   help="Verlangsamung pro Platine, z.B. 0.001 = +0,1%% je Platine")
    p.add_argument("--fehler", type=float, default=0.05, help="Anteil fehlerhafter Platinen")
    p.add_argument("--keine-kamera", dest="kamera", action="store_false",
                   help="keine Kamera-Ergebnisse erzeugen")
    p.add_argument("--start", metavar="ISO", help="Startzeit für --out (Default: jetzt)")
    p.add_argument("--seed", type=int, help="Zufallsstartwert (reproduzierbare Daten)")
    args = p.parse_args()

    rng = random.Random(args.seed)
    sim = Mehrere(args, rng)

    if args.out:
        if args.platinen == 0:
            args.platinen = 500
        t0 = parse_ts(args.start) if args.start else time.time()
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        n = 0
        with open(args.out, "w", encoding="utf-8") as f:
            for _, topic, payload in sim.ereignisse(t0):
                f.write(json.dumps({"topic": topic, "payload": payload}) + "\n")
                n += 1
        print(f"{n} Ereignisse, {len(sim.linien)} Linie(n) mit je {args.platinen} Platinen "
              f"-> {args.out}", file=sys.stderr)
        return

    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        sys.exit("paho-mqtt fehlt: pip install -r linie/requirements.txt")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if args.user:
        client.username_pw_set(args.user, args.password)
    client.connect(args.broker, args.port)
    client.loop_start()
    print(f"Simulator sendet {len(sim.linien)} Linie(n) an {args.broker}:{args.port} "
          f"unter {args.prefix}/... "
          f"(Strg+C beendet)", file=sys.stderr)
    try:
        for ankunft, topic, payload in sim.ereignisse(time.time()):
            warten = ankunft - time.time()
            if warten > 0:
                time.sleep(warten)
            client.publish(topic, json.dumps(payload), qos=1)
            print(topic, json.dumps(payload), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
