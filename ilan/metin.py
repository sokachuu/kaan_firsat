"""Sayfa metnini satırlara, tablolara, maddelere ve tarihlere ayıran yardımcılar."""
import re
from datetime import date
from urllib.parse import quote

from bs4 import BeautifulSoup

from bot.ortak import sade

AYLAR = {"ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6, "temmuz": 7,
         "agustos": 8, "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12}
AY_ADLARI = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
             "Kasım", "Aralık"]
ILLER = ["Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Aksaray", "Amasya", "Ankara", "Antalya", "Ardahan",
         "Artvin", "Aydın", "Balıkesir", "Bartın", "Batman", "Bayburt", "Bilecik", "Bingöl", "Bitlis", "Bolu",
         "Burdur", "Bursa", "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır", "Düzce", "Edirne", "Elazığ",
         "Erzincan", "Erzurum", "Eskişehir", "Gaziantep", "Giresun", "Gümüşhane", "Hakkari", "Hatay", "Iğdır",
         "Isparta", "İstanbul", "İzmir", "Kahramanmaraş", "Karabük", "Karaman", "Kars", "Kastamonu", "Kayseri",
         "Kırıkkale", "Kırklareli", "Kırşehir", "Kilis", "Kocaeli", "Konya", "Kütahya", "Malatya", "Manisa",
         "Mardin", "Mersin", "Muğla", "Muş", "Nevşehir", "Niğde", "Ordu", "Osmaniye", "Rize", "Sakarya", "Samsun",
         "Siirt", "Sinop", "Sivas", "Şanlıurfa", "Şırnak", "Tekirdağ", "Tokat", "Trabzon", "Tunceli", "Uşak",
         "Van", "Yalova", "Yozgat", "Zonguldak"]
IL_SADE = {sade(i): i for i in ILLER}
_IL_DESENI = re.compile(r"\b(" + "|".join(sorted(IL_SADE, key=len, reverse=True)) + r")\b")

_BOSLUK = re.compile("[ \\t\\r\\n\u00a0\u200b\u2060\ufeff\u00ad]+")
_BLOK = ["p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol", "section", "article"]


def duz(metin):
    return _BOSLUK.sub(" ", metin or "").strip()


def corba(html):
    return BeautifulSoup(html or "", "lxml")


def tablo_satirlari(tablo):
    """Birleştirilmiş hücreleri (rowspan/colspan) açarak tabloyu satır listesine çevirir."""
    izgara, cikan = {}, []
    satirlar = [tr for tr in tablo.find_all("tr") if tr.find_parent("table") is tablo]
    for r, tr in enumerate(satirlar):
        c, satir = 0, {}
        for td in tr.find_all(["td", "th"], recursive=False):
            while (r, c) in izgara:
                satir[c] = izgara[(r, c)]
                c += 1
            metin = _hucre_metni(td)
            try:
                rs, cs = int(td.get("rowspan") or 1), int(td.get("colspan") or 1)
            except ValueError:
                rs = cs = 1
            rs, cs = min(max(rs, 1), 300), min(max(cs, 1), 40)
            for i in range(rs):
                for j in range(cs):
                    izgara[(r + i, c + j)] = metin
            for j in range(cs):
                satir[c + j] = metin
            c += cs
        while (r, c) in izgara:
            satir[c] = izgara[(r, c)]
            c += 1
        cikan.append([satir.get(k, "") for k in range(max(satir) + 1)] if satir else [])
    return [s for s in cikan if any(s)]


def _hucre_metni(td):
    """Hücredeki paragrafları ayrı satır olarak korur (maddeler birbirine karışmasın)."""
    parcalar = []
    for p in td.find_all(["p", "li", "div"]):
        if p.find(["p", "li", "div", "table"]):
            continue
        m = duz(p.get_text(" "))
        if m:
            parcalar.append(m)
    butun = duz(td.get_text(" "))
    if parcalar and abs(len(duz(" ".join(parcalar))) - len(butun)) <= 2:
        return "\n".join(parcalar)
    return butun


def satir_ve_tablolar(dugum):
    """Düğümün içini (satırlar, tablolar) olarak verir; tabloların yeri satırlarda '[[TABLO n]]' diye durur."""
    dugum = corba(str(dugum))
    for x in dugum(["script", "style", "button", "nav", "noscript", "svg"]):
        x.decompose()
    tablolar = []
    for t in dugum.find_all("table"):
        if t.find_parent("table"):
            continue
        tablolar.append(tablo_satirlari(t))
        t.replace_with(f"\n[[TABLO {len(tablolar) - 1}]]\n")
    for b in dugum.find_all(_BLOK):
        b.insert_before("\n")
        b.insert_after("\n")
    satirlar = [duz(s) for s in dugum.get_text("").split("\n")]
    return [s for s in satirlar if s], tablolar


