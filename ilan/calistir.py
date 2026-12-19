"""İlan botunun bir turu: komutları işler, resmî siteleri tarar, uygun ilanları Telegram'a gönderir.

Depo ve çalışma kayıtları herkese açık olduğu için buradaki hiçbir log satırı kişisel bilgi, gönderilen ilanın
adı ya da elenme nedeni içermez; yalnızca sayılar yazılır.
"""
import os
import re
import time
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

from bot.ortak import TR_SAAT, html_kacis, log, sade, simdi
from bot.telegram import Telegram, TelegramHatasi

from . import asker
from . import komutlar as K
from . import mesaj as M
from . import osym
from .durum import Durum
from .kaynaklar import (Ag, AgHatasi, IlanGov, Iskur, grup_bul, kurum_kaynaklari, oncelikli_mi, ust_duzey_mi,
                        uzatma_mi)
from .kurallar import ilani_degerlendir, lise_gecer_mi, okul_yaziyor_mu, secim_yontemi
from .sartlar import Ilan, il_kontenjani
from .tabanlar import taban_satiri

KOK = Path(__file__).resolve().parent.parent
VERI = KOK / "ilan_veri"
TARAMA_ARALIGI = 50 * 60            # okunabilen site en sık 50 dakikada bir taranır; okunamayan her turda denenir
TAM_TARAMA = 20 * 3600              # günde bir kez listenin tamamı gezilir
TUR_SINIRI = 14 * 60                # bir tur en fazla bu kadar sürer; kalanlar sonraki tura kalır
ESKI_DUYURU = 14                    # son günü yazmayan duyuru bu kadar günden eskiyse geçilir
HATA_UYARISI = 24 * 3600            # bir site bu kadar süre hiç okunamazsa haber verilir
OSYM = SimpleNamespace(kod="osym", ad="ÖSYM (KPSS tercih kılavuzları)")


def sessiz_mi(an=None):
    return (an or simdi()).hour < 8


