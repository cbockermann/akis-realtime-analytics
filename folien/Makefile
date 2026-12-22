# AKIS Seminar -- Folien (im Ordner folien/)
#
#   make                Foliensatz 2026 bauen (akis2026.pdf)
#   make hausarbeiten   Themen für Hausarbeiten (hausarbeiten2026.pdf, auch Anhang im Vortrag)
#   make handouts       Handouts zu den Themen (handouts/handout_*.pdf, C auch englisch)
#   make alt            alte Fassung bauen (main.pdf, WS 2025/26)
#   make gantt          Gantt-Diagramm der alten Fassung
#   make clean          LaTeX-Hilfsdateien löschen
#   make distclean      ... und die PDFs

DECK ?= akis2026
LATEXMK := latexmk -pdf -interaction=nonstopmode -halt-on-error

.PHONY: all folien hausarbeiten handouts alt gantt clean distclean

all: folien

folien:
	$(LATEXMK) $(DECK).tex

hausarbeiten:
	$(LATEXMK) hausarbeiten2026.tex

handouts:
	cd handouts && $(LATEXMK) handout_edge.tex handout_opcua.tex handout_opcua_en.tex

alt:
	$(LATEXMK) main.tex

gantt:
	python3 python/gantt.py > gantt_chart.tex
	pdflatex gantt

clean:
	latexmk -c $(DECK).tex hausarbeiten2026.tex main.tex
	cd handouts && latexmk -c handout_edge.tex handout_opcua.tex handout_opcua_en.tex
	rm -f gantt.aux gantt.log

distclean: clean
	latexmk -C $(DECK).tex hausarbeiten2026.tex
