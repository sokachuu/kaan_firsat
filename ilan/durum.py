"""Botun hafızası. Depo herkese açık olduğu için dosyanın TAMAMI bot anahtarıyla şifrelenir."""
import base64
import gzip
import hashlib
import json
import os
import time
from datetime import date
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from bot.ortak import sade

from .profil import Profil

ILAN_TUTMA = 120 * 86400       # görülen ilanlar 120 gün hatırlanır
ELENME_TUTMA = 30 * 86400      # "neden elendi" sayımı son 30 günü gösterir
GUNSUZ_TUTMA = 21 * 86400      # son günü okunamayan ilan açık listesinde en fazla bu kadar durur
OSYM_TUTMA = 400 * 86400       # KPSS dönemleri bir yıldan biraz fazla hatırlanır


def _kilit(token):
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("kamu-ilan:" + token).encode()).digest()))


class Durum:
    def __init__(self, klasor, token):
        self.klasor = Path(klasor)
        self.dosya = self.klasor / "durum.bin"
        self.token = token
        self.v = {}

    def yukle(self):
        try:
            self.v = json.loads(gzip.decompress(_kilit(self.token).decrypt(self.dosya.read_bytes())))
        except FileNotFoundError:
            self.v = {}
        except (InvalidToken, OSError, ValueError):
            self.v = {}
        for k, bos in (("ilan", {}), ("acik", []), ("imza", {}), ("kaynak", {}), ("elenme", []), ("hafta", {}),
                       ("acilmayan", {}), ("osym", {})):
            self.v.setdefault(k, bos)
        return self

    def kaydet(self):
        self.klasor.mkdir(parents=True, exist_ok=True)
        gecici = self.dosya.with_suffix(".tmp")
        ham = gzip.compress(json.dumps(self.v, ensure_ascii=False, separators=(",", ":")).encode())
        gecici.write_bytes(_kilit(self.token).encrypt(ham))
        os.replace(gecici, self.dosya)

    # ------------------------------------------------------------ profil
    @property
    def profil(self):
        return Profil.sozlukten(self.v.get("profil"))

    def profil_kaydet(self, profil):
        self.v["profil"] = profil.sozluk()

    # ------------------------------------------------------------ ilanlar
    def biliniyor(self, kaynak, kimlik):
        return f"{kaynak}:{kimlik}" in self.v["ilan"]

    def isaretle(self, kaynak, kimlik, karar, kurum="", an=None):
        self.v["ilan"][f"{kaynak}:{kimlik}"] = {"d": karar, "t": int(an or time.time()), "k": sade(kurum)[:90]}

    def uymayan_kurum_mu(self, kurum, an=None):
        """Bu kurumun son iki ayda şartları tutmayan bir ilanı görülmüş mü (süre uzatımı onunla ilgilidir)."""
        an, kurum = an or time.time(), sade(kurum)
        return any(kurum in x.get("k", "") for x in self.v["ilan"].values()
                   if kurum and x.get("d") in ("elendi", "ust", "gecmis") and an - x.get("t", 0) < 60 * 86400)

    def yeniden_bak(self):
        """Bilgiler değişince: şartı tutmadığı için elenmiş ilanlar yeniden değerlendirilsin."""
        self.v["ilan"] = {k: x for k, x in self.v["ilan"].items() if x.get("d") != "elendi"}
        self.v["imza"] = {k: x for k, x in self.v["imza"].items() if x.get("d") != "elendi"}
        self.hemen_tara()

    def hemen_tara(self):
        self.v["son_tam"] = 0
        for k in self.v["kaynak"].values():
            k["iyi"] = 0

    def acik_ekle(self, kayit, an=None):
        kayit.setdefault("t", int(an or time.time()))
        self.v["acik"] = [a for a in self.v["acik"] if a["k"] != kayit["k"]] + [kayit]

    def acik_ilanlar(self, bugun=None):
        bugun = (bugun or date.today()).isoformat()
        return sorted((a for a in self.v["acik"] if not a.get("son") or a["son"] >= bugun),
                      key=lambda a: a.get("son") or "9999")

    def elendi_say(self, kodlar, an=None):
        an = int(an or time.time())
        self.v["elenme"] += [[an, k] for k in kodlar]

    def temizle(self, an=None):
        an = int(an or time.time())
        self.v["ilan"] = {k: x for k, x in self.v["ilan"].items() if an - x.get("t", 0) < ILAN_TUTMA}
        self.v["imza"] = {k: x for k, x in self.v["imza"].items() if an - x.get("t", 0) < ILAN_TUTMA}
        self.v["elenme"] = [x for x in self.v["elenme"] if an - x[0] < ELENME_TUTMA]
        o = self.v["osym"]
        o["donem"] = {k: x for k, x in o.get("donem", {}).items() if an - x.get("t", 0) < OSYM_TUTMA}
        if len(o.get("gecmis", {})) > 4:
            o["gecmis"] = dict(sorted(o["gecmis"].items(), key=lambda x: [int(p) for p in x[0].split("/")])[-4:])
        sinir = date.fromtimestamp(an - 3 * 86400).isoformat()
        self.v["acik"] = [a for a in self.v["acik"]
                          if (a["son"] >= sinir if a.get("son") else an - a.get("t", 0) < GUNSUZ_TUTMA)][-200:]
