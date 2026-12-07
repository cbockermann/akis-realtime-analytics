# AKIS Seminar -- Simulationsumgebung (im Ordner docker/)
#
#   Docker-Stack
#   make stack-up       MQTT, Kafka, InfluxDB, Grafana, S3-Bildablage und Operatoren starten
#   make stack-demo     ... zusätzlich Demo-Generator (simulierte Linien, Profil demo)
#   make stack-down     Stack stoppen
#   make stack-logs     Logs verfolgen
#   make stack-reset    Stack stoppen und alle gespeicherten Daten löschen
#
#   Lokal (ohne Docker, Python-Umgebung in .venv)
#   make generator      Demo-Generator starten (generator/fabrik.yaml)
#   make aoi            AOI-Auswertung starten (Kamerabilder -> kpi/aoi_...)
#   make bestand        Operator "Bestand auf der Linie"
#   make bestand-naiv   naive Variante (Zähler wie auf der Folie)
#   make durchlaufzeit  Operator "Durchlaufzeit"
#   make simulator      einfacher Simulator für Linie 3 (Bochum)
#   make werke          alle Werke der Ruhrplatine simulieren (Brno Linie 3 driftet)
#   make mithoeren      alle Nachrichten der Linie anzeigen (mosquitto_sub)
#
#   Datensätze (ohne Broker)
#   make daten          daten/linie3.jsonl erzeugen
#   make werke-daten    daten/ruhrplatine.jsonl (alle Werke)
#   make replay         Operatoren auf dem Datensatz laufen lassen
#
# Einstellungen auf der Kommandozeile überschreiben, z.B.
#   make bestand BROKER=mqtt.hsbo.de
#   make daten PLATINEN=2000 DRIFT=0.0005 SEED=42

BROKER    ?= localhost
PORT      ?= 1883
PREFIX    ?= ruhrplatine/bochum/linie3

DATEN     ?= daten/linie3.jsonl
PLATINEN  ?= 500
DRIFT     ?= 0.0
SEED      ?= 1
SIM_OPTS  ?=

# Rahmenhandlung: 6 Werke, 40 Linien
FIRMA     ?= ruhrplatine
WERKE     ?= bochum:4,brno:8,timisoara:6,guadalajara:6,penang:8,suzhou:8
DRIFT_BEI ?= brno/linie3=0.002
WERKE_DATEN ?= daten/ruhrplatine.jsonl

VENV      := .venv
PY        := $(VENV)/bin/python
LINIE     := linie
MQTT_ARGS  = --broker $(BROKER) --port $(PORT) --prefix $(PREFIX)

.PHONY: venv daten simulator bestand bestand-naiv durchlaufzeit replay mithoeren \
        werke werke-daten werke-dlz generator aoi \
        stack-up stack-demo stack-down stack-logs stack-reset clean

# --- Python-Umgebung -------------------------------------------------------

venv: $(PY)

$(PY): $(LINIE)/requirements.txt
	python3 -m venv $(VENV)
	$(PY) -m pip install -q -r $(LINIE)/requirements.txt
	@touch $(PY)

# --- Daten und Operatoren --------------------------------------------------

# Neuer Datensatz (ohne Broker, ohne Warten). Weitere Störungen über SIM_OPTS,
# z.B. SIM_OPTS="--late 0.1 --stau 0.05"
daten:
	python3 $(LINIE)/simulator.py --out $(DATEN) --platinen $(PLATINEN) \
	    --drift $(DRIFT) --seed $(SEED) --prefix $(PREFIX) $(SIM_OPTS)

simulator: $(PY)
	$(PY) $(LINIE)/simulator.py $(MQTT_ARGS) --drift $(DRIFT) $(SIM_OPTS)

bestand: $(PY)
	$(PY) $(LINIE)/bestand.py $(MQTT_ARGS)

bestand-naiv: $(PY)
	$(PY) $(LINIE)/bestand.py --naiv $(MQTT_ARGS)

durchlaufzeit: $(PY)
	$(PY) $(LINIE)/durchlaufzeit.py $(MQTT_ARGS)

replay: $(DATEN)
	@echo "== Bestand =="
	python3 $(LINIE)/bestand.py --replay $(DATEN) | tail -n 5
	@echo "== Durchlaufzeit =="
	python3 $(LINIE)/durchlaufzeit.py --replay $(DATEN) | tail -n 5

$(DATEN):
	$(MAKE) daten

mithoeren:
	mosquitto_sub -h $(BROKER) -p $(PORT) -t '$(PREFIX)/#' -v

# --- Alle Werke der Ruhrplatine AG ---------------------------------------------

werke: $(PY)
	$(PY) $(LINIE)/simulator.py --broker $(BROKER) --port $(PORT) --prefix $(FIRMA) \
	    --werke $(WERKE) --drift-bei $(DRIFT_BEI) $(SIM_OPTS)

werke-daten:
	python3 $(LINIE)/simulator.py --out $(WERKE_DATEN) --platinen $(PLATINEN) --seed $(SEED) \
	    --prefix $(FIRMA) --werke $(WERKE) --drift-bei $(DRIFT_BEI) $(SIM_OPTS)

werke-dlz: $(PY)
	$(PY) $(LINIE)/durchlaufzeit.py --broker $(BROKER) --port $(PORT) --prefix '$(FIRMA)/+/+'

FABRIK ?= generator/fabrik.yaml

generator: $(PY)
	$(PY) $(LINIE)/generator.py --broker $(BROKER) --port $(PORT) --config $(FABRIK) \
	    --ablage daten/aoi_bilder

aoi: $(PY)
	$(PY) $(LINIE)/aoi_auswertung.py --broker $(BROKER) --port $(PORT) --speichern daten/nio

# --- Docker-Stack (docker/compose.yaml) ---------------------------------------

COMPOSE := docker compose

stack-up:
	$(COMPOSE) up -d --build

stack-demo:
	$(COMPOSE) --profile demo up -d --build

stack-down:
	$(COMPOSE) --profile demo down

stack-logs:
	$(COMPOSE) logs -f --tail 50

# Alles inkl. gespeicherter Daten (InfluxDB, Kafka, Grafana) löschen
stack-reset:
	$(COMPOSE) --profile demo down -v

clean:
	rm -rf $(VENV) $(LINIE)/__pycache__
