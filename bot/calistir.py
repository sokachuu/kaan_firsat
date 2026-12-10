"""Bir tarama turu: komutları işle, siteleri tara, fırsatları doğrula, Telegram'dan gönder."""
import hashlib
import json
import os
import re
import time
import traceback
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from . import ayarlar as A
from . import kaynak_akakce as AK
from . import kaynak_hepsiburada as HB
from . import kaynak_trendyol as TY
from . import komutlar as K
from . import kurallar as R
from . import teshis
from .ag import AgHatasi, Engel, Istemci
from .durum import Durum
from .ortak import binlik, bulunma, gun_farki, gun_no, log, sade, simdi, tl, yonelme
from .telegram import Telegram, TelegramHatasi, firsat_mesaji

KOK = Path(__file__).resolve().parent.parent
VERI = KOK / "veri"
AYAR_DOSYASI = KOK / "ayarlar.yml"
DURUM_MD = KOK / "durum.md"
SURE_SINIRI = 15 * 60
AKAKCE_ESLEME_HAKKI = 3
KAYNAK_ADI = {"akakce": "Akakçe", "trendyol": "Trendyol", "hepsiburada": "Hepsiburada"}


def _ozet_hash(nesne):
    return hashlib.sha1(json.dumps(nesne, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def _neden_kisa(neden):
    return re.sub(r"\s*\(.*?\)", "", neden or "bilinmiyor").strip()


class Calisma:
    def __init__(self):
        self.basla = time.time()
        self.bugun = gun_no()
        self.token = os.environ.get("TELEGRAM_TOKEN", "").strip()
        self.olay = os.environ.get("OLAY", "")
        self.teshis_istendi = os.environ.get("TESHIS") == "1"
        self.durum = Durum(VERI, self.token).yukle()
        self.tg = Telegram(self.token) if self.token else None
        self.istemci = Istemci()
        self.belge, self.ayar, self.ayar_hatalari = A.yukle(AYAR_DOSYASI)
        self.sahip = self.durum.sahip()
        self.red = Counter()
        self.gecenler = {}
        self.incelenen = Counter()
        self.dogrulama_hakki = 0
        self.esleme_hakki = AKAKCE_ESLEME_HAKKI
        self.komutla_degisti = False
        self.yeni_sahip = False

    # ------------------------------------------------------------ yardımcılar
    def sure_doldu(self):
        return time.time() - self.basla > SURE_SINIRI

    def gonder(self, metin, sessiz=False):
        if not (self.tg and self.sahip):
            log("Telegram'a gönderilemedi (sahip ya da anahtar yok):", metin[:80])
            return False
        try:
            self.tg.mesaj(self.sahip, metin, sessiz=sessiz)
            return True
        except TelegramHatasi as e:
            log("Telegram hatası:", e)
            return False

    def sessiz_mi(self):
        try:
            aralik = A.sessiz_aralik(self.ayar["sessiz_saatler"])
        except ValueError:
            return False
        if not aralik:
            return False
        dk = simdi().hour * 60 + simdi().minute
        bas, bit = aralik
        return bas <= dk < bit if bas <= bit else (dk >= bas or dk < bit)

    def reddet(self, anahtar, fiyat, neden):
        self.red[_neden_kisa(neden)] += 1
        if anahtar and fiyat:
            self.durum.dogrulama_yaz(anahtar, fiyat, "red: " + neden)

    def saglik(self, kaynak, basarili, hata=""):
        sonuc = self.durum.saglik(kaynak, basarili, hata)
        ad = KAYNAK_ADI.get(kaynak, kaynak)
        if sonuc == "uyar":
            self.gonder(f"⚠️ {yonelme(ad)} birkaç saattir erişemiyorum (site otomatik erişimi engelliyor olabilir). "
                        "Diğer kaynaklarla devam ediyorum, erişim gelince haber veririm.")
        elif sonuc == "geri_geldi":
            self.gonder(f"✅ {yonelme(ad)} erişim geri geldi.")

    def pencere(self):
        return int(self.ayar["gecmis_ay"] * 30.5)

    # ------------------------------------------------------------ ayarlar
    def ayarlari_hazirla(self):
        b = self.durum.v["bilgi"]
        if self.belge is None and self.durum.v.get("ayar_yedek"):
            self.ayar, _ = A.dogrula(self.durum.v["ayar_yedek"])
        elif self.belge is not None and not self.ayar_hatalari:
            self.durum.v["ayar_yedek"] = json.loads(json.dumps(self.ayar))
        hata_hash = _ozet_hash(self.ayar_hatalari) if self.ayar_hatalari else None
        if hata_hash != b.get("ayar_hata_hash"):
            if self.ayar_hatalari and self.gonder(
                    "⚠️ ayarlar.yml dosyasında sorun var:\n• " + "\n• ".join(self.ayar_hatalari)
                    + "\nSorunlu ayarlar yerine son çalışan ya da varsayılan değerleri kullanıyorum."):
                b["ayar_hata_hash"] = hata_hash
            elif not self.ayar_hatalari:
                b["ayar_hata_hash"] = None

    def ayar_degisikligini_bildir(self):
        """Ayarlar GitHub'dan değiştirildiyse neyin değiştiğini kısaca haber verir."""
        b = self.durum.v["bilgi"]
        h = _ozet_hash(self.ayar)
        onceki = b.get("ayar_onceki")
        if b.get("ayar_hash") and b["ayar_hash"] != h and not self.komutla_degisti and not self.yeni_sahip \
                and isinstance(onceki, dict):
            satirlar = A.farklar(onceki, self.ayar)
            if satirlar:
                self.gonder("✅ Ayarların güncellendi:\n" + "\n".join(satirlar))
        b["ayar_hash"] = h
        b["ayar_onceki"] = json.loads(json.dumps(self.ayar))

    # ------------------------------------------------------------ Telegram komutları
    def komutlari_isle(self):
        if not self.tg:
            log("UYARI: TELEGRAM_TOKEN tanımlı değil; mesaj gönderilemeyecek.")
            return
        if self.sahip is None:
            self.bot_bilgisi()
        try:
            gelenler = self.tg.guncellemeler(self.durum.v.get("tg_offset"))
        except TelegramHatasi as e:
            log("Telegram güncellemeleri alınamadı:", e)
            return
        log(f"Telegram: {len(gelenler)} yeni mesaj")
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
                self.yeni_sahip = True
                self.durum.yedek_iste()
                log("Bot sahibi kaydedildi.")
                try:
                    self.tg.komut_menusu(K.MENU)
                except TelegramHatasi as e:
                    log("komut menüsü ayarlanamadı:", e)
                self.gonder(K.hosgeldin(ad, self.ayar))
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
                self.gonder(K.hosgeldin(ad, self.ayar))
                continue
            cevap, degisti = K.isle(komut, arguman, self.belge, self.ayar, self.durum)
            if degisti:
                A.kaydet(self.belge, AYAR_DOSYASI)
                self.belge, self.ayar, self.ayar_hatalari = A.yukle(AYAR_DOSYASI)
                self.komutla_degisti = True
            self.gonder(cevap)

    def bot_bilgisi(self):
        """Sahip henüz yokken botun kimliğini ve webhook durumunu kayda yazar (sorun gidermek için)."""
        try:
            ben = self.tg.api("getMe") or {}
            wh = self.tg.api("getWebhookInfo") or {}
            log(f"Telegram botu: @{ben.get('username')} ({ben.get('first_name')}) | bekleyen mesaj: "
                f"{wh.get('pending_update_count')} | webhook: {'VAR' if wh.get('url') else 'yok'}")
            if wh.get("url"):
                self.tg.api("deleteWebhook")
                log("Telegram webhook'u kaldırıldı; artık mesajlar okunabilir.")
        except TelegramHatasi as e:
            log("Telegram bot bilgisi alınamadı:", e)

    # ------------------------------------------------------------ teşhis
    def teshis_gerekli(self):
        son = self.durum.v["bilgi"].get("teshis_zamani", 0)
        if self.teshis_istendi or self.durum.yeni or not son:
            return True
        return self.olay == "push" and time.time() - son > 20 * 60

    def teshis_yap(self):
        log("Teşhis modu çalışıyor…")
        sonuc = teshis.calistir(self.istemci, self.ayar)
        teshis.kaydet(sonuc, VERI)
        param = teshis.ty_dusuk_fiyat_parametresi(sonuc)
        if param:                       # bulunamazsa önceki çalışan değer korunur
            self.durum.v["ty_dusuk_param"] = param
        self.durum.v["bilgi"]["teshis_zamani"] = time.time()
        ozet = {k: ("tamam" if v.get("ok") else ("ENGEL" if v.get("engel") else "HATA"))
                for k, v in sonuc.items() if isinstance(v, dict)}
        self.durum.v["bilgi"]["teshis_ozet"] = ozet
        log("Teşhis özeti:", json.dumps(ozet, ensure_ascii=False), "| Trendyol düşük fiyat filtresi:", param)
        self.durum.yedek_iste()

    # ------------------------------------------------------------ Akakçe
    def akakce_kategorileri(self):
        k = self.durum.v.get("akakce_kat") or {}
        if k.get("liste") and gun_farki(k.get("g", self.bugun), self.bugun) < 3:
            return k["liste"], k.get("cins") or []
        sayfa = AK.liste_sayfasi(self.istemci)
        self.durum.v["akakce_kat"] = {"g": self.bugun, "liste": sayfa["kategoriler"], "cins": sayfa["cinsiyetler"]}
        return sayfa["kategoriler"], sayfa["cinsiyetler"]

    def akakce_hedefleri(self, kategoriler, cinsiyetler):
        dahil = [sade(x) for x in self.ayar["akakce_kategorileri"]]
        haric = [sade(x) for x in self.ayar["akakce_haric_kategoriler"]]
        erkek = next((c[0] for c in cinsiyetler if sade(c[1]) == "erkek"), None)
        hedefler = []
        for kod, ad in kategoriler:
            s = sade(ad)
            if any(re.search(r"(?<![a-z0-9])" + re.escape(h), s) for h in haric if h):
                continue
            if any(re.search(r"(?<![a-z0-9])" + re.escape(d), s) for d in dahil if d):
                giyim = "giyim" in s or "ayakkabi" in s
                hedefler.append((kod, ad, erkek if giyim else None))
        return hedefler

    def akakce_tara(self):
        if not self.ayar["kaynaklar"]["akakce_6_ay"] or self.ayar["tarama"]["akakce_sayfa"] <= 0:
            return []
        adaylar, hata, basarili = [], "", False
        try:
            kategoriler, cinsiyetler = self.akakce_kategorileri()
            hedefler = self.akakce_hedefleri(kategoriler, cinsiyetler)
            sayfa_hakki = self.ayar["tarama"]["akakce_sayfa"]
            istekler = []
            if hedefler:
                i = self.durum.v["rotasyon"].get("akakce", 0) % len(hedefler)
                n = max(1, sayfa_hakki // 3)
                secilen = [hedefler[(i + j) % len(hedefler)] for j in range(min(n, len(hedefler)))]
                self.durum.v["rotasyon"]["akakce"] = (i + len(secilen)) % len(hedefler)
                for kod, _, cins in secilen:     # en yeni 2 sayfa + en popüler 1 sayfa
                    istekler += [{"kategori": kod, "cinsiyet": cins, "sayfa": 1, "siralama": AK.SIRALAMA_YENI},
                                 {"kategori": kod, "cinsiyet": cins, "sayfa": 2, "siralama": AK.SIRALAMA_YENI},
                                 {"kategori": kod, "cinsiyet": cins, "sayfa": 1, "siralama": 1}]
            else:
                istekler = [{"sayfa": p} for p in range(1, sayfa_hakki + 1)]
            for p in istekler[:sayfa_hakki]:
                if self.sure_doldu():
                    break
                try:
                    sayfa = AK.liste_sayfasi(self.istemci, **p)
                except (Engel, AgHatasi) as e:
                    hata = str(e)
                    if isinstance(e, Engel):
                        break
                    continue
                basarili = True
                for it in sayfa["urunler"]:
                    self.incelenen["akakce"] += 1
                    aday = self.akakce_on_kontrol(it)
                    if aday:
                        adaylar.append(aday)
                if not sayfa["urunler"]:
                    continue
        except (Engel, AgHatasi) as e:
            hata = str(e)
        except Exception as e:
            hata = f"{type(e).__name__}: {e}"
            log("Akakçe taramasında hata:", traceback.format_exc())
        self.saglik("akakce", basarili, hata)
        log(f"Akakçe: {self.incelenen['akakce']} ürün, {len(adaylar)} aday" + (f" (hata: {hata})" if hata else ""))
        return adaylar

    def akakce_on_kontrol(self, it):
        a = self.ayar
        if not it.get("fiyat") or it["fiyat"] > a["en_yuksek_fiyat"] or it["fiyat"] < a["en_dusuk_fiyat"]:
            return None
        if it.get("indirim", 0) < max(8, a["en_az_indirim"] * 0.5):
            return None
        if R.on_suzgec(it["ad"], a):
            return None
        tur = sade(urlparse(it.get("url", "")).path.strip("/").split("/")[0])
        if any(sade(h) and sade(h) in tur for h in a.get("akakce_haric_urun_turleri") or []):
            return None
        kayit = self.durum.v["akakce"].get(it["no"])
        if kayit and abs(kayit.get("p", 0) - it["fiyat"]) < it["fiyat"] * 0.01:
            if kayit.get("s", "").startswith("red") and gun_farki(kayit.get("g", self.bugun), self.bugun) < 3:
                return None
            if kayit.get("s") == "gecti" and kayit.get("a") and \
                    self.durum.daha_once_gonderildi(kayit["a"], kayit.get("sp") or it["fiyat"], self.bugun):
                return None
        return {"tur": "akakce", "oncelik": it["indirim"] + (5 if it.get("teklif_sayisi", 1) >= 3 else 0), "veri": it}

    def akakce_dogrula(self, it):
        a = self.ayar
        d = AK.urun_sayfasi(self.istemci, it["url"])
        tercih = {sade(m) for m in a["magazalar"]}
        teklifler = [t for t in d["teklifler"] if not t.get("tukendi")]
        uygun = [t for t in teklifler if sade(t["magaza"]) in tercih]
        kayit = {"g": self.bugun, "p": it["fiyat"]}
        if not uygun:
            kayit["s"] = "red: tercih edilen mağazada yok"
            self.durum.v["akakce"][it["no"]] = kayit
            self.red["tercih ettiğin mağazalarda yok"] += 1
            return None
        t = uygun[0]
        if t["fiyat"] > it["fiyat"] * (1 + a["tolerans"] / 100):
            kayit["s"] = "red: mağaza fiyatı piyasanın en ucuzundan yüksek"
            self.durum.v["akakce"][it["no"]] = kayit
            self.red["mağaza fiyatı piyasadan yüksek"] += 1
            return None
        link = None
        if t["link"]:
            try:
                link = AK.magaza_linki(self.istemci, t["link"])
            except (Engel, AgHatasi) as e:
                log("Akakçe yönlendirmesi açılamadı:", e)
        if not link:
            link = self.magazada_bul(t["magaza"], t.get("baslik") or d.get("ad") or it["ad"], t["fiyat"])
        if not link:
            kayit["s"] = "red: mağaza linki alınamadı"
            self.durum.v["akakce"][it["no"]] = kayit
            self.red["mağaza linki alınamadı"] += 1
            return None
        detay, magaza, anahtar = None, t["magaza"], f"ak:{it['no']}"
        if "trendyol.com" in link:
            magaza, no = "Trendyol", TY.urun_no(link)
            anahtar = f"ty:{no}" if no else anahtar
            detay = TY.urun_sayfasi(self.istemci, link)
        elif "hepsiburada.com" in link:
            magaza, kod = "Hepsiburada", HB.urun_kodu(link)
            anahtar = f"hb:{kod}" if kod else anahtar
            detay = HB.urun_sayfasi(self.istemci, link)
        if detay is None:
            detay = {"ad": d.get("ad") or it["ad"], "fiyat": t["fiyat"], "liste_fiyat": t["fiyat"],
                     "puan": d.get("puan"), "yorum": d.get("yorum"), "kargo_bedava": t.get("kargo_bedava"),
                     "stokta": True, "bedenler": [], "satici": t.get("satici")}
        aday = {"kaynak": "akakce", "magaza": magaza, "anahtar": anahtar, "ad": detay.get("ad") or it["ad"],
                "url": (detay.get("url") or link), "resim": detay.get("resim") or it.get("resim") or d.get("resim"),
                "fiyat": detay.get("fiyat") or t["fiyat"], "liste_fiyat": detay.get("liste_fiyat"),
                "kargo_bedava": detay.get("kargo_bedava") if detay.get("kargo_bedava") is not None else t.get("kargo_bedava"),
                "akakce_url": d.get("url")}
        self.durum.fiyat_kaydet(anahtar, aday["fiyat"], self.bugun)
        bilgi = {"liste_6_ay": True, "piyasa_fiyat": it["fiyat"], "liste_indirim": it.get("indirim"),
                 "gecmis_ozet": AK.gecmis_ozeti(d["gecmis"], self.bugun, a["gecmis_ay"]), "teklifler": teklifler}
        gecmis = self.durum.gecmis_ozeti(anahtar, self.pencere(), self.bugun, haric_bugun=True)
        sonuc = R.degerlendir(aday, detay, a, bilgi, gecmis)
        kayit.update({"s": "gecti" if sonuc["gecti"] else "red: " + sonuc["neden"], "a": anahtar, "sp": aday["fiyat"]})
        self.durum.v["akakce"][it["no"]] = kayit
        return aday, sonuc

    def magazada_bul(self, magaza, baslik, fiyat):
        """Akakçe'deki teklifi mağazanın kendi aramasında ad ve fiyatla bulup linkini döner."""
        sorgu = " ".join(sade(baslik).split()[:8])
        if not sorgu:
            return None
        try:
            if sade(magaza) == "trendyol":
                urunler, _ = TY.ara(self.istemci, sorgu, siralama="SCORE", en_yuksek=fiyat * 1.3)
            elif sade(magaza) == "hepsiburada":
                urunler, _ = HB.ara(self.istemci, sorgu, siralama="")
            else:
                return None
        except (Engel, AgHatasi, ValueError) as e:
            log("mağazada arama yapılamadı:", e)
            return None
        uygun = [u for u in urunler if abs(u["fiyat"] - fiyat) <= max(1.0, fiyat * 0.015)
                 and AK.eslesme_puani(baslik, u["ad"]) >= 0.5]
        uygun.sort(key=lambda u: -AK.eslesme_puani(baslik, u["ad"]))
        return uygun[0]["url"] if uygun else None

    def akakce_eslestir(self, ad, marka, fiyat):
        """Trendyol/Hepsiburada ürününü Akakçe'de bulup 6 aylık geçmişini ve piyasa fiyatlarını getirir."""
        if self.esleme_hakki <= 0 or R.giyim_mi(ad):
            return None
        self.esleme_hakki -= 1
        kelimeler = [k for k in sade(ad).split() if k not in sade(marka).split()][:6]
        sorgu = " ".join(([sade(marka)] if marka else []) + kelimeler)
        try:
            adaylar = AK.otomatik_tamamla(self.istemci, sorgu)
            if not adaylar:
                adaylar = AK.arama(self.istemci, sorgu)
        except (Engel, AgHatasi, ValueError) as e:
            log("Akakçe eşleştirme yapılamadı:", e)
            return None
        puanli = sorted(((AK.eslesme_puani(ad, x["ad"], marka), x) for x in adaylar), key=lambda px: -px[0])
        if not puanli or puanli[0][0] < 0.6:
            return None
        try:
            d = AK.urun_sayfasi(self.istemci, puanli[0][1]["url"])
        except (Engel, AgHatasi) as e:
            log("Akakçe ürün sayfası açılamadı:", e)
            return None
        teklifler = [t for t in d["teklifler"] if not t.get("tukendi")]
        if teklifler and not 0.5 <= teklifler[0]["fiyat"] / fiyat <= 2:
            return None
        return {"liste_6_ay": False, "piyasa_fiyat": teklifler[0]["fiyat"] if teklifler else None,
                "gecmis_ozet": AK.gecmis_ozeti(d["gecmis"], self.bugun, self.ayar["gecmis_ay"]),
                "teklifler": teklifler, "url": d.get("url")}

    # ------------------------------------------------------------ Trendyol ve Hepsiburada aramaları
    def sirali_aramalar(self, kaynak, adet):
        tum = A.tum_aramalar(self.ayar)
        if not tum or adet <= 0:
            return []
        i = self.durum.v["rotasyon"].get(kaynak, 0) % len(tum)
        secilen = [tum[(i + j) % len(tum)] for j in range(min(adet, len(tum)))]
        self.durum.v["rotasyon"][kaynak] = (i + len(secilen)) % len(tum)
        return secilen

    def liste_urunu_isle(self, u, adaylar):
        """Arama sonucundaki ürünün fiyatını kaydeder; fırsat olabilecekse aday listesine ekler."""
        a = self.ayar
        self.durum.fiyat_kaydet(u["anahtar"], u["fiyat"], self.bugun)
        self.incelenen[u["kaynak"]] += 1
        if u.get("tukendi"):
            return
        kargo = 0 if u.get("kargo_bedava") else a["kargo_tahmini"]
        if u["fiyat"] + kargo > a["en_yuksek_fiyat"] or u["fiyat"] < a["en_dusuk_fiyat"]:
            return
        if R.on_suzgec(u["ad"], a):
            return
        if u.get("puan") is not None and (u["puan"] < a["en_az_puan"] or (u.get("yorum") or 0) < a["en_az_yorum"]):
            return
        sinyal = 0
        if u.get("dusuk_yuzde") and u.get("dusuk_gun"):
            sinyal = u["dusuk_yuzde"]
        g = self.durum.gecmis_ozeti(u["anahtar"], self.pencere(), self.bugun, haric_bugun=True)
        if g and g["kapsam"] >= 28 and u["fiyat"] <= g["en_dusuk"] * (1 + a["tolerans"] / 100) and g["ortanca"] > 0:
            sinyal = max(sinyal, round((g["ortanca"] - u["fiyat"]) * 100 / g["ortanca"]))
        if sinyal < a["en_az_indirim"] * 0.8:
            return
        if self.durum.dogrulama_al(u["anahtar"], u["fiyat"], self.bugun):
            return
        if self.durum.daha_once_gonderildi(u["anahtar"], u["fiyat"], self.bugun):
            return
        adaylar.append({"tur": u["kaynak"], "oncelik": sinyal, "veri": u})

    def trendyol_tara(self):
        if not self.ayar["kaynaklar"]["trendyol_arama"]:
            return []
        adaylar, hata, basarili = [], "", False
        kelimeler = self.sirali_aramalar("trendyol", self.ayar["tarama"]["arama_sayisi"])
        ek = self.durum.v.get("ty_dusuk_param") or {"lpd": "30"}
        for kelime in kelimeler:
            if self.sure_doldu():
                break
            cins = {"wg": "2"} if "erkek" in sade(kelime).split() else {}
            try:
                urunler, _ = TY.ara(self.istemci, kelime, en_yuksek=self.ayar["en_yuksek_fiyat"] * 1.6, ek=cins)
                basarili = True
                for u in urunler:
                    self.liste_urunu_isle(u, adaylar)
                if ek:
                    urunler, _ = TY.ara(self.istemci, kelime, en_yuksek=self.ayar["en_yuksek_fiyat"], ek={**ek, **cins})
                    for u in urunler:
                        self.liste_urunu_isle(u, adaylar)
            except Engel as e:
                hata = str(e)
                break
            except (AgHatasi, ValueError) as e:
                hata = str(e)
        self.saglik("trendyol", basarili or not kelimeler, hata)
        log(f"Trendyol: {self.incelenen['trendyol']} ürün, {len(adaylar)} aday" + (f" (hata: {hata})" if hata else ""))
        return adaylar

    def hepsiburada_tara(self):
        if not self.ayar["kaynaklar"]["hepsiburada_arama"]:
            return []
        adaylar, hata, basarili = [], "", False
        kelimeler = self.sirali_aramalar("hepsiburada", max(1, self.ayar["tarama"]["arama_sayisi"] // 2))
        bos = 0
        for kelime in kelimeler:
            if self.sure_doldu():
                break
            try:
                urunler, yontem = HB.ara(self.istemci, kelime)
            except Engel as e:
                hata = str(e)
                break
            except (AgHatasi, ValueError) as e:
                hata = str(e)
                continue
            if not urunler:
                bos += 1
                hata = f"arama sayfası okunamadı ({yontem})"
                continue
            basarili = True
            for u in urunler:
                self.liste_urunu_isle(u, adaylar)
        self.saglik("hepsiburada", basarili or not kelimeler, hata)
        log(f"Hepsiburada: {self.incelenen['hepsiburada']} ürün, {len(adaylar)} aday" + (f" (hata: {hata})" if hata else ""))
        return adaylar

    def liste_urunu_dogrula(self, u):
        if u["kaynak"] == "trendyol":
            detay, magaza = TY.urun_sayfasi(self.istemci, u["url"]), "Trendyol"
        else:
            detay, magaza = HB.urun_sayfasi(self.istemci, u["url"]), "Hepsiburada"
        if not detay:
            self.reddet(u["anahtar"], u["fiyat"], "ürün sayfası okunamadı")
            return None
        aday = {**u, "magaza": magaza, "url": detay.get("url") or u["url"], "resim": detay.get("resim") or u.get("resim")}
        bilgi = self.akakce_eslestir(detay.get("ad") or u["ad"], detay.get("marka") or u.get("marka", ""),
                                     detay.get("fiyat") or u["fiyat"])
        gecmis = self.durum.gecmis_ozeti(u["anahtar"], self.pencere(), self.bugun, haric_bugun=True)
        return aday, R.degerlendir(aday, detay, self.ayar, bilgi, gecmis)

    # ------------------------------------------------------------ doğrulama ve gönderim
    def dogrula(self, adaylar):
        self.dogrulama_hakki = self.ayar["tarama"]["dogrulama_sayisi"]
        gorulen = set()
        kuyruklar = {}
        for aday in sorted(adaylar, key=lambda x: -x["oncelik"]):
            kuyruklar.setdefault(aday["tur"], []).append(aday)
        sirali = []
        while any(kuyruklar.values()):
            for tur in ("akakce", "trendyol", "hepsiburada"):
                if kuyruklar.get(tur):
                    sirali.append(kuyruklar[tur].pop(0))
        for aday in sirali:
            if self.dogrulama_hakki <= 0 or self.sure_doldu():
                break
            v = aday["veri"]
            if v["anahtar"] in gorulen:
                continue
            gorulen.add(v["anahtar"])
            self.dogrulama_hakki -= 1
            try:
                sonuc = self.akakce_dogrula(v) if aday["tur"] == "akakce" else self.liste_urunu_dogrula(v)
            except (Engel, AgHatasi) as e:
                log("doğrulama yapılamadı:", v.get("ad", "")[:50], e)
                self.red["sayfa açılamadı"] += 1
                continue
            except Exception:
                log("doğrulamada beklenmeyen hata:", traceback.format_exc())
                self.red["hata"] += 1
                continue
            if not sonuc:
                continue
            urun, karar = sonuc
            if karar["gecti"]:
                onceki = self.gecenler.get(urun["anahtar"])
                if not onceki or onceki[1]["skor"] < karar["skor"]:
                    self.gecenler[urun["anahtar"]] = (urun, karar)
                log(f"FIRSAT: {urun['ad'][:60]} {tl(karar['fiyat'])} %{karar['indirim']}")
            else:
                self.reddet(urun["anahtar"], karar.get("fiyat") or urun.get("fiyat"), karar["neden"])
                log(f"elendi: {urun['ad'][:50]} — {karar['neden']}")

    def firsatlari_gonder(self):
        if not self.gecenler:
            return 0
        if self.ayar["duraklat"]:
            log(f"{len(self.gecenler)} fırsat bulundu ama gönderim duraklatılmış.")
            return 0
        if not (self.tg and self.sahip):
            log(f"{len(self.gecenler)} fırsat bulundu ama Telegram sahibi yok (bota /start yazılmalı).")
            return 0
        kalan = self.ayar["gunluk_limit"] - self.durum.bugun_gonderilen(self.bugun)
        gonderilen = 0
        for urun, karar in sorted(self.gecenler.values(), key=lambda x: -x[1]["skor"]):
            if kalan <= 0:
                log("günlük fırsat sınırına ulaşıldı")
                break
            if self.durum.daha_once_gonderildi(urun["anahtar"], karar["fiyat"], self.bugun):
                continue
            metin, buton = firsat_mesaji(urun, karar, self.ayar)
            try:
                self.tg.foto(self.sahip, urun.get("resim"), metin, sessiz=self.sessiz_mi(), buton=buton)
            except TelegramHatasi as e:
                log("fırsat gönderilemedi:", e)
                continue
            self.durum.gonderildi(urun["anahtar"], karar["fiyat"], self.bugun)
            kalan -= 1
            gonderilen += 1
        return gonderilen

    # ------------------------------------------------------------ bitiş
    def durum_dosyasi(self):
        b = self.durum.v["bilgi"]
        if b.get("durum_md_gun") == self.bugun and DURUM_MD.exists():
            return
        v = self.durum.v
        gun = v["gunluk"].get(str(self.bugun), {})
        satirlar = ["# Fırsat Botu Durumu", "",
                    f"Son güncelleme: {simdi():%d.%m.%Y %H:%M} (günde bir kez güncellenir)", "",
                    f"- Bugün incelenen ürün: {binlik(gun.get('incelenen', 0))}",
                    f"- Bugün gönderilen fırsat: {gun.get('gonderilen', 0)}",
                    f"- Şimdiye kadar gönderilen fırsat: {binlik(b.get('toplam_gonderilen', 0))}",
                    f"- Fiyat geçmişi tutulan ürün: {binlik(len(v['urunler']))}", "", "## Kaynaklar", ""]
        for k, ad in KAYNAK_ADI.items():
            s = v["saglik"].get(k)
            if s:
                satirlar.append(f"- {ad}: " + ("çalışıyor" if not s.get("ardisik_hata") else
                                               f"{s['ardisik_hata']} turdur erişilemiyor ({s.get('son_hata', '')})"))
        DURUM_MD.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
        b["durum_md_gun"] = self.bugun
        self.durum.yedek_iste()

    def ilk_bildirim(self, gonderilen):
        b = self.durum.v["bilgi"]
        if b.get("ilk_bildirim") or not self.sahip:
            return
        toplam = sum(self.incelenen.values())
        if toplam == 0:
            return
        parcalar = [f"{bulunma(KAYNAK_ADI[k])} {binlik(n)}" for k, n in self.incelenen.items() if n]
        metin = (f"✅ Bot çalışıyor! İlk taramayı bitirdim: {', '.join(parcalar)} ürün inceledim.\n\n"
                 + ("Kurallarına uyan fırsatları yukarıda gönderdim. " if gonderilen else
                    "Şimdilik kurallarına uyan bir fırsat çıkmadı; çıktığında hemen yazacağım. ")
                 + "Botun son durumunu /durum ile görebilirsin.")
        if self.gonder(metin):
            b["ilk_bildirim"] = True

    # ------------------------------------------------------------ ana akış
    def calistir(self):
        self.ayarlari_hazirla()
        self.komutlari_isle()
        self.ayar_degisikligini_bildir()
        if self.teshis_gerekli():
            try:
                self.teshis_yap()
            except Exception:
                log("teşhis sırasında hata:", traceback.format_exc())
        adaylar = []
        for tara in (self.akakce_tara, self.trendyol_tara, self.hepsiburada_tara):
            if self.sure_doldu():
                break
            try:
                adaylar += tara()
            except Exception:
                log("tarama hatası:", traceback.format_exc())
        log(f"Toplam aday: {len(adaylar)}")
        self.dogrula(adaylar)
        gonderilen = self.firsatlari_gonder()
        toplam = sum(self.incelenen.values())
        self.durum.gunluk_say("incelenen", toplam, self.bugun)
        b = self.durum.v["bilgi"]
        b["son_tarama"] = f"{simdi():%d.%m.%Y %H:%M}"
        b["son_redler"] = R.neden_ozeti(self.red)
        self.ilk_bildirim(gonderilen)
        self.durum_dosyasi()
        log(f"Bitti: {toplam} ürün incelendi, {len(self.gecenler)} fırsat, {gonderilen} gönderildi. "
            f"Elenme nedenleri: {b['son_redler'] or '-'}")


def main():
    c = None
    try:
        c = Calisma()
        c.calistir()
        c.durum.v["bilgi"]["ardisik_cokme"] = 0
    except Exception:
        log("BEKLENMEYEN HATA:", traceback.format_exc())
        if c is not None:
            b = c.durum.v.setdefault("bilgi", {})
            b["ardisik_cokme"] = b.get("ardisik_cokme", 0) + 1
            if b["ardisik_cokme"] == 3:
                c.gonder("⚠️ Bot son 3 turdur bir hatayla karşılaşıyor. Ayrıntılar GitHub'daki Actions "
                         "sekmesinde; Claude'a gösterirsen düzeltebilir.")
    finally:
        if c is not None:
            try:
                c.durum.temizle()
                c.durum.kaydet()
            except Exception:
                log("durum kaydedilemedi:", traceback.format_exc())
            c.istemci.kapat()
