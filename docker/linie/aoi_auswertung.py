#!/usr/bin/env python3
"""AOI-Auswertung: misst die Lage der drei Steine im Kamerabild.

Einfachste Bildverarbeitung, bewusst ohne OpenCV:
  1. Bild nach HSV, gesättigte Pixel = Stein (die Palette ist weiß)
  2. Farbton trennt gelb / grün / blau
  3. Schwerpunkt = Position, zweite Momente = Verdrehung
  4. Vergleich mit dem Referenzbild (Soll-Lage) -> Abweichung in mm und Grad

Live:    abonniert <prefix>/aoi/bild     (Modus "zentral": Bild auswerten) und
                   <prefix>/aoi/ergebnis (Modus "edge"/"hybrid": schon ausgewertet)
         und sendet je Platine
           <linie>/kpi/aoi_abweichung   {"value": mm, "stein": "gelb", ...}  (je Stein)
           <linie>/kpi/aoi_nio          {"value": 0|1, "grund": ...}
Datei:   aoi_auswertung.py --bild foto.jpg   (eine Messung ausgeben)
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image

HIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aoi")

# Farbton in Pillow-HSV (0..255)
FARBTON = {"gelb": (25, 55), "gruen": (70, 110), "blau": (135, 175)}
MIN_SAETTIGUNG = 60
MIN_FLAECHE = 2500          # Pixel; kleiner = Stein fehlt


def messen(bild: Image.Image, roi=None) -> dict:
    """-> farbe: {"x", "y", "winkel", "flaeche"} oder None (nicht gefunden)."""
    hsv = np.asarray(bild.convert("RGB").convert("HSV"))
    h, s = hsv[..., 0].astype(int), hsv[..., 1]
    maske = s > MIN_SAETTIGUNG
    if roi:                                  # nur innerhalb der Palette suchen
        innen = np.zeros_like(maske)
        x0, y0, x1, y1 = roi
        innen[y0 + 10:y1 - 10, x0 + 10:x1 - 10] = True
        maske &= innen
    ergebnis = {}
    for farbe, (lo, hi) in FARBTON.items():
        m = maske & (h >= lo) & (h <= hi)
        ys, xs = np.nonzero(m)
        if len(xs) < MIN_FLAECHE:
            ergebnis[farbe] = None
            continue
        cx, cy = xs.mean(), ys.mean()
        # Hauptachse aus den zweiten Momenten (Grad, gegen den Uhrzeigersinn)
        mxx, myy = ((xs - cx) ** 2).mean(), ((ys - cy) ** 2).mean()
        mxy = ((xs - cx) * (ys - cy)).mean()
        winkel = -math.degrees(0.5 * math.atan2(2 * mxy, mxx - myy))
        ergebnis[farbe] = {"x": round(float(cx), 1), "y": round(float(cy), 1),
                           "winkel": round(winkel, 1), "flaeche": int(len(xs))}
    return ergebnis


def winkel_diff(a: float, b: float) -> float:
    """Differenz zweier Achsen-Winkel (Periode 180°)."""
    return (a - b + 90) % 180 - 90


class Auswertung:
    def __init__(self, toleranz_mm: float, toleranz_grad: float):
        with open(os.path.join(HIER, "soll.json")) as f:
            soll = json.load(f)
        self.mm = soll["mm_pro_px"]
        self.roi = soll["palette"]
        self.groesse = soll["bild"]
        self.referenz = soll["referenz"]     # Messung am Referenzbild (IO)
        self.tol_mm, self.tol_grad = toleranz_mm, toleranz_grad

    def bewerten(self, bild: Image.Image) -> dict:
        if list(bild.size) != self.groesse:      # hochauflösendes Kamerabild
            bild = bild.convert("RGB").resize(self.groesse, Image.BILINEAR)
        ist = messen(bild, self.roi)
        steine, gruende = {}, []
        for farbe, ref in self.referenz.items():
            m = ist.get(farbe)
            if m is None:
                steine[farbe] = None
                gruende.append(f"{farbe} fehlt")
                continue
            dx = (m["x"] - ref["x"]) * self.mm
            dy = (m["y"] - ref["y"]) * self.mm
            dw = winkel_diff(m["winkel"], ref["winkel"])
            ab = math.hypot(dx, dy)
            steine[farbe] = {"dx_mm": round(dx, 2), "dy_mm": round(dy, 2),
                             "abweichung_mm": round(ab, 2), "winkel": round(dw, 1)}
            if ab > self.tol_mm:
                gruende.append(f"{farbe} versetzt ({ab:.1f} mm)")
            if abs(dw) > self.tol_grad:
                gruende.append(f"{farbe} verdreht ({dw:.0f}°)")
        return {"io": not gruende, "gruende": gruende, "steine": steine}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(__doc__.splitlines()[2:]))
    p.add_argument("--broker", default=os.environ.get("BROKER", "localhost"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "1883")))
    p.add_argument("--prefix", default=os.environ.get("PREFIX", "ruhrplatine/+/+"))
    p.add_argument("--toleranz", type=float, default=1.5, help="zulässiger Versatz in mm")
    p.add_argument("--toleranz-winkel", type=float, default=10.0,
                   help="zulässige Verdrehung in Grad")
    p.add_argument("--bild", help="nur diese Bilddatei auswerten")
    p.add_argument("--speichern", metavar="ORDNER", help="NIO-Bilder hier ablegen")
    p.add_argument("-q", "--quiet", action="store_true")
    args = p.parse_args()

    a = Auswertung(args.toleranz, args.toleranz_winkel)
    if args.bild:
        print(json.dumps(a.bewerten(Image.open(args.bild)), indent=2, ensure_ascii=False))
        return

    import paho.mqtt.client as mqtt
    topic_in = f"{args.prefix}/aoi/bild"
    topic_erg = f"{args.prefix}/aoi/ergebnis"

    def on_connect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe([(topic_in, 1), (topic_erg, 1)])
            print(f"AOI-Auswertung: {topic_in}, {topic_erg}", file=sys.stderr, flush=True)

    def on_message(client, userdata, msg):
        bild = None
        try:
            d = json.loads(msg.payload)
            if msg.topic.endswith("/aoi/ergebnis"):          # Edge hat schon gerechnet
                r = {"io": d["io"], "gruende": d.get("gruende", []), "steine": d["steine"]}
                quelle = "edge"
            else:                                            # wir rechnen zentral
                bild = Image.open(io.BytesIO(base64.b64decode(d["bild"])))
                r = a.bewerten(bild)
                quelle = "zentral"
        except (ValueError, KeyError, OSError) as err:
            print(f"unlesbare Nachricht auf {msg.topic}: {err}", file=sys.stderr)
            return
        linie = msg.topic.rsplit("/aoi/", 1)[0]
        basis = {"uuid": d.get("uuid"), "time": d.get("time"), "quelle": quelle}
        for farbe, s in r["steine"].items():
            if s is not None:
                client.publish(f"{linie}/kpi/aoi_abweichung",
                               json.dumps({**basis, "value": s["abweichung_mm"],
                                           "stein": farbe, "winkel": s["winkel"]}))
        client.publish(f"{linie}/kpi/aoi_nio", json.dumps(
            {**basis, "value": 0 if r["io"] else 1, "grund": ", ".join(r["gruende"]),
             "bild": d.get("bild") if quelle == "edge" else None}))
        if not r["io"] and args.speichern and bild is not None:
            os.makedirs(args.speichern, exist_ok=True)
            bild.save(os.path.join(args.speichern, f"{d.get('time')}_{d.get('uuid')}.jpg"))
        if not args.quiet:
            print(linie, d.get("uuid"), quelle, len(msg.payload), "Byte",
                  "IO" if r["io"] else "NIO " + ", ".join(r["gruende"]),
                  d.get("bild", "") if quelle == "edge" else "", flush=True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect_async(args.broker, args.port)
    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
