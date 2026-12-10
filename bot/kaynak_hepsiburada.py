"""Hepsiburada: arama sayfası ve ürün sayfası.

Ürün sayfasındaki veriler <script id="reduxStore"> içindeki JSON'dan, yoksa sayfanın
schema.org (ld+json) bilgilerinden okunur. Arama sayfasının yapısı sık değiştiği için
birkaç yöntem sırayla denenir.
"""
import json
import re
from urllib.parse import quote_plus, urljoin

from .ortak import derin_bul, ilk_deger, ld_json_nesneleri, sade, sayi, script_icerikleri, temizle, yol

SITE = "https://www.hepsiburada.com"
BASLIK = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "accept-language": "tr-TR,tr;q=0.9,en;q=0.8",
    "referer": SITE + "/",
    "upgrade-insecure-requests": "1",
}
_URUN_LINKI = re.compile(r"-(?:p|pm)-([A-Za-z0-9]{6,})")


def urun_kodu(url):
    m = _URUN_LINKI.search(url or "")
    return m.group(1).upper() if m else None


def _mutlak(url):
    url = (url or "").replace("&amp;", "&").strip()
    return urljoin(SITE, url) if url else ""


# ---------------------------------------------------------------- arama
def ara(istemci, kelime, sayfa=1, siralama="coksatan"):
    url = f"{SITE}/ara?q={quote_plus(kelime)}" + (f"&siralama={siralama}" if siralama else "") + \
        (f"&sayfa={sayfa}" if sayfa > 1 else "")
    r = istemci.get(url, basliklar=BASLIK, zaman_asimi=30)
    return arama_cozumle(r.text)


def arama_cozumle(html):
    """-> (ürünler, yöntem). Yöntem teşhis için hangi okuma yolunun işe yaradığını söyler."""
    urunler = _ld_json_listesi(html)
    if urunler:
        return urunler, "ld+json"
    urunler = _gomulu_json(html)
    if urunler:
        return urunler, "gömülü json"
    urunler = _kartlar(html)
    return urunler, ("kart" if urunler else "bulunamadı")


def _urun(ad, url, fiyat, liste=None, puan=None, yorum=None, resim=None, marka=""):
    kod = urun_kodu(url)
    if not (ad and url and fiyat and kod):
        return None
    return {"kaynak": "hepsiburada", "anahtar": f"hb:{kod}", "no": kod, "ad": temizle(ad), "marka": temizle(marka),
            "url": _mutlak(url).split("?")[0], "resim": resim, "fiyat": round(fiyat, 2),
            "liste_fiyat": round(max(x for x in (liste, fiyat) if x), 2),
            "puan": puan, "yorum": int(yorum) if yorum else None, "kargo_bedava": None,
            "dusuk_gun": None, "dusuk_fiyat": None, "dusuk_yuzde": None}


def _ld_json_listesi(html):
    sonuc = []
    for n in ld_json_nesneleri(html):
        if str(n.get("@type", "")).lower() != "itemlist":
            continue
        for el in n.get("itemListElement") or []:
            it = el.get("item") if isinstance(el, dict) and isinstance(el.get("item"), dict) else el
            if not isinstance(it, dict):
                continue
            img = it.get("image")
            u = _urun(it.get("name"), it.get("url") or (el.get("url") if isinstance(el, dict) else None),
                      sayi(ilk_deger(it.get("offers"), "price", "lowPrice")),
                      puan=sayi(yol(it, "aggregateRating", "ratingValue")),
                      yorum=sayi(yol(it, "aggregateRating", "reviewCount") or yol(it, "aggregateRating", "ratingCount")),
                      resim=img[0] if isinstance(img, list) and img else img,
                      marka=yol(it, "brand", "name") or "")
            if u:
                sonuc.append(u)
    return sonuc


def _json_adaylari(html):
    for govde in script_icerikleri(html):
        govde = govde.strip()
        if not govde or len(govde) < 200:
            continue
        bas = govde.find("{")
        if bas < 0 or bas > 400:
            continue
        try:
            yield json.JSONDecoder().raw_decode(govde, bas)[0]
        except ValueError:
            continue


