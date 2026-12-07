#!/usr/bin/env python3
"""Bestand (work in progress): Wie viele Platinen sind gerade auf der Linie?

Liest:     <prefix>/rfid/+            (Prefix darf Wildcards enthalten)
Schreibt:  <linie>/kpi/wip   {"value": 4, "ts": "..."}            (retained)
           <linie>/kpi/wip_verloren {"uuid": ..., "seit": ...}     (nach Timeout)

Zwei Varianten -- gut für die Live-Demo nebeneinander:

  python bestand.py           robust: Menge der Platinen auf der Linie,
                              Doppellesungen werden ignoriert, Platinen ohne
                              Auslauf-Lesung fallen nach --timeout heraus.
  python bestand.py --naiv    wie auf der Folie: Zähler +1 / -1, keine
                              Deduplizierung. Zählt bei Doppellesungen falsch
                              und kann sogar negativ werden.
"""

from linie import Dedup, Ereignis, basis_argumente, iso, run


class Bestand:
    def __init__(self, start: str, ende: str, dedup: float, timeout: float):
        self.start, self.ende = start, ende
        self.dedup = Dedup(dedup)
        self.timeout = timeout
        self.auf_linie: dict[str, float] = {}   # tag -> Zeitpunkt am Einlauf
        self.frueh_aus: dict[str, float] = {}   # Auslauf gesehen, Einlauf noch nicht

    def _wert(self, ts):
        return [("wip", {"value": len(self.auf_linie), "ts": iso(ts)})]

    def process(self, e: Ereignis):
        if e.reader not in (self.start, self.ende) or not self.dedup.ist_neu(e):
            return []
        if e.reader == self.start:
            if self.frueh_aus.pop(e.tag, None) is not None:
                return []   # Einlauf kam verspätet -- Platine ist schon durch
            self.auf_linie[e.tag] = e.ts
        elif self.auf_linie.pop(e.tag, None) is None:
            self.frueh_aus[e.tag] = e.ts            # Einlauf (noch) nicht gesehen
            return []
        return self._wert(e.ts)

    def tick(self, jetzt: float):
        if self.timeout <= 0:
            return []
        for tag in [t for t, t1 in self.frueh_aus.items() if jetzt - t1 > self.timeout]:
            del self.frueh_aus[tag]
        weg = [t for t, t0 in self.auf_linie.items() if jetzt - t0 > self.timeout]
        if not weg:
            return []
        aus = []
        for tag in weg:
            aus.append(("wip_verloren", {"uuid": tag, "seit": iso(self.auf_linie.pop(tag)),
                                         "ts": iso(jetzt)}))
        return aus + self._wert(jetzt)


class BestandNaiv:
    """Die Variante von der Folie: ein einfacher Zähler."""

    def __init__(self, start: str, ende: str):
        self.start, self.ende = start, ende
        self.bestand = 0

    def process(self, e: Ereignis):
        if e.reader == self.start:
            self.bestand += 1
        elif e.reader == self.ende:
            self.bestand -= 1
        else:
            return []
        return [("wip_naiv", {"value": self.bestand, "ts": iso(e.ts)})]

    def tick(self, jetzt: float):
        return []


def main():
    p = basis_argumente(__doc__.splitlines()[0])
    p.add_argument("--timeout", type=float, default=120.0,
                   help="Platine gilt nach x s ohne Auslauf-Lesung als verloren (0 = nie)")
    p.add_argument("--naiv", action="store_true",
                   help="einfacher Zähler wie auf der Folie (schreibt kpi/wip_naiv)")
    args = p.parse_args()
    if args.naiv:
        run(lambda: BestandNaiv(args.start, args.ende), args)
    else:
        run(lambda: Bestand(args.start, args.ende, args.dedup, args.timeout), args)


if __name__ == "__main__":
    main()
