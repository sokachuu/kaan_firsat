"""İlan kaynakları: yalnızca resmî kurum siteleri.

Her kaynak iki iş yapar:
  liste(...) : yayındaki ilanların kısa listesi  -> [Oge]
  oku(oge)   : tek bir ilanın şartları            -> Ilan (okunamazsa None)

Siteler yavaş ve kimliği açık bir şekilde okunur; engel ya da doğrulama çıkarsa üstüne gidilmez.
"""
import json
import re
import socket
import subprocess
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from curl_cffi import requests as creq

from bot.ortak import sade

from . import asker
from .kurallar import okul_yaziyor_mu
from .metin import AYLAR, corba, duz, gun_yaz, pdf_satirlari, satir_ve_tablolar, tarihler
from .sartlar import Ilan, Kadro, ad_duzelt, duyuru_coz, govdeyi_coz, ilan_gov_coz, sayi_oku

UA = ("Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; "
      "+https://github.com/sokachuu/kaan_firsat)")


class AgHatasi(Exception):
    pass


class AgYasak(AgHatasi):
    """Site bu adresi robots.txt ile botlara kapatmış."""


@dataclass
class Oge:
    kimlik: str
    baslik: str
    url: str
    kaynak: str
    tarih: date = None
    kurum: str = ""
    ek: dict = field(default_factory=dict)


# ---------------------------------------------------------------- ağ
class Ag:
    """Aynı siteye istekler arasında bekleyen sade istemci + JavaScript'li sayfalar için Chrome."""

    def __init__(self, bekleme=1.5):
        self.oturum = creq.Session()
        self.bekleme = bekleme
        self._son = {}
        self._acik = {}
        self._robots = {}

    def _izinli_mi(self, url):
        """Sitenin robots.txt dosyasında botlara kapattığı adres açılmaz."""
        ev = urlparse(url).hostname or ""
        if ev not in self._robots:
            kurallar = RobotFileParser()
            try:
                r = self.oturum.get(f"https://{ev}/robots.txt", headers={"User-Agent": UA}, timeout=(12, 30))
            except Exception as e:
                raise AgHatasi(f"{ev}: robots.txt okunamadı ({type(e).__name__})")
            duz_metin = r.status_code == 200 and "<html" not in r.text[:500].lower()
            kurallar.parse(r.text.splitlines() if duz_metin else [])
            self._robots[ev] = kurallar
        if not self._robots[ev].can_fetch("IlanTakipBotu", url):
            raise AgYasak(f"{ev}: site bu adresi botlara kapatmış")

    def _bagli_mi(self, url):
        """GitHub her turu başka bir makinede çalıştırır; bazı siteler bazı makinelere hiç cevap vermez.
        Öyleyse beklemeden vazgeçilir, site bir sonraki turda yeniden denenir."""
        ev = urlparse(url).hostname or ""
        if ev not in self._acik:
            self._acik[ev] = False
            for _ in range(2):
                try:
                    socket.create_connection((ev, 443), timeout=10).close()
                    self._acik[ev] = True
                    break
                except OSError:
                    continue
        if not self._acik[ev]:
            raise AgHatasi(f"{ev}: bu makineden bağlanılamıyor")

    def _sirasini_bekle(self, url):
        self._bagli_mi(url)
        self._izinli_mi(url)
        ev = urlparse(url).hostname or ""
        gecen = time.time() - self._son.get(ev, 0)
        if gecen < self.bekleme:
            time.sleep(self.bekleme - gecen)
        self._son[ev] = time.time()

    def istek(self, yontem, url, deneme=2, **kw):
        basliklar = {"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9", **kw.pop("headers", {})}
        son = "bilinmeyen hata"
        for n in range(deneme):
            self._sirasini_bekle(url)
            try:
                r = self.oturum.request(yontem, url, headers=basliklar, timeout=(12, kw.get("timeout", 45)),
                                        **{k: v for k, v in kw.items() if k != "timeout"})
            except Exception as e:
                son = type(e).__name__
                time.sleep(3 * (n + 1))
                continue
            if r.status_code == 200:
                return r
            son = f"HTTP {r.status_code}"
            if r.status_code in (403, 404, 410, 429):
                break
            time.sleep(3 * (n + 1))
        raise AgHatasi(f"{urlparse(url).hostname}: {son}")

    def sayfa(self, url, **kw):
        return self.istek("GET", url, **kw).text

    def dosya(self, url):
        return self.istek("GET", url, timeout=90).content

    def krom(self, url, butce=15000):
        self._sirasini_bekle(url)
        try:
            p = subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox",
                                f"--virtual-time-budget={butce}", "--dump-dom", url],
                               capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise AgHatasi(f"{urlparse(url).hostname}: tarayıcı {type(e).__name__}")
        if len(p.stdout) < 500:
            raise AgHatasi(f"{urlparse(url).hostname}: boş sayfa")
        return p.stdout

    def kapat(self):
        self.oturum.close()


