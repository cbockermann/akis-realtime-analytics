"""Simulierte AOI-Kamera: setzt die drei Steine mit Abweichung auf die leere Palette.

    from aoi_bild import AOIKamera
    kamera = AOIKamera()
    jpeg = kamera.bild({"gruen": (0.4, -0.2, 3.0), "gelb": None, "blau": (0, 0, 0)})

Pro Stein: (dx_mm, dy_mm, winkel_grad) relativ zur Soll-Lage, None = Stein fehlt.
Die Bildbausteine liegen in aoi/ (erzeugt mit aoi/erzeuge_assets.py aus den
Fotos der LEGO-Linie). Braucht nur Pillow.
"""

from __future__ import annotations

import io
import json
import os
import random

from PIL import Image, ImageEnhance, ImageFilter

HIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aoi")
FARBEN = ("gruen", "gelb", "blau")


class AOIKamera:
    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        with open(os.path.join(HIER, "soll.json")) as f:
            self.soll = json.load(f)
        self.mm_pro_px = self.soll["mm_pro_px"]
        self.palette = Image.open(os.path.join(HIER, "palette.png")).convert("RGB")
        self.steine = {}
        for farbe in FARBEN:
            s = Image.open(os.path.join(HIER, f"{farbe}.png")).convert("RGBA")
            schatten = Image.new("RGBA", s.size, (40, 45, 60, 0))
            schatten.putalpha(s.getchannel("A").point(lambda a: int(a * 0.28)))
            self.steine[farbe] = (s, schatten)

    def bild(self, lage: dict, qualitaet: int = 85) -> bytes:
        """lage: farbe -> (dx_mm, dy_mm, winkel_grad) oder None. Liefert JPEG-Bytes."""
        return self.kodieren(self.rendern(lage), "jpeg", qualitaet=qualitaet)

    def rendern(self, lage: dict) -> Image.Image:
        """Bild in Grundauflösung (790x685) -- das sieht der Edge-Knoten."""
        bild = self.palette.copy()
        for farbe in FARBEN:
            wert = lage.get(farbe)
            if wert is None:
                continue
            dx, dy, winkel = wert
            stein, schatten = self.steine[farbe]
            soll = self.soll["steine"][farbe]
            cx = soll["x"] + dx / self.mm_pro_px
            cy = soll["y"] + dy / self.mm_pro_px
            for ebene, versatz, unschaerfe in ((schatten, (-9, 5), 6), (stein, (0, 0), 0)):
                e = ebene.rotate(winkel, resample=Image.BICUBIC, expand=True)
                if unschaerfe:
                    e = e.filter(ImageFilter.GaussianBlur(unschaerfe))
                x = round(cx - e.size[0] / 2 + versatz[0])
                y = round(cy - e.size[1] / 2 + versatz[1])
                bild.paste(e, (x, y), e)
        # Kamera: leicht schwankende Belichtung
        return ImageEnhance.Brightness(bild).enhance(self.rng.uniform(0.97, 1.03))

    def kodieren(self, bild: Image.Image, fmt: str = "jpeg", skalierung: float = 1.0,
                 qualitaet: int = 85) -> bytes:
        """Bild zum Verschicken. skalierung > 1 und fmt="png" ergeben die Datenmenge
        einer echten AOI-Kamera (2,5 -> ca. 2000x1700 px, verlustfrei, 5-8 MB)."""
        if skalierung != 1.0:
            gross = (round(bild.size[0] * skalierung), round(bild.size[1] * skalierung))
            bild = bild.resize(gross, Image.BILINEAR)
            if fmt == "png":                     # Sensorrauschen: macht PNG realistisch groß
                import numpy as np
                a = np.asarray(bild, np.int16)
                a += np.random.default_rng(self.rng.getrandbits(32)).integers(
                    -1, 2, a.shape, dtype=np.int16)
                bild = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        puffer = io.BytesIO()
        if fmt == "png":
            bild.save(puffer, "PNG", compress_level=1)
        else:
            bild.save(puffer, "JPEG", quality=qualitaet)
        return puffer.getvalue()


if __name__ == "__main__":
    # Beispielbilder: python3 aoi_bild.py <zielordner>
    import sys
    ziel = sys.argv[1] if len(sys.argv) > 1 else "."
    k = AOIKamera(random.Random(1))
    beispiele = {
        "io": {"gruen": (0, 0, 0), "gelb": (0, 0, 0), "blau": (0, 0, 0)},
        "drift": {"gruen": (1.8, -1.2, 6), "gelb": (2.1, -0.9, -4), "blau": (1.5, -1.6, 9)},
        "nio_fehlt": {"gruen": (0.2, 0.1, 1), "gelb": None, "blau": (-0.3, 0.2, -2)},
    }
    for name, lage in beispiele.items():
        with open(os.path.join(ziel, f"aoi_{name}.jpg"), "wb") as f:
            f.write(k.bild(lage))