def _gomulu_json(html):
    sonuc, gorulen = [], set()
    for veri in _json_adaylari(html):
        for _, liste in derin_bul(veri, ("products", "productList", "items", "listings")):
            if not isinstance(liste, list):
                continue
            for p in liste:
                if not isinstance(p, dict):
                    continue
                ad = p.get("name") or p.get("productName") or yol(p, "variantList", 0, "name")
                url = p.get("url") or p.get("productUrl") or yol(p, "variantList", 0, "url")
                fiyatlar = [sayi(v) for _, v in derin_bul(p, ("finalPrice", "price", "value", "currentPrice"))
                            if isinstance(v, (int, float, str))]
                fiyatlar = [f for f in fiyatlar if f and f > 0]
                u = _urun(ad, url, min(fiyatlar) if fiyatlar else None,
                          puan=sayi(ilk_deger(p, "ratingStar", "averageRating", "rating")),
                          yorum=sayi(ilk_deger(p, "reviewCount", "totalReviewCount", "commentCount")),
                          resim=ilk_deger(p, "imageUrl", "image"), marka=ilk_deger(p, "brand", "brandName") or "")
                if u and u["anahtar"] not in gorulen:
                    gorulen.add(u["anahtar"])
                    sonuc.append(u)
    return sonuc


def _kartlar(html):
    """Her ürün kartını (<article ...productCard...>) ayrı ayrı okur."""
    sonuc, gorulen = [], set()
    for blok in re.findall(r'<article[^>]*class="[^"]*productCard[^"]*"[^>]*>(.*?)</article>', html or "", re.S):
        a = re.search(r'<a[^>]*title="([^"]+)"[^>]*href="([^"]+)"', blok) or \
            re.search(r'<a[^>]*href="([^"]+)"[^>]*title="([^"]+)"', blok)
        if not a:
            continue
        ad, href = (a.group(1), a.group(2)) if "title=" in a.group(0).split("href=")[0] else (a.group(2), a.group(1))
        fiyatlar = [sayi(x) for x in re.findall(r"(\d{1,3}(?:\.\d{3})*,\d{2})\s*(?:<[^>]+>\s*)*TL", blok)]
        fiyatlar = [f for f in fiyatlar if f]
        img = re.search(r'<img[^>]*src="(https://productimages\.hepsiburada\.net/[^"]+)"', blok)
        u = _urun(_html_coz(ad), href, min(fiyatlar) if fiyatlar else None,
                  liste=max(fiyatlar) if fiyatlar else None, resim=img.group(1) if img else None)
        if u and u["anahtar"] not in gorulen:
            gorulen.add(u["anahtar"])
            sonuc.append(u)
    return sonuc


def _html_coz(metin):
    import html as _h
    return _h.unescape(metin or "")


def _resim_bul(veri, html):
    adaylar = [x for _, x in derin_bul(veri, ("link", "url", "imageUrl", "image", "src", "notFormattedUrl",
                                              "thumbnailNotFormatted", "thumbnail"))
               if isinstance(x, str) and "productimages.hepsiburada.net" in x]
    if not adaylar:
        adaylar = re.findall(r'https://productimages\.hepsiburada\.net/[^"\'\s]+?\.(?:jpg|jpeg|png|webp)', html or "")
    if not adaylar:
        return None
    secilen = next((x for x in adaylar if "{size}" in x), adaylar[0])
    if "{size}" in secilen:
        return secilen.replace("{size}", "1500")
    return re.sub(r"/s/(\d+)/\d+(?:-\d+)?/", r"/s/\1/1500/", secilen)


# ---------------------------------------------------------------- ürün sayfası
def urun_sayfasi(istemci, url):
    r = istemci.get(url, basliklar=BASLIK, zaman_asimi=35)
    d = sayfa_cozumle(r.text)
    if d:
        d["url"] = str(r.url).split("#")[0]
    return d


def _redux(html):
    for govde in script_icerikleri(html, kimlik="reduxStore"):
        try:
            return json.loads(govde.strip())
        except ValueError:
            continue
    return None


def _ozellik(varyant, ad):
    for p in varyant.get("properties") or []:
        if isinstance(p, dict) and sade(p.get("name") or p.get("displayName")) == ad:
            return temizle(yol(p, "valueObject", "actualValue") or p.get("value"))
    return None


