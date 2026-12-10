"""İnternet istekleri: tarayıcı gibi görünen bağlantı, siteyi yormayan bekleme, engel tespiti.

Bot hiçbir koruma sistemini aşmaya çalışmaz: bir site "robot musun" sayfası gösterirse
o turda o siteyi bırakır ve sonraki turda tekrar dener.
"""
import random
import time
from urllib.parse import urlparse

from curl_cffi import requests as creq

from .ortak import log

ENGEL_IZLERI = (
    "just a moment...", "attention required", "cf-chl", "challenge-platform", "cf-browser-verification",
    "sorry, you have been blocked", "g-recaptcha", "hcaptcha", "captcha-delivery", "px-captcha",
    "robot olmadığınızı", "güvenlik doğrulaması", "access denied", "request unsuccessful",
)


class Engel(Exception):
    """Site otomatik erişimi engelledi (403/robot sayfası)."""


class AgHatasi(Exception):
    """Bağlantı kurulamadı ya da site hata döndürdü."""


def engel_sayfasi_mi(metin):
    bas = (metin or "")[:6000].lower()
    return any(iz in bas for iz in ENGEL_IZLERI)


class Istemci:
    def __init__(self, bekleme=(1.2, 2.6), taklit="chrome"):
        self.bekleme = bekleme
        self.taklit = taklit
        self._oturumlar = {}
        self._son = {}
        self.sayac = {}

    def _oturum(self, host):
        s = self._oturumlar.get(host)
        if s is None:
            s = creq.Session(impersonate=self.taklit)
            self._oturumlar[host] = s
        return s

    def _say(self, host, ne):
        d = self.sayac.setdefault(host, {"istek": 0, "basarili": 0, "engel": 0, "hata": 0})
        d[ne] = d.get(ne, 0) + 1

    def _bekle(self, host):
        gecen = time.time() - self._son.get(host, 0)
        hedef = random.uniform(*self.bekleme)
        if gecen < hedef:
            time.sleep(hedef - gecen)
        self._son[host] = time.time()

    def get(self, url, *, basliklar=None, cerezler=None, parametreler=None, zaman_asimi=25,
            deneme=2, yonlendir=True, engel_kontrol=True):
        host = urlparse(url).hostname or "?"
        son_hata = None
        for i in range(deneme + 1):
            self._bekle(host)
            self._say(host, "istek")
            try:
                r = self._oturum(host).get(url, headers=basliklar, cookies=cerezler, params=parametreler,
                                           timeout=zaman_asimi, allow_redirects=yonlendir)
            except Exception as e:  # bağlantı hatası: oturumu yenileyip tekrar dene
                son_hata = f"{type(e).__name__}: {e}"
                self._oturumlar.pop(host, None)
                time.sleep(2 + 3 * i)
                continue
            if r.status_code in (429, 503) and not (r.status_code == 503 and engel_sayfasi_mi(r.text)):
                son_hata = f"HTTP {r.status_code}"
                time.sleep(8 + 10 * i + random.uniform(0, 4))
                continue
            if r.status_code in (401, 403) or (engel_kontrol and r.status_code != 404 and engel_sayfasi_mi(r.text)):
                self._say(host, "engel")
                raise Engel(f"{host}: HTTP {r.status_code}")
            if r.status_code >= 500:
                son_hata = f"HTTP {r.status_code}"
                time.sleep(3 + 4 * i)
                continue
            self._say(host, "basarili")
            return r
        self._say(host, "hata")
        raise AgHatasi(f"{host}: {son_hata}")

    def post_json(self, url, veri, zaman_asimi=25):
        host = urlparse(url).hostname or "?"
        self._say(host, "istek")
        try:
            r = self._oturum(host).post(url, json=veri, timeout=zaman_asimi)
        except Exception as e:
            self._say(host, "hata")
            raise AgHatasi(f"{host}: {type(e).__name__}: {e}")
        self._say(host, "basarili")
        return r

    def kapat(self):
        for s in self._oturumlar.values():
            try:
                s.close()
            except Exception as e:  # kapanış hatası önemsiz
                log("oturum kapatılamadı:", e)
        self._oturumlar.clear()
