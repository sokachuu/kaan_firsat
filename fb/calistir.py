"""Fenerbahçe haber botunun bir turu: komutları işler, siteleri okur, yeni haberleri Telegram'a gönderir."""
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bot.ag import AgHatasi, Engel, Istemci
from bot.ortak import TR_SAAT, html_kacis, kisalt, log, sade, simdi
from bot.telegram import Telegram, TelegramHatasi

from . import ayar as A
from . import komutlar as K
from .durum import Durum
from .kaynaklar import (GENEL_HARITALAR, KAYNAKLAR, akisi_coz, baslik_temizle, dizin_adresleri,
                        haber_haritasi_mi, ozet_hazirla, robots_haritalari, rss_baglantilari, sayfa_ozeti,
                        site_haritasi_dizini_mi)
from .suzgec import ayni_haber, elenme_nedeni, fb_ile_ilgili, kokler

KOK = Path(__file__).resolve().parent.parent
VERI = KOK / "fb_veri"
AYAR_DOSYASI = Path(__file__).resolve().parent / "ayarlar.yml"

TAZELIK = 12 * 3600          # bundan eski haberler gönderilmez
AYNI_HABER_SURESI = 12 * 3600
KESIF_ARALIGI = 6 * 3600     # akışı bulunamayan site en erken 6 saat sonra yeniden aranır
EN_FAZLA_ADAY = 16           # keşifte bir site için denenecek en fazla adres
_AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def link_anahtari(link):
    p = urlparse(link or "")
    yol = re.sub(r"/+$", "", p.path or "")
    return f"{(p.hostname or '').removeprefix('www.')}{yol}".lower() + (f"?{p.query}" if "id=" in (p.query or "") else "")


def sessiz_mi(aralik, an=None):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", (aralik or "").strip())
    if not m:
        return False
    an = an or simdi()
    dk = an.hour * 60 + an.minute
    bas, bit = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
    return bas <= dk < bit if bas <= bit else (dk >= bas or dk < bit)


def zaman_yazisi(tarih, an=None):
    if not tarih:
        return ""
    t = tarih.astimezone(TR_SAAT)
    an = an or simdi()
    if t.date() == an.date():
        return f"{t:%H:%M}"
    return f"{t.day} {_AYLAR[t.month - 1]} {t:%H:%M}"


def mesaj_metni(oge, ozet, an=None):
    satirlar = [f"⚽ <b>{html_kacis(kisalt(baslik_temizle(oge['baslik']), 220))}</b>"]
    if ozet:
        satirlar += ["", html_kacis(ozet)]
    zaman = zaman_yazisi(oge.get("tarih"), an)
    satirlar += ["", f"📰 {html_kacis(oge['kaynak'])}" + (f" · {zaman}" if zaman else "")]
    return "\n".join(satirlar)


def akis_puani(ogeler, hepsi_fb=False):
    """Akış seçimi: önce sitenin kendi özetini veren akışlar, sonra daha çok Fenerbahçe haberi olanlar."""
    fb = [o for o in ogeler if hepsi_fb or fb_ile_ilgili(o["baslik"], o["ozet"])]
    ozetli = any(ozet_hazirla(o["ozet"], o["baslik"]) for o in fb)
    return (ozetli, len(fb), len(ogeler))


