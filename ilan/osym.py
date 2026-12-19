"""ÖSYM KPSS merkezi atama tercih kılavuzları.

Yeni bir KPSS tercih kılavuzu yayımlanınca lise (ortaöğretim) kadro tablosunu okur ve bot sahibine uyan kadroları
ÖSYM kodlarıyla gönderir. Aynı dönemin yerleştirme sonuçları (en küçük ve en büyük puanlar) çıkınca bu kadroların
tabanlarını gönderir. Kılavuz mesajında, sonuçları çıkmış önceki dönemlerin tabanları da yer alır.

Bu dosyada kişisel bilgi YOKTUR: profil şifreli hafızadan gelir, hafızaya yalnızca ÖSYM'nin herkese açık
tablolarından alınan satırlar yazılır.
"""
import io
import math
import re
import statistics
import time
from dataclasses import dataclass
from datetime import date
from urllib.parse import urljoin

from bot.ortak import html_kacis, kisalt, sade

from .kaynaklar import AgHatasi
from .metin import IL_SADE, corba, duz, gun_yaz, tarihler
from .mesaj import GUNLER, kalan_gun
from .profil import Profil
from .sartlar import ad_duzelt

KOK = "https://osym.gov.tr"
KILAVUZ_LISTESI = KOK + "/SinavGrubu/Menu/338"      # KPSS > Kılavuzlar
SAYISAL_LISTESI = KOK + "/SinavGrubu/Menu/341"      # KPSS > Sayısal Bilgiler
BAKIS_ARALIGI = 3 * 3600         # ÖSYM listeleri en sık üç saatte bir okunur
YENI_SINIR = 40                  # bundan eski kılavuz yeni sayılmaz (gün)
YAKIN_KM = 160                   # bu uzaklıktaki iller "sana yakın" sayılır (kuş uçuşu)
GECMIS_DONEM = 2                 # kılavuz mesajında tabanı gösterilen önceki dönem sayısı
MESAJ_SINIRI = 3800

# İl merkezlerinin yaklaşık konumu (enlem, boylam); yalnızca yakınlık sıralaması için.
IL_KONUM = {
    "Adana": (37.00, 35.32), "Adıyaman": (37.76, 38.28), "Afyonkarahisar": (38.76, 30.54), "Ağrı": (39.72, 43.05),
    "Aksaray": (38.37, 34.03), "Amasya": (40.65, 35.83), "Ankara": (39.93, 32.86), "Antalya": (36.90, 30.70),
    "Ardahan": (41.11, 42.70), "Artvin": (41.18, 41.82), "Aydın": (37.85, 27.84), "Balıkesir": (39.65, 27.88),
    "Bartın": (41.63, 32.34), "Batman": (37.88, 41.13), "Bayburt": (40.26, 40.23), "Bilecik": (40.14, 29.98),
    "Bingöl": (38.88, 40.50), "Bitlis": (38.40, 42.11), "Bolu": (40.74, 31.61), "Burdur": (37.72, 30.29),
    "Bursa": (40.19, 29.06), "Çanakkale": (40.15, 26.41), "Çankırı": (40.60, 33.62), "Çorum": (40.55, 34.95),
    "Denizli": (37.77, 29.09), "Diyarbakır": (37.91, 40.24), "Düzce": (40.84, 31.16), "Edirne": (41.68, 26.56),
    "Elazığ": (38.68, 39.22), "Erzincan": (39.75, 39.49), "Erzurum": (39.90, 41.27), "Eskişehir": (39.78, 30.52),
    "Gaziantep": (37.07, 37.38), "Giresun": (40.91, 38.39), "Gümüşhane": (40.46, 39.48), "Hakkari": (37.58, 43.74),
    "Hatay": (36.20, 36.16), "Iğdır": (39.92, 44.05), "Isparta": (37.76, 30.55), "İstanbul": (41.01, 28.98),
    "İzmir": (38.42, 27.14), "Kahramanmaraş": (37.58, 36.93), "Karabük": (41.20, 32.62), "Karaman": (37.18, 33.22),
    "Kars": (40.60, 43.10), "Kastamonu": (41.38, 33.78), "Kayseri": (38.73, 35.48), "Kırıkkale": (39.85, 33.51),
    "Kırklareli": (41.73, 27.22), "Kırşehir": (39.15, 34.16), "Kilis": (36.72, 37.12), "Kocaeli": (40.77, 29.92),
    "Konya": (37.87, 32.48), "Kütahya": (39.42, 29.98), "Malatya": (38.35, 38.31), "Manisa": (38.61, 27.43),
    "Mardin": (37.31, 40.74), "Mersin": (36.80, 34.64), "Muğla": (37.22, 28.36), "Muş": (38.74, 41.49),
    "Nevşehir": (38.62, 34.71), "Niğde": (37.97, 34.68), "Ordu": (40.98, 37.88), "Osmaniye": (37.07, 36.25),
    "Rize": (41.02, 40.52), "Sakarya": (40.78, 30.40), "Samsun": (41.29, 36.33), "Siirt": (37.93, 41.94),
    "Sinop": (42.03, 35.15), "Sivas": (39.75, 37.02), "Şanlıurfa": (37.16, 38.79), "Şırnak": (37.52, 42.46),
    "Tekirdağ": (40.98, 27.51), "Tokat": (40.31, 36.55), "Trabzon": (41.00, 39.72), "Tunceli": (39.11, 39.55),
    "Uşak": (38.68, 29.41), "Van": (38.49, 43.38), "Yalova": (40.65, 29.27), "Yozgat": (39.82, 34.81),
    "Zonguldak": (41.45, 31.79),
}