# ---------------------------------------------------------------- maddeler
_MADDE = re.compile(
    r"\n+"
    r"|[\u2022\u25aa\u25cf\u25e6\u25cb\u2713\u2714\u27a2\uf000-\uf8ff]+"      # madde işaretleri (Word'den gelenler dahil)
    r"|\s[-–*]\s+(?=[A-ZÇĞİÖŞÜa-zçğıöşü“\"(\d])"
    r"|(?:(?<=\s)|^)(?:\d{1,2}|[a-zçğıöşüA-ZÇĞİÖŞÜ])\s?[-.)]\s?(?=[A-ZÇĞİÖŞÜ“\"(])"
    r"|(?<=[a-zçğıöşü)”\"])[.;]\s+(?=[A-ZÇĞİÖŞÜ“\"(\-*\d])")


def maddeler(metin):
    """Şart metnini maddelere böler: '1- ... 2- ...', '- ...', cümleler."""
    return [m for m in (duz(p) for p in _MADDE.split(metin or "")) if len(m) > 2]


def temiz_url(url):
    """Adresteki boşluk ve Türkçe harfleri kodlar; Telegram düğmesi boşluklu adresi kabul etmez."""
    return quote((url or "").strip(), safe="%/:=&?~#+!$,;'@()*[]-._")


_YENI_MADDE = re.compile(r"^(?:\(?\d{1,2}\s?[.)-]|\(?[a-zçğıöşü]\s?[.)-]|[IVX]{1,4}\s?[.)-]|[A-ZÇĞİÖŞÜ]\s?[.)-]|"
                         "[-–•●▪*\u2022\uf000-\uf8ff])")


def pdf_satirlari(metin):
    """PDF metnini satırlara ayırır; satır sonunda bölünmüş cümleleri birleştirir, sayfa numaralarını atar."""
    cikan = []
    for ham in (metin or "").split("\n"):
        s = duz(ham)
        if not s or re.fullmatch(r"[-–]?\s?\d{1,3}\s?[-–]?", s):
            continue
        onceki = cikan[-1] if cikan else ""
        if onceki and not _YENI_MADDE.match(s) and not re.search(r"[.:;!?]$", onceki) \
                and (len(onceki) >= 60 or s[0].islower()):
            cikan[-1] = f"{onceki} {s}"
        else:
            cikan.append(s)
    return cikan


def iller(metin):
    """Metinde adı geçen iller (sırayla, tekrarsız)."""
    gorulen = []
    for m in _IL_DESENI.finditer(sade(metin)):
        ad = IL_SADE[m.group(1)]
        if ad not in gorulen:
            gorulen.append(ad)
    return gorulen


# ---------------------------------------------------------------- tarihler
_AY_DESENI = "|".join(["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim",
                       "kasım", "aralık"])
_TARIH = re.compile(
    r"(?<!\d)(\d{1,2})\s?[./-]\s?(\d{1,2})\s?[./-]\s?(20\d{2}|19\d{2})(?!\d)"
    r"|(?<!\d)(\d{1,2})\s+(" + _AY_DESENI + r")(?:\s+(20\d{2}|19\d{2}))?", re.I)
_SAAT = re.compile(r"(?<!\d)([01]?\d|2[0-4])\s?[.:]\s?([0-5]\d)(?!\d|[./]\d)")


def _kucuk(metin):
    return (metin or "").replace("İ", "i").replace("I", "ı").lower()


def tarihler(metin):
    """-> [(date, baslangic, bitis)]. '23 Kasım – 07 Aralık 2026' gibi yılsız ilk tarih, sonrakinin yılını alır."""
    bulunan = []
    for m in _TARIH.finditer(_kucuk(metin)):
        if m.group(1):
            g, a, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            g, a, y = int(m.group(4)), AYLAR[sade(m.group(5))], int(m.group(6)) if m.group(6) else None
        bulunan.append([g, a, y, m.start(), m.end()])
    yil = None
    for x in reversed(bulunan):
        if x[2] is None:
            x[2] = yil
        yil = x[2]
    cikan = []
    for g, a, y, b, s in bulunan:
        if y is None:
            continue
        try:
            cikan.append((date(y, a, g), b, s))
        except ValueError:
            continue
    return cikan


def saat_bul(metin):
    m = _SAAT.search(metin or "")
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


_ARALIK = re.compile(r"^[\s\])]*(?:\([^)]{0,25}\))?\s*(?:[-–—]|ile|ilâ|ila|/)\s*(?:saat[^\d]{0,5}[\d.:]+\s*[-–]?\s*)?[\[(]?$")


_CUMLE_SONU = re.compile(r"(?<=[a-zçğıöşü)\]”’])\.\s+(?=[A-ZÇĞİÖŞÜ“])")
_BASKA_TARIH = re.compile(r"hak kazan|sinav (?:yer|tarih|gun)|sonuc|itiraz|yayi[nm]lan|ilan edil|teslim|\bkura|sozlu")


