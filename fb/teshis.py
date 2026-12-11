"""Teşhis modu: her sitenin hangi haber akışının okunabildiğini ve kaç Fenerbahçe haberi verdiğini yazar."""
import json
import time
from urllib.parse import urljoin

from bot.ag import AgHatasi, Engel
from bot.ortak import kisalt, log

from .kaynaklar import (KAYNAKLAR, akisi_coz, dizin_adresleri, haber_haritasi_mi, ozet_hazirla,
                        robots_haritalari, rss_baglantilari, site_haritasi_dizini_mi)
from .suzgec import elenme_nedeni, fb_ile_ilgili


def _getir(ist, url):
    r = ist.get(url, zaman_asimi=20, deneme=0)
    if r.status_code != 200:
        raise AgHatasi(f"HTTP {r.status_code}")
    metin = r.text
    if site_haritasi_dizini_mi(metin):
        adresler = dizin_adresleri(metin)
        secim = [u for u in adresler if haber_haritasi_mi(u)] or adresler[:1]
        if not secim:
            return [], "boş site haritası dizini"
        r = ist.get(urljoin(url, secim[0]), zaman_asimi=20, deneme=0)
        metin = r.text
        return akisi_coz(metin, url), f"dizin → {secim[0]}"
    return akisi_coz(metin, url), ""


def teshis_calistir(ist):
    baslangic = time.time()
    ozet = {}
    for k in KAYNAKLAR:
        adaylar = list(k["adaylar"])
        try:
            r = ist.get(k["ana"], zaman_asimi=20, deneme=0)
            bulunan = rss_baglantilari(r.text, k["ana"]) if r.status_code == 200 else []
            log(f"[{k['ad']}] ana sayfa HTTP {r.status_code}, RSS bağlantıları: {bulunan[:8]}")
            adaylar += bulunan
        except (Engel, AgHatasi) as e:
            log(f"[{k['ad']}] ana sayfa açılamadı: {e}")
        try:
            r = ist.get(urljoin(k["ana"], "/robots.txt"), zaman_asimi=20, deneme=0, engel_kontrol=False)
            haritalar = robots_haritalari(r.text) if r.status_code == 200 else []
            log(f"[{k['ad']}] robots.txt haber haritaları: {haritalar[:5]}")
            adaylar += haritalar
        except (Engel, AgHatasi) as e:
            log(f"[{k['ad']}] robots.txt açılamadı: {e}")
        tekil = []
        for u in adaylar:
            if u not in tekil:
                tekil.append(u)
        sonuclar = []
        for u in tekil[:14]:
            try:
                ogeler, not_ = _getir(ist, u)
            except (Engel, AgHatasi) as e:
                log(f"[{k['ad']}] {u} → HATA {e}")
                continue
            except Exception as e:  # teşhiste her hatayı yazıp devam et
                log(f"[{k['ad']}] {u} → beklenmeyen {type(e).__name__}: {e}")
                continue
            fb = [o for o in ogeler if fb_ile_ilgili(o["baslik"], o["ozet"])]
            uygun = [o for o in ogeler if not elenme_nedeni(o)]
            ozetli = sum(1 for o in uygun if ozet_hazirla(o["ozet"], o["baslik"]))
            tarihli = sum(1 for o in ogeler if o.get("tarih"))
            en_yeni = max((o["tarih"] for o in ogeler if o.get("tarih")), default=None)
            log(f"[{k['ad']}] {u} → {len(ogeler)} haber, {len(fb)} Fenerbahçe, {len(uygun)} uygun, "
                f"{ozetli} özetli, {tarihli} tarihli, en yeni: {en_yeni:%d.%m %H:%M} {not_}" if en_yeni else
                f"[{k['ad']}] {u} → {len(ogeler)} haber, {len(fb)} Fenerbahçe, {len(uygun)} uygun, "
                f"{ozetli} özetli, tarih yok {not_}")
            for o in uygun[:3]:
                log(f"      • {kisalt(o['baslik'], 90)} | özet: {kisalt(ozet_hazirla(o['ozet'], o['baslik']), 80)}")
            sonuclar.append({"url": u, "haber": len(ogeler), "fb": len(fb), "uygun": len(uygun), "ozetli": ozetli})
        en_iyi = max(sonuclar, key=lambda s: (s["fb"], s["haber"]), default=None)
        ozet[k["ad"]] = en_iyi
    log("Teşhis özeti: " + json.dumps(ozet, ensure_ascii=False))
    log(f"Teşhis {time.time() - baslangic:.0f} saniye sürdü.")