def _bedenler(urun):
    """Ürünün aynı renkteki beden/numara seçenekleri: [{'deger', 'stok', 'fiyat', 'url'}]."""
    varyantlar = [v for v in urun.get("variants") or [] if isinstance(v, dict)]
    mevcut = next((v for v in varyantlar if v.get("sku") == urun.get("sku")), None) or \
        next((v for v in varyantlar if v.get("isDefault")), {})
    renk = _ozellik(mevcut, "renk")
    bulunan = {}
    for v in varyantlar:
        beden = _ozellik(v, "beden") or _ozellik(v, "numara") or _ozellik(v, "ayakkabi numarasi")
        if not beden:
            continue
        vrenk = _ozellik(v, "renk")
        if renk and vrenk and sade(vrenk) != sade(renk):
            continue
        stok = bool(v.get("isInStock"))
        onceki = bulunan.get(beden)
        if onceki is None or (stok and not onceki["stok"]):
            bulunan[beden] = {"deger": beden, "stok": stok, "fiyat": sayi(v.get("price")), "url": v.get("url")}
    return list(bulunan.values())


def _stok(urun):
    st = urun.get("isInStock")
    if st is None:
        st = yol(urun, "stockInformation", "isInStock")
    return True if st is None else bool(st)


def sayfa_cozumle(html):
    redux = _redux(html)
    urun = yol(redux, "productState", "product") if isinstance(redux, dict) else None
    d = {"ad": "", "marka": "", "fiyat": None, "liste_fiyat": None, "puan": None, "yorum": None, "satici": "",
         "satici_puani": None, "kargo_bedava": None, "stokta": True, "cinsiyet": "", "kategori": "",
         "bedenler": [], "resim": None, "kupon_fiyat": None, "beden_adi": "", "beden_tipi": ""}
    if isinstance(urun, dict):
        fiyatlar = [sayi(p.get("value")) for p in urun.get("prices") or [] if isinstance(p, dict)]
        fiyatlar = [f for f in fiyatlar if f and f > 0]
        eski = [sayi(p.get("value")) for p in urun.get("originalPrices") or urun.get("oldPrices") or []
                if isinstance(p, dict)]
        d.update({
            "ad": temizle(urun.get("name")),
            "marka": temizle(urun.get("brand") if isinstance(urun.get("brand"), str) else yol(urun, "brand", "name")),
            "fiyat": min(fiyatlar) if fiyatlar else None,
            "satici": temizle(urun.get("merchantName")),
            "satici_puani": sayi(yol(urun, "merchant", "lifetimeRating") or yol(urun, "merchant", "rating")),
            "kargo_bedava": bool(yol(urun, "shipmentInformation", "freeShipping")),
            "stokta": _stok(urun),
            "kategori": temizle(ilk_deger(urun, "categoryPath", "categoryName", "mainCategoryName") or ""),
            "bedenler": _bedenler(urun),
            "moda": urun.get("isFashionProduct") if isinstance(urun.get("isFashionProduct"), bool) else None,
        })
        eski = [e for e in eski if e]
        if d["fiyat"]:
            d["liste_fiyat"] = max(eski + fiyatlar + [d["fiyat"]])
        d["resim"] = _resim_bul(urun, html)
        d["puan"] = sayi(ilk_deger(urun, "ratingStar", "averageRating", "rating"))
        d["yorum"] = sayi(ilk_deger(urun, "reviewCount", "totalReviewCount", "ratingCount", "commentCount"))
    for n in ld_json_nesneleri(html):
        if str(n.get("@type", "")).lower() not in ("product", "productgroup"):
            continue
        d["ad"] = d["ad"] or temizle(n.get("name"))
        d["marka"] = d["marka"] or temizle(yol(n, "brand", "name") or "")
        d["fiyat"] = d["fiyat"] or sayi(ilk_deger(n.get("offers"), "price", "lowPrice"))
        r = n.get("aggregateRating") if isinstance(n.get("aggregateRating"), dict) else {}
        if r.get("ratingValue") is not None:
            d["puan"] = sayi(r.get("ratingValue"))
            d["yorum"] = sayi(r.get("reviewCount") or r.get("ratingCount")) or d["yorum"]
        img = n.get("image")
        d["resim"] = d["resim"] or (img[0] if isinstance(img, list) and img else img)
    if d["puan"] is not None and not 0 <= d["puan"] <= 5:
        d["puan"] = None
    d["yorum"] = int(d["yorum"]) if d["yorum"] else None
    d["liste_fiyat"] = d["liste_fiyat"] or d["fiyat"]
    return d if d["fiyat"] else None