# ---------------------------------------------------------------- duyuru başlığı süzgeci
_ALIM = re.compile(r"\balim|\balinaca|\btemin|\balinmasi|istihdam\w* (?:\w+ ){0,2}ilan|"
                   r"(?:pomem|pmyo|bekci|polis meslek).*(?:basvuru|giris sinav|ogrenci aday)|"
                   r"(?:basvuru|kilavuz).*(?:pomem|pmyo|bekci|polis meslek)")
_KIM = re.compile(r"personel|memur|\bisci|sofor|hizmetli|bekci|polis|pomem|pmyo|\ber\b|erbas|guvenlik|kati[pb]|"
                  r"mubasir|zabita|itfaiye|gorevli|pozisyon|\bkorucu|ogrenci alimi")
# alımın sonraki aşamaları ve alımla ilgisi olmayan duyurular
_SONRASI = re.compile(
    r"sonuc|sozlu sinav|uygulamali sinav|sinava|sinav (?:tarih|yer|takvim|giris|duyuru)|tercih|yerlestir|"
    r"atama(?!li)|atanan|nakil|gorevde yuksel|unvan degis|itiraz|uygulama metin|egitim (?:programi|takvimi)|"
    r"\bstaj(?!yer)|ihale|hizmet alimi|malzeme|mal alimi|mal ve hizmet|noter|\bkura\b|kesin kayit|"
    r"cagri(?! merkez)|iptal|gecis|yuksek lisans|doktora|lisansustu|kursiyer|kazanan|hak kazan|istenilecek belge|"
    r"sehit yakin|malul|\bengelli")
# lise mezununun giremeyeceği işler; başlıkta lise düzeyi bir kadro da geçiyorsa ilan yine açılıp okunur
_UST_DUZEY = re.compile(
    r"mufettis|uzman yardimci|kaymakam|\balan uzmani|bireysel danisman|bilisim personel|"
    r"\bmuhendisi?\b|ogretim (?:uyesi|elemani|gorevlisi)|akademik personel|denetci yardimci|"
    r"hakim (?:\w+ ){0,2}aday|tetkik hakim|\bavukat|restorator|doktora|yuksek lisans|vergi denetim|subay|"
    r"pilot|\btabip|\bhekim|cozumleyici|mutercim|psikolog|pedagog|kontrolor|idare memuru ogrenci")
_LISE_KADRO = re.compile(
    r"destek personel|hizmetli|sofor|guvenlik gorevli|buro personel|buro iscisi|kati[pb]|mubasir|\bisci|temizlik|"
    r"bekci|memur(?!u ogrenci)|polis|erbas|\ber\b|itfaiye|zabita|cesitli|muhtelif")


def ust_duzey_mi(baslik):
    s = sade(baslik)
    return bool(_UST_DUZEY.search(s) and not _LISE_KADRO.search(s))


def alim_duyurusu_mu(baslik):
    s = sade(baslik)
    return bool(_ALIM.search(s) and _KIM.search(s) and not _SONRASI.search(s)) and not ust_duzey_mi(baslik)


def uzatma_mi(baslik):
    """Başvuru süresinin uzatılması (tercih, belge ya da ihale süresi değil)."""
    s = sade(baslik)
    return bool(re.search(r"sure(?:si)?(?:nin)? uzat", s)
                and not re.search(r"tercih|\bsinav|belge|ihale|evrak|egitim", s))


