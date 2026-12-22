# AKIS Seminar -- Echtzeitdaten und Visualisierung
#
#   make                Folien bauen          (-> folien/akis2026.pdf)
#   make stack-up       Docker-Stack starten  (siehe docker/Makefile)
#   make stack-demo     ... mit Demo-Generator
#
# Alle Ziele aus folien/Makefile und docker/Makefile funktionieren auch hier.

FOLIEN_ZIELE := folien hausarbeiten handouts alt gantt distclean

.PHONY: all clean $(FOLIEN_ZIELE)

all: folien

$(FOLIEN_ZIELE):
	$(MAKE) -C folien $@

clean:
	$(MAKE) -C folien clean
	$(MAKE) -C docker clean

# alles andere (stack-up, generator, bestand, daten, ...) -> docker/
%:
	$(MAKE) -C docker $@
