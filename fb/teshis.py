"""Teşhis modu: her sitenin hangi haber akışının okunabildiğini, kaç Fenerbahçe haberi verdiğini
ve son 24 saatte kaç haber gönderilmiş olacağını yazar."""
import json
import time
from urllib.parse import urljoin

from bot.ag import AgHatasi, Engel
from bot.ortak import kisalt, log

from .kaynaklar import (GENEL_HARITALAR, KAYNAKLAR, akisi_coz, baslik_temizle, dizin_adresleri,
                        haber_haritasi_mi, ozet_hazirla, rss_baglantilari, site_haritasi_dizini_mi)
from .suzgec import ayni_haber, elenme_nedeni, fb_ile_ilgili, kokler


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
        return akisi_coz(r.text, url), f"dizin → {secim[0]}"
    return akisi_coz(metin, url), ""


def _dene(ist, kaynak, u):
    from .calistir import akis_puani
    try:
        ogeler, not_ = _getir(ist, u)
    except (Engel, AgHatasi) as e:
        log(f"[{kaynak['ad']}] {u} → HATA {e}")
        return None
    except Exception as e:  # teşhiste her hatayı yazıp devam et
        log(f"[{kaynak['ad']}] {u} → beklenmeyen {type(e).__name__}: {e}")
        return None
    hepsi_fb = bool(kaynak.get("hepsi_fb")) or "fenerbahce" in u.lower()
    for o in ogeler:
        o["fb_akisi"] = hepsi_fb
        o["kaynak"] = kaynak["ad"]
    fb = [o for o in ogeler if hepsi_fb or fb_ile_ilgili(o["baslik"], o["ozet"])]
    uygun = [o for o in ogeler if not elenme_nedeni(o)]
    ozetli = sum(1 for o in uygun if ozet_hazirla(o["ozet"], o["baslik"]))
    tarihler = [o["tarih"] for o in ogeler if o.get("tarih")]
    en_yeni = f"{max(tarihler):%d.%m %H:%M}" if tarihler else "yok"
    en_eski = f"{min(tarihler):%d.%m %H:%M}" if tarihler else "yok"
    log(f"[{kaynak['ad']}] {u} → {len(ogeler)} haber, {len(fb)} Fenerbahçe, {len(uygun)} uygun, {ozetli} özetli, "
        f"tarih aralığı {en_eski} – {en_yeni} {not_}")
    for o in uygun[:2]:
        log(f"      • {kisalt(baslik_temizle(o['baslik']), 90)} | özet: {kisalt(ozet_hazirla(o['ozet'], o['baslik']), 90)}")
    return {"url": u, "puan": akis_puani(ogeler, hepsi_fb), "ogeler": ogeler, "uygun": len(uygun)}


def teshis_calistir(ist):
    baslangic = time.time()
    secilen = {}
    for k in KAYNAKLAR:
        adaylar = list(k["adaylar"])
        try:
            r = ist.get(k["ana"], zaman_asimi=20, deneme=0)
            bulunan = rss_baglantilari(r.text, k["ana"]) if r.status_code == 200 else []
            log(f"[{k['ad']}] ana sayfa HTTP {r.status_code}, RSS bağlantıları: {bulunan[:6]}")
            adaylar += bulunan
        except (Engel, AgHatasi) as e:
            log(f"[{k['ad']}] ana sayfa açılamadı: {e}")
        try:
            r = ist.get(urljoin(k["ana"], "/robots.txt"), zaman_asimi=20, deneme=0, engel_kontrol=False)
            haritalar = [s.split(":", 1)[1].strip() for s in r.text.splitlines()
                         if s.lower().startswith("sitemap:")] if r.status_code == 200 else []
            log(f"[{k['ad']}] robots.txt site haritaları: {haritalar[:8]}")
            adaylar += [u for u in haritalar if haber_haritasi_mi(u)]
        except (Engel, AgHatasi) as e:
            log(f"[{k['ad']}] robots.txt açılamadı: {e}")
        tekil = []
        for u in adaylar:
            if u not in tekil:
                tekil.append(u)
        sonuclar = [s for s in (_dene(ist, k, u) for u in tekil[:12]) if s]
        if not any(s["puan"][1] for s in sonuclar):
            log(f"[{k['ad']}] akış bulunamadı, yaygın site haritası adresleri deneniyor")
            sonuclar += [s for s in (_dene(ist, k, urljoin(k["ana"], y)) for y in GENEL_HARITALAR) if s]
        en_iyi = max(sonuclar, key=lambda s: s["puan"], default=None)
        if en_iyi and en_iyi["puan"][1]:
            secilen[k["ad"]] = en_iyi
    log("Seçilen akışlar: " + json.dumps({a: {"url": s["url"], "puan": s["puan"]} for a, s in secilen.items()},
                                         ensure_ascii=False))
    log("Okunamayan siteler: " + ", ".join(k["ad"] for k in KAYNAKLAR if k["ad"] not in secilen))

    # Son 24 saatte bot çalışıyor olsaydı kaç haber gönderirdi?
    simdi = time.time()
    adaylar = []
    for ad, s in secilen.items():
        for o in s["ogeler"]:
            if o.get("tarih") and simdi - o["tarih"].timestamp() <= 86400 and not elenme_nedeni(o):
                adaylar.append(o)
    adaylar.sort(key=lambda o: o["tarih"].timestamp())
    gonderilecek, kaynak_sayisi = [], {}
    for o in adaylar:
        kk = kokler(o["baslik"])
        if any(ayni_haber(kk, x["kok"]) for x in gonderilecek if o["tarih"].timestamp() - x["t"] < 12 * 3600):
            continue
        gonderilecek.append({"kok": kk, "t": o["tarih"].timestamp(), "o": o})
        kaynak_sayisi[o["kaynak"]] = kaynak_sayisi.get(o["kaynak"], 0) + 1
    log(f"Son 24 saat: {len(adaylar)} uygun haber, aynı haberler birleşince {len(gonderilecek)} mesaj. "
        f"Site başına: {json.dumps(kaynak_sayisi, ensure_ascii=False)}")
    for x in gonderilecek[-15:]:
        log(f"      → {x['o']['tarih']:%H:%M} {x['o']['kaynak']}: {kisalt(baslik_temizle(x['o']['baslik']), 90)}")
    log(f"Teşhis {time.time() - baslangic:.0f} saniye sürdü.")