# Boy, kilo, yaş ya da sağlık şartı olan özel şart başlıkları: bunlar elle kontrol edilsin diye ayrı gösterilir.
_BEDENI = re.compile(r"bekci|infaz ve koruma|orman muhafaza|koruma ve guvenlik|itfaiye|zabita|silahli kuvvet|"
                     r"jandarma|sahil guvenlik|emniyet genel")
_BELGE = [("guvenlik", r"ozel guvenlik"), ("bilgisayar", r"bilgisayar isletmen"), ("src", r"\bsrc\b"),
          ("operator", r"operator"), ("ustalik", r"ustalik|mesleki yeterlilik|kalfalik"), ("hijyen", r"hijyen")]
NEDEN = {"cinsiyet": "cinsiyet şartı", "ehliyet": "ehliyet sınıfı", "ehliyet_yili": "ehliyet süresi",
         "belge": "belge/sertifika", "yas": "yaş", "askerlik": "askerlik"}


# ---------------------------------------------------------------- liste sayfaları
@dataclass
class Donem:
    kod: str            # '2026/2'
    baslik: str
    url: str
    tarih: date = None

    @property
    def genel_mi(self):
        """'Bazı Kamu Kurum ve Kuruluşlarının ...' dönemi (bakanlığa özel kılavuzlar değil)."""
        return "bazi kamu kurum" in sade(self.baslik)


_DONEM = re.compile(r"KPSS\s*-?\s*(\d{4})\s*/\s*(\d{1,2})")


def liste_coz(html, tur):
    """KPSS kılavuz ('kilavuz') ya da sayısal bilgi ('sayisal') listesi -> [Donem], yayın sırasıyla."""
    cikan, gorulen = [], set()
    for a in corba(html).find_all("a", href=True):
        metin = duz(a.get_text(" "))
        m = _DONEM.search(metin)
        s = sade(metin)
        if not m or (tur == "kilavuz" and "tercih kilavuz" not in s) or (tur == "sayisal" and "sayisal bilgi" not in s):
            continue
        url = urljoin(KOK, a["href"].strip())
        if url in gorulen:
            continue
        gorulen.add(url)
        t = tarihler(metin[:m.start()])
        cikan.append(Donem(f"{m.group(1)}/{int(m.group(2))}", duz(metin[m.start():]), url, t[0][0] if t else None))
    return cikan


def belgeler(html, url):
    """Kılavuz ya da sayısal bilgi sayfasındaki PDF'ler: genel, tablo, nitelik, ozel, taban."""
    bulunan = {}
    for a in corba(html).find_all("a", href=True):
        s = sade(a.get_text(" "))
        if not s or not re.search(r"\.pdf(?:$|\?)", a["href"], re.I):
            continue
        u = urljoin(url, a["href"].strip())
        if s.startswith("genel bilgi"):
            bulunan.setdefault("genel", u)
        elif "ortaogretim mezunlarinin" in s and "tercih" in s:
            bulunan.setdefault("tablo", u)
        elif "ortaogretim mezunlari icin nitelik" in s:
            bulunan.setdefault("nitelik", u)
        elif s.startswith("ozel kosul"):
            bulunan.setdefault("ozel", u)
        elif "en kucuk ve en buyuk" in s and "ortaogretim" in s:
            bulunan.setdefault("taban", u)
    return bulunan


def pdf_yazi(icerik, duzen=True):
    """PDF metni. duzen=True sütun boşluklarını korur (tablolar için)."""
    from pypdf import PdfReader
    try:
        sayfalar = PdfReader(io.BytesIO(icerik)).pages
        return "\n".join((s.extract_text(extraction_mode="layout") if duzen else s.extract_text()) or ""
                         for s in sayfalar)
    except Exception as e:
        raise AgHatasi(f"ÖSYM: PDF okunamadı ({type(e).__name__})")


# ---------------------------------------------------------------- kadro tablosu
@dataclass
class Satir:
    kod: str
    kurum: str
    ist: str            # istihdam şekli
    unvan: str
    il: str
    ilce: str
    adet: int
    nit: list

    def liste(self):
        return [self.kod, self.kurum, self.ist, self.unvan, self.il, self.ilce, self.adet, self.nit]

    @classmethod
    def listeden(cls, x):
        return cls(*x)


