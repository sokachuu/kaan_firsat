"""Akakçe: "Son 6 Ayın En Ucuz Fiyatlı Ürünleri" listesi, ürün sayfası (mağaza teklifleri ve
fiyat geçmişi tablosu) ve ürün arama.

Akakçe birçok mağazanın fiyatını izlediği için buradaki "son 6 ayın en ucuzu" bilgisi piyasa
genelindeki en düşük fiyata göredir.
"""
import json
import re
from urllib.parse import quote_plus, urljoin, urlparse

from .ortak import derin_bul, ld_json_nesneleri, sade, sayi, tarih_coz, temizle, yol

SITE = "https://www.akakce.com"
LISTE = SITE + "/son-alti-ayin-en-ucuz-fiyatli-urunleri/"
OTOMATIK = "https://api6.akakce.com/autocomplete"
BASLIK = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "accept-language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "referer": SITE + "/",
    "upgrade-insecure-requests": "1",
}
SAYFA_BOYU = 32
SIRALAMA_YENI = 3          # 1 popüler, 2 ucuz, 3 en yeni, 4 pahalı

_LI = re.compile(r'<li data-pr="(\d+)"([^>]*)>(.*?)</li>', re.S)
_MAGAZA_HOSTLARI = ("trendyol.com", "hepsiburada.com", "amazon.com.tr", "n11.com", "pazarama.com",
                    "mediamarkt.com.tr", "teknosa.com", "vatanbilgisayar.com", "pttavm.com",
                    "ciceksepeti.com", "boyner.com.tr", "a101.com.tr", "idefix.com")


def _mutlak(url):
    url = (url or "").replace("&amp;", "&").strip()
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return SITE + url
    return url


def liste_adresi(kategori=None, cinsiyet=None, siralama=SIRALAMA_YENI, sayfa=1):
    p = []
    if kategori:
        p.append(f"c={kategori}")
    if cinsiyet:
        p.append(f"f={cinsiyet}")
    if siralama and siralama != 1:
        p.append(f"s={siralama}")
    if sayfa > 1:
        p.append(f"p={sayfa}")
    return LISTE + ("?" + "&".join(p) if p else "")


def liste_sayfasi(istemci, **kw):
    r = istemci.get(liste_adresi(**kw), basliklar=BASLIK, zaman_asimi=30)
    return liste_cozumle(r.text)


def _json_dizisi(metin, isaret):
    i = (metin or "").find(isaret)
    if i < 0:
        return []
    try:
        return json.JSONDecoder().raw_decode(metin, i + len(isaret))[0]
    except ValueError:
        return []


def liste_cozumle(html):
    """-> {'urunler': [...], 'toplam': n, 'kategoriler': [(kod, ad)], 'cinsiyetler': [(kod, ad)]}"""
    urunler = []
    for no, nitelik, blok in _LI.findall(html or ""):
        href = re.search(r'href="([^"]+)"', blok)
        ad = re.search(r"<h3[^>]*>(.*?)</h3>", blok, re.S)
        img = re.search(r'<img[^>]*?(?:data-src|src)="([^"]+)"', blok)
        fiyat = re.search(r'class="pt_v\d">(.*?)TL', blok, re.S)
        indirim = re.search(r"%\s*(\d+)\s*</i>", blok)
        teklif = re.search(r"\+\s*(\d+)\s*F[İI]YAT", blok, re.I)
        marka = re.search(r'data-mk="([^"]*)"', nitelik)
        urun = {
            "kaynak": "akakce",
            "anahtar": f"ak:{no}",
            "no": no,
            "ad": temizle(ad.group(1)) if ad else "",
            "url": _mutlak(href.group(1)) if href else "",
            "resim": _mutlak(img.group(1)) if img else None,
            "marka": temizle(marka.group(1)) if marka else "",
            "fiyat": sayi(temizle(fiyat.group(1))) if fiyat else None,
            "indirim": int(indirim.group(1)) if indirim else 0,
            "teklif_sayisi": int(teklif.group(1)) if teklif else 1,
        }
        if urun["ad"] and urun["fiyat"]:
            urunler.append(urun)
    toplam = re.search(r'"countOfProducts":(\d+)', html or "")
    kategoriler = [(str(c.get("ctCode")), temizle(c.get("ctName")))
                   for c in _json_dizisi(html, '"subCategories":') if isinstance(c, dict) and c.get("ctCode")]
    cinsiyetler = [(str(c.get("id")), temizle(c.get("name")))
                   for c in _json_dizisi(html, '"name":"Cinsiyet","filters":') if isinstance(c, dict)]
    return {"urunler": urunler, "toplam": int(toplam.group(1)) if toplam else None,
            "kategoriler": kategoriler, "cinsiyetler": cinsiyetler}


# ---------------------------------------------------------------- ürün sayfası
def urun_sayfasi(istemci, url):
    r = istemci.get(url, basliklar=BASLIK, zaman_asimi=30)
    d = urun_cozumle(r.text)
    d["url"] = str(r.url)
    return d