class Calisma:
    def __init__(self):
        self.token = os.environ.get("FB_TELEGRAM_TOKEN", "").strip()
        self.teshis = os.environ.get("TESHIS") == "1"
        self.ist = Istemci()
        self.tg = Telegram(self.token) if self.token else None
        self.durum = Durum(VERI, self.token)
        self.belge, self.ayar, self.ayar_hatalari = A.yukle(AYAR_DOSYASI)
        self.sahip = None
        self.gonderilen = 0

    # ------------------------------------------------------------ ana akış
    def calistir(self):
        if self.teshis:
            from .teshis import teshis_calistir
            teshis_calistir(self.ist)
            return
        for h in self.ayar_hatalari:
            log("Ayar uyarısı:", h)
        if not self.tg:
            log("FB_TELEGRAM_TOKEN tanımlı değil; bot çalışmadan çıkıyor. (GitHub > Settings > Secrets)")
            return
        self.durum.yukle()
        self.sahip = self.durum.sahip()
        try:
            self.komutlari_isle()
            ogeler = self.haberleri_topla()
            self.haberleri_isle(ogeler)
        finally:
            self.durum.v["son_tur"] = int(time.time())
            self.durum.temizle()
            self.durum.kaydet()
            self.ist.kapat()
        log(f"Bitti: {self.gonderilen} haber gönderildi.")

    # ------------------------------------------------------------ Telegram
    def gonder(self, metin, buton=None):
        if self.sahip is None:
            return False
        try:
            self.tg.mesaj(self.sahip, metin, sessiz=sessiz_mi(self.ayar["sessiz_saatler"]), buton=buton)
            return True
        except TelegramHatasi as e:
            log("Telegram mesajı gönderilemedi:", e)
            return False

    def komutlari_isle(self):
        try:
            gelenler = self.tg.guncellemeler(self.durum.v.get("tg_offset"))
        except TelegramHatasi as e:
            log("Telegram güncellemeleri alınamadı:", e)
            return
        log(f"Telegram: {len(gelenler)} yeni mesaj")
        if self.sahip is None and not gelenler:
            self.bot_bilgisi()
        for g in gelenler:
            self.durum.v["tg_offset"] = g["update_id"] + 1
            m = g.get("message") or {}
            sohbet = m.get("chat") or {}
            if sohbet.get("type") != "private" or not m.get("text"):
                continue
            sid = sohbet.get("id")
            ad = (m.get("from") or {}).get("first_name", "")
            komut, arguman = K.komutu_ayir(m["text"])
            if self.sahip is None and komut in ("start", "basla"):
                self.durum.sahip_ata(sid)
                self.sahip = sid
                log("Bot sahibi kaydedildi.")
                try:
                    self.tg.komut_menusu(K.MENU)
                except TelegramHatasi as e:
                    log("komut menüsü ayarlanamadı:", e)
                self.gonder(K.hosgeldin(ad))
                continue
            if sid != self.sahip:
                if komut in ("start", "basla"):
                    try:
                        self.tg.mesaj(sid, "Bu özel bir bottur.")
                    except TelegramHatasi:
                        pass
                continue
            if komut is None:
                self.gonder("Komutların listesi için /yardim yaz.")
                continue
            if komut in ("start", "basla"):
                self.gonder(K.hosgeldin(ad))
                continue
            cevap, degisti = K.isle(komut, arguman, self.belge, self.ayar, self.durum_metni)
            if degisti:
                A.kaydet(self.belge, AYAR_DOSYASI)
                self.belge, self.ayar, self.ayar_hatalari = A.yukle(AYAR_DOSYASI)
            self.gonder(cevap)

    def bot_bilgisi(self):
        """Sahip henüz yokken botun kimliğini kayda yazar (doğru botun anahtarı girilmiş mi görmek için)."""
        try:
            ben = self.tg.api("getMe") or {}
            wh = self.tg.api("getWebhookInfo") or {}
            log(f"Telegram botu: @{ben.get('username')} ({ben.get('first_name')}) | "
                f"webhook: {'VAR' if wh.get('url') else 'yok'} — bota Başlat (/start) yazılması bekleniyor")
            if wh.get("url"):
                self.tg.api("deleteWebhook")
        except TelegramHatasi as e:
            log("Telegram bot bilgisi alınamadı:", e)

    def durum_metni(self):
        v = self.durum.v
        satirlar = ["<b>Durum</b>"]
        if v.get("son_tur"):
            satirlar.append(f"Son tarama: {datetime.fromtimestamp(v['son_tur'], TR_SAAT):%H:%M}")
        satirlar.append(f"Bugün gönderilen haber: {v['gunluk'].get(simdi().strftime('%Y%m%d'), 0)}")
        calisan = [k["ad"] for k in KAYNAKLAR if (v["kaynak"].get(k["ad"]) or {}).get("url")
                   and not (v["kaynak"].get(k["ad"]) or {}).get("hata")]
        satirlar.append(f"Okunabilen siteler: {len(calisan)}/{len(KAYNAKLAR)}")
        okunamayan = [k["ad"] for k in KAYNAKLAR if k["ad"] not in calisan]
        if okunamayan:
            satirlar.append("Okunamayan: " + html_kacis(", ".join(okunamayan)))
        yasak = self.ayar.get("yasakli_kelimeler") or []
        satirlar.append("Yasaklı kelimeler: " + (html_kacis(", ".join(yasak)) if yasak else "yok"))
        if self.ayar.get("duraklat"):
            satirlar.append("⏸ Bot duraklatıldı (/devam ile başlat)")
        return "\n".join(satirlar)

    # ------------------------------------------------------------ siteler
    def akisi_getir(self, url):
        r = self.ist.get(url, zaman_asimi=20, deneme=1)
        if r.status_code != 200:
            raise AgHatasi(f"{urlparse(url).hostname}: HTTP {r.status_code}")
        metin = r.text
        if site_haritasi_dizini_mi(metin):
            adresler = dizin_adresleri(metin)
            secim = [u for u in adresler if haber_haritasi_mi(u)] or adresler[:1]
            if not secim:
                return []
            r = self.ist.get(urljoin(url, secim[0]), zaman_asimi=20, deneme=1)
            if r.status_code != 200:
                raise AgHatasi(f"{urlparse(url).hostname}: HTTP {r.status_code}")
            metin = r.text
        return akisi_coz(metin, url)

    def kesfet(self, kaynak):
        """Sitenin okunabilen en iyi haber akışını bulur: -> (adres, haberler)."""
        adaylar = list(kaynak["adaylar"])
        try:
            r = self.ist.get(kaynak["ana"], zaman_asimi=20, deneme=1)
            if r.status_code == 200:
                adaylar += rss_baglantilari(r.text, kaynak["ana"])
        except (Engel, AgHatasi) as e:
            log(f"{kaynak['ad']}: ana sayfa açılamadı ({e})")
        try:
            r = self.ist.get(urljoin(kaynak["ana"], "/robots.txt"), zaman_asimi=20, deneme=1, engel_kontrol=False)
            if r.status_code == 200:
                adaylar += robots_haritalari(r.text)
        except (Engel, AgHatasi):
            pass
        adaylar += [urljoin(kaynak["ana"], y) for y in GENEL_HARITALAR]
        en_iyi, en_iyi_puan = (None, []), (False, -1, -1)
        tekil = []
        for u in adaylar:
            if u not in tekil:
                tekil.append(u)
        for u in tekil[:EN_FAZLA_ADAY]:
            try:
                ogeler = self.akisi_getir(u)
            except (Engel, AgHatasi) as e:
                log(f"{kaynak['ad']}: {u} okunamadı ({e})")
                continue
            if len(ogeler) < 3:
                continue
            puan = akis_puani(ogeler, kaynak.get("hepsi_fb") or "fenerbahce" in sade(u))
            if puan > en_iyi_puan:
                en_iyi, en_iyi_puan = (u, ogeler), puan
        return en_iyi

    def kaynagi_oku(self, kaynak):
        kd = self.durum.v["kaynak"].setdefault(kaynak["ad"], {})
        an = int(time.time())
        if kd.get("url"):
            try:
                ogeler = self.akisi_getir(kd["url"])
                if not ogeler:
                    raise AgHatasi("akışta haber yok")
                kd.update(hata=0, son=an)
                return ogeler
            except (Engel, AgHatasi) as e:
                kd["hata"] = kd.get("hata", 0) + 1
                log(f"{kaynak['ad']}: okunamadı ({e}); {kd['hata']}. hata")
                if kd["hata"] < 3:
                    return []
                kd.pop("url", None)
        if an - kd.get("kesif", 0) < KESIF_ARALIGI:
            return []
        kd["kesif"] = an
        url, ogeler = self.kesfet(kaynak)
        if url:
            log(f"{kaynak['ad']}: haber akışı bulundu → {url}")
            kd.update(url=url, hata=0, son=an)
            return ogeler
        kd["hata"] = kd.get("hata", 0) + 1
        log(f"{kaynak['ad']}: okunabilen bir haber akışı bulunamadı")
        return []

    def haberleri_topla(self):
        tum = []
        for k in KAYNAKLAR:
            try:
                ogeler = self.kaynagi_oku(k)
            except Exception as e:  # bir sitenin beklenmedik hatası diğerlerini durdurmasın
                log(f"{k['ad']}: beklenmeyen hata: {type(e).__name__}: {e}")
                continue
            akis = (self.durum.v["kaynak"].get(k["ad"]) or {}).get("url", "")
            fb_akisi = bool(k.get("hepsi_fb")) or "fenerbahce" in sade(akis)
            for o in ogeler:
                o["kaynak"] = k["ad"]
                o["fb_akisi"] = fb_akisi
            fb = sum(1 for o in ogeler if fb_akisi or fb_ile_ilgili(o["baslik"], o["ozet"]))
            if ogeler:
                log(f"{k['ad']}: {len(ogeler)} haber ({fb} Fenerbahçe)")
            tum.extend(ogeler)
        return tum

    # ------------------------------------------------------------ haberler
    def haberleri_isle(self, ogeler):
        an = time.time()
        d = self.durum
        taze = []
        for o in ogeler:
            anahtar = link_anahtari(o["link"])
            if not anahtar or d.goruldu_mu(anahtar):
                continue
            o["anahtar"] = anahtar
            if o.get("tarih") and an - o["tarih"].timestamp() > TAZELIK:
                d.gorduk(anahtar, an)
                continue
            neden = elenme_nedeni(o, self.ayar["yasakli_kelimeler"])
            if neden:
                d.gorduk(anahtar, an)
                if neden != "Fenerbahçe ile ilgili değil":
                    log(f"atlandı: {kisalt(o['baslik'], 70)} — {neden}")
                continue
            taze.append(o)
        taze.sort(key=lambda o: o["tarih"].timestamp() if o.get("tarih") else an)

        ilk_tur = not d.v.get("ilk_tur_tamam")
        if ilk_tur or self.sahip is None or self.ayar["duraklat"]:
            for o in taze:
                d.gorduk(o["anahtar"], an)
            if ilk_tur:
                d.v["ilk_tur_tamam"] = True
                log(f"İlk tur: mevcut {len(taze)} Fenerbahçe haberi gönderilmeden kaydedildi.")
            elif self.sahip is None:
                log(f"Bot sahibi yok (bota /start yazılmalı); {len(taze)} haber gönderilmedi.")
            else:
                log(f"Bot duraklatılmış; {len(taze)} haber gönderilmedi.")
            return

        onceki = [set(g["k"]) for g in d.son_gonderilenler(AYNI_HABER_SURESI, an)]
        secilen = []
        for o in taze:
            k = kokler(o["baslik"])
            if any(ayni_haber(k, x) for x in onceki) or any(ayni_haber(k, x["kok"]) for x in secilen):
                d.gorduk(o["anahtar"], an)
                log(f"aynı haber, atlandı: {kisalt(o['baslik'], 70)} ({o['kaynak']})")
                continue
            o["kok"] = k
            secilen.append(o)

        sinir = self.ayar["tur_basina_en_fazla"]
        if len(secilen) > sinir:
            log(f"{len(secilen)} yeni haber var; {sinir} tanesi gönderiliyor, kalanlar sonraki tura kaldı.")
        for o in secilen[:sinir]:
            if self.haberi_gonder(o):
                d.gonderildi(o["anahtar"], o["kok"], o["kaynak"], an)
                d.gunluk_say(simdi().strftime("%Y%m%d"))
                self.gonderilen += 1
                time.sleep(1)
            else:
                break

    def haberi_gonder(self, o):
        ozet = ozet_hazirla(o.get("ozet", ""), o["baslik"])
        if not ozet:
            try:
                r = self.ist.get(o["link"], zaman_asimi=20, deneme=1)
                if r.status_code == 200:
                    ozet = ozet_hazirla(sayfa_ozeti(r.text), o["baslik"])
            except (Engel, AgHatasi) as e:
                log(f"özet için sayfa açılamadı: {e}")
        log(f"HABER: {kisalt(o['baslik'], 80)} ({o['kaynak']})")
        return self.gonder(mesaj_metni(o, ozet), buton=("📖 Habere git", o["link"]))


def ana():
    Calisma().calistir()