_ISTIHDAM = r"(?:KİT\s+)?SÖZLEŞMELİ\s+PERSONEL|SÜREKLİ\s+İŞÇİ|GEÇİCİ\s+PERSONEL|KADROLU\s+İŞÇİ|İŞÇİ|MEMUR"
_TABLO_SATIRI = re.compile(
    r"^\s*(?P<kod>\d{9})\s+\d{3,7}\s+(?P<kurum>.*?)\s+(?P<ist>" + _ISTIHDAM + r")\s+(?P<orta>.*?)\s+"
    r"(?P<tes>MERKEZ|TAŞRA|YURTDIŞI|YURT DIŞI)\s+(?:[A-ZÇĞİÖŞÜ]{1,4}\s+\d{1,2}\s+)?(?P<adet>\d{1,5})"
    r"(?P<nit>(?:\s+\d{4})*)\s*$")
_BASLIK_SATIRI = re.compile(r"TABLO-\d|ÖSYM KODU|ARANAN NİTELİK|Aranan Nitelikleri|^\s*SINIFI\s*$|^\s*HİZMET\s*$|"
                            r"KPSS[- ]?\d{4}|^\s*\d{1,3}\s*$")


def _il_ayir(orta):
    """'DESTEK PERSONELİ   HATAY   ANTAKYA' -> ('DESTEK PERSONELİ', 'HATAY', 'ANTAKYA')."""
    parcalar = [p for p in re.split(r"\s{2,}", orta.strip()) if p]
    for i, p in enumerate(parcalar[1:], 1):
        if sade(p) in IL_SADE:
            return " ".join(parcalar[:i]), p, " ".join(parcalar[i + 1:])
    kelimeler = orta.split()
    for i, k in enumerate(kelimeler[1:], 1):           # sütunlar tek boşlukla birleşmişse
        if sade(k) in IL_SADE:
            return " ".join(kelimeler[:i]), k, " ".join(kelimeler[i + 1:])
    return duz(orta), "", ""


def tablo_coz(metin):
    """Ortaöğretim kadro tablosunun (düzenli PDF metni) satırları -> [Satir].

    Uzun kurum ve ünvan adları PDF'te iki satıra bölünür; ilk parça kod satırının hemen üstünde durur."""
    cikan, bekleyen = [], []
    for satir in (metin or "").split("\n"):
        m = _TABLO_SATIRI.match(satir)
        if not m:
            if satir.strip() and not _BASLIK_SATIRI.search(satir):
                bekleyen.append((len(satir) - len(satir.lstrip()), duz(satir)))
            continue
        on_kurum = " ".join(t for x, t in bekleyen if x < m.start("ist"))
        on_unvan = " ".join(t for x, t in bekleyen if x >= m.start("ist"))
        bekleyen = []
        unvan, il, ilce = _il_ayir(m.group("orta"))
        cikan.append(Satir(m.group("kod"), duz(f"{on_kurum} {m.group('kurum')}"), duz(m.group("ist")),
                           duz(f"{on_unvan} {unvan}"), il, ilce, int(m.group("adet")), m.group("nit").split()))
    return cikan


def taban_coz(metin):
    """En küçük / en büyük puan tablosu -> {kod: [en küçük, en büyük, yerleşen, kontenjan]}."""
    cikan = {}
    for satir in (metin or "").split("\n"):
        m = re.match(r"^\s*(\d{9})\s.*?\s(\d{1,5})\s+(\d{1,5})\s+(\d{1,5})(?:\s+(\S+)\s+(\S+))?\s*$", satir)
        if not m:
            continue
        sayi = lambda x: float(x.replace(",", ".")) if x and re.fullmatch(r"\d{1,3}[,.]\d+", x) else None
        cikan[m.group(1)] = [sayi(m.group(5)), sayi(m.group(6)), int(m.group(3)), int(m.group(2))]
    return cikan


# ---------------------------------------------------------------- nitelik kodları ve özel şartlar
def kod_anlamlari(metin):
    """'6506 B Sınıfı Sürücü Belgesi sahibi olmak.' satırları -> {'6506': '...'} (ilk tanım geçerli)."""
    anlam, son = {}, None
    for satir in (metin or "").split("\n"):
        m = re.match(r"^\s*(\d{4})\s+(\S.*)$", satir)
        if m:
            son = m.group(1)
            anlam.setdefault(son, duz(m.group(2)))
        elif son and satir.strip() and anlam.get(son, "").endswith("-") and len(satir.strip()) < 60:
            anlam[son] += duz(satir)
    return anlam


def genel_kodlar(anlam):
    """'Ortaöğretim Kurumlarının herhangi bir alanından mezun olmak' kodları (her lise mezununa açık)."""
    return {k for k, a in anlam.items() if k[0] == "2" and "herhangi bir alanindan mezun" in sade(a)} or {"2001"}


def _ozel_baslik(anlam):
    """'Bakınız: Başvurma Özel Şartları - Gelir İdaresi Başkanlığı' -> 'Gelir İdaresi Başkanlığı'."""
    m = re.search(r"Şartları\s*(?:\([^)]*\))?\s*[-–]\s*(.+)$", anlam or "")
    return duz(m.group(1)).rstrip("-– ") if m else ""


