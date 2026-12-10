"""Ortak yardımcılar: Türkçe metin, para, tarih ve sayfa içindeki JSON'u ayıklama."""
import html as _html
import json
import re
import sys
from datetime import datetime, timedelta, timezone

TR_SAAT = timezone(timedelta(hours=3))


def simdi():
    return datetime.now(TR_SAAT)


def gun_no(dt=None):
    """Tarihi 20261210 gibi bir sayıya çevirir."""
    return int((dt or simdi()).strftime("%Y%m%d"))


def gun_tarihi(no):
    return datetime.strptime(str(no), "%Y%m%d").replace(tzinfo=TR_SAAT)


def gun_farki(eski, yeni):
    return (gun_tarihi(yeni) - gun_tarihi(eski)).days


def gunler_once(n, bugun=None):
    return gun_no((gun_tarihi(bugun) if bugun else simdi()) - timedelta(days=n))


def log(*parcalar):
    print(f"[{simdi():%H:%M:%S}]", *parcalar, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- metin
_KUCUK = str.maketrans({"I": "ı", "İ": "i"})
_SADE = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c",
                       "â": "a", "î": "i", "û": "u", "é": "e"})


def tr_kucuk(metin):
    return (metin or "").translate(_KUCUK).lower()


def sade(metin):
    """'Erkek Kapüşonlu SWEATSHİRT' -> 'erkek kapusonlu sweatshirt' (karşılaştırma için)."""
    metin = tr_kucuk(metin).translate(_SADE)
    metin = re.sub(r"[^a-z0-9]+", " ", metin)
    return " ".join(metin.split())


def kelime_gecer(metin, kelime):
    """Kelime metinde bir kelimenin başında geçiyor mu (Türkçe karakterlerden bağımsız)."""
    m, k = sade(metin), sade(kelime)
    if not m or not k:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(k), m) is not None


def temizle(metin):
    if metin is None:
        return ""
    metin = _html.unescape(re.sub(r"<[^>]+>", " ", str(metin)))
    return " ".join(metin.split())


_RAKAM_OKUNUS = {"0": "sıfır", "1": "bir", "2": "iki", "3": "üç", "4": "dört", "5": "beş", "6": "altı",
                 "7": "yedi", "8": "sekiz", "9": "dokuz"}


def _ek_tabani(ad):
    s = tr_kucuk(ad).strip()
    if s and s[-1].isdigit():
        s = _RAKAM_OKUNUS[s[-1]]
    unlu = next((c for c in reversed(s) if c in "aıoueiöü"), "e")
    return s, ("a" if unlu in "aıou" else "e")


def bulunma(ad):
    """'Trendyol' -> "Trendyol'da", 'Akakçe' -> "Akakçe'de", 'MediaMarkt' -> "MediaMarkt'ta"."""
    s, u = _ek_tabani(ad)
    return f"{ad}'{'t' if s and s[-1] in 'fstkçşhp' else 'd'}{u}"


def yonelme(ad):
    """'Trendyol' -> "Trendyol'a", 'Hepsiburada' -> "Hepsiburada'ya", 'Akakçe' -> "Akakçe'ye"."""
    s, u = _ek_tabani(ad)
    return f"{ad}'{'y' if s and s[-1] in 'aıoueiöü' else ''}{u}"


def kisalt(metin, n):
    metin = temizle(metin)
    return metin if len(metin) <= n else metin[: n - 1].rstrip() + "…"


def html_kacis(metin):
    return _html.escape(str(metin or ""), quote=False)


# ---------------------------------------------------------------- para
def sayi(deger):
    """2029.1 / '2.029,10' / '477,48 TL' / '519' -> float; okunamazsa None."""
    if deger is None or isinstance(deger, bool):
        return None
    if isinstance(deger, (int, float)):
        return float(deger)
    if isinstance(deger, dict):
        return sayi(deger.get("value"))
    metin = re.sub(r"[^\d,.\-]", "", str(deger))
    if not metin or metin in "-.,":
        return None
    if "," in metin and "." in metin:
        if metin.rfind(",") > metin.rfind("."):
            metin = metin.replace(".", "").replace(",", ".")
        else:
            metin = metin.replace(",", "")
    elif "," in metin:
        metin = metin.replace(",", ".")
    elif metin.count(".") >= 1 and all(len(p) == 3 for p in metin.lstrip("-").split(".")[1:]):
        metin = metin.replace(".", "")
    try:
        return float(metin)
    except ValueError:
        return None


def yuzde(deger):
    """'-%23' / '%12' / 8 -> 23 / 12 / 8 (mutlak tam sayı)."""
    if deger is None or isinstance(deger, bool):
        return None
    if isinstance(deger, (int, float)):
        return abs(int(round(deger)))
    m = re.search(r"\d+(?:[.,]\d+)?", str(deger))
    return abs(int(round(float(m.group(0).replace(",", "."))))) if m else None


