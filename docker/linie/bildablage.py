"""Bildablage für das Claim-Check-Muster.

Große Daten (AOI-Bilder) gehen nicht über MQTT, sondern in einen Speicher.
Über MQTT geht nur ein Verweis darauf:

    {"uuid": "04A3F2B1", "io": false, "bild": "s3://aoi/bochum/linie3/....png"}

Zwei Varianten:
    MinIO / S3   --minio host:port  (Zugang aus MINIO_USER / MINIO_PASSWORD)
    Ordner       --ablage ORDNER    (lokal, ohne Docker; Verweis file://...)
"""

from __future__ import annotations

import os


class OrdnerAblage:
    def __init__(self, ordner: str):
        self.ordner = os.path.abspath(ordner)

    def speichern(self, schluessel: str, daten: bytes, typ: str) -> str:
        pfad = os.path.join(self.ordner, schluessel)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "wb") as f:
            f.write(daten)
        return f"file://{pfad}"


class MinioAblage:
    """S3-kompatibler Objektspeicher (MinIO im Docker-Stack, ginge auch mit AWS S3)."""

    def __init__(self, endpunkt: str, user: str, passwort: str, bucket: str = "aoi"):
        import boto3
        url = endpunkt if "://" in endpunkt else f"http://{endpunkt}"
        self.client = boto3.client("s3", endpoint_url=url, aws_access_key_id=user,
                                   aws_secret_access_key=passwort, region_name="us-east-1")
        self.bucket = bucket
        self._bereit = False

    def speichern(self, schluessel: str, daten: bytes, typ: str) -> str:
        if not self._bereit:
            vorhanden = [b["Name"] for b in self.client.list_buckets().get("Buckets", [])]
            if self.bucket not in vorhanden:
                self.client.create_bucket(Bucket=self.bucket)
            self._bereit = True
        self.client.put_object(Bucket=self.bucket, Key=schluessel, Body=daten, ContentType=typ)
        return f"s3://{self.bucket}/{schluessel}"


def ablage_aus(args):
    if getattr(args, "minio", None):
        return MinioAblage(args.minio, os.environ.get("MINIO_USER", "minio"),
                           os.environ.get("MINIO_PASSWORD", ""),
                           os.environ.get("MINIO_BUCKET", "aoi"))
    return OrdnerAblage(getattr(args, "ablage", None) or "daten/aoi_bilder")