# ---------------------------------------------------------------- ilan.gov.tr
class IlanGov:
    ad = "ilan.gov.tr"
    kod = "ilangov"
    grup = None
    kok = "https://www.ilan.gov.tr"
    yol = "/ilan/kategori/44/kamu-personel-alim-ve-sinavlari"

    def sayfayi_coz(self, html):
        cikan = []
        for a in corba(html).find_all("a", href=re.compile(r"^/ilan/\d+/kamu-akademik")):
            no = re.match(r"/ilan/(\d+)/", a["href"]).group(1)
            baslik = re.sub(r"\s*-\s*[A-Z]{2,5}\d{4,}\s*$", "", duz(a.get("title") or ""))
            kurum = duz(a.find("span").get_text(" ")) if a.find("span") else ""
            if no not in {o.kimlik for o in cikan}:
                cikan.append(Oge(no, baslik or kurum, self.kok + a["href"], self.kod, kurum=kurum))
        return cikan

    def liste(self, ag, biliniyor, tam=False, en_fazla=14):
        """Yeni ilan çıkmayan ilk sayfada durur; 'tam' ise bütün sayfaları gezer. -> (ogeler, tamamı mı)."""
        hepsi = []
        for n in range(1, en_fazla + 1):
            url = self.kok + self.yol + (f"?currentPage={n}" if n > 1 else "")
            sayfa = self.sayfayi_coz(ag.krom(url))
            if not sayfa:
                if n == 1:
                    raise AgHatasi("ilan.gov.tr: liste okunamadı")
                return hepsi, True
            yeni = [o for o in sayfa if o.kimlik not in {x.kimlik for x in hepsi}]
            hepsi += yeni
            if not yeni or len(sayfa) < 12:
                return hepsi, True
            if not tam and all(biliniyor(o) for o in yeni):
                return hepsi, False
        return hepsi, False

    def oku(self, ag, oge):
        ilan = ilan_gov_coz(ag.krom(oge.url), oge.kimlik, oge.url)
        if ilan:
            ilan.kurum = ilan.kurum or oge.kurum
        return ilan


