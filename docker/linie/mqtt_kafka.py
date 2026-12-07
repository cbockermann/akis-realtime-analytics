#!/usr/bin/env python3
"""Bridge MQTT -> Kafka: legt die RFID-Ereignisse aller Linien in ein Kafka-Topic.

    MQTT   ruhrplatine/<werk>/<linie>/rfid/<station>   (Payload der M5Stack-Module)
    Kafka  Topic "rfid", Schlüssel = uuid der Platine

Der Schlüssel bestimmt die Partition: Alle Ereignisse *einer Platine* landen
in derselben Partition -- genau die Voraussetzung für den Durchlaufzeit-Join
(siehe Folie "Partitionierung").

Wert der Kafka-Nachricht = dasselbe Format wie die JSONL-Dateien des Simulators:
    {"topic": "ruhrplatine/bochum/linie3/rfid/r2", "payload": {...}}
Damit lässt sich ein Kafka-Topic auch 1:1 als Datei exportieren und abspielen.
"""

import argparse
import json
import os
import signal
import sys

FELD_TAG = os.environ.get("FELD_TAG", "uuid")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--broker", default=os.environ.get("BROKER", "localhost"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "1883")))
    p.add_argument("--mqtt-topic", default=os.environ.get("MQTT_TOPIC", "ruhrplatine/+/+/rfid/+"))
    p.add_argument("--kafka", default=os.environ.get("KAFKA", "localhost:9094"),
                   help="Kafka bootstrap server (im Docker-Netz: kafka:9092)")
    p.add_argument("--kafka-topic", default=os.environ.get("KAFKA_TOPIC", "rfid"))
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()

    import paho.mqtt.client as mqtt
    from confluent_kafka import Producer

    producer = Producer({"bootstrap.servers": args.kafka,
                         "linger.ms": 20,           # kleine Batches
                         "enable.idempotence": True})
    zaehler = {"ok": 0, "fehler": 0}

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"MQTT-Verbindung fehlgeschlagen: {reason_code}", file=sys.stderr)
            return
        client.subscribe(args.mqtt_topic, qos=1)
        print(f"MQTT {args.broker}:{args.port} {args.mqtt_topic} -> "
              f"Kafka {args.kafka} {args.kafka_topic}", file=sys.stderr, flush=True)

    def on_message(client, userdata, msg):
        try:
            payload = json.loads(msg.payload)
            key = str(payload.get(FELD_TAG, "")).encode() or None
        except (ValueError, AttributeError) as err:
            zaehler["fehler"] += 1
            print(f"unlesbare Nachricht auf {msg.topic}: {err}", file=sys.stderr)
            return
        wert = json.dumps({"topic": msg.topic, "payload": payload}).encode()
        producer.produce(args.kafka_topic, key=key, value=wert)
        producer.poll(0)
        zaehler["ok"] += 1
        if args.verbose:
            print(msg.topic, payload, flush=True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="mqtt-kafka-bridge")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect_async(args.broker, args.port)   # wartet, bis der Broker da ist

    def stop(*_):
        client.disconnect()
    signal.signal(signal.SIGTERM, stop)

    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        pass
    finally:
        producer.flush(5)
        print(f"weitergeleitet: {zaehler['ok']}, unlesbar: {zaehler['fehler']}", file=sys.stderr)


if __name__ == "__main__":
    main()