def tl(deger):
    """1299.9 -> '1.299,90 TL', 1299 -> '1.299 TL'."""
    if deger is None:
        return "?"
    deger = round(float(deger), 2)
    if abs(deger - round(deger)) < 0.005:
        metin = f"{int(round(deger)):,}".replace(",", ".")
    else:
        metin = f"{deger:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return metin + " TL"


def ondalik(deger, basamak=1):
    """4.5 -> '4,5'."""
    if deger is None:
        return "?"
    return f"{float(deger):.{basamak}f}".replace(".", ",")


def binlik(deger):
    return f"{int(deger):,}".replace(",", ".") if deger is not None else "?"


# ---------------------------------------------------------------- JSON ayıklama
_COZUCU = json.JSONDecoder()


def json_isaretten_sonra(metin, isaret):
    """`isaret`ten hemen sonra başlayan JSON değerini çözer (bulamazsa None)."""
    if not metin:
        return None
    i = metin.find(isaret)
    while i >= 0:
        j = i + len(isaret)
        while j < len(metin) and metin[j] in " \t\r\n":
            j += 1
        try:
            return _COZUCU.raw_decode(metin, j)[0]
        except ValueError:
            i = metin.find(isaret, i + 1)
    return None


def script_icerikleri(html, tip=None, kimlik=None):
    """<script ...>...</script> içeriklerini verir; tip/kimlik ile süzülebilir."""
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html or "", re.S | re.I):
        nitelik, govde = m.group(1), m.group(2)
        if tip and not re.search(r'type=["\']' + re.escape(tip) + r'["\']', nitelik, re.I):
            continue
        if kimlik and not re.search(r'id=["\']' + re.escape(kimlik) + r'["\']', nitelik, re.I):
            continue
        yield govde


def ld_json_nesneleri(html):
    """application/ld+json bloklarındaki nesneleri (listeler ve @graph açılmış) verir."""
    for govde in script_icerikleri(html, tip="application/ld+json"):
        try:
            veri = json.loads(govde.strip())
        except ValueError:
            continue
        yigin = [veri]
        while yigin:
            x = yigin.pop()
            if isinstance(x, list):
                yigin.extend(x)
            elif isinstance(x, dict):
                if isinstance(x.get("@graph"), list):
                    yigin.extend(x["@graph"])
                yield x


def derin_bul(nesne, anahtarlar, sinir=200000):
    """İç içe sözlük/listelerde verilen anahtarların değerlerini sırayla verir."""
    anahtarlar = set(anahtarlar)
    yigin = [nesne]
    sayac = 0
    while yigin and sayac < sinir:
        x = yigin.pop()
        sayac += 1
        if isinstance(x, dict):
            for k, v in x.items():
                if k in anahtarlar:
                    yield k, v
                if isinstance(v, (dict, list)):
                    yigin.append(v)
        elif isinstance(x, list):
            yigin.extend(y for y in x if isinstance(y, (dict, list)))


def ilk_deger(nesne, *anahtarlar):
    for _, v in derin_bul(nesne, anahtarlar):
        if v not in (None, "", [], {}):
            return v
    return None


def yol(nesne, *adimlar):
    for a in adimlar:
        if isinstance(nesne, dict):
            nesne = nesne.get(a)
        elif isinstance(nesne, list) and isinstance(a, int) and -len(nesne) <= a < len(nesne):
            nesne = nesne[a]
        else:
            return None
    return nesne


def gunluk_seri(g, baslangic, bitis):
    """Değişim noktalarından [baslangic, bitis] arasındaki her günün fiyatını üretir."""
    if bitis < baslangic:
        return []
    seri, i, fiyat = [], 0, None
    gun = gun_tarihi(baslangic)
    son = gun_tarihi(bitis)
    while i < len(g) and g[i][0] <= baslangic:
        fiyat = g[i][1]
        i += 1
    while gun <= son:
        no = int(gun.strftime("%Y%m%d"))
        while i < len(g) and g[i][0] <= no:
            fiyat = g[i][1]
            i += 1
        if fiyat is not None:
            seri.append(fiyat)
        gun += timedelta(days=1)
    return seri


TR_AYLAR = {"ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6, "temmuz": 7,
            "agustos": 8, "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12}


def tarih_coz(metin):
    """'10.12.2026', '2026-12-10', '10 Aralık 2026', 'Aralık 2026' -> 20261210 (ay ise ayın 15'i)."""
    t = temizle(metin)
    if not t:
        return None
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        y, a, g = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return _gecerli(y, a, g)
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", t)
    if m:
        return _gecerli(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    s = sade(t)
    m = re.search(r"(?:(\d{1,2}) )?([a-z]+) (\d{4})", s)
    if m and m.group(2) in TR_AYLAR:
        return _gecerli(int(m.group(3)), TR_AYLAR[m.group(2)], int(m.group(1)) if m.group(1) else 15)
    m = re.search(r"(\d{1,2})[./](\d{4})", t)
    if m:
        return _gecerli(int(m.group(2)), int(m.group(1)), 15)
    return None


def _gecerli(y, a, g):
    try:
        return int(datetime(y, a, g).strftime("%Y%m%d"))
    except ValueError:
        return None