# ---------------------------------------------------------------- İŞKUR e-Şube
class Iskur:
    ad = "İŞKUR"
    kod = "iskur"
    grup = None
    kok = "https://esube.iskur.gov.tr"
    ara = "/Istihdam/AcikIsIlanAra.aspx"

    @staticmethod
    def form(html):
        f = corba(html).find("form")
        if not f:
            raise AgHatasi("İŞKUR: arama formu bulunamadı")
        veri = {}
        for e in f.find_all(["input", "select"]):
            ad = e.get("name")
            if not ad:
                continue
            if e.name == "select":
                o = e.find("option", selected=True) or e.find("option")
                veri[ad] = (o.get("value") if o is not None else "") or ""
            elif e.get("type") in ("hidden", "text"):
                veri[ad] = e.get("value") or ""
            elif e.get("type") in ("checkbox", "radio") and e.has_attr("checked"):
                veri[ad] = e.get("value") or "on"
        return veri

    def sonuclari_coz(self, html):
        s = corba(html)
        ogeler = []
        for a in s.select("a[data-ilanno]"):
            no = a["data-ilanno"].strip()
            tr = a.find_parent("tr")
            isveren = tr.select_one("span[id$=ctlIsverenDL]") if tr else None
            t = tarihler(a.get("data-sontarih") or "")
            meslek = duz(a.get("data-meslekler") or "")
            ogeler.append(Oge(no, meslek, f"{self.kok}/Istihdam/AcikIsIlanDetay.aspx?uiID={no}", self.kod,
                              kurum=duz(isveren.get_text(" ")) if isveren else "",
                              ek={"son": t[0][0] if t else None, "yer": duz(a.get("data-il") or ""),
                                  "adet": sayi_oku(a.get("data-acikissayi") or "")}))
        metin = duz(s.get_text(" "))
        if not ogeler and "kayıt bulunamadı" not in metin:
            raise AgHatasi("İŞKUR: sonuç sayfası okunamadı")
        m = re.search(r"/ (\d+) Sayfaya Git", metin)
        return ogeler, int(m.group(1)) if m else 1

    def liste(self, ag, il, en_fazla=8):
        """Verilen ilde oturanların başvurabileceği, lise mezununa açık, genel kamu işçi ilanları."""
        url = self.kok + self.ara
        html = ag.sayfa(url)
        veri = self.form(html)
        il_kodu = next((o.get("value") for o in corba(html).select("select[name='ctl04$ctlIl'] option")
                        if sade(o.get_text()) == sade(il)), None)
        if not il_kodu:
            raise AgHatasi("İŞKUR: il listesi okunamadı")
        veri.update({"ctl04$IsyeriTuruRadios": "kamuRadio", "ctl04$ctlIl": il_kodu, "ctl04$ulkeGeneliChk": "on",
                     "ctl04$tercihEdilenIkametChk": "on", "ctl04$ctlOgrenimDurum": "3", "ctl04$ctlKisiselDurum": "9"})
        hedef = "ctl04$ctlAcikIsPageCommand$CommandItem_Search"
        hepsi = []
        for n in range(1, en_fazla + 1):
            r = ag.istek("POST", url, data={**veri, "__EVENTTARGET": hedef, "__EVENTARGUMENT": ""},
                         headers={"Referer": url, "Origin": self.kok}, timeout=60)
            ogeler, sayfa_sayisi = self.sonuclari_coz(r.text)
            hepsi += [o for o in ogeler if o.kimlik not in {x.kimlik for x in hepsi}]
            if n >= sayfa_sayisi:
                break
            veri, hedef = self.form(r.text), "ctl04$ctlDataPagerDetay$btnNext"
        return hepsi, True

    def oku(self, ag, oge):
        html = ag.sayfa(oge.url, headers={"Referer": self.kok + self.ara})
        return self.coz(html, oge)

    @staticmethod
    def coz(html, oge):
        satirlar, _ = satir_ve_tablolar(corba(html).find("form") or html)
        butun = "\n".join(satirlar)
        if "Nitelik ve Beceriler" not in butun:
            return None
        govde, _, kuyruk = butun.partition("Nitelik ve Beceriler")
        bas = govde.rfind("yasal işlem yapma hakları saklıdır.")
        sartlar = govde[bas + 35:].strip() if bas >= 0 else govde
        if "Engelli\" belgesi olanlar" in govde or "eski hükümlü" in govde[:bas if bas > 0 else 0].lower():
            sartlar = 'Geçerli engelli belgesi olanlar başvurabilir.\n' + sartlar
        kuyruk = kuyruk.split("İlan Geri Bildirim")[0]
        # deneyim: "Meslek / Deneyim / Aşçı / 5 / Yıl"
        m = re.search(r"Deneyim\s*\n(?:.*\n)?\s*(\d{1,2})\s*\n?\s*Yıl", kuyruk)
        if m and int(m.group(1)) > 0:
            sartlar += f"\nEn az {m.group(1)} yıl deneyim"
        if "Genel Bölüm Adı" in kuyruk:
            sartlar += "\nOrtaöğretim kurumlarının ilanda sayılan bölümlerinden mezun olmak"
        else:
            sartlar += "\nEn az ortaöğretim mezunu olmak" if re.search(
                r"En Az Öğrenim Seviyesi\s*:?\s*Ortaöğretim", kuyruk) else "\nOrtaöğretim mezunu olmak"
        yer = oge.ek.get("yer") or ""
        calisma = re.search(r"\(([^)]*)\)", yer)
        ilan = Ilan(oge.kimlik, oge.url, baslik=oge.baslik, kurum=oge.kurum,
                    sehir=duz(calisma.group(1)) if calisma else yer, kaynak="İŞKUR", genel="",
                    son_gun=oge.ek.get("son"))
        ilan.kadrolar = [Kadro(ad=oge.baslik, adet=oge.ek.get("adet"), metin=sartlar)]
        kura = re.search(r"Doğrudan Kuraya Tabi", govde)
        sinav = re.search(r"Kurum Sınavına Tabi", govde)
        ilan.ozel["secim"] = ("Doğrudan kurayla alıyor" if kura else
                              "Önce kura, sonra kurumun sınavı var" if sinav else "")
        ilan.ozel["iskur"] = True
        return ilan


