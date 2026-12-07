# AKIS Seminar – Echtzeitdaten und Visualisierung

Vortrag und Demo-Umgebung für das fachbereichsübergreifende **AKIS-Seminar** der
Hochschule Bochum (Master, Informatik und Ingenieurwissenschaften).

Der Vortrag erklärt Konzepte der Echtzeit-Datenverarbeitung an einem durchgehenden
Anwendungsfall: Die fiktive **Ruhrplatine AG** fertigt Radarsensoren für Autos in
sechs Werken mit rund 40 Bestückungslinien. Eine Reklamation („Montag, 8:12 Uhr …“)
führt von der Unternehmensebene bis zu einer einzelnen Linie – Linie 3 in Bochum.
Diese Linie gibt es als **LEGO-Nachbau** im Seminarraum: ein Förderband mit
RFID-Stationen (M5Stack Core2) und einer AOI-Kamera (Raspberry Pi), die prüft, ob die
drei „Bauteile“ richtig auf der Platine sitzen.

Behandelt werden unter anderem: Publish/Subscribe mit MQTT, Topic-Struktur
(Unified Namespace), Zeitreihen in InfluxDB, Dashboards mit Grafana, zustandsbehaftete
Stream-Operatoren (Bestand, Durchlaufzeit), Fenster, Event-Zeit und Watermarks,
Partitionierung und Replay mit Kafka, Drift-Erkennung, Kalibrierung als
Kosten-Nutzen-Entscheidung und Edge Computing.

## Aufbau des Repositorys

```
folien/                 Foliensatz (LaTeX Beamer, Theme der HS Bochum)
  akis2026.tex          Hauptdatei des aktuellen Vortrags
  slides2026/           Kapitel des aktuellen Vortrags
  graphics/             Bilder
  main.tex, slides/     ältere Fassung (bis WS 2025/26)
  python/               Hilfsskripte für Abbildungen der älteren Fassung

docker/                 Simulations- und Demo-Umgebung
  compose.yaml          Docker-Stack (MQTT, Kafka, InfluxDB, Grafana, S3, ...)
  .env.example          Vorlage für Zugangsdaten -> nach .env kopieren
  linie/                Python-Code: Operatoren, Generator, AOI-Auswertung
  web/                  Webseite der Ruhrplatine AG, darin leitstand/ (digitaler Zwilling)
  nginx/                nginx-Konfiguration: Webseite + /mqtt, /grafana, /influxdb, /kafka, /storage
  apache/               Beispiel für Apache als HTTPS-Reverse-Proxy davor
  generator/fabrik.yaml welche Werke, Linien und Stationen simuliert werden
  grafana/, telegraf/,  Konfiguration der Dienste
  mosquitto/
```

## Folien bauen

Benötigt eine TeX-Distribution mit `latexmk` (z.B. TeX Live oder MacTeX).

```bash
make            # -> folien/akis2026.pdf
make alt        # ältere Fassung -> folien/main.pdf
```

## Simulationsumgebung

### Datenfluss

```
RFID-Stationen (M5Stack) --MQTT--> mosquitto --+--> telegraf -----------> InfluxDB --> Grafana
AOI-Kamera (Raspberry Pi) --MQTT-->            +--> mqtt-kafka ---------> Kafka    --> Kafka-UI
                          --S3 (NIO-Bilder)--> RustFS
                                               +--> bestand, durchlaufzeit, aoi
                                                       |  Kennzahlen per MQTT (.../kpi/...)
                                                       +--> telegraf --> InfluxDB
```

### Starten

Benötigt Docker (z.B. Docker Desktop).

```bash
cp docker/.env.example docker/.env    # Passwörter und Token setzen
make stack-up                         # Grundstack
make stack-demo                       # ... zusätzlich simulierte Linien
```

Alles Webbasierte liefert ein nginx (Dienst `web`) unter **einer** Adresse aus:

