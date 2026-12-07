#!/usr/bin/env python3
"""Durchlaufzeit: Wie lange braucht eine Platine vom Einlauf bis zum Auslauf?

Verbindet die Ereignisse einer Platine über die Tag-ID (ein Join auf dem Strom).

Liest:     <prefix>/rfid/+            (Prefix darf Wildcards enthalten)
Schreibt:  <linie>/kpi/dlz        {"uuid": ..., "value": 8.21, "ts": ...}
               Durchlaufzeit Einlauf -> Auslauf in Sekunden (Event-Zeit)
           <linie>/kpi/abschnitt  {"uuid": ..., "von": "r1", "nach": "r2", "value": 3.1, "ts": ...}
               Zeit zwischen zwei aufeinanderfolgenden Readern
           <linie>/kpi/verloren   {"uuid": ..., "zuletzt": "r2", "seit": ..., "ts": ...}
               Platine nach --timeout s nicht am Auslauf angekommen

Gerechnet wird mit den Zeitstempeln der Reader (Event-Zeit), nicht mit der
Ankunftszeit. Verspätete Nachrichten ergeben dadurch trotzdem die richtige
Dauer. Liegen Reader-Uhr und Rechner-Uhr weit auseinander, greift das Timeout
zu früh oder zu spät.
"""

from linie import Dedup, Ereignis, basis_argumente, iso, run


class Durchlaufzeit:
    def __init__(self, start: str, ende: str, dedup: float, timeout: float):
        self.start, self.ende = start, ende
        self.dedup = Dedup(dedup)
        self.timeout = timeout
        self.einlauf: dict[str, float] = {}               # tag -> Zeit am Einlauf
        self.zuletzt: dict[str, tuple[str, float]] = {}   # tag -> (reader, Zeit)
        # Auslauf-Lesungen, deren Einlauf-Lesung (verspätet) noch nicht da ist
        self.frueh_aus: dict[str, float] = {}             # tag -> Zeit am Auslauf

    def process(self, e: Ereignis):
        if not self.dedup.ist_neu(e):
            return []
        aus = []

        # Abschnittszeit zum vorherigen Reader dieser Platine -- nur wenn die
        # Ereignisse in der richtigen Reihenfolge ankommen (Event-Zeit steigt)
        vorher = self.zuletzt.get(e.tag)
        if vorher is not None and e.reader != self.start and vorher[0] != e.reader \
                and e.ts > vorher[1]:
            von, t_von = vorher
            aus.append(("abschnitt", {"uuid": e.tag, "von": von, "nach": e.reader,
                                      "value": round(e.ts - t_von, 3), "ts": iso(e.ts)}))

        if e.reader == self.start:
            t_ende = self.frueh_aus.pop(e.tag, None)
            if t_ende is not None:
                # Einlauf kam verspätet an -- die Platine ist längst durch.
                aus.append(("dlz", {"uuid": e.tag, "value": round(t_ende - e.ts, 3),
                                    "ts": iso(t_ende), "verspaetet": True}))
            else:
                self.einlauf[e.tag] = e.ts
                self.zuletzt[e.tag] = (e.reader, e.ts)
        elif e.reader == self.ende:
            t0 = self.einlauf.pop(e.tag, None)
            self.zuletzt.pop(e.tag, None)
            if t0 is not None:
                aus.append(("dlz", {"uuid": e.tag, "value": round(e.ts - t0, 3),
                                    "ts": iso(e.ts)}))
            else:
                self.frueh_aus[e.tag] = e.ts          # auf Einlauf-Lesung warten
        elif e.tag in self.einlauf:
            if vorher is None or e.ts > vorher[1]:
                self.zuletzt[e.tag] = (e.reader, e.ts)
        return aus

    def tick(self, jetzt: float):
        """Ein Join auf einem endlosen Strom braucht eine Grenze: das Timeout."""
        if self.timeout <= 0:
            return []
        aus = []
        # Auslauf ohne Einlauf: Einlauf-Lesung fehlt wohl ganz -> vergessen
        for tag in [t for t, t1 in self.frueh_aus.items() if jetzt - t1 > self.timeout]:
            del self.frueh_aus[tag]
        for tag in [t for t, t0 in self.einlauf.items() if jetzt - t0 > self.timeout]:
            t0 = self.einlauf.pop(tag)
            reader, _ = self.zuletzt.pop(tag, (self.start, t0))
            aus.append(("verloren", {"uuid": tag, "zuletzt": reader,
                                     "seit": iso(t0), "ts": iso(jetzt)}))
        return aus


def main():
    p = basis_argumente(__doc__.splitlines()[0])
    p.add_argument("--timeout", type=float, default=120.0,
                   help="Platine gilt nach x s ohne Auslauf-Lesung als verloren (0 = nie)")
    args = p.parse_args()
    run(lambda: Durchlaufzeit(args.start, args.ende, args.dedup, args.timeout), args)


if __name__ == "__main__":
    main()