def _ul_blogu(html, kimlik):
    m = re.search(r'<ul[^>]*id=["\']' + kimlik + r'["\'][^>]*>(.*?)</ul>', html or "", re.S | re.I)
    return m.group(1) if m else ""


def _span(li, sinif):
    m = re.search(r'<(?:span|em|b)[^>]*class=["\'](?:[^"\']*\s)?' + sinif + r'(?:\s[^"\']*)?["\'][^>]*>(.*?)</(?:span|em|b)>',
                  li, re.S | re.I)
    return m.group(1) if m else ""


def teklifleri_cozumle(html):
    teklifler = []
    blok = _ul_blogu(html, "PL")
    for ham in re.split(r"<li\b", blok)[1:]:
        li = ham.split("</li>")[0]
        fiyat = sayi(temizle(_span(li, r"pt_v\d")))
        if not fiyat or fiyat <= 0:
            continue
        v = _span(li, r"v_v\d")
        alt = re.search(r'<img[^>]+alt=["\']([^"\']+)["\']', v or li)
        satici_metni = temizle(v).lstrip("/ ")
        magaza = temizle(alt.group(1)) if alt else (satici_metni.split("/")[0] if satici_metni else "")
        kargo = temizle(_span(li, r"uk_v\d"))
        linkler = [_mutlak(h) for h in re.findall(r'href=["\']([^"\']+)["\']', li)]
        dogrudan = next((h for h in linkler if any(s in (urlparse(h).hostname or "") for s in _MAGAZA_HOSTLARI)), None)
        stok = temizle(_span(li, r"stock_v\d"))
        teklifler.append({
            "magaza": magaza or "Mağaza",
            "baslik": temizle(_span(li, r"pn_v\d")),
            "satici": satici_metni,
            "fiyat": fiyat,
            "kargo_bedava": "ücretsiz" in kargo.lower() or "bedava" in kargo.lower(),
            "kargo_metni": kargo,
            "link": dogrudan or (linkler[0] if linkler else ""),
            "tukendi": "tükendi" in li.lower() or "stokta yok" in stok.lower(),
        })
    teklifler.sort(key=lambda t: t["fiyat"])
    return teklifler


def gecmisi_cozumle(html):
    """Fiyat geçmişi tablosu -> [(gün_no, en düşük fiyat)], eskiden yeniye."""
    m = re.search(r'<table[^>]*class=["\'][^"\']*graph_table[^"\']*["\'][^>]*>(.*?)</table>', html or "", re.S | re.I)
    if not m:
        return []
    satirlar = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S | re.I):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)
        if len(tds) < 2:
            continue
        gun = tarih_coz(tds[0])
        fiyat = sayi(temizle(tds[1]))
        if gun and fiyat:
            satirlar.append((gun, fiyat))
    satirlar.sort()
    return satirlar


def ld_teklifleri(html):
    """Sayfanın schema.org bilgisindeki teklifler: [{'fiyat', 'link', 'satici'}]."""
    sonuc = []
    for n in ld_json_nesneleri(html):
        for _, o in derin_bul(n, ("offers",)):
            for x in (o if isinstance(o, list) else [o]):
                if not isinstance(x, dict):
                    continue
                if isinstance(x.get("offers"), list):
                    continue
                fiyat = sayi(x.get("price") or x.get("lowPrice"))
                if fiyat and x.get("url"):
                    sonuc.append({"fiyat": fiyat, "link": _mutlak(x["url"]),
                                  "satici": temizle(yol(x, "seller", "name") or "")})
    return sonuc


def _linkleri_eslestir(teklifler, ld):
    kullanilan = set()
    for t in teklifler:
        if t["link"]:
            continue
        adaylar = [(i, x) for i, x in enumerate(ld) if i not in kullanilan and abs(x["fiyat"] - t["fiyat"]) < 1]
        if len(adaylar) > 1:
            ayni = [(i, x) for i, x in adaylar if sade(t["magaza"]) and sade(t["magaza"]) in sade(x["satici"] + " " + x["link"])]
            adaylar = ayni or adaylar
        if adaylar:
            i, x = adaylar[0]
            kullanilan.add(i)
            t["link"] = x["link"]


def urun_cozumle(html):
    teklifler = teklifleri_cozumle(html)
    _linkleri_eslestir(teklifler, ld_teklifleri(html))
    d = {"teklifler": teklifler, "gecmis": gecmisi_cozumle(html),
         "ad": "", "resim": None, "puan": None, "yorum": None}
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html or "", re.S)
    if h1:
        d["ad"] = temizle(h1.group(1))
    for n in ld_json_nesneleri(html):
        if str(n.get("@type", "")).lower() in ("product", "productgroup"):
            d["ad"] = d["ad"] or temizle(n.get("name"))
            img = n.get("image")
            d["resim"] = d["resim"] or (img[0] if isinstance(img, list) and img else img)
            d["puan"] = d["puan"] or sayi(yol(n, "aggregateRating", "ratingValue"))
            d["yorum"] = d["yorum"] or sayi(yol(n, "aggregateRating", "reviewCount") or yol(n, "aggregateRating", "ratingCount"))
    return d