# ---------------------------------------------------------------- kurum duyuruları
def _gun_ay(metin, bugun=None):
    """'15 Ara', '11 Ara 2026' -> date (yıl yoksa bugüne en yakın geçmiş)."""
    bugun = bugun or date.today()
    m = re.match(r"(\d{1,2}) ([a-z]{3})\w*(?: (\d{4}))?", sade(metin))
    ay = next((n for k, n in AYLAR.items() if m and k.startswith(m.group(2))), None)
    if not m or not ay:
        return None
    try:
        t = date(int(m.group(3)) if m.group(3) else bugun.year, ay, int(m.group(1)))
        return t if m.group(3) or t <= bugun + timedelta(days=2) else date(bugun.year - 1, ay, int(m.group(1)))
    except ValueError:
        return None


class Duyuru:
    """Kurum sitesindeki duyuru listesi: yalnızca personel alım duyuruları alınır."""
    en_eski = 45          # bundan eski duyurulara bakılmaz (gün)

    def __init__(self, kod, ad, kurum, grup, liste_url, govde=None):
        self.kod, self.ad, self.kurum, self.grup, self.liste_url, self.govde = kod, ad, kurum, grup, liste_url, govde

    def ham_liste(self, html):
        raise NotImplementedError

    def liste(self, ag, biliniyor=None, tam=False):
        hepsi = self.ham_liste(ag.sayfa(self.liste_url))
        if not hepsi:
            raise AgHatasi(f"{self.ad}: duyuru listesi okunamadı")
        sinir = date.today() - timedelta(days=self.en_eski)
        return [o for o in hepsi if (not o.tarih or o.tarih >= sinir)
                and (alim_duyurusu_mu(o.baslik) or (uzatma_mi(o.baslik) and _KIM.search(sade(o.baslik))))], True

    def oku(self, ag, oge):
        html = ag.sayfa(oge.url)
        ilan = duyuru_coz(html, oge.kimlik, oge.url, oge.baslik, self.kurum, self.ad, self.govde)
        self._kilavuz_ekle(ag, ilan, html, oge.url)
        return ilan

    @staticmethod
    def kilavuz_adresi(html, url):
        """Sayfadaki başvuru kılavuzu / ilan PDF'i."""
        adaylar = []
        for a in corba(html).find_all("a", href=re.compile(r"(?i)\.pdf(?:$|\?)|DosyaIndir")):
            s = sade(a.get_text(" ") + " " + a["href"])
            if re.search(r"dilekce|etik|kvkk|aydinlatma|mevzuat|form\b", s):
                continue
            adaylar.append((0 if re.search(r"kilavuz|alim|temin|ilan", s) else 1, urljoin(url, a["href"])))
        return min(adaylar)[1] if adaylar else None

    def _kilavuz_ekle(self, ag, ilan, html, url):
        askerlik_isi = re.search(r"uzman erbas|sozlesmeli er\b|sozlesmeli erbas", sade(ilan.baslik)) is not None
        if not askerlik_isi and ilan.kadrolar and okul_yaziyor_mu(ilan):
            return
        adres = self.kilavuz_adresi(html, url)
        if not adres:
            if askerlik_isi:
                ilan.ozel["asker"] = None
            return
        ilan.ozel["kilavuz"] = adres
        try:
            metin = asker.pdf_metni(ag.dosya(adres))
        except AgYasak:
            ilan.ozel["kilavuz_kapali"], metin = True, ""
        except Exception:
            metin = ""
        if askerlik_isi:
            ilan.ozel["asker"] = asker.kilavuz_oku(metin) if len(metin) > 2000 else None
            asker_ilani_doldur(ilan)
        elif len(metin) > 500:
            gun, saat = ilan.son_gun, ilan.son_saat
            govdeyi_coz(ilan, pdf_satirlari(metin), ilan.tablolar)
            if gun:
                ilan.son_gun, ilan.son_saat = gun, saat