_BOLUM = re.compile(r"(?m)^\s*2\.(\d{1,2})\.\s+(\S.*)$")


def ozel_kurallar(metin):
    """Genel Bilgiler'in 'Başvurma Özel Şartları' bölümleri -> {kod: {'yil', 'yas_ust', 'yas_alt'}}."""
    metin = re.split(r"(?m)^\s*3\.\s+D[İI]ĞER HUSUSLAR", metin or "")[0]
    basliklar = list(_BOLUM.finditer(metin))
    kurallar = {}
    for i, m in enumerate(basliklar):
        govde = metin[m.start():basliklar[i + 1].start() if i + 1 < len(basliklar) else len(metin)]
        ilk = "\n".join(govde.split("\n")[:2])
        tek = re.sub(r"\s+", " ", govde)
        kural = {}
        y = re.search(r"(?:\((\d{1,2})\)|\b(\d{1,2}))\s*yıl\s+(?:süre(?:yle|\s+ile)\s+)?(?:fiilen\s+)?görev\s+yap", tek) \
            or re.search(r"fiilen\s+(\d{1,2})\s+yıl", tek)
        if y:
            kural["yil"] = int(next(g for g in y.groups() if g))
        u = re.search(r"(\d{2})\s+yaşını\s+(?:doldurmamış|bitirmemiş)\s+olma", tek)
        if u:
            kural["yas_ust"] = int(u.group(1))
        a = re.search(r"(\d{2})\s+yaşın(?:ı\s+doldurmuş|ın\s+üzerinde)\s+olma", tek)
        if a:
            kural["yas_alt"] = int(a.group(1))
        for kod in re.findall(r"\((\d{4})\)", ilk):
            kurallar[kod] = kural
    return kurallar


def gorevler(metin):
    """Destek personeli maddeleri: {kod: 'temizlik', ...}; sürücü belgesi isteyenler için 'ehliyet' anahtarı."""
    m = re.search(r"(?m)^\s*2\.\d{1,2}\.\s+DESTEK PERSONEL", metin or "")
    if not m:
        return {}
    bolum = metin[m.start():]
    sonraki = _BOLUM.search(bolum, 10)
    bolum = bolum[:sonraki.start()] if sonraki else bolum
    cikan = {}
    for madde in re.split(r"\n\s*[a-zçğıöşü]\)\s", bolum):
        g = re.search(r"öncelikli\s+olarak\s+(.{3,40}?)\s+hizmetlerinde", madde)
        if not g:
            continue
        is_ = duz(g.group(1))
        for kod in re.findall(r"(?<!\d)(\d{4})(?!\d)", madde[:g.start()]):
            cikan.setdefault(kod, is_)
        if re.search(r"sürücü\s+belgesi\s+şartı", madde, re.I):
            cikan.setdefault("ehliyet", is_)
    return cikan


def genel_uyarilar(metin):
    tek = re.sub(r"\s+", " ", metin or "")
    v = {}
    m = re.search(r"(\d{1,2})\s*['’]?\s*[a-zıüöçşğ]{0,3}\s+geçmemek üzere", tek)
    if m:
        v["tercih_sayisi"] = int(m.group(1))
    if re.search(r"yerleştirilen adaylar,? daha sonraki personel alımları için yerleştirmelerine esas alınan puanla "
                 r"başvuruda bulunamaz", tek):
        v["puan_kullanilir"] = True
    if re.search(r"başka bir sınav veya mülakat yapılmaksızın", tek):
        v["mulakat_yok"] = True
    return v


def tercih_tarihleri(metin):
    """-> {'bas': 'YYYY-AA-GG', 'son': ..., 'saat': 'SS:DD'} (okunamayan alan yazılmaz)."""
    tek = re.sub(r"\s+", " ", metin or "")
    v = {}
    m = re.search(r"tercihlerini (.{4,60}?) tarihleri arasında", tek)
    if m:
        t = tarihler(m.group(1))
        if t:
            v["son"] = t[-1][0].isoformat()
            ilk = re.match(r"\s*(\d{1,2})\s*[-–]\s*\d{1,2}\s+[^\d\s]+\s+\d{4}", m.group(1))
            if len(t) > 1:
                v["bas"] = t[0][0].isoformat()
            elif ilk:
                v["bas"] = t[-1][0].replace(day=int(ilk.group(1))).isoformat()
    s = re.search(r"(\d{1,2} [^\d\s]+ \d{4}) günü,? saat (\d{1,2})[.:](\d{2})\S* sona erecek", tek)
    if s:
        t = tarihler(s.group(1))
        if t:
            v["son"] = t[0][0].isoformat()
            v["saat"] = f"{int(s.group(2)):02d}:{s.group(3)}"
    return v


# ---------------------------------------------------------------- ÖSYM'den okuma
def kilavuz_listesi(ag):
    return liste_coz(ag.sayfa(KILAVUZ_LISTESI), "kilavuz")