def _basvuru_tarihi_mi(satir, yer):
    """Tarih, başvurunun mu yoksa sınav yeri/sonuç ilanı gibi başka bir işin mi tarihi (aynı cümleye bakılır)."""
    bas = max([m.end() for m in _CUMLE_SONU.finditer(satir) if m.end() <= yer], default=0)
    son = min([m.start() for m in _CUMLE_SONU.finditer(satir) if m.start() >= yer], default=len(satir))
    s = sade(satir[bas:son])
    if not _BASKA_TARIH.search(s):
        return True
    return re.search(r"basvur|muracaat|is ?gucu talep|iskur", s) is not None and not re.search(r"basvuru\w* (?:sonuc|degerlendir)", s)


def son_basvuru(satirlar, tablolar=(), bugun=None):
    """Son başvuru gününü bulur: -> (date, saat) ya da (None, None)."""
    adaylar = []        # (öncelik, date, saat)

    def ekle(oncelik, tarih, cevre):
        adaylar.append((oncelik, tarih, saat_bul(cevre)))

    for tablo in tablolar:
        for satir in tablo:
            for i, h in enumerate(satir[:-1]):
                s = sade(h)
                if ("son basvuru" in s or "basvuru bitis" in s or "son muracaat" in s) and len(s) < 60:
                    t = tarihler(satir[i + 1])
                    if t:
                        ekle(0, t[-1][0], satir[i + 1][t[-1][2]:])
                elif "basvuru" in s and len(s) < 60 and not re.search(r"sonuc|itiraz|acikla|gazete|basla", s):
                    t = tarihler(satir[i + 1])
                    if len(t) >= 2 and 0 <= (t[1][0] - t[0][0]).days <= 60:
                        ekle(1, t[1][0], satir[i + 1][t[1][2]:])

    for satir in satirlar:
        s = sade(satir)
        if "basvur" not in s and "muracaat" not in s:
            continue
        ts = tarihler(satir)
        if not ts:
            continue
        # "Son başvuru tarihi: 23.12.2026 - 13.00"
        m = re.search(r"son (?:başvuru|müracaat)[^:]{0,40}?(?:tarihi|günü|gunu)?[^:\d]{0,45}:?\s*", _kucuk(satir))
        if m:
            sonra = [t for t in ts if t[1] >= m.start()]
            if sonra and sonra[0][1] - m.end() <= 25:
                ekle(1, sonra[0][0], satir[sonra[0][2]:sonra[0][2] + 40])
        # aralık: "14.12.2026 – 29.12.2026", "... ile ... tarihleri arasında"
        for (t1, _, e1), (t2, b2, e2) in zip(ts, ts[1:]):
            ara = satir[e1:b2]
            if not _basvuru_tarihi_mi(satir, b2):
                continue
            if t2 >= t1 and (t2 - t1).days <= 60 and (_ARALIK.match(ara) or _ARALIK.match(ara.lower())):
                ekle(2, t2, satir[e2:e2 + 60])
            elif t2 >= t1 and (t2 - t1).days <= 60 and re.search(r"başla", _kucuk(satir[e1:b2])) \
                    and re.search(r"sona er|bite|kapan|son bul", _kucuk(satir[e2:e2 + 90])):
                ekle(2, t2, satir[e2:e2 + 60])
        # "16-21 Aralık 2026 tarihleri arasında"
        for t, b, e in ts:
            if _basvuru_tarihi_mi(satir, b) and re.search(r"(?<!\d)\d{1,2}\s?[-–]\s?$", satir[:b]) and (
                    re.match(r"\s*tarihleri aras", satir[e:e + 30]) or re.search(r"basvuru tarih", s)):
                ekle(2, t, satir[e:e + 60])
        # "... 18 Aralık 2026 tarihi saat 16.00'ya kadar uzatılmıştır / yapılacaktır"
        for t, b, e in ts:
            kuyruk = _kucuk(satir[e:e + 75])
            if _basvuru_tarihi_mi(satir, b) and re.match(r"(?:[^.;]|(?<=\d)\.(?=\d)){0,55}?(?:kadar|mesai bitimi|mesai saati)", kuyruk) \
                    and "teslim" not in kuyruk and not re.search(r"ücret|öde", _kucuk(satir[e:e + 110])):
                ekle(3 if "uzat" not in kuyruk else 0, t, satir[e:e + 45])
    if not adaylar:
        return None, None
    en_iyi = min(a[0] for a in adaylar)
    secilen = [a for a in adaylar if a[0] == en_iyi]
    gun = max(a[1] for a in secilen)
    saatler = [a[2] for a in adaylar if a[1] == gun and a[2]]
    return gun, (saatler[0] if saatler else None)


def gun_yaz(t):
    return f"{t.day} {AY_ADLARI[t.month - 1]} {t.year}"