def asker_ilani_doldur(ilan):
    """Kılavuzdan okunanları ilanın ortak alanlarına yazar."""
    v = ilan.ozel.get("asker") or {}
    ad = "Sözleşmeli Er" if re.search(r"sozlesmeli er\b", sade(ilan.baslik)) else "Uzman Erbaş"
    ilan.kadrolar = [Kadro(ad=ad, adet=v.get("adet"), cinsiyet="erkek", taban=v.get("kpss"))]
    if not ilan.son_gun and v.get("son_gun"):
        ilan.son_gun, ilan.son_saat = v["son_gun"], v["son_saat"]
    bilgi = list(v.get("bilgi") or [])
    m = re.search(r"[Ss]ınav ücreti (\d[\d.]*)\s*(?:\([^)]*\))?\s*TL", ilan.genel)
    if m:
        son = next((t[0][0] for s in ilan.genel.split("\n") if re.search(r"ücret", s)
                    for t in [[x for x in tarihler(s) if x[1] > s.find("ücret")]] if t), None)
        ek = f", son ödeme {gun_yaz(son)}" if son else ""
        bilgi.append(f"Sınav ücreti {m.group(1)} TL{ek}. Yatırılmazsa başvuru geçersiz.")
    ilan.ozel["bilgi"] = bilgi


class Adalet(Duyuru):
    """Adalet Bakanlığının siteleri (Ceza ve Tevkifevleri, Personel Genel Müdürlüğü): başlık + tarih tablosu."""

    def ham_liste(self, html):
        cikan = []
        for tr in corba(html).find_all("tr"):
            a = tr.find("a", href=re.compile(r"/Home/SayfaDetay/"))
            if not a:
                continue
            href = a["href"].strip()
            t = tarihler(duz(tr.find_all("td")[-1].get_text(" "))) if tr.find_all("td") else []
            kimlik = href.rsplit("/", 1)[-1][-60:]
            baslik = duz(a.get_text(" "))
            if baslik and kimlik not in {o.kimlik for o in cikan}:
                cikan.append(Oge(kimlik, baslik, urljoin(self.liste_url, href), self.kod, t[-1][0] if t else None,
                                 self.kurum))
        return cikan


class Ogm(Duyuru):
    """Orman Genel Müdürlüğü: liste sayfanın içindeki JSON benzeri bloktadır."""
    _oge = re.compile(r'\{\s*Title:\s*("(?:[^"\\]|\\.)*")\s*,\s*Date:\s*new Date\("(\d{4})-(\d{2})-(\d{2})[^"]*"\)\s*,'
                      r'\s*Link:\s*("(?:[^"\\]|\\.)*")')

    def ham_liste(self, html):
        cikan = []
        for m in self._oge.finditer(html):
            try:
                baslik, link = json.loads(m.group(1)), json.loads(m.group(5))
                t = date(int(m.group(2)), int(m.group(3)), int(m.group(4)))
            except ValueError:
                continue
            cikan.append(Oge(link.rsplit("/", 1)[-1][:80], duz(baslik), urljoin(self.liste_url, link), self.kod, t,
                             self.kurum))
        return cikan


class Icisleri(Duyuru):
    """İçişleri ailesinin siteleri (Emniyet, Jandarma Akademisi, Sahil Güvenlik) aynı yapıdadır."""

    def ham_liste(self, html):
        cikan = []
        for a in corba(html).select("a.announce-text[href]"):
            url = urljoin(self.liste_url, a["href"])
            t = a.parent.select_one(".announce-date")
            kimlik = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1][-80:]
            if kimlik and kimlik not in {o.kimlik for o in cikan}:
                cikan.append(Oge(kimlik, duz(a.get_text(" ")), url, self.kod,
                                 _gun_ay(t.get_text(" ")) if t else None, self.kurum))
        return cikan