def sayisal_listesi(ag):
    return liste_coz(ag.sayfa(SAYISAL_LISTESI), "sayisal")


def _belge_metni(ag, adres, duzen):
    try:
        return pdf_yazi(ag.dosya(adres), duzen)
    except AgHatasi:
        return ""


def kilavuz_oku(ag, donem, tam=True):
    """Kılavuzun lise tablosu ve şartları -> hafızaya yazılacak kayıt; lise tablosu yoksa None.
    tam=False: Genel Bilgiler indirilmez (geçmiş dönemlerin tabanı için tablo ve kodlar yeterli)."""
    belge = belgeler(ag.sayfa(donem.url), donem.url)
    if "tablo" not in belge:
        return None
    satirlar = tablo_coz(pdf_yazi(ag.dosya(belge["tablo"])))
    if not satirlar:
        raise AgHatasi("ÖSYM: lise kadro tablosu okunamadı")
    anlam = {}
    for ad in ("ozel", "nitelik"):
        if ad in belge:
            for k, a in kod_anlamlari(_belge_metni(ag, belge[ad], False)).items():
                anlam.setdefault(k, a)
    genel = genel_kodlar(anlam)
    gm = _belge_metni(ag, belge["genel"], False) if tam and "genel" in belge else ""
    acik = [s for s in satirlar if genel & set(s.nit)]
    kullanilan = {c for s in acik for c in s.nit}
    return {
        "donem": donem.kod, "baslik": donem.baslik, "url": donem.url, "tablo": belge["tablo"],
        "yayin": donem.tarih.isoformat() if donem.tarih else None, **tercih_tarihleri(gm),
        "toplam_kod": len(satirlar), "toplam_kadro": sum(s.adet for s in satirlar),
        "genel_kadro": sum(s.adet for s in acik), "genel": sorted(genel),
        "satirlar": [s.liste() for s in acik],
        "anlam": {k: anlam[k] for k in sorted(kullanilan) if k in anlam},
        "kural": {k: x for k, x in ozel_kurallar(gm).items() if k in kullanilan and x},
        "gorev": {k: x for k, x in gorevler(gm).items() if k in kullanilan or k == "ehliyet"},
        "uyari": genel_uyarilar(gm), "t": int(time.time()), "durum": None, "sonuc": None,
    }


def taban_oku(ag, donem):
    """Sayısal bilgiler sayfasındaki ortaöğretim en küçük/en büyük puanları; henüz yoksa None."""
    belge = belgeler(ag.sayfa(donem.url), donem.url)
    if "taban" not in belge:
        return None
    return taban_coz(pdf_yazi(ag.dosya(belge["taban"]))) or None


def genel_istatistik(kodlar, tabanlar):
    """Verilen kodların tabanları -> {'en_dusuk', 'ortanca', 'kod'} ya da None (kimse yerleşmediyse)."""
    puanlar = sorted(tabanlar[k][0] for k in kodlar if k in tabanlar and tabanlar[k][0])
    if not puanlar:
        return None
    return {"en_dusuk": puanlar[0], "ortanca": round(statistics.median(puanlar), 2), "kod": len(puanlar)}


GECMIS_ALANLAR = ("donem", "satirlar", "anlam", "kural", "gorev", "genel")


def gecmis_kaydi(kayit, tabanlar):
    """Sonucu çıkmış bir dönemin, sonradan başka profillerle de süzülebilecek özeti."""
    kodlar = {x[0] for x in kayit["satirlar"]}
    return {**{k: kayit.get(k) for k in GECMIS_ALANLAR}, "t": int(time.time()),
            "taban": {k: x for k, x in tabanlar.items() if k in kodlar}}


def _donem_sirasi(kod):
    return tuple(int(p) for p in kod.split("/"))


def gecmis_hesapla(ag, kilavuzlar, sayisallar, haric, onbellek):
    """Sonucu çıkmış son 'Bazı Kamu Kurum' dönemlerini (bir kez) okuyup onbellek'e yazar -> dönem kodları."""
    cikan = []
    for d in sorted((d for d in sayisallar if d.genel_mi and d.kod != haric),
                    key=lambda d: d.tarih or date.min, reverse=True):
        if len(cikan) >= GECMIS_DONEM:
            break
        if d.kod not in onbellek:
            k = next((x for x in kilavuzlar if x.kod == d.kod and x.genel_mi), None)
            if not k:
                continue
            try:
                kayit = kilavuz_oku(ag, k, tam=False)
                tabanlar = taban_oku(ag, d) if kayit else None
            except AgHatasi:
                continue            # bu tur okunamadı; sonraki turda yeniden denenir
            onbellek[d.kod] = gecmis_kaydi(kayit, tabanlar) if kayit and tabanlar else {}
        if onbellek[d.kod]:
            cikan.append(d.kod)
    return cikan


