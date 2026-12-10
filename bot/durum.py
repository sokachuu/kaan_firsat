"""Botun hafızası: fiyat geçmişi, gönderilen fırsatlar, sayaçlar.

veri/durum.json.gz dosyasında tutulur. Telegram sohbet kimliği, proje herkese açık olduğu için
Telegram anahtarından türetilen bir şifreyle saklanır.
"""
import base64
import gzip
import hashlib
import json
import os
import statistics
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .ortak import gun_farki, gun_no, gunler_once, gunluk_seri, log

SURUM = 1
GECMIS_TUTMA_GUN = 400     # bu kadar gündür görülmeyen ürünün geçmişi silinir
EN_FAZLA_URUN = 25000


def _anahtar(token):
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("firsat-botu:" + token).encode()).digest()))


class Durum:
    def __init__(self, klasor, token=""):
        self.klasor = Path(klasor)
        self.dosya = self.klasor / "durum.json.gz"
        self.token = token or ""
        self.v = {}
        self.yeni = True

    # ------------------------------------------------------------ dosya
    def yukle(self):
        try:
            with gzip.open(self.dosya, "rt", encoding="utf-8") as f:
                self.v = json.load(f)
            self.yeni = False
        except FileNotFoundError:
            self.v = {}
        except Exception as e:
            log("durum dosyası okunamadı, sıfırdan başlanıyor:", e)
            self.v = {}
        self.v.setdefault("surum", SURUM)
        for k in ("urunler", "akakce", "gonderilen", "gunluk", "saglik", "rotasyon", "dogrulama", "bilgi"):
            self.v.setdefault(k, {})
        return self

    def kaydet(self):
        self.klasor.mkdir(parents=True, exist_ok=True)
        gecici = self.dosya.with_suffix(".tmp")
        with gzip.open(gecici, "wt", encoding="utf-8") as f:
            json.dump(self.v, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(gecici, self.dosya)

    def yedek_iste(self):
        self.klasor.mkdir(parents=True, exist_ok=True)
        (self.klasor / ".yedekle").write_text("1")

    # ------------------------------------------------------------ sahip (Telegram sohbeti)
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

    # ------------------------------------------------------------ fiyat geçmişi
    def fiyat_kaydet(self, anahtar, fiyat, bugun=None, **bilgi):
        """Günlük en düşük fiyatı değişim noktaları olarak tutar: g = [[gün, fiyat], ...]."""
        if not fiyat or fiyat <= 0:
            return
        bugun = bugun or gun_no()
        u = self.v["urunler"].setdefault(anahtar, {"g": []})
        g = u["g"]
        fiyat = round(float(fiyat), 2)
        if g and g[-1][0] == bugun:
            g[-1][1] = min(g[-1][1], fiyat)
            if len(g) >= 2 and g[-2][1] == g[-1][1]:
                g.pop()
        elif not g or g[-1][1] != fiyat:
            g.append([bugun, fiyat])
        u["s"] = bugun
        u.setdefault("i", bugun)          # ilk görüldüğü gün
        for k, val in bilgi.items():
            if val is not None:
                u[k] = val

    def gecmis_ozeti(self, anahtar, gun_sayisi, bugun=None, haric_bugun=False):
        """Son `gun_sayisi` günün özeti -> {'kapsam', 'en_dusuk', 'ortanca', 'en_yuksek'} ya da None.

        Ortanca, günlere göre ağırlıklıdır (ürünün çoğu gün hangi fiyatta durduğu = "normal fiyat").
        haric_bugun=True ise bugünkü fiyat hesaba katılmaz (bugünün fiyatını geçmişle kıyaslamak için).
        """
        u = self.v["urunler"].get(anahtar)
        if not u or not u.get("g"):
            return None
        bugun = bugun or gun_no()
        ilk = u.get("i") or u["g"][0][0]
        sinir = max(gunler_once(gun_sayisi, bugun), ilk)
        son_gun = gunler_once(1, bugun) if haric_bugun else bugun
        seri = gunluk_seri(u["g"], sinir, son_gun)
        if not seri:
            return None
        return {"kapsam": min(gun_farki(ilk, son_gun) + 1, gun_sayisi), "en_dusuk": min(seri),
                "ortanca": statistics.median(seri), "en_yuksek": max(seri), "gun": len(seri)}

    # ------------------------------------------------------------ gönderilenler ve sayaçlar
    def daha_once_gonderildi(self, anahtar, fiyat, bugun=None):
        """Aynı ürün 7 gün içinde gönderildiyse ve fiyat en az %5 daha düşmediyse True."""
        k = self.v["gonderilen"].get(anahtar)
        if not k:
            return False
        bugun = bugun or gun_no()
        if gun_farki(k["g"], bugun) >= 7:
            return False
        return fiyat > k["p"] * 0.95

    def gonderildi(self, anahtar, fiyat, bugun=None):
        bugun = bugun or gun_no()
        self.v["gonderilen"][anahtar] = {"g": bugun, "p": round(float(fiyat), 2)}
        gs = self.v["gunluk"].setdefault(str(bugun), {"gonderilen": 0})
        gs["gonderilen"] = gs.get("gonderilen", 0) + 1
        self.v["bilgi"]["toplam_gonderilen"] = self.v["bilgi"].get("toplam_gonderilen", 0) + 1

    def bugun_gonderilen(self, bugun=None):
        return self.v["gunluk"].get(str(bugun or gun_no()), {}).get("gonderilen", 0)

    def gunluk_say(self, ne, n=1, bugun=None):
        gs = self.v["gunluk"].setdefault(str(bugun or gun_no()), {"gonderilen": 0})
        gs[ne] = gs.get(ne, 0) + n

    # ------------------------------------------------------------ doğrulama önbelleği
    def dogrulama_al(self, anahtar, fiyat, bugun=None):
        """Aynı fiyatla son 3 günde elenmiş bir ürünü tekrar açmamak için."""
        d = self.v["dogrulama"].get(anahtar)
        if not d:
            return None
        bugun = bugun or gun_no()
        if gun_farki(d["g"], bugun) >= 3 or fiyat < d["p"] * 0.98:
            return None
        return d

    def dogrulama_yaz(self, anahtar, fiyat, sonuc, bugun=None):
        self.v["dogrulama"][anahtar] = {"g": bugun or gun_no(), "p": round(float(fiyat), 2), "s": sonuc[:120]}

    # ------------------------------------------------------------ site sağlığı
    def saglik(self, kaynak, basarili, hata_metni=""):
        s = self.v["saglik"].setdefault(kaynak, {"ardisik_hata": 0, "uyarildi": False})
        if basarili:
            geri_geldi = s.get("uyarildi", False)
            s.update({"ardisik_hata": 0, "uyarildi": False, "son_basari": gun_no()})
            return "geri_geldi" if geri_geldi else None
        s["ardisik_hata"] = s.get("ardisik_hata", 0) + 1
        s["son_hata"] = hata_metni[:200]
        if s["ardisik_hata"] >= 6 and not s.get("uyarildi"):
            s["uyarildi"] = True
            return "uyar"
        return None

    # ------------------------------------------------------------ temizlik
    def temizle(self, bugun=None):
        bugun = bugun or gun_no()
        urunler = self.v["urunler"]
        for k in [k for k, u in urunler.items() if gun_farki(u.get("s", bugun), bugun) > GECMIS_TUTMA_GUN]:
            del urunler[k]
        if len(urunler) > EN_FAZLA_URUN:
            for k, _ in sorted(urunler.items(), key=lambda kv: kv[1].get("s", 0))[: len(urunler) - EN_FAZLA_URUN]:
                del urunler[k]
        sinir = gunler_once(200, bugun)
        for k, u in urunler.items():   # 200 günden eski değişim noktalarını tek noktaya indir
            g = u.get("g") or []
            eski = [p for p in g if p[0] < sinir]
            if len(eski) > 1:
                u["g"] = [eski[-1]] + [p for p in g if p[0] >= sinir]
        for kume, gun in (("gonderilen", 60), ("dogrulama", 7), ("akakce", 45)):
            d = self.v[kume]
            for k in [k for k, x in d.items() if gun_farki(x.get("g", bugun), bugun) > gun]:
                del d[k]
        gunler = sorted(self.v["gunluk"].keys())
        for k in gunler[:-40]:
            del self.v["gunluk"][k]
