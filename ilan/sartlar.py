"""İlan sayfasından kadroları (pozisyonları) ve her birinin şartlarını çıkarır."""
import re
from dataclasses import dataclass, field

from bot.ortak import sade

from .metin import corba, duz, satir_ve_tablolar, son_basvuru


@dataclass
class Kadro:
    ad: str
    adet: int = None
    metin: str = ""          # yalnızca bu kadroya ait şartlar
    cinsiyet: str = ""       # erkek / kadin / hepsi / "" (yazmıyor)
    taban: float = None      # KPSS alt sınırı
    yer: str = ""


@dataclass
class Ilan:
    kimlik: str
    url: str
    baslik: str = ""
    kurum: str = ""
    sehir: str = ""
    kaynak: str = ""
    genel: str = ""          # bütün kadrolar için geçerli metin
    kadrolar: list = field(default_factory=list)
    tablolar: list = field(default_factory=list)
    son_gun: object = None
    son_saat: str = None
    ozel: dict = field(default_factory=dict)   # kaynağa özgü ek bilgiler


KADRO_ADI = re.compile(
    r"personel|memur|gorevli|teknisyen|isci|sofor|hizmetli|katib|isletmen|operator|bekci|\ber\b|erbas|asci|"
    r"guvenlik|temizlik|buro|veznedar|sekreter|itfaiye|zabita|muhendis|avukat|tekniker|psikolog|hemsire|usta|"
    r"uzman|mufettis|istatistikci|programci|mimar|\bebe\b|eczaci|fizyoterapist|diyetisyen|laborant|kaptan|"
    r"mubasir|makinist|berber|garson|bahcivan|kalorifer|santral|tabip|hekim|cozumleyici|tercuman|sosyolog|antrenor")
_FIIL = re.compile(
    r"\b(olmak|olmamak|gerekmektedir|gerekir|edilecektir|yapilacaktir|olacaktir|alinacaktir|bulunmamak|edilir|"
    r"yapilir|sayilacaktir|istenecektir|yuklenecektir|yapilacak|taşımak|tasimak|edilmeyecektir|yapilacaktir)\b")
_KISI = re.compile(r"\(\s*(\d{1,4})\s*(?:\([^)]*\)\s*)?(?:kişi|kisi|adet|kadro)\s*\)", re.I)
_BOLUM_SADE = re.compile(
    r"^(?:[a-z0-9]{1,4} )?(?:basvuru(?:nun|larin)? (?:sekli|yeri|suresi|takvimi|tarih|adresi|icin|sartlari|genel|"
    r"ozel|islemleri|esnasinda|sirasinda|degerlendir)|genel sartlar|genel kosullar|ozel sartlar|"
    r"isteni?len belgeler|istenen belgeler|"
    r"gerekli belgeler|aranan belgeler|diger (?:aciklama|hususlar)|basvurularin (?:alinmasi|degerlendir|"
    r"sonuc)|degerlendirme|yerlestirme|sinav (?:tarihi|yeri|sekli|konulari)|sonuclarin|itiraz|iletisim|soru ve)")


def _buyuk_harf_orani(metin):
    harf = [c for c in metin if c.isalpha()]
    return sum(1 for c in harf if c.isupper()) / len(harf) if harf else 0


def kadro_basligi_mi(satir):
    s = sade(satir)
    if len(satir) > 170 or not s or not KADRO_ADI.search(s) or _FIIL.search(s):
        return False
    if re.search(r"\b(alim ilani|ilani|basvuru(?:lar)?|belge(?:ler)?|rektorlug|bakanligi|baskanligi|mudurlugunden)\b", s):
        return False
    kelime = len(s.split())
    if re.search(r"(?:pozisyonu|kadrosu|unvani)(?:na)? (?:icin|basvur)|ozel sartlari?$|"
                 r"(?:pozisyon|kadro|unvan)\w* istihdam edil\w+ icin$", s) or _KISI.search(satir):
        return True
    if satir.rstrip().endswith(":") and kelime <= 12:
        return True
    return False


