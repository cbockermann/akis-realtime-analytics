#!/usr/bin/env python3
"""Einmalig: Bildbausteine für die simulierte AOI-Kamera erzeugen.

Quelle sind die Fotos der LEGO-Linie in aoi/fotos/:
  linie_palette_leer.webp   Übersicht mit leerer Palette -> Hintergrund
  aoi_io.webp               Kamerabild einer guten Platine -> Steine + Soll-Lage

Ergebnis (linie/aoi/):
  palette.png               leere Palette im Bildausschnitt der Kamera
  gruen.png, gelb.png, blau.png   Steine mit Transparenz
  soll.json                 Soll-Lage der Steine (Pixel) und Maßstab

Braucht opencv-python, Pillow, numpy -- nur hier, nicht im Generator.
    python3 linie/aoi/erzeuge_assets.py      (im Ordner docker/)
"""

import json
import os

import cv2
import numpy as np
from PIL import Image

HIER = os.path.dirname(os.path.abspath(__file__))
FOTOS = os.path.join(HIER, "fotos")

# Palette im Kamerabild (aoi_io.webp, 790x685) und im Übersichtsfoto (2000x1125)
PAL_IO = (73, 110, 650, 560)          # x0, y0, x1, y1
PAL_LEER = (790, 392, 1288, 782)

# Ein 2x4-Stein ist 15,8 mm breit; im Kamerabild ca. 75 px
MM_PRO_PX = 15.8 / 75.0


def hintergrund():
    io = Image.open(os.path.join(FOTOS, "aoi_io.webp"))
    leer = Image.open(os.path.join(FOTOS, "linie_palette_leer.webp")).convert("RGB")
    W, H = io.size
    # Ausschnitt so wählen, dass die Palette dort liegt, wo sie im Kamerabild liegt
    s = (PAL_LEER[2] - PAL_LEER[0]) / (PAL_IO[2] - PAL_IO[0])
    x0 = PAL_LEER[0] - PAL_IO[0] * s
    y0 = PAL_LEER[1] - PAL_IO[1] * s
    box = (round(x0), round(y0), round(x0 + W * s), round(y0 + H * s))
    bild = leer.crop(box).resize((W, H), Image.LANCZOS)
    # Helligkeit an das Kamerabild angleichen (Innenfläche der Palette)
    a = np.asarray(io.convert("RGB"), np.float32)[140:200, 110:620].reshape(-1, 3)
    b = np.asarray(bild, np.float32)[140:200, 110:620].reshape(-1, 3)
    faktor = np.median(a, 0) / np.median(b, 0)
    bild = np.clip(np.asarray(bild, np.float32) * faktor, 0, 255).astype(np.uint8)
    Image.fromarray(bild).save(os.path.join(HIER, "palette.png"))


def steine():
    io = np.asarray(Image.open(os.path.join(FOTOS, "aoi_io.webp")).convert("RGB"))
    hsv = cv2.cvtColor(io, cv2.COLOR_RGB2HSV)
    innen = np.zeros(hsv.shape[:2], np.uint8)
    innen[PAL_IO[1] + 10:PAL_IO[3] - 10, PAL_IO[0] + 10:PAL_IO[2] - 10] = 1
    maske = ((hsv[..., 1] > 60) & (innen > 0)).astype(np.uint8)
    maske = cv2.morphologyEx(maske, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(maske)

    soll = {"mm_pro_px": MM_PRO_PX, "bild": [io.shape[1], io.shape[0]],
            "palette": list(PAL_IO), "steine": {}}
    for i in range(1, n):
        x, y, w, h, flaeche = st[i]
        if flaeche < 3000:
            continue
        r, g, b = io[lab == i].mean(0)
        farbe = "blau" if b > r and b > g else ("gelb" if r > 150 and g > 150 else "gruen")
        m = (lab == i).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        # Löcher füllen (Glanzlichter)
        konturen, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        m = np.zeros_like(m)
        cv2.drawContours(m, konturen, -1, 1, -1)
        rand = 6
        y0, y1, x0, x1 = y - rand, y + h + rand, x - rand, x + w + rand
        alpha = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 0.8)[y0:y1, x0:x1]
        rgba = np.dstack([io[y0:y1, x0:x1], (alpha * 255).astype(np.uint8)])
        Image.fromarray(rgba, "RGBA").save(os.path.join(HIER, f"{farbe}.png"))
        cy, cx = np.argwhere(m).mean(0)
        soll["steine"][farbe] = {"x": round(float(cx), 1), "y": round(float(cy), 1),
                                 "ecke": [int(x0), int(y0)]}
        print(farbe, soll["steine"][farbe])

    with open(os.path.join(HIER, "soll.json"), "w") as f:
        json.dump(soll, f, indent=2)


def referenz():
    """Referenzbild (alle Steine in Soll-Lage) einmal vermessen -> soll.json."""
    import sys
    sys.path.insert(0, os.path.join(HIER, ".."))
    from aoi_auswertung import messen
    from aoi_bild import AOIKamera
    k = AOIKamera()
    bild = Image.open(__import__("io").BytesIO(
        k.bild({f: (0, 0, 0) for f in ("gruen", "gelb", "blau")})))
    pfad = os.path.join(HIER, "soll.json")
    with open(pfad) as f:
        soll = json.load(f)
    soll["referenz"] = messen(bild, soll["palette"])
    print("Referenz", soll["referenz"])
    with open(pfad, "w") as f:
        json.dump(soll, f, indent=2)


if __name__ == "__main__":
    hintergrund()
    steine()
    referenz()