| Pfad | Dienst |
|---|---|
| <http://localhost:8081/> | Webseite der Ruhrplatine AG (Einstieg) |
| <http://localhost:8081/leitstand/> | Leitstand (Parameter `?werk=bochum`) |
| `ws://localhost:8081/mqtt` | MQTT über WebSocket (für Leitstand und Startseite) |
| <http://localhost:8081/grafana/> | Grafana (lesend ohne Login) |
| <http://localhost:8081/influxdb/> | InfluxDB |
| <http://localhost:8081/kafka/> | Kafka-UI |
| <http://localhost:8081/storage> | S3-Bildablage (RustFS-Konsole); auch die S3-API ist hier erreichbar |

Direkt erreichbar (für Entwicklung; nur an `127.0.0.1` gebunden, außer MQTT 1883 – s. `DIREKT_IP`):

| Dienst | Adresse |
|---|---|
| MQTT (mosquitto) | `localhost:1883`, Websockets `9001` |
| Kafka | `localhost:9094` (im Docker-Netz `kafka:9092`) |
| Kafka-UI | <http://localhost:8080/kafka/> |
| InfluxDB | <http://localhost:8086> |
| Grafana | <http://localhost:3000/grafana/> |
| S3-Bildablage (RustFS) | <http://localhost:9090/rustfs/console/> (Konsole), S3-API `localhost:9000` |

**Hinter einem Reverse Proxy** (z.B. Apache mit HTTPS) genügt es, alles an den nginx
weiterzuleiten – Beispiel in `docker/apache/akis-demo.conf`:

```
Browser --https/wss--> Apache :443 --http/ws--> nginx :8081 --> mosquitto, grafana, influxdb, kafka-ui, s3
```

- In `docker/.env`: `WEB_PORT=127.0.0.1:8081` (nginx nur für den Proxy) und
  `GRAFANA_ROOT_URL=https://<server>/grafana/`.
- Im Proxy: `ProxyPreserveHost On`, `X-Forwarded-Proto: https` und WebSocket-Upgrade.
  WebSockets braucht es für `/mqtt` (Leitstand, Startseite) und `/grafana/api/live/ws`;
  die Kafka-UI nutzt Server-Sent Events (nicht puffern).
- Die Seiten verwenden nur relative Pfade und bei HTTPS automatisch `wss://`.
- Alle anderen Ports sind an `127.0.0.1` gebunden (Docker umgeht Firewalls wie ufw).
  Offen bleibt nur MQTT 1883 für die M5Stacks der echten Linie.

Zwei Kniffe stecken in `docker/nginx/default.conf`: InfluxDB kennt keinen Unterpfad (nginx
setzt den Basispfad der Oberfläche um und leitet `/api/v2` weiter), und die RustFS-Konsole
spricht S3 mit dem eigenen Ursprung (signierte S3-Anfragen an `/` gehen an RustFS).

Weitere Ziele: `make stack-logs`, `make stack-down`, `make stack-reset` (löscht auch
alle gespeicherten Daten). Alle Ziele stehen in `docker/Makefile`.

### Nachrichten

Topics folgen dem Schema `ruhrplatine/<werk>/<linie>/...`.

| Topic | Inhalt |
|---|---|
| `.../rfid/<station>` | RFID-Lesung: `{"time": 1796663112, "uuid": "04A3F2B1", "station_id": "r2"}` (Unix-Zeit in s) |
| `.../status/<station>` | Gerät online/offline (retained, Last Will) |
| `.../aoi/bild` | AOI-Bild (Modus `zentral`): `{"time", "uuid", "station_id": "aoi", "format", "bild": <base64>}` |
| `.../aoi/ergebnis` | AOI-Ergebnis vom Edge-Knoten: `{"time", "uuid", "io", "gruende", "steine", "bild"?}` |
| `.../kpi/<name>` | Kennzahlen der Operatoren: `wip`, `dlz`, `abschnitt`, `aoi_abweichung`, `aoi_nio`, ... |
| `.../sim/set` | Steuerung des Demo-Generators (JSON) |
| `.../sim/state` | aktueller Zustand einer simulierten Linie (retained) |

### Demo-Generator

Der Generator (`docker/linie/generator.py`) simuliert Linien Station für Station:
Jede RFID-Station und jede AOI-Kamera hat eine eigene Geräte-ID und eine eigene
MQTT-Verbindung. Welche Werke und Linien laufen, steht in
`docker/generator/fabrik.yaml`. Die Bochumer Linie 3 fehlt dort absichtlich – das ist
die echte LEGO-Linie.