def bolum_basligi_mi(satir):
    s = sade(satir)
    if len(satir) > 150 or not s:
        return False
    if _BOLUM_SADE.match(s) and len(s.split()) <= 14 and not _FIIL.search(s):
        return True
    return len(s.split()) >= 2 and _buyuk_harf_orani(satir) > 0.9 and not satir.startswith("[[TABLO")


# ---------------------------------------------------------------- küçük çözücüler
def cinsiyet_oku(metin):
    s = sade(metin)
    if not s:
        return ""
    if re.fullmatch(r"e", s):
        return "erkek"
    if re.fullmatch(r"k", s):
        return "kadin"
    if re.search(r"\be k\b|\bk e\b|farketmez|fark etmez|belirtilmemis|tumu|hepsi", s):
        return "hepsi"
    erkek, kadin = re.search(r"\berkek\b|\bbay\b", s), re.search(r"\bkadin\b|\bbayan\b", s)
    if erkek and kadin:
        return "hepsi"
    return "erkek" if erkek else "kadin" if kadin else ""


def sayi_oku(metin):
    """'12', '4.273', '3 (üç)', '20 kişi' -> 12 / 4273 / 3 / 20."""
    m = re.match(r"\s*(\d{1,3}(?:\.\d{3})+|\d{1,5})(?!\d|[./]\d)", metin or "")
    return int(m.group(1).replace(".", "")) if m else None


_PUAN = [
    re.compile(r"\ben az (\d{2})(?: \d{2})?(?: [a-z]+){0,3} (?:puan|ve uzeri|ve ustu)"),
    re.compile(r"(?<![a-z0-9])(?<!p )(\d{2})(?: \d{2})?(?: [a-z]+){0,3} (?:puan|ve uzeri|ve ustu)"),
    re.compile(r"\basgari (?:kpss )?(?:puan[a-z]* )?(\d{2})\b"),
    re.compile(r"\bpuan[a-z]*(?: [a-z]+){0,4} en az (\d{2})\b"),
]


def taban_oku(metin):
    """Metindeki KPSS alt sınırı (birden çok puan türü varsa P94'e en yakın olan)."""
    s = sade(metin)
    if not s:
        return None
    parcalar = [s]
    if re.search(r"p ?94", s) and re.search(r"p ?3\b|p ?93", s):
        i = re.search(r"p ?94", s).start()
        parcalar = [s[i:i + 140], s]
    for p in parcalar:
        for d in _PUAN:
            m = d.search(p)
            if m and 40 <= int(m.group(1)) <= 99:
                return float(m.group(1))
    return None


def ad_duzelt(ad):
    """'MÜ-4- DESTEK PERSONELİ (Temizlik) -(Erkek) - (4 Kişi)' -> 'Destek Personeli (Temizlik)'."""
    ad = re.sub(r"^T\.\s?C\.\s+", "", duz(ad.replace("\n", " ")))
    ad = _KISI.sub("", ad)
    ad = re.sub(r"\(\s*(?:erkek|kadın|kadin|bay|bayan|e|k)\s*(?:[/,-]\s*(?:erkek|kadın|kadin|bay|bayan|e|k)\s*)?\)", "",
                ad, flags=re.I)
    ad = re.sub(r"\s*(?:pozisyonu|kadrosu|[uü]nvanı)(?:na)?\s*(?:için|başvur\w*).*$", "", ad, flags=re.I)
    ad = re.sub(r"\s*(?:pozisyon|kadro|unvan|ünvan)\w*\s+istihdam edil\w+\s+için\s*[;:,]?\s*$", "", ad, flags=re.I)
    ad = re.sub(r"\s*özel şartlar[ıi]?\s*:?$", "", ad, flags=re.I)
    ad = re.sub(r"\s*ÖZEL ŞARTLAR[Iİ]?\s*:?$", "", ad)
    ad = re.sub(r"^(?:[A-ZÇĞİÖŞÜ]{1,4}\s?[-.]?\s?\d{1,3}|\d{1,3}|[a-zçğıöşüA-ZÇĞİÖŞÜ])\s*[-.)]+\s*", "", ad)
    ad = re.sub(r"[\s\-–:*,]+$", "", ad).strip()
    hepsi = _buyuk_harf_orani(ad) > 0.9
    ad = " ".join(_bas_harf(k) if hepsi or _buyuk_kelime(k) else k for k in ad.split(" "))
    return re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", ad))


