"""Botun hafızası (fb_veri/durum.json.gz): sahip, görülen ve gönderilen haberler, kaynakların durumu."""
import base64
import gzip
import hashlib
import json
import os
import time
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

GORULEN_TUTMA = 4 * 86400        # görülen haberler 4 gün hatırlanır
GONDERILEN_TUTMA = 2 * 86400     # aynı haber kontrolü için gönderilenler 2 gün hatırlanır


def _anahtar(token):
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("fb-haber:" + token).encode()).digest()))


class Durum:
    def __init__(self, klasor, token=""):
        self.klasor = Path(klasor)
        self.dosya = self.klasor / "durum.json.gz"
        self.token = token or ""
        self.v = {}
        self.yeni = True

    def yukle(self):
        try:
            with gzip.open(self.dosya, "rt", encoding="utf-8") as f:
                self.v = json.load(f)
            self.yeni = False
        except FileNotFoundError:
            self.v = {}
        except (OSError, ValueError):
            self.v = {}
        for k, varsayilan in (("gorulen", {}), ("gonderilen", []), ("kaynak", {}), ("gunluk", {})):
            self.v.setdefault(k, varsayilan)
        return self

    def kaydet(self):
        self.klasor.mkdir(parents=True, exist_ok=True)
        gecici = self.dosya.with_suffix(".tmp")
        with gzip.open(gecici, "wt", encoding="utf-8") as f:
            json.dump(self.v, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(gecici, self.dosya)

    # ------------------------------------------------------------ sahip (şifreli)
    def sahip(self):
        sifreli = self.v.get("sahip")
        if not sifreli or not self.token:
            return None
        try:
            return int(_anahtar(self.token).decrypt(sifreli.encode()).decode())
        except (InvalidToken, ValueError):
            return None

    def sahip_ata(self, sohbet_id):
        self.v["sahip"] = _anahtar(self.token).encrypt(str(sohbet_id).encode()).decode()

    # ------------------------------------------------------------ haberler
    def goruldu_mu(self, anahtar):
        return anahtar in self.v["gorulen"]

    def gorduk(self, anahtar, an=None):
        self.v["gorulen"][anahtar] = int(an or time.time())

    def gonderildi(self, anahtar, kokler, kaynak, an=None):
        an = int(an or time.time())
        self.gorduk(anahtar, an)
        self.v["gonderilen"].append({"k": sorted(kokler), "t": an, "s": kaynak})

    def son_gonderilenler(self, saniye, an=None):
        sinir = int(an or time.time()) - saniye
        return [g for g in self.v["gonderilen"] if g.get("t", 0) >= sinir]

    def gunluk_say(self, gun, n=1):
        self.v["gunluk"][str(gun)] = self.v["gunluk"].get(str(gun), 0) + n

    def temizle(self, an=None):
        an = int(an or time.time())
        self.v["gorulen"] = {k: t for k, t in self.v["gorulen"].items() if an - t < GORULEN_TUTMA}
        self.v["gonderilen"] = [g for g in self.v["gonderilen"] if an - g.get("t", 0) < GONDERILEN_TUTMA]
        gunler = sorted(self.v["gunluk"])
        for g in gunler[:-14]:
            self.v["gunluk"].pop(g, None)