def gecmis_ozeti(onbellek, kodlar, profil):
    """Geçmiş dönemlerde bu profile uyan türden kadroların tabanları -> [{'donem', 'en_dusuk', 'ortanca', 'kod'}]."""
    cikan = []
    for kod in kodlar:
        kayit = onbellek.get(kod) or {}
        if not kayit.get("satirlar"):
            continue
        uyanlar, _ = degerlendir(kayit, profil, date.today())
        ist = genel_istatistik([u.satir.kod for u in uyanlar], kayit.get("taban") or {})
        if ist:
            cikan.append({"donem": kod, **ist})
    return cikan


def son_gecmis(onbellek, haric, n=GECMIS_DONEM):
    """Hafızadaki en yeni n geçmiş dönem (haric dışında)."""
    return sorted((k for k, x in onbellek.items() if x and x.get("satirlar") and k != haric),
                  key=_donem_sirasi, reverse=True)[:n]


# ---------------------------------------------------------------- profile göre süzme
def _ehliyet_var(profil, sinif):
    """Kılavuza göre BE, CE, DE, D1E ve C1E sahipleri E'siz sınıfı isteyen kadroları da tercih edebilir."""
    siniflar = set(profil.ehliyet) | {e[:-1] for e in profil.ehliyet if len(e) > 1 and e.endswith("e")}
    return sinif in Profil(ehliyet=siniflar).ehliyet_kapsami()


def _gun(kayit):
    try:
        return date.fromisoformat(kayit.get("son") or "")
    except ValueError:
        return None


@dataclass
class Uyan:
    satir: Satir
    notlar: list
    gorev: str = ""
    kontrol: str = ""
    oncelik: str = ""


def degerlendir(kayit, profil, gun=None):
    """-> (uyanlar [Uyan], elenme sayacı {neden: kadro sayısı})."""
    gun = gun or _gun(kayit) or date.today()
    genel, anlam, kural, gorev = set(kayit["genel"]), kayit["anlam"], kayit["kural"], kayit["gorev"]
    yas = profil.yas(gun)
    uyanlar, elenen = [], {}
    for s in map(Satir.listeden, kayit["satirlar"]):
        nedenler, notlar, kontrol = [], [], []
        for k in s.nit:
            if k in genel or k[0] in "2345":
                continue                    # öğrenim kodu: satırda genel kod bulunduğu için yeterli
            a, sa = anlam.get(k, ""), sade(anlam.get(k, ""))
            if "cinsiyeti erkek" in sa or "cinsiyeti kadin" in sa:
                if profil.cinsiyet != ("erkek" if "erkek" in sa else "kadin"):
                    nedenler.append("cinsiyet")
            elif re.match(r"[a-z]\d?e? sinifi surucu belgesi", sa):
                if not _ehliyet_var(profil, sa.split()[0]):
                    nedenler.append("ehliyet")
            elif re.search(r"surucu belgesine en az (\d+) yil", sa):
                n = int(re.search(r"en az (\d+) yil", sa).group(1))
                if yas is not None and yas - 18 < n:
                    nedenler.append("ehliyet_yili")
                else:
                    notlar.append(f"ehliyet en az {n} yıllık olmalı")
            elif sa.startswith("bakiniz"):
                baslik = _ozel_baslik(a)
                if _BEDENI.search(sade(baslik)):
                    kontrol.append(baslik)
                kr = kural.get(k) or {}
                if yas is not None and ((kr.get("yas_ust") and yas >= kr["yas_ust"])
                                        or (kr.get("yas_alt") and yas < kr["yas_alt"])):
                    nedenler.append("yas")
                if kr.get("yil"):
                    notlar.append(f"atandığın yerde {kr['yil']} yıl çalışma zorunluluğu")
            elif "askerlig" in sa and "yapmis" in sa:
                if profil.askerlik != "yapti":
                    nedenler.append("askerlik")
            elif re.search(r"sertifika|belgesi|kimlik karti|yeterlig|ruhsat|brove", sa):
                belge = next((ad for ad, desen in _BELGE if re.search(desen, sa)), None)
                if not belge or belge not in profil.belge:
                    nedenler.append("belge")
            elif not a:
                notlar.append(f"{k} kodunu kılavuzdan kontrol et")
        if nedenler:
            for n in dict.fromkeys(nedenler):
                elenen[n] = elenen.get(n, 0) + s.adet
            continue
        is_ = ""
        if "destek personel" in sade(s.unvan):
            is_ = next((gorev[k] for k in s.nit if k in gorev), "")
            if not is_ and "ehliyet" in gorev and any(re.match(r"[a-z]\d?e? sinifi surucu", sade(anlam.get(k, "")))
                                                    for k in s.nit):
                is_ = gorev["ehliyet"]
        b = sade(" ".join([s.kurum, s.unvan] + kontrol))
        oncelik = ("cezaevi" if re.search(r"infaz (?:ve )?koruma|ceza (?:ve )?(?:tevkif|infaz)", b) else
                   "katip" if re.search(r"(?:zabit|icra) katib", b) else
                   "orman" if re.search(r"orman muhafaza|orman genel mudurlug|orman isci", b) else "")
        uyanlar.append(Uyan(s, list(dict.fromkeys(notlar)), is_, ", ".join(dict.fromkeys(kontrol)), oncelik))
    return uyanlar, elenen