_KALAN = {"VE", "VEYA", "İLE", "ILE"}
_KISALTMA = {"VHKİ", "CNC", "PVC", "TMY", "KBRN", "KPSS", "SRC", "TIR", "İKM"}
_ROMA = re.compile(r"^\(?[IVX]{1,4}\.?\)?$")


def _buyuk_kelime(kelime):
    harf = [c for c in kelime if c.isalpha()]
    if kelime in _KALAN:
        return True
    return len(harf) >= 3 and all(c.isupper() for c in harf) and "".join(harf) not in _KISALTMA


def _bas_harf(kelime):
    if kelime in _KALAN:
        return kelime.replace("İ", "i").replace("I", "ı").lower()
    if _ROMA.match(kelime):
        return kelime
    kucuk = kelime.replace("İ", "i").replace("I", "ı").lower()
    for i, c in enumerate(kucuk):
        if c.isalpha():
            return kucuk[:i] + {"i": "İ", "ı": "I"}.get(c, c.upper()) + kucuk[i + 1:]
    return kucuk


# ---------------------------------------------------------------- tablolar
def _sutun_turu(baslik):
    s = sade(baslik)
    if not s or len(s) > 90:
        return None
    if re.search(r"\bkod\w*|sira no|\bno\b|yili$|\byedek\b|sinav tarihi|istihdam sekli|hizmet sinifi|derece", s) \
            and not re.search(r"niteli[kg]|sart", s):
        return None
    if re.search(r"taban puan|asgari(?: kpss)? puan", s):
        return "taban"
    if re.search(r"\b(adet|adedi|sayisi|sayi|kontenjan\w*|asil|kisi sayisi|alinacak sayi)\b", s):
        return "adet"
    if re.search(r"niteli[kg]|\bsart|aciklama|gorev tanimi|ozellik|diger hususlar", s):
        return "sart"
    if re.search(r"unvan|pozisyon|kadro|meslek|alim turu", s):
        return "ad"
    if "cinsiyet" in s:
        return "cinsiyet"
    if re.search(r"kpss|puan turu", s) and not re.search(r"ogrenim|mezun", s):
        return "puan"
    if re.search(r"ogrenim|mezun|egitim durumu|bolum|okul", s):
        return "ogrenim"
    if re.search(r"gorev yeri|istihdam|calisma yeri|alinacak il|\bil\b|\bili\b|birimi?$", s):
        return "yer"
    return None


def _baslik_satiri(tablo):
    """Kadro tablosunun başlık satırını bulur: -> (satır no, sütun türleri) ya da (None, None)."""
    for i, satir in enumerate(tablo[:4]):
        if len(set(satir)) < 2:
            continue
        turler = [_sutun_turu(h) for h in satir]
        if "ad" in turler and len({t for t in turler if t}) >= 2:
            return i, turler
    return None, None