def gecmis_ozeti(gecmis, bugun, ay):
    """Akakçe geçmişinden (fiyat değişim noktaları) son `ay` ayın gün ağırlıklı özetini çıkarır."""
    import statistics
    from .ortak import gun_farki, gunler_once, gunluk_seri
    if not gecmis:
        return None
    pencere = int(ay * 30.5)
    ilk = gecmis[0][0]
    if ilk > bugun:
        return None
    seri = gunluk_seri([list(x) for x in gecmis], max(gunler_once(pencere, bugun), ilk), bugun)
    if not seri:
        return None
    return {"kapsam": min(gun_farki(ilk, bugun), pencere), "en_dusuk": min(seri),
            "ortanca": statistics.median(seri), "en_yuksek": max(seri)}


def magaza_linki(istemci, link):
    """Akakçe'nin yönlendirme linkini mağazanın kendi ürün linkine çevirir."""
    if not link:
        return None
    host = urlparse(link).hostname or ""
    if any(s in host for s in _MAGAZA_HOSTLARI):
        return link
    r = istemci.get(link, basliklar=BASLIK, zaman_asimi=30, engel_kontrol=False)
    son = str(r.url)
    if any(s in (urlparse(son).hostname or "") for s in _MAGAZA_HOSTLARI):
        return son
    m = re.search(r"https?://(?:www\.)?(?:" + "|".join(re.escape(h) for h in _MAGAZA_HOSTLARI) + r")/[^\"'<>\s]+",
                  r.text or "")
    return m.group(0).replace("&amp;", "&") if m else None


# ---------------------------------------------------------------- arama (eşleştirme için)
def otomatik_tamamla(istemci, sorgu):
    r = istemci.get(OTOMATIK, basliklar={**BASLIK, "accept": "application/json"},
                    parametreler={"q": sorgu}, zaman_asimi=15)
    try:
        veri = r.json()
    except ValueError:
        return []
    sonuc = []
    for grup in yol(veri, "result", "groups") or []:
        for it in grup.get("items") or []:
            eylem = it.get("action") or {}
            if eylem.get("type", "p") == "p" and eylem.get("url"):
                sonuc.append({"ad": temizle(it.get("text")), "url": _mutlak(eylem["url"])})
    return sonuc


def arama(istemci, sorgu):
    r = istemci.get(f"{SITE}/arama/?q={quote_plus(sorgu)}", basliklar=BASLIK, zaman_asimi=30)
    sonuc = []
    blok = _ul_blogu(r.text, "APL") or r.text
    for ham in re.split(r"<li\b", blok)[1:]:
        li = ham.split("</li>")[0]
        a = re.search(r'<a[^>]*href="([^"]+)"[^>]*title="([^"]+)"', li)
        if a:
            href, ad = a.group(1), a.group(2)
        else:
            a = re.search(r'<a[^>]*title="([^"]+)"[^>]*href="([^"]+)"', li)
            if not a:
                continue
            href, ad = a.group(2), a.group(1)
        fiyat = sayi(temizle(_span(li, r"pt_v\d")))
        sonuc.append({"ad": temizle(ad), "url": _mutlak(urljoin(SITE, href)), "fiyat": fiyat})
    return sonuc


_ONEMSIZ = {"ve", "ile", "icin", "tl", "yeni", "orijinal", "garantili", "turkiye", "erkek", "kadin", "unisex",
            "siyah", "beyaz", "gri", "mavi", "lacivert", "kirmizi", "yesil", "bej", "kahverengi", "renk", "adet",
            "set", "model", "urun", "uyumlu", "kablosuz", "bluetooth", "ozel", "seri", "pro"}


def anlamli_kelimeler(metin):
    return {k for k in sade(metin).split() if len(k) >= 2 and k not in _ONEMSIZ}


def eslesme_puani(ad1, ad2, marka=""):
    """İki ürün adının aynı ürünü anlatma olasılığı (0-1). Model kodları (rakam içeren) önemlidir."""
    a, b = anlamli_kelimeler(ad1), anlamli_kelimeler(ad2)
    if not a or not b:
        return 0.0
    if marka and sade(marka) and sade(marka).split()[0] not in sade(ad2):
        return 0.0
    kodlar_a = {k for k in a if any(c.isdigit() for c in k)}
    kodlar_b = {k for k in b if any(c.isdigit() for c in k)}
    if kodlar_a and kodlar_b and not (kodlar_a & kodlar_b):
        return 0.0
    ortak = len(a & b)
    return ortak / max(1, min(len(a), len(b)))