# ---------------------------------------------------------------- mesajlar
def _il_adi(il):
    return IL_SADE.get(sade(il), ad_duzelt(il)) if il else ""


def mesafe(il1, il2):
    a, b = IL_KONUM.get(_il_adi(il1)), IL_KONUM.get(_il_adi(il2))
    if not a or not b:
        return 9999
    f1, f2 = math.radians(a[0]), math.radians(b[0])
    df, dl = f2 - f1, math.radians(b[1] - a[1])
    h = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _p(x):
    return f"{x:.2f}".replace(".", ",") if isinstance(x, float) else str(x)


def _puan(x):
    return f"{float(x):g}".replace(".", ",")


def _satir_yaz(u, taban=None):
    s = u.satir
    unvan = ad_duzelt(s.unvan) + (f" ({u.gorev})" if u.gorev else "")
    tur = " · memur" if s.ist == "MEMUR" else " · KİT" if s.ist.startswith("KİT") else ""
    ilce = sade(s.ilce)
    yer = _il_adi(s.il) + ("" if not ilce or ilce == "merkez" else " (tüm ilçeler)" if ilce == "tum ilceler"
                           else f"/{ad_duzelt(s.ilce)}")
    ek = [f"{s.adet} kişi"] + ([f"taban {_p(taban)}"] if taban else []) + u.notlar
    return (f"• <code>{s.kod}</code> {html_kacis(kisalt(ad_duzelt(s.kurum), 60))} · {html_kacis(unvan)}{tur}"
            f" · {html_kacis(yer)} · {html_kacis(', '.join(ek))}")


def _parcala(satirlar, devam_basligi):
    """Satırları sırasıyla Telegram sınırına göre mesajlara böler; yeni mesaj devam başlığıyla başlar."""
    mesajlar, simdiki = [], []
    for satir in satirlar:
        if simdiki and len("\n".join(simdiki + [satir])) > MESAJ_SINIRI:
            mesajlar.append("\n".join(simdiki).strip())
            simdiki = [devam_basligi, ""] if satir else [devam_basligi]
        simdiki.append(satir)
    if simdiki:
        mesajlar.append("\n".join(simdiki).strip())
    return [m for m in mesajlar if m]


def _sirala(uyanlar, il):
    return sorted(uyanlar, key=lambda u: (round(mesafe(il, u.satir.il)), -u.satir.adet, u.satir.kod))


def tercih_satiri(kayit, bugun=None):
    gun = _gun(kayit)
    if not gun:
        return "🗓 Tercih tarihlerini okuyamadım, kılavuzdan bak"
    saat = f", saat {kayit['saat'].replace(':', '.')}" if kayit.get("saat") else ""
    try:
        bas = date.fromisoformat(kayit["bas"]) if kayit.get("bas") else None
    except ValueError:
        bas = None
    aralik = f"{gun_yaz(bas)} – " if bas and bas < gun else ""
    return (f"🗓 Tercih: {aralik}<b>{gun_yaz(gun)} {GUNLER[gun.weekday()]}{saat}</b>'a kadar "
            f"({kalan_gun(gun, bugun)})")


_ETIKET = {"cezaevi": "🔴 Cezaevi kadrosu var", "katip": "⌨️ Kâtiplik kadrosu var", "orman": "🌲 Orman kadrosu var"}