def tablo_kadrolari(tablo):
    i, turler = _baslik_satiri(tablo)
    if i is None:
        return []
    basliklar = list(tablo[i])
    # iki katlı başlık: alttaki satır da sütun adı taşıyorsa başlık sayılır
    while i + 1 < len(tablo):
        alt = tablo[i + 1]
        ayni = sum(1 for a, b in zip(tablo[i], alt) if a and a == b)
        alt_turler = [_sutun_turu(h) for h in alt]
        if ayni >= 2 and len({t for t in alt_turler if t}) >= 2 and "ad" in alt_turler:
            for k, h in enumerate(alt):
                if k < len(basliklar) and h and h != basliklar[k]:
                    basliklar[k] = h
                    turler[k] = alt_turler[k] or turler[k]
            i += 1
        else:
            break
    kadrolar = []
    for satir in tablo[i + 1:]:
        if len(set(x for x in satir if x)) < 2:
            continue
        al = {}
        for k, h in enumerate(satir):
            tur = turler[k] if k < len(turler) else None
            if tur and h and h not in al.setdefault(tur, []):
                al[tur].append(h)
        adlar = [a for a in al.get("ad", []) if not a.replace(".", "").isdigit() and KADRO_ADI.search(sade(a))]
        if not adlar:
            adlar = [a for a in al.get("ad", []) if re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{3}", a)]
        if not adlar or re.match(r"(?:genel )?toplam", sade(adlar[0])):
            continue
        ad = adlar[-1]
        adet = None
        for a in al.get("adet", []):
            n = sayi_oku(a)
            if n is not None:
                adet = n
                break
        if adet is None:
            # "İstihdam Edilecek Yer | Merkez: 96 | İstanbul: 2" gibi yer sütunlarındaki sayılar
            yer_sayilari = [sayi_oku(satir[k]) for k, t in enumerate(turler) if t == "yer" and k < len(satir)]
            yer_sayilari = [n for n in yer_sayilari if n]
            # başlığı tanınmayan ama üst başlığı "istihdam yeri" olan sütunlar
            if yer_sayilari:
                adet = sum(yer_sayilari)
        yer = " ".join(x for x in al.get("yer", []) if sayi_oku(x) is None and x.strip("-– ")
                       and not re.match(r"ek ?\d", sade(x)))
        metin = "\n".join(al.get("ogrenim", []) + al.get("puan", []) + al.get("sart", []))
        cins = cinsiyet_oku(" ".join(al.get("cinsiyet", []))) or cinsiyet_oku(" ".join(re.findall(r"\(([^)]*)\)", ad)))
        taban = None
        for t in al.get("taban", []):
            sayilar = [int(n) for n in re.findall(r"(?<![0-9a-z])(\d{2})(?![0-9])", sade(t)) if 40 <= int(n) <= 99]
            taban = float(sayilar[0]) if sayilar else taban
        if taban is None:
            taban = taban_oku("\n".join(al.get("puan", []) + al.get("sart", [])))
        kadrolar.append(Kadro(ad=ad_duzelt(ad), adet=adet, metin=metin, cinsiyet=cins, taban=taban,
                              yer=yer if len(yer) <= 60 else ""))
    return kadrolar


# ---------------------------------------------------------------- metin blokları
_SONRAKI_BOLUM = re.compile(r"basvuru(?:nun|larin)? (?:sekli|yeri|suresi|takvimi|tarih|adresi|islemleri|esnasinda|"
                            r"degerlendir)|belgeler|degerlendirme|diger|sinav|sonuc|iletisim|yerlestirme")


def metin_kadrolari(satirlar):
    """Başlık + altındaki maddeler biçiminde yazılmış kadrolar: -> (kadrolar, kullanılan satır numaraları)."""
    kadrolar, kullanilan = [], set()
    i = 0
    while i < len(satirlar):
        if kadrolar and bolum_basligi_mi(satirlar[i]) and _SONRAKI_BOLUM.search(sade(satirlar[i])):
            break          # kadrolar bitti; "başvuru şekli", "belgeler" bölümündeki tekrarlar kadro sayılmaz
        if not kadro_basligi_mi(satirlar[i]):
            i += 1
            continue
        j = i + 1
        while j < len(satirlar) and not kadro_basligi_mi(satirlar[j]) and not bolum_basligi_mi(satirlar[j]) \
                and not satirlar[j].startswith("[[TABLO") and j - i < 60:
            j += 1
        govde = "\n".join(genel_kontenjan(satirlar[i + 1:j]))
        s = sade(govde)
        if re.search(r"mezun|p ?94|p ?93|\bp ?3\b|kpss|surucu belgesi", s):
            m = _KISI.search(satirlar[i])
            parantez = " ".join(re.findall(r"\(([^)]*)\)", satirlar[i]))
            kadrolar.append(Kadro(ad=ad_duzelt(satirlar[i]), adet=int(m.group(1)) if m else None, metin=govde,
                                  cinsiyet=cinsiyet_oku(parantez), taban=taban_oku(govde)))
            kullanilan.update(range(i, j))
        i = j
    return kadrolar, kullanilan


def genel_kontenjan(satirlar):
    """'1- Öncelikli mezuniyet kontenjanı ... 2- Genel mezuniyet kontenjanı ...' bloğunda genel olanı seçer."""
    yer = [(i, bool(re.search(r"\bgenel\b", sade(x)))) for i, x in enumerate(satirlar)
           if re.search(r"\b(?:genel|oncelikli|ozel)\b.{0,20}\bkontenjan", sade(x)) and len(x) < 120]
    if not any(g for _, g in yer):
        return satirlar
    secilen = list(satirlar[:yer[0][0]])
    for (i, genel), (j, _) in zip(yer, yer[1:] + [(len(satirlar), False)]):
        if genel:
            secilen += satirlar[i + 1:j]
    return secilen


def _adetleri_tamamla(kadrolar, genel):
    """'5.259 zabıt kâtibi (Ek-1/A), 1.041 mübaşir ...' cümlesinden eksik sayıları doldurur."""
    s = sade(genel)
    ters = re.search(r"(?:pozisyonunda|kadrosunda|unvaninda) \d", s) is not None     # "Orman işçisi pozisyonunda 3105"
    for k in kadrolar:
        if k.adet is not None:
            continue
        ad, n = re.escape(sade(k.ad)), r"(\d{1,3}(?: \d{3})+|\d{1,5})"
        m = re.search(rf"\b{ad} (?:pozisyonunda|kadrosunda|unvaninda) {n}\b", s) if ters else \
            re.search(rf"(?<![\d/])\b{n} (?:adet |kisi )?{ad}\b", s)
        if m:
            k.adet = int(m.group(1).replace(" ", ""))
    return kadrolar


def _benzerlik(a, b):
    a, b = set(sade(a).split()), set(sade(b).split())
    return len(a & b) / len(a | b) if a and b else 0


def kadrolari_bul(satirlar, tablolar):
    """-> (kadrolar, genel metin)."""
    tablodan = [k for t in tablolar for k in tablo_kadrolari(t)]
    metinden, kullanilan = metin_kadrolari(satirlar)
    genel = "\n".join(s for i, s in enumerate(satirlar) if i not in kullanilan and not s.startswith("[[TABLO"))
    if not tablodan:
        return _adetleri_tamamla(_birlestir(metinden), genel), genel
    eslesen = set()
    for k in tablodan:
        puanlar = [(_benzerlik(k.ad, m.ad), -n) for n, m in enumerate(metinden)]
        if not puanlar:
            continue
        p, n = max(puanlar)
        if p >= 0.6:
            m = metinden[-n]
            eslesen.add(-n)
            k.metin = (k.metin + "\n" + m.metin).strip()
            k.cinsiyet = k.cinsiyet or m.cinsiyet
            k.taban = k.taban or m.taban
            k.adet = k.adet if k.adet is not None else m.adet
    return _adetleri_tamamla(_birlestir(tablodan), genel), genel


def _birlestir(kadrolar):
    """Aynı ad ve şartlarla birkaç satıra (il il) bölünmüş kadroları tek kadro yapar."""
    cikan, dizin = [], {}
    for k in kadrolar:
        a = (sade(k.ad), sade(k.metin), k.cinsiyet)
        if a in dizin:
            onceki = cikan[dizin[a]]
            if k.adet and onceki.adet and k.yer != onceki.yer:
                onceki.adet += k.adet
                onceki.yer = ""
            continue
        dizin[a] = len(cikan)
        cikan.append(k)
    return cikan


# ---------------------------------------------------------------- sayfalar
def ilan_gov_coz(html, kimlik, url):
    """ilan.gov.tr ilan sayfası -> Ilan (ilan yayından kalkmışsa None)."""
    s = corba(html)
    if not s.h1 or "bulunamad" in sade(duz(s.h1.get_text(" "))):
        return None
    baslik = duz(s.h1.get_text(" "))
    baslik = re.sub(r"\s*(Düzeltme|Düzeltilen) İlan(ına|a) Git\s*$", "", baslik)
    satirlar, tablolar = satir_ve_tablolar(s)
    bas = next((i + 1 for i, x in enumerate(satirlar) if x.startswith("İlan Metni")), 0)
    son = next((i for i, x in enumerate(satirlar) if x == "İlan Bilgileri" and i > bas), len(satirlar))
    bilgi = {}
    for a, b in zip(satirlar[son:son + 20], satirlar[son + 1:son + 21]):
        if a in ("İlan Sahibi", "İlan Numarası", "Şehir", "İlan Türü", "Resmî Gazete Yayım Tarihi"):
            bilgi[a] = b
    ilan = Ilan(kimlik=kimlik, url=url, baslik=baslik, kurum=bilgi.get("İlan Sahibi", ""),
                sehir=bilgi.get("Şehir", ""), kaynak="ilan.gov.tr")
    govdeyi_coz(ilan, satirlar[bas:son], tablolar)
    return ilan


def _kontenjan_ayir(satirlar):
    """Tek ünvanlı ilanda genel kontenjan maddelerini kadroya, kalanını genel metne ayırır."""
    satirlar = [s for s in satirlar if not s.startswith("[[TABLO")]
    secilen = genel_kontenjan(satirlar)
    if len(secilen) == len(satirlar):
        return "", "\n".join(satirlar)
    bas = next(i for i, s in enumerate(satirlar) if re.search(r"\bgenel\b.{0,20}\bkontenjan", sade(s)) and len(s) < 120)
    son = next((i for i in range(bas + 1, len(satirlar)) if bolum_basligi_mi(satirlar[i])), len(satirlar))
    ilk = next(i for i, s in enumerate(satirlar) if re.search(r"\bkontenjan", sade(s)) and len(s) < 120)
    kalan = satirlar[:ilk] + [s for s in satirlar[son:] if "oncelikli" not in sade(s)]
    return "\n".join(satirlar[bas + 1:son]), "\n".join(kalan)


def baslik_kadrosu(baslik):
    """Tek ünvanlı ilanda kadro adı başlıktadır: 'Sözleşmeli Zabıt Kâtibi Alımı İlanı' -> 'Zabıt Kâtibi'."""
    ad = re.sub(r"\[.*?\]|\(.*?\)", " ", baslik)
    ad = re.split(r"(?i)\s+al[ıi]m|\s+temin|\s+(?:personel\w*\s+)?istihdam|\s+pozisyon|\s+sınav\s+il[aâ]n", ad)[0]
    ad = re.split(r"(?i)\b(?:başkanlığı|bakanlığı|müdürlüğü|rektörlüğü)(?:ndan|na|nden)?\b|\baracılığıyla\b|\büzere\b", ad)[-1]
    ad = re.sub(r"(?i)\b(?:20\d{2}|yılı|dönem|sözleşmeli|adet|kişi|kadrolu|[\d.]+)\b", " ", ad)
    ad = duz(re.sub(r"\s+", " ", ad)).strip(" -–.,")
    s = sade(ad)
    if not s or s == "personel" or "pozisyon" in s or len(s.split()) > 6 or not KADRO_ADI.search(s):
        return None
    return Kadro(ad=ad_duzelt(ad))


def govdeyi_coz(ilan, satirlar, tablolar):
    ilan.tablolar = tablolar
    ilan.kadrolar, ilan.genel = kadrolari_bul(satirlar, tablolar)
    ilan.ozel.pop("baslik_kadro", None)
    if not ilan.kadrolar:
        tek = baslik_kadrosu(ilan.baslik)
        if tek:
            tek.metin, ilan.genel = _kontenjan_ayir(satirlar)
            m = re.search(r"([\d.]{1,6}) (?:adet |kişi )?(?:sözleşmeli )?" + re.escape(tek.ad), ilan.genel, re.I)
            tek.adet = sayi_oku(m.group(1)) if m else None
            ilan.kadrolar, ilan.ozel["baslik_kadro"] = [tek], True
    ilan.son_gun, ilan.son_saat = son_basvuru(satirlar, tablolar)


def il_kontenjani(ilan, il):
    """İl il dağılım tablosunda oturulan ilin satırı: 'Orman İşçisi 41, Arazöz Şoförü 12' (yoksa '')."""
    for tablo in ilan.tablolar:
        for i, satir in enumerate(tablo[:4]):
            yer = next((k for k, h in enumerate(satir) if re.fullmatch(r"(?:alinacak )?il(?:i|ler)?(?: adi)?", sade(h))),
                       None)
            if yer is None:
                continue
            for s in tablo[i + 1:]:
                if len(s) > yer and sade(s[yer]) == sade(il):
                    parca = [f"{ad_duzelt(h)} {sayi_oku(v)}" for k, (h, v) in enumerate(zip(satir, s))
                             if k != yer and re.fullmatch(r"[\d.]{1,6}", v) and sayi_oku(v)
                             and not re.search(r"toplam|sira|\btop\b|puan|yili", sade(h))]
                    return ", ".join(parca[:6])
    return ""


_DIP = re.compile(r"^(?:son|diger|ilgili|guncel|tum) (?:duyuru|haber)\w*$|^(?:duyuru|haber)\w* arsivi$|^sosyal medya$")
_ILAN_SOZU = re.compile(r"kpss|mezun|\badaylar|\bsinav|\bpozisyon|\bkadro|basvuru")


def govde_satirlari(satirlar, baslik):
    """Üstteki menüyü ve alttaki 'Son Duyurular' listesini atar.

    Yeni ilanın başlığı alttaki listede de geçtiği için son geçtiği yer değil, ardından ilan metni gelen yer alınır.
    """
    hedef = sade(baslik)
    yerler = [i for i, x in enumerate(satirlar) if sade(x) == hedef]
    if yerler:
        def puan(aralik):
            parca = satirlar[aralik[0] + 1:aralik[1]]
            return len(_ILAN_SOZU.findall(sade(" ".join(parca)))), sum(map(len, parca))
        bas = max(zip(yerler, yerler[1:] + [len(satirlar)]), key=puan)[0]
        satirlar = satirlar[bas + 1:] or satirlar
    uzunluk = 0
    for i, x in enumerate(satirlar):
        if _DIP.search(sade(x)) and uzunluk > (0 if yerler else 1500):
            return satirlar[:i]
        uzunluk += len(x)
    return satirlar


def duyuru_coz(html, kimlik, url, baslik, kurum, kaynak, govde_secici=None):
    """Kurumların kendi sitelerindeki alım duyuruları (CTE, OGM, Emniyet ...)."""
    s = corba(html)
    dugum = s.select_one(govde_secici) if govde_secici else None
    satirlar, tablolar = satir_ve_tablolar(dugum or s)
    satirlar = govde_satirlari(satirlar, baslik)
    ilan = Ilan(kimlik=kimlik, url=url, baslik=baslik, kurum=kurum, kaynak=kaynak)
    govdeyi_coz(ilan, satirlar, tablolar)
    return ilan
