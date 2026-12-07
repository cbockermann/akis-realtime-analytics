"""Gemeinsame Bausteine für die Stream-Operatoren der LEGO-Produktionsstraße.

Ein Operator ist ein Objekt mit zwei Methoden:

    process(event)  -> Liste von (kpi_name, payload)   # pro RFID-Ereignis
    tick(jetzt)     -> Liste von (kpi_name, payload)   # regelmäßig (Timeouts)

`run()` kümmert sich um den Rest: entweder live per MQTT oder als Replay
einer aufgezeichneten JSONL-Datei (dann wird kein Broker gebraucht).

Mehrere Linien: enthält --prefix MQTT-Wildcards (z.B. "ruhrplatine/+/+"),
läuft pro Linie eine eigene Operator-Instanz. Die Ergebnisse landen jeweils
unter <linie>/kpi/..., also z.B. ruhrplatine/brno/linie3/kpi/dlz.

Annahmen über das Nachrichtenformat (an die echte Linie anpassen, z.B. per
Umgebungsvariable FELD_TAG / FELD_READER / FELD_TS). So senden die M5Stack-
Core2-Module mit RFID-Unit:

    Topic:    <prefix>/rfid/<reader>          z.B. akis/linie1/rfid/r2
    Payload:  {"time": 1796663112, "uuid": "04A3F2B1", "station_id": "r2"}

Fehlt "station_id", wird der letzte Teil des Topics genommen.
Fehlt "time", wird die Ankunftszeit verwendet (= Verarbeitungszeit!).
"time" darf eine Unix-Zeit in s oder ms oder ein ISO-Zeitstempel sein.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

FELD_TAG = os.environ.get("FELD_TAG", "uuid")
FELD_READER = os.environ.get("FELD_READER", "station_id")
FELD_TS = os.environ.get("FELD_TS", "time")


# ---------------------------------------------------------------------------
# Ereignisse und Zeit
# ---------------------------------------------------------------------------

@dataclass
class Ereignis:
    tag: str
    reader: str
    ts: float  # Event-Zeit in Sekunden (Unix)


def parse_ts(wert) -> float:
    """ISO-String oder Unix-Zeit (s oder ms) -> Sekunden."""
    if isinstance(wert, (int, float)):
        return wert / 1000.0 if wert > 1e11 else float(wert)
    s = str(wert).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def iso(t: float) -> str:
    """Sekunden -> ISO-Zeitstempel (UTC, Millisekunden)."""
    return (datetime.fromtimestamp(t, timezone.utc)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def parse_ereignis(payload, topic: str | None = None) -> Ereignis:
    d = json.loads(payload) if isinstance(payload, (str, bytes, bytearray)) else payload
    reader = d.get(FELD_READER)
    if reader is None and topic:
        reader = topic.rsplit("/", 1)[-1]
    ts = d.get(FELD_TS)
    return Ereignis(
        tag=str(d[FELD_TAG]),
        reader=str(reader).lower(),
        ts=parse_ts(ts) if ts is not None else time.time(),
    )


# ---------------------------------------------------------------------------
# Deduplizierung
# ---------------------------------------------------------------------------

class Dedup:
    """Unterdrückt wiederholte Lesungen (tag, reader) innerhalb von `fenster` s.

    Ein Tag, der im Feld eines Readers liegen bleibt, wird laufend neu gelesen.
    Solange die Lesungen dicht aufeinander folgen, zählt nur die erste.
    """

    def __init__(self, fenster: float):
        self.fenster = fenster
        self.zuletzt: dict[tuple[str, str], float] = {}

    def ist_neu(self, e: Ereignis) -> bool:
        if self.fenster <= 0:
            return True
        key = (e.tag, e.reader)
        vorher = self.zuletzt.get(key)
        self.zuletzt[key] = e.ts
        if len(self.zuletzt) > 50_000:          # Speicher begrenzen
            grenze = e.ts - self.fenster
            self.zuletzt = {k: t for k, t in self.zuletzt.items() if t >= grenze}
        return vorher is None or abs(e.ts - vorher) > self.fenster


# ---------------------------------------------------------------------------
# Ausführung: live (MQTT) oder Replay (JSONL)
# ---------------------------------------------------------------------------

def basis_argumente(beschreibung: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=beschreibung)
    p.add_argument("--broker", default=os.environ.get("BROKER", "localhost"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "1883")))
    p.add_argument("--user", default=os.environ.get("MQTT_USER"))
    p.add_argument("--password", default=os.environ.get("MQTT_PASSWORD"))
    p.add_argument("--prefix", default=os.environ.get("PREFIX", "ruhrplatine/bochum/linie3"),
                   help="Topic-Präfix der Linie, Wildcards erlaubt "
                        "(Default: ruhrplatine/bochum/linie3; alle Linien: ruhrplatine/+/+)")
    p.add_argument("--start", default="r1", help="Reader am Einlauf (Default: r1)")
    p.add_argument("--ende", default="r4", help="Reader am Auslauf (Default: r4)")
    p.add_argument("--dedup", type=float, default=2.0,
                   help="Doppellesungen innerhalb von x s ignorieren (0 = aus)")
    p.add_argument("--replay", metavar="DATEI",
                   help="JSONL-Datei abspielen statt MQTT (kein Broker nötig)")
    p.add_argument("-q", "--quiet", action="store_true", help="keine Ausgabe auf stdout")
    return p


def _ausgeben(args, topic, payload):
    if not args.quiet:
        print(f"{topic} {json.dumps(payload, ensure_ascii=False)}", flush=True)


def linie_von(topic: str | None, args) -> str:
    """'ruhrplatine/brno/linie3/rfid/r2' -> 'ruhrplatine/brno/linie3'"""
    if topic and "/rfid/" in topic:
        return topic.rsplit("/rfid/", 1)[0]
    return args.prefix


class ProLinie:
    """Hält eine Operator-Instanz pro Linie -- Zustand wird nie vermischt."""

    def __init__(self, fabrik):
        self.fabrik = fabrik
        self.ops: dict[str, object] = {}

    def process(self, linie: str, e: Ereignis):
        op = self.ops.get(linie)
        if op is None:
            op = self.ops[linie] = self.fabrik()
        return [(f"{linie}/kpi/{n}", p) for n, p in op.process(e)]

    def tick(self, jetzt: float):
        return [(f"{linie}/kpi/{n}", p)
                for linie, op in self.ops.items() for n, p in op.tick(jetzt)]


def run(fabrik, args) -> None:
    """fabrik: Funktion ohne Argumente, die einen neuen Operator erzeugt."""
    ops = ProLinie(fabrik)
    if args.replay:
        _run_replay(ops, args)
    else:
        _run_mqtt(ops, args)


def _run_replay(operator, args) -> None:
    """Spielt eine JSONL-Datei in Dateireihenfolge (= Ankunftsreihenfolge) ab.

    Jede Zeile ist entweder {"topic": ..., "payload": {...}} (Format des
    Simulators) oder direkt ein RFID-Ereignis.
    """
    uhr = 0.0
    with open(args.replay, encoding="utf-8") as f:
        for zeile in f:
            zeile = zeile.strip()
            if not zeile:
                continue
            d = json.loads(zeile)
            topic = d.get("topic")
            if topic is not None and "/rfid/" not in topic:
                continue
            e = parse_ereignis(d.get("payload", d), topic)
            # Im Replay gibt es keine Wanduhr: die größte gesehene Event-Zeit
            # dient als Uhr für Timeouts.
            uhr = max(uhr, e.ts)
            for t, payload in operator.process(linie_von(topic, args), e) + operator.tick(uhr):
                _ausgeben(args, t, payload)


def _run_mqtt(operator, args) -> None:
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        sys.exit("paho-mqtt fehlt: pip install -r linie/requirements.txt")

    lock = threading.Lock()
    topic_in = f"{args.prefix}/rfid/+"

    def senden(client, topic, payload):
        _ausgeben(args, topic, payload)
        # retain: neue Abonnenten (z.B. Grafana) sehen sofort den letzten Wert
        client.publish(topic, json.dumps(payload), qos=0, retain=True)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"Verbindung fehlgeschlagen: {reason_code}", file=sys.stderr)
            return
        client.subscribe(topic_in, qos=1)
        print(f"verbunden mit {args.broker}:{args.port}, abonniert {topic_in}",
              file=sys.stderr)

    def on_message(client, userdata, msg):
        try:
            e = parse_ereignis(msg.payload, msg.topic)
        except (ValueError, KeyError, TypeError) as err:
            print(f"unlesbare Nachricht auf {msg.topic}: {err}", file=sys.stderr)
            return
        with lock:
            ausgaben = operator.process(linie_von(msg.topic, args), e)
        for topic, payload in ausgaben:
            senden(client, topic, payload)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if args.user:
        client.username_pw_set(args.user, args.password)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.broker, args.port)
    client.loop_start()
    try:
        while True:
            time.sleep(1.0)
            with lock:
                ausgaben = operator.tick(time.time())
            for topic, payload in ausgaben:
                senden(client, topic, payload)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()