def kilavuz_mesajlari(kayit, profil, gecmis=(), bugun=None):
    """-> [(metin, butonlar)]. Sıra: özet ve uyarılar, sana yakın kadrolar, özel şartlılar, kalan kadrolar."""
    uyanlar, elenen = degerlendir(kayit, profil)
    rahat = [u for u in uyanlar if not u.kontrol]
    kontrol = [u for u in uyanlar if u.kontrol]
    uyari = kayit.get("uyari") or {}
    donem = html_kacis(kayit["donem"])
    satirlar = [f"📘 <b>KPSS-{donem} MERKEZİ ATAMA TERCİH KILAVUZU</b>", "Lise (ortaöğretim) kadroları",
                tercih_satiri(kayit, bugun)]
    nasil = ["ais.osym.gov.tr'den"] + ([f"en fazla {uyari['tercih_sayisi']} tercih"] if uyari.get("tercih_sayisi")
                                       else [])
    satirlar.append("📝 Tercihler " + ", ".join(nasil) + "." + (
        " Sınav ya da mülakat yok, puan sırasına göre yerleştiriliyor." if uyari.get("mulakat_yok") else ""))
    sana = sum(u.satir.adet for u in uyanlar)
    satirlar += ["", f"Lise kadrosu <b>{kayit['toplam_kadro']}</b> · bölüm şartı olmayan "
                     f"<b>{kayit['genel_kadro']}</b> · sana uyan <b>{sana}</b> kadro ({len(uyanlar)} kod)"]
    satirlar += [f"<b>{_ETIKET[o]}</b>" for o in dict.fromkeys(u.oncelik for u in uyanlar if u.oncelik)]
    if elenen:
        satirlar.append("Sana uymayan: " + ", ".join(f"{NEDEN.get(k, k)} {n} kadro" for k, n in
                                                      sorted(elenen.items(), key=lambda x: -x[1])))
    if gecmis:
        satirlar.append("📊 Geçmiş dönemlerde sana uyan türden kadroların tabanı: " + " · ".join(
            f"KPSS-{g['donem']} en düşük {_p(g['en_dusuk'])}, ortanca {_p(g['ortanca'])}" for g in gecmis))
    if profil.puan:
        satirlar.append(f"Senin puanın: <b>{_puan(profil.puan)}</b>")
    if uyari.get("puan_kullanilir") and uyanlar:
        satirlar.append("⚠️ Yerleşirsen, göreve başlamasan bile bu puanla sonraki alımlara başvuramazsın. "
                        "Yalnızca gerçekten gideceğin yerleri yaz.")
    if not uyanlar:
        satirlar += ["", "Bu kılavuzda sana uyan lise kadrosu yok."]
    sirali = _sirala(rahat, profil.il)
    yakin = sorted((u for u in sirali if mesafe(profil.il, u.satir.il) <= YAKIN_KM), key=lambda u: -u.satir.adet)
    uzak = [u for u in sirali if u not in yakin]
    if yakin:
        satirlar += ["", f"<b>Sana yakın ({html_kacis(profil.il)} ve çevresi)</b>"] + [_satir_yaz(u) for u in yakin]
    elif rahat:
        satirlar += ["", f"{html_kacis(profil.il)} ve çevresinde sana uyan kadro yok."]
    if kontrol:
        satirlar += ["", "<b>🔎 Özel şartı var, kılavuzdan kontrol et</b>"]
        satirlar += [_satir_yaz(u) + f"\n     ↳ {html_kacis(u.kontrol)}: boy, kilo, yaş ya da sağlık şartlarına bak"
                     for u in _sirala(kontrol, profil.il)]
    if uzak:
        satirlar += ["", "<b>Sana uyan diğer kadrolar</b> (yakından uzağa)"] + [_satir_yaz(u) for u in uzak]
    butonlar = [("📘 Kılavuz sayfası", kayit["url"]), ("📄 Lise kadro tablosu", kayit["tablo"])]
    mesajlar = _parcala(satirlar, f"<b>KPSS-{donem}: sana uyan kadrolar</b> (devamı)")
    return [(m, butonlar if i == 0 else None) for i, m in enumerate(mesajlar)]


def sonuc_mesajlari(kayit, tabanlar, profil):
    """Yerleştirme sonuçları çıkınca: sana uyan kadroların tabanları."""
    uyanlar, _ = degerlendir(kayit, profil)
    puan = float(profil.puan) if profil.puan else None
    genel = genel_istatistik([u.satir.kod for u in uyanlar], tabanlar)
    bas = [f"📊 <b>KPSS-{html_kacis(kayit['donem'])} SONUÇLARI: TABAN PUANLAR</b>",
           "Lise kadrolarında yerleşen son kişinin puanı (taban)", ""]
    if genel:
        bas.append(f"Sana uyan kadrolarda en düşük taban <b>{_p(genel['en_dusuk'])}</b>, "
                   f"ortanca {_p(genel['ortanca'])} ({genel['kod']} kod)")
    tabanli = [(u, tabanlar[u.satir.kod][0]) for u in uyanlar if u.satir.kod in tabanlar]
    bos = [u for u, t in tabanli if not t]
    if puan is not None:
        yeter = [u for u, t in tabanli if t and t <= puan]
        bas.append(f"Senin puanın <b>{_puan(puan)}</b>: sana uyan kadrolardan {len(yeter)} tanesinin tabanı "
                   "puanının altında kaldı." if yeter else f"Senin puanın <b>{_puan(puan)}</b>: sana uyan "
                   "kadroların hiçbirinin tabanı puanına inmedi.")
    if bos:
        bas.append(f"Boş kalan (kimsenin yerleşmediği) {len(bos)} kod var.")
    yakin = [(u, t) for u, t in tabanli if mesafe(profil.il, u.satir.il) <= YAKIN_KM]
    if yakin:
        bas += ["", "<b>Sana yakın kadrolar</b>"] + [_satir_yaz(u, t) for u, t in
                                                       sorted(yakin, key=lambda x: (x[1] or 0))]
    dusuk = sorted((x for x in tabanli if x[1] and x not in yakin), key=lambda x: x[1])[:12]
    if dusuk:
        bas += ["", "<b>Tabanı en düşük kadrolar</b>"] + [_satir_yaz(u, t) for u, t in dusuk]
    return [(m, None) for m in _parcala(bas, f"<b>KPSS-{html_kacis(kayit['donem'])} sonuçları</b> (devamı)")]