class Calisma:
    def __init__(self, veri=VERI, ag=None, tg=None, token=None):
        self.token = token if token is not None else os.environ.get("ILAN_TELEGRAM_TOKEN", "").strip()
        self.ag = ag or Ag()
        self.tg = tg or (Telegram(self.token) if self.token else None)
        self.durum = Durum(veri, self.token)
        self.basla = time.time()
        self.sayac = {"yeni": 0, "gonderilen": 0, "elenen": 0}

    # ------------------------------------------------------------ ana akış
    def calistir(self):
        if not self.tg:
            log("ILAN_TELEGRAM_TOKEN tanımlı değil; bot çalışmadan çıkıyor. (GitHub > Settings > Secrets)")
            return
        self.durum.yukle()
        try:
            self.komutlari_isle()
            if self.sahip is None:
                log("Bot sahibi henüz yok; bota Başlat (/start) yazılması bekleniyor.")
            elif self.durum.profil.eksikler():
                log("Bilgiler henüz girilmemiş; tarama yapılmadı.")
            elif self.durum.v.get("duraklat"):
                log("Bot duraklatılmış.")
            else:
                self.tara()
                self.osym_bak()
                self.hatirlat()
                self.haftalik()
        finally:
            self.durum.temizle()
            self.durum.kaydet()
            self.ag.kapat()
        log(f"Bitti: {self.sayac['yeni']} yeni ilana bakıldı, {self.sayac['gonderilen']} mesaj gönderildi.")

    @property
    def sahip(self):
        return self.durum.v.get("sahip")

    # ------------------------------------------------------------ Telegram
    def gonder(self, metin, butonlar=None):
        veri = {"chat_id": self.sahip, "text": metin, "parse_mode": "HTML", "disable_notification": sessiz_mi(),
                "link_preview_options": {"is_disabled": True}}
        if butonlar:
            veri["reply_markup"] = {"inline_keyboard": [[{"text": y, "url": u}] for y, u in butonlar]}
        try:
            try:
                self.tg.api("sendMessage", **veri)
            except TelegramHatasi as e:
                if not butonlar or not re.search(r"button|url", str(e), re.I):
                    raise
                veri.pop("reply_markup")           # düğmedeki adres kabul edilmediyse bağlantı yazıyla gider
                veri["text"] += "\n\n" + "\n".join(html_kacis(u) for _, u in butonlar)
                self.tg.api("sendMessage", **veri)
            time.sleep(0.6)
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
        for g in gelenler:
            self.durum.v["tg_offset"] = g["update_id"] + 1
            m = g.get("message") or {}
            sohbet = m.get("chat") or {}
            if sohbet.get("type") != "private" or not m.get("text"):
                continue
            sid, ad = sohbet.get("id"), (m.get("from") or {}).get("first_name", "")
            komut, arguman = K.komutu_ayir(m["text"])
            if self.sahip is None and komut in ("start", "basla"):
                self.durum.v["sahip"] = sid
                log("Bot sahibi kaydedildi.")
                try:
                    self.tg.komut_menusu(K.MENU)
                except TelegramHatasi as e:
                    log("komut menüsü ayarlanamadı:", e)
                self.gonder(K.hosgeldin(ad, self.durum.profil))
                continue
            if sid != self.sahip:
                if komut in ("start", "basla"):
                    try:
                        self.tg.mesaj(sid, "Bu özel bir bottur.")
                    except TelegramHatasi:
                        pass
                continue
            if komut in ("start", "basla"):
                self.gonder(K.hosgeldin(ad, self.durum.profil))
            elif komut in ("kpss", "osym", "tercih"):
                for metin, butonlar in self.kpss_mesajlari():
                    self.gonder(metin, butonlar)
            elif komut is None:
                self.gonder("Komutların listesi için /yardim yaz.")
            else:
                self.gonder(K.isle(komut, arguman, self.durum,
                                   {"durum": self.durum_metni, "ilanlar": self.ilanlar_metni}))

    def ilanlar_metni(self):
        acik = self.durum.acik_ilanlar()
        if not acik:
            return "Şu an başvurabileceğin açık bir ilan yok. Çıkar çıkmaz yazacağım."
        return M.liste_mesaji(acik, f"Açık ilanlar ({len(acik)})")

    def durum_metni(self):
        v = self.durum.v
        satirlar = ["<b>Durum</b>"]
        if v.get("son_tarama"):
            satirlar.append(f"Son tarama: {datetime.fromtimestamp(v['son_tarama'], TR_SAAT):%d.%m %H:%M}")
        else:
            satirlar.append("Henüz tarama yapılmadı.")
        satirlar.append(f"Sana uyan açık ilan: {len(self.durum.acik_ilanlar())}")
        bozuk = self.okunamayanlar()
        satirlar.append("Okunamayan site: " + (html_kacis(", ".join(bozuk)) if bozuk else "yok"))
        if v["elenme"]:
            satirlar += ["", "<b>Son 30 günde elenen kadroların nedeni</b>"] + M.elenme_ozeti(v["elenme"])
        if v.get("duraklat"):
            satirlar += ["", "⏸ Bot duraklatıldı (/devam ile başlat)"]
        return "\n".join(satirlar)

    # ------------------------------------------------------------ tarama
    def sure_doldu(self):
        return time.time() - self.basla > TUR_SINIRI

    def tara(self):
        v = self.durum.v
        sirada = [k for k in kurum_kaynaklari() + [Iskur(), IlanGov()]
                  if time.time() - v["kaynak"].get(k.kod, {}).get("iyi", 0) >= TARAMA_ARALIGI]
        if not sirada:
            log("Siteler son bir saat içinde tarandı; bu tur yalnızca komutlara bakıldı.")
            return
        tam = time.time() - v.get("son_tam", 0) >= TAM_TARAMA
        for kaynak in sirada:
            if self.sure_doldu():
                log("Süre doldu, kalan siteler sonraki tura kaldı.")
                break
            try:
                if self.kaynagi_isle(kaynak, tam):
                    self.kaynak_iyi(kaynak)
                    if kaynak.kod == "ilangov" and tam:
                        v["son_tam"] = int(time.time())
            except (AgHatasi, TelegramHatasi) as e:
                self.kaynak_kotu(kaynak, e)
            except Exception as e:  # bir sitedeki beklenmedik hata diğerlerini durdurmasın
                self.kaynak_kotu(kaynak, AgHatasi(f"beklenmeyen hata ({type(e).__name__})"))
            self.durum.kaydet()
        v["son_tarama"] = int(time.time())

    def kaynagi_isle(self, kaynak, tam):
        biliniyor = lambda o: self.durum.biliniyor(kaynak.kod, o.kimlik)
        if kaynak.kod == "iskur":
            ogeler, _ = kaynak.liste(self.ag, self.durum.profil.il)
        else:
            ogeler, _ = kaynak.liste(self.ag, biliniyor, tam)
        yeni = [o for o in ogeler if not biliniyor(o)]
        log(f"{kaynak.ad}: listede {len(ogeler)} ilan, {len(yeni)} yeni")
        for o in yeni:
            if self.sure_doldu():
                log("Süre doldu, kalan ilanlar sonraki tura kaldı.")
                return False
            if kaynak.kod != "iskur" and ust_duzey_mi(o.baslik):
                self.durum.isaretle(kaynak.kod, o.kimlik, "ust", o.baslik)
                continue
            self.sayac["yeni"] += 1
            try:
                ilan = kaynak.oku(self.ag, o)
            except AgHatasi as e:          # tek ilan açılmadıysa diğerlerine devam, buna sonra yine bakılır
                self.ilan_acilmadi(kaynak, o, e)
                continue
            karar = self.ilani_isle(kaynak, o, ilan)
            if karar:
                self.durum.isaretle(kaynak.kod, o.kimlik, karar, ilan.kurum if ilan else "")
        return True

    def ilan_acilmadi(self, kaynak, oge, hata):
        """Üç denemede de açılmayan alım duyurusunu şartsız olarak haber verir."""
        k = f"{kaynak.kod}:{oge.kimlik}"
        n = self.durum.v["acilmayan"][k] = self.durum.v["acilmayan"].get(k, 0) + 1
        log(f"{kaynak.ad}: bir ilan açılamadı ({hata}); {n}. deneme")
        if n < 3:
            return
        self.durum.v["acilmayan"].pop(k)
        if kaynak.kod != "ilangov":
            ilan = Ilan(oge.kimlik, oge.url, baslik=oge.baslik, kurum=oge.kurum, son_gun=oge.ek.get("son"))
            metin, butonlar = M.belirsiz_mesaji(ilan, "Sayfası bende açılmadı; şartlarına ilandan bak.",
                                                oncelikli_mi(ilan))
            self._say(self.gonder(metin, butonlar))
        self.durum.isaretle(kaynak.kod, oge.kimlik, "acilmadi")

    def kaynak_iyi(self, kaynak):
        self.durum.v["kaynak"][kaynak.kod] = {"ad": kaynak.ad, "iyi": int(time.time())}

    def kaynak_kotu(self, kaynak, hata):
        k = self.durum.v["kaynak"].setdefault(kaynak.kod, {})
        k["ad"] = kaynak.ad
        ilk = k.setdefault("ilk_hata", int(time.time()))
        log(f"{kaynak.ad}: bu tur okunamadı ({hata})")
        if not k.get("uyarildi") and time.time() - ilk >= HATA_UYARISI:
            k["uyarildi"] = self.gonder(
                f"⚠️ {html_kacis(kaynak.ad)} sitesini bir gündür okuyamıyorum. Bu sitedeki ilanları "
                "kaçırıyor olabilirim; arada kendin de bak.")

    def okunamayanlar(self):
        """Üç saattir okunamayan siteler (tek tük kopmalar sayılmaz)."""
        return [k["ad"] for k in self.durum.v["kaynak"].values()
                if k.get("ilk_hata") and time.time() - k["ilk_hata"] >= 3 * 3600]

    # ------------------------------------------------------------ tek ilan
    def ilani_isle(self, kaynak, oge, ilan):
        """İlanı değerlendirip gerekiyorsa gönderir -> karar ('gonderildi', 'elendi', ...) ya da None (sonra dene)."""
        if ilan is None:
            return "yok"
        if ilan.son_gun and ilan.son_gun < date.today():
            return "gecmis"
        if not ilan.son_gun and oge.tarih and (date.today() - oge.tarih).days > ESKI_DUYURU:
            return "gecmis"          # son günü okunamayan eski duyuru yeni ilan gibi gönderilmesin
        oncelik = oncelikli_mi(ilan)
        grup = kaynak.grup or grup_bul(ilan)
        imza = f"{grup}|{ilan.son_gun}" if grup and ilan.son_gun else None
        eski = self.durum.v["imza"].get(imza) if imza else None
        if eski and eski.get("s") != kaynak.kod:
            return "mukerrer"

        if uzatma_mi(ilan.baslik) or re.search(r"^(?:duzeltme|iptal) ilani", sade(ilan.baslik)):
            return self.duzeltme_isle(kaynak, oge, ilan)

        if ilan.ozel.get("kilavuz_kapali"):
            metin, butonlar = M.belirsiz_mesaji(
                ilan, "Şartları kılavuzda yazıyor. Site o dosyayı botlara kapattığı için okuyamadım; "
                      "aşağıdaki düğmeden açıp kendin bak.", oncelik)
            return self.ilani_gonder(kaynak, oge, ilan, metin, butonlar, "belirsiz", "Şartları kılavuzda", imza)

        profil = self.durum.profil
        if "asker" in ilan.ozel:
            sonuclar = [(k, asker.degerlendir(ilan.ozel["asker"], profil)) for k in ilan.kadrolar]
        else:
            sonuclar = ilani_degerlendir(ilan, profil, bool(oncelik))
            ilan.ozel.setdefault("secim", secim_yontemi(ilan))
        uyanlar = [(k, s) for k, s in sonuclar if s.durum != "elendi"]
        if uyanlar:
            if "asker" not in ilan.ozel:
                self.ek_bilgi(ilan, uyanlar, profil, grup)
            metin, butonlar = M.ilan_mesaji(ilan, uyanlar, oncelik)
            durumu = "notlu" if any(s.durum == "notlu" for _, s in uyanlar) else "uygun"
            kadro = ", ".join(dict.fromkeys(k.ad for k, _ in uyanlar))
            return self.ilani_gonder(kaynak, oge, ilan, metin, butonlar, durumu, kadro, imza)
        if sonuclar:
            self.durum.elendi_say(sorted({s.nedenler[0][0] for _, s in sonuclar if s.nedenler}))
            self.sayac["elenen"] += 1
            if imza:
                self.durum.v["imza"][imza] = {"s": kaynak.kod, "t": int(time.time()), "d": "elendi"}
            return "elendi"
        neden = None
        if lise_gecer_mi(ilan) and (oncelik or not ilan.kadrolar):
            neden = "Bu ilandaki kadroları tek tek okuyamadım ama lise mezunu geçiyor. Şartlarına ilandan bak."
        elif not ilan.kadrolar and (oncelik or kaynak.grup) and not okul_yaziyor_mu(ilan):
            neden = "Yeni bir alım duyurusu. Şartlarını okuyamadım, ilandan bak."
        if neden:
            metin, butonlar = M.belirsiz_mesaji(ilan, neden, oncelik)
            return self.ilani_gonder(kaynak, oge, ilan, metin, butonlar, "belirsiz", "Şartları ilandan bak", imza)
        return "ust"

    @staticmethod
    def ek_bilgi(ilan, uyanlar, profil, grup):
        """Klavye sınavı, tek başvuru hakkı ve geçen alımın tabanı gibi karar verdiren bilgiler."""
        s = sade(ilan.genel + " " + " ".join(k.metin for k, _ in uyanlar))
        bilgi = ilan.ozel.setdefault("bilgi", [])
        if re.search(r"uc dakikada(?: \w+){0,8} doksan kelime", s):
            kim = ", ".join(k.ad for k, _ in uyanlar if re.search(r"uc dakikada(?: \w+){0,8} doksan kelime",
                                                                  sade(k.metin)))
            bilgi.append((f"{kim}: bilgisayarda" if kim else "Bilgisayarda")
                         + " 3 dakikada en az 90 doğru kelime yazma sınavı var")
        if re.search(r"sadece bir unvan icin|birden fazla adalet komisyonuna|farkli komisyona birden fazla basvuru", s):
            bilgi.append("Yalnızca bir ünvana ve bir yere başvurabiliyorsun; fazlası hepsini geçersiz yapıyor")
        adlar = sade(" ".join(k.ad for k, _ in uyanlar))
        for kim, kadro, mezun in (("Gardiyanlıkta ceza infaz", "infaz ve koruma", "ceza infaz ve guvenlik hizmetleri"),
                                  ("Kâtiplikte adalet ve hukuk", "katib", "hukuk fakultesi")):
            if kadro in adlar and any(mezun in s[max(0, m.start() - 450):m.start()]
                                      for m in re.finditer("diger adaylar ise bu siralamayi takiben", s)):
                bilgi.append(f"{kim} mezunları sıralamada öne geçiyor" + (
                    ". Genel kontenjanı ayrı verilen yerlerde bu öncelik yok; hangileri olduğu ilanın Ek-1 listesinde "
                    "yazıyor" if "kontenjan grubu icin ayri" in s else ""))
        pay = il_kontenjani(ilan, profil.il)
        if pay:
            bilgi.append(f"{profil.il} kontenjanı: {pay}")
        ilan.ozel["taban"] = [t for t in (taban_satiri(k, profil, grup) for k, _ in uyanlar) if t]

    def duzeltme_isle(self, kaynak, oge, ilan):
        """Süre uzatımı / düzeltme / iptal: daha önce gönderilmiş ilanla eşleştirir."""
        kurum = sade(ilan.kurum) or sade(ilan.baslik)
        acik = next((a for a in self.durum.v["acik"] if a.get("kurum") and a["kurum"] == kurum), None)
        s = sade(ilan.baslik)
        if acik:
            if uzatma_mi(ilan.baslik) and ilan.son_gun:
                acik["son"], acik["saat"], acik["hatirlatildi"] = ilan.son_gun.isoformat(), ilan.son_saat, False
                neden = f"Daha önce gönderdiğim ilanın süresi uzatıldı: {acik['baslik']}"
            elif s.startswith("iptal"):
                self.durum.v["acik"].remove(acik)
                neden = f"Daha önce gönderdiğim ilan iptal edildi: {acik['baslik']}"
            else:
                neden = f"Daha önce gönderdiğim ilanda düzeltme yapıldı: {acik['baslik']}"
        elif uzatma_mi(ilan.baslik) and not self.durum.uymayan_kurum_mu(ilan.kurum):
            neden = ("Bu alımın başvuru süresi uzatılmış. İlk ilan yayından kalktığı için kadrolarını göremiyorum; "
                     "lise mezunu alıp almadığına Kariyer Kapısı'ndan bak.")
        else:
            return "ust"
        metin, butonlar = M.belirsiz_mesaji(ilan, neden, etiket="🔁 <b>İLAN DEĞİŞTİ</b>" if acik else None)
        return "gonderildi" if self._say(self.gonder(metin, butonlar)) else None

    def _say(self, oldu):
        self.sayac["gonderilen"] += 1 if oldu else 0
        return oldu

    def ilani_gonder(self, kaynak, oge, ilan, metin, butonlar, durumu, kadro, imza):
        if not self._say(self.gonder(metin, butonlar)):
            return None
        yakin = ilan.son_gun is not None and (ilan.son_gun - date.today()).days <= 2
        self.durum.acik_ekle({
            "k": f"{kaynak.kod}:{oge.kimlik}", "baslik": M.baslik_yaz(ilan.baslik), "url": ilan.url, "kadro": kadro,
            "d": durumu,
            "son": ilan.son_gun.isoformat() if ilan.son_gun else None, "saat": ilan.son_saat,
            "kurum": sade(ilan.kurum), "hatirlatildi": yakin})
        if imza:
            self.durum.v["imza"][imza] = {"s": kaynak.kod, "t": int(time.time()), "d": "gonderildi"}
        return "gonderildi"

    # ------------------------------------------------------------ ÖSYM KPSS merkezi atama
    def osym_bak(self):
        """Yeni KPSS tercih kılavuzu ya da yerleştirme sonucu var mı (en sık üç saatte bir)."""
        v = self.durum.v["osym"]
        if time.time() - v.get("son", 0) < osym.BAKIS_ARALIGI or self.sure_doldu():
            return
        try:
            if self.osym_turu(v):
                v["son"] = int(time.time())
            self.kaynak_iyi(OSYM)
        except (AgHatasi, TelegramHatasi) as e:
            self.kaynak_kotu(OSYM, e)
        except Exception as e:  # ÖSYM'deki beklenmeyen bir hata botun geri kalanını durdurmasın
            self.kaynak_kotu(OSYM, AgHatasi(f"beklenmeyen hata ({type(e).__name__})"))
        self.durum.kaydet()

    def osym_turu(self, v):
        """-> True: her şey işlendi; False: gönderilemeyen mesaj var, sonraki turda yeniden denenir."""
        bugun = date.today()
        donemler, gecmis = v.setdefault("donem", {}), v.setdefault("gecmis", {})
        kilavuzlar = osym.kilavuz_listesi(self.ag)
        if not kilavuzlar:
            raise AgHatasi("ÖSYM: kılavuz listesi okunamadı")
        yeni = [d for d in kilavuzlar if d.kod not in donemler and (
            (d.tarih and (bugun - d.tarih).days <= osym.YENI_SINIR) or (not d.tarih and d in kilavuzlar[:3]))]
        log(f"ÖSYM: listede {len(kilavuzlar)} KPSS kılavuzu, {len({d.kod for d in yeni})} yeni")
        tamam, sayisallar = True, None
        for kod in dict.fromkeys(d.kod for d in yeni):
            kayit = None
            for d in (x for x in yeni if x.kod == kod):      # aynı dönemin değişiklik sayfası da listede olabilir
                kayit = osym.kilavuz_oku(self.ag, d)
                if kayit:
                    break
            if not kayit:
                donemler[kod] = {"durum": "lise_yok", "t": int(time.time())}
                continue
            log(f"ÖSYM KPSS-{kod}: lise tablosunda {kayit['toplam_kod']} satır")
            if kayit.get("son") and kayit["son"] < bugun.isoformat():
                kayit["durum"] = "gecmis"
            else:
                if sayisallar is None:
                    sayisallar = osym.sayisal_listesi(self.ag)
                onceki = osym.gecmis_ozeti(gecmis, osym.gecmis_hesapla(self.ag, kilavuzlar, sayisallar, kod, gecmis),
                                           self.durum.profil)
                if not self.osym_gonder(osym.kilavuz_mesajlari(kayit, self.durum.profil, onceki)):
                    tamam = False
                    continue
                kayit["durum"] = "gonderildi"
            donemler[kod] = kayit
            self.durum.kaydet()
        bekleyen = {k for k, x in donemler.items() if x.get("durum") == "gonderildi" and not x.get("sonuc")}
        if bekleyen:
            if sayisallar is None:
                sayisallar = osym.sayisal_listesi(self.ag)
            for d in sayisallar:
                kayit = donemler.get(d.kod)
                if d.kod not in bekleyen or kayit.get("sonuc"):
                    continue
                tabanlar = osym.taban_oku(self.ag, d)
                if not tabanlar:
                    continue
                if not self.osym_gonder(osym.sonuc_mesajlari(kayit, tabanlar, self.durum.profil)):
                    tamam = False
                    continue
                gecmis[d.kod] = osym.gecmis_kaydi(kayit, tabanlar)
                kayit["sonuc"] = {"t": int(time.time()), "taban": gecmis[d.kod]["taban"]}
                log(f"ÖSYM KPSS-{d.kod}: yerleştirme sonuçları okundu")
        return tamam

    def osym_gonder(self, mesajlar):
        """Mesajları sırayla gönderir -> ilk mesaj gittiyse True."""
        sonuclar = [self._say(self.gonder(metin, butonlar)) for metin, butonlar in mesajlar]
        return bool(sonuclar and sonuclar[0])

    def kpss_mesajlari(self, bugun=None):
        """/kpss: tercihi açık dönemde sana uyan kadrolar; yoksa son dönemin tabanları."""
        v = self.durum.v["osym"]
        bugun = (bugun or date.today()).isoformat()
        kayitlar = sorted((x for x in v.get("donem", {}).values() if x.get("satirlar")),
                          key=lambda x: x.get("t", 0), reverse=True)
        acik = next((x for x in kayitlar if x.get("son") and x["son"] >= bugun), None)
        if acik:
            gecmis = v.get("gecmis", {})
            onceki = osym.gecmis_ozeti(gecmis, osym.son_gecmis(gecmis, acik["donem"]), self.durum.profil)
            return osym.kilavuz_mesajlari(acik, self.durum.profil, onceki)
        son = next((x for x in kayitlar if x.get("sonuc")), None)
        if son:
            return osym.sonuc_mesajlari(son, son["sonuc"]["taban"], self.durum.profil)
        return [("Şu an tercihi açık bir KPSS merkezi ataması yok. Yeni tercih kılavuzu çıkınca sana uyan "
                 "kadroları kodlarıyla göndereceğim.", None)]

    # ------------------------------------------------------------ hatırlatma ve haftalık özet
    def hatirlat(self, an=None):
        an = an or simdi()
        if not 9 <= an.hour < 22:
            return
        yakin = [a for a in self.durum.acik_ilanlar(an.date()) if a.get("son") and not a.get("hatirlatildi")
                 and (date.fromisoformat(a["son"]) - an.date()).days <= 2]
        if yakin and self.gonder(M.liste_mesaji(yakin, "⏰ Son günleri yaklaşan ilanlar", an.date())):
            for a in yakin:
                a["hatirlatildi"] = True

    def haftalik(self, an=None):
        an = an or simdi()
        hafta = f"{an.isocalendar().year}-{an.isocalendar().week}"
        if an.weekday() != 6 or an.hour < 18 or self.durum.v["hafta"].get("son") == hafta:
            return
        sinir = an.timestamp() - 7 * 86400
        bakilan = sum(1 for x in self.durum.v["ilan"].values() if x.get("t", 0) >= sinir)
        gonderilen = sum(1 for x in self.durum.v["ilan"].values()
                         if x.get("t", 0) >= sinir and x.get("d") == "gonderildi")
        elenen = [x for x in self.durum.v["elenme"] if x[0] >= sinir]
        satirlar = ["<b>Haftanın özeti</b>", f"{bakilan} yeni ilana baktım, {gonderilen} tanesini sana gönderdim."]
        if elenen:
            satirlar += ["", "Lise düzeyinde olup sana uymayanların nedeni:"] + M.elenme_ozeti(elenen, 4)
        satirlar += ["", f"Şu an açık ilanın: {len(self.durum.acik_ilanlar(an.date()))} (/ilanlar)"]
        if self.gonder("\n".join(satirlar)):
            self.durum.v["hafta"]["son"] = hafta


def ana():
    if os.environ.get("TESHIS") == "1":
        from .teshis import calistir
        calistir()
        return
    Calisma().calistir()