class Msb(Duyuru):
    """MSB Personel Temin: sayfa JavaScript'le oluştuğu için Chrome ile okunur."""

    def ham_liste(self, html):
        cikan = []
        for a in corba(html).find_all("a", href=re.compile(r"DuyuruDetay/\?id=[0-9a-f-]{30,}")):
            kutu = a.find_parent(["td", "div"])
            h3 = kutu.find("h3") if kutu else None
            if not h3:
                continue
            kimlik = a["href"].rsplit("=", 1)[-1]
            t = tarihler(duz(kutu.get_text(" ")))
            cikan.append(Oge(kimlik, duz(h3.get_text(" ")), urljoin(self.liste_url, a["href"]), self.kod,
                             t[-1][0] if t else None, self.kurum))
        return cikan

    def liste(self, ag, biliniyor=None, tam=False):
        hepsi = self.ham_liste(ag.krom(self.liste_url))
        if not hepsi:
            raise AgHatasi(f"{self.ad}: temin listesi okunamadı")
        sinir = date.today() - timedelta(days=self.en_eski)
        return [o for o in hepsi if (not o.tarih or o.tarih >= sinir) and alim_duyurusu_mu(o.baslik)], True

    def oku(self, ag, oge):
        html = ag.krom(oge.url)
        ilan = duyuru_coz(html, oge.kimlik, oge.url, oge.baslik, self.kurum, self.ad)
        ilan.baslik = ad_duzelt(re.sub(r"^MSB ", "", ilan.baslik))
        self._kilavuz_ekle(ag, ilan, html, oge.url)
        return ilan


def kurum_kaynaklari():
    return [
        Adalet("cte", "Ceza ve Tevkifevleri Gn. Md.", "Adalet Bakanlığı Ceza ve Tevkifevleri Genel Müdürlüğü", "cte",
               "https://cte.adalet.gov.tr/Home/TumHaberler/1"),
        Adalet("pgm", "Adalet Bakanlığı Personel Gn. Md.", "Adalet Bakanlığı Personel Genel Müdürlüğü", "pgm",
               "https://pgm.adalet.gov.tr/Home/TumHaberler/1"),
        Adalet("iidb", "Adalet Bakanlığı İcra İşleri", "Adalet Bakanlığı İcra İşleri Dairesi Başkanlığı", "iidb",
               "https://iidb.adalet.gov.tr/Home/TumHaberler/1"),
        Ogm("ogm", "Orman Genel Müdürlüğü", "Orman Genel Müdürlüğü", "ogm", "https://www.ogm.gov.tr/tr/duyurular"),
        Msb("msb", "MSB Personel Temin", "Millî Savunma Bakanlığı", "msb",
            "https://personeltemin.msb.gov.tr/AnaSayfa/Teminler"),
        Icisleri("egm", "Emniyet Genel Müdürlüğü", "Emniyet Genel Müdürlüğü", "egm",
                 "https://www.egm.gov.tr/duyurular"),
        Icisleri("jsga", "Jandarma ve Sahil Güvenlik Akademisi", "Jandarma Genel Komutanlığı", "jandarma",
                 "https://www.jsga.edu.tr/duyurular"),
        Icisleri("sahil", "Sahil Güvenlik Komutanlığı", "Sahil Güvenlik Komutanlığı", "sahil",
                 "https://www.sg.gov.tr/duyurular"),
    ]


_GRUPLAR = [("cte", r"ceza (?:ve )?(?:tevkif|infaz)|cezaev"), ("iidb", r"icra (?:kati[pb]|daire|isleri)"),
            ("pgm", r"adalet bakanlig"),
            ("ogm", r"orman genel mudurlug"),
            ("egm", r"emniyet genel mudurlug"), ("jandarma", r"jandarma"), ("sahil", r"sahil guvenlik"),
            ("msb", r"milli savunma bakanlig")]


def grup_bul(ilan):
    """Aynı alım iki ayrı sitede çıkarsa tek kez göndermek için kurum grubu."""
    s = sade(ilan.kurum + " " + ilan.baslik)
    for ad, desen in _GRUPLAR:
        if re.search(desen, s):
            return ad
    return None


def oncelikli_mi(ilan):
    """Cezaevi, kâtiplik ve orman işçiliği alımları ayrı, öne çıkan bir bildirimle gider."""
    s = sade(ilan.kurum + " " + ilan.baslik + " " + " ".join(k.ad for k in ilan.kadrolar))
    if re.search(r"infaz (?:ve )?koruma|ceza (?:ve )?(?:tevkif|infaz)|cezaev", s):
        return "cezaevi"
    if re.search(r"(?:zabit|icra) katib", s):
        return "katip"
    if re.search(r"orman isci|orman yangin|arazoz", s) or (re.search(r"orman genel|orman bolge|orman isletme", s)
                                                          and re.search(r"\bisci", s)):
        return "orman"
    return None