Zur Laufzeit lässt er sich per MQTT steuern, z.B.:

```bash
# Linie langsamer werden lassen / Bauteile wandern lassen
mosquitto_pub -t ruhrplatine/bochum/linie4/sim/set -m '{"drift": 0.003, "aoi_drift": 0.05}'
# Kalibrieren: Drift zurücksetzen, Linie steht dafür kalibrier_dauer Sekunden (Standard 10)
mosquitto_pub -t ruhrplatine/bochum/linie4/sim/set -m '{"kalibrieren": true}'
# Not-Aus auslösen und wieder freigeben
mosquitto_pub -t ruhrplatine/bochum/linie2/sim/set -m '{"not_aus": true}'
mosquitto_pub -t ruhrplatine/bochum/linie2/sim/set -m '{"not_aus": false}'
# Stau an Station r3 für 30 s
mosquitto_pub -t ruhrplatine/bochum/linie2/sim/set -m '{"stau_jetzt": {"station": "r3", "dauer": 30}}'
# Modul r2 verliert 20 s das WLAN und liefert danach gepuffert nach
mosquitto_pub -t ruhrplatine/bochum/linie1/sim/set -m '{"offline": {"station": "r2", "dauer": 20}}'
# AOI: ganzes Bild zur Zentrale, nur Ergebnis (Edge) oder Ergebnis + NIO-Bilder (hybrid)
mosquitto_pub -t ruhrplatine/bochum/linie4/sim/set -m '{"aoi_modus": "edge"}'
# neue Linie zur Laufzeit anlegen
mosquitto_pub -t ruhrplatine/brno/linie1/sim/set -m '{"start": true}'
```

Alle Befehle und Parameter stehen in `docker/linie/generator.py`.

### Webseite und Leitstand

Die Startseite (`docker/web/index.html`, <http://localhost:8081>) stellt die fiktive
Ruhrplatine AG vor: Produkt (Radarsensor), Fertigung, Werke und die LEGO-Modelllinie mit
einer kleinen Live-Anzeige. Das Bild der LEGO-Linie gehört nach
`docker/web/bilder/lego-linie.jpg`; fehlt es, zeigt die Seite einen Platzhalter.

Der Leitstand (`docker/web/leitstand/`, <http://localhost:8081/leitstand/>) zeigt die Fabrik als
schematischen digitalen Zwilling: Linien mit Stationen und laufenden Platinen, Kennzahlen,
Meldungen und den MQTT-Verkehr. Er ist eine statische Seite (nginx), die sich direkt per
MQTT über WebSocket (`/mqtt`) mit dem Broker verbindet – ohne eigenes Backend. Knöpfe für
Kalibrieren, Einlauf stoppen, AOI-Modus und Not-Aus schicken Befehle an `.../sim/set`;
echte Linien (ohne `sim/state`) werden nur angezeigt. Von jeder Linie führt ein Link ins
Grafana-Dashboard.

URL-Parameter: `?werk=bochum`, `?broker=ws://host:9001/`, `?grafana=http://host:3000/grafana`.
Ohne Parameter nutzt der Leitstand dieselbe Adresse wie die Seite (`/mqtt`, `/grafana`).

### Ohne Docker

Die Python-Skripte laufen auch lokal gegen einen beliebigen MQTT-Broker
(Python-Umgebung wird beim ersten Aufruf in `docker/.venv` angelegt):

```bash
make generator BROKER=localhost       # simulierte Linien
make bestand durchlaufzeit aoi        # Operatoren (jeweils in eigenem Terminal)
make daten && make replay             # Datensatz erzeugen und ohne Broker auswerten
```

## Ideen für Projekte

- Die echte LEGO-Linie über OPC UA statt MQTT anbinden
- Live-Webseite als digitaler Zwilling einer Linie
- AOI-Auswertung robuster machen (Palette finden und ausrichten) und auf den Raspberry Pi bringen
- Drift erkennen und Kalibrierzeitpunkt vorhersagen
- Durchlaufzeit als Flink-SQL-Job auf dem Kafka-Topic `rfid`
