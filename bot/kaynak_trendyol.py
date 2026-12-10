"""Trendyol: arama servisi (apigw.trendyol.com) ve ürün sayfası.

Yurt dışındaki bir sunucudan (GitHub) bağlanırken Türkiye mağazasını seçmek için dört basit
çerez gönderilir; yoksa site ülke seçme sayfasına yönlendirir.
"""
import re
from urllib.parse import parse_qs, urlparse

from .ortak import ilk_deger, json_isaretten_sonra, ld_json_nesneleri, sayi, temizle, yol, yuzde

SITE = "https://www.trendyol.com"
GATEWAY = "https://apigw.trendyol.com"
ARAMA = GATEWAY + "/discovery-sfint-search-service/api/search/products/"
FILTRELER = GATEWAY + "/discovery-sfint-search-service/api/search/aggregations"
CDN = "https://cdn.dsmcdn.com"
CEREZ = {"storefrontId": "1", "countryCode": "TR", "language": "tr", "platform": "web"}
API_BASLIK = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "tr-TR,tr;q=0.9,en;q=0.8",
    "origin": SITE,
    "referer": SITE + "/",
    "x-agentname": "web",
    "x-platform": "web",
}
SAYFA_BASLIK = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "accept-language": "tr-TR,tr;q=0.9,en;q=0.8",
    "upgrade-insecure-requests": "1",
}
SAYFA_BOYU = 36
_KUCULT = re.compile(r"/mnresize/[^/]*/[^/]*/")
_URUN_NO = re.compile(r"-p-(\d{3,12})(?:[/?#]|$)")


def resim(url):
    url = temizle(url)
    if not url:
        return None
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/"):
        url = CDN + url
    return _KUCULT.sub("/", url)


def urun_linki(yol_veya_no):
    s = str(yol_veya_no or "")
    if s.startswith("http"):
        return s
    if s.startswith("/"):
        return SITE + s
    return f"{SITE}/x/x-p-{s}"


def urun_no(url):
    m = _URUN_NO.search(urlparse(url or "").path)
    return m.group(1) if m else None


# ---------------------------------------------------------------- arama
def arama_parametreleri(kelime, sayfa=1, siralama="BEST_SELLER", en_yuksek=None, ek=None):
    p = {"channelId": 1, "pi": sayfa, "pageSize": SAYFA_BOYU, "q": kelime}
    if siralama:
        p["sst"] = siralama
    if en_yuksek:
        p["prc"] = f"0-{int(en_yuksek)}"
    if ek:
        p.update(ek)
    return p


def ara(istemci, kelime, sayfa=1, siralama="BEST_SELLER", en_yuksek=None, ek=None):
    """-> (ürünler, toplam). Ağ hatasında ag.Engel / ag.AgHatasi fırlatır."""
    r = istemci.get(ARAMA, basliklar=API_BASLIK, cerezler=CEREZ,
                    parametreler=arama_parametreleri(kelime, sayfa, siralama, en_yuksek, ek))
    veri = r.json()
    return arama_cozumle(veri)


def arama_cozumle(veri):
    data = veri.get("data") if isinstance(veri, dict) and isinstance(veri.get("data"), dict) else veri
    data = data if isinstance(data, dict) else {}
    urunler = [u for u in (kart_cozumle(p) for p in data.get("products") or []) if u]
    toplam = data.get("total")
    return urunler, (int(toplam) if isinstance(toplam, (int, float)) else None)


def kart_cozumle(p):
    """Arama sonucundaki bir ürün kartını sade bir sözlüğe çevirir."""
    if not isinstance(p, dict):
        return None
    no = p.get("contentId") or p.get("id")
    if not no:
        return None
    fiyat_ = p.get("price") if isinstance(p.get("price"), dict) else {}
    tek = p.get("singlePrice") if isinstance(p.get("singlePrice"), dict) else {}
    oneri = p.get("recommendedRetailPrice") if isinstance(p.get("recommendedRetailPrice"), dict) else {}
    satis = sayi(fiyat_.get("current"))
    sepette = sayi(fiyat_.get("discountedPrice"))
    efektif = sepette if sepette and sepette > 0 else satis
    if not efektif:
        efektif = sayi(tek.get("salePriceNumeric")) if tek.get("componentType") != "TY_PLUS_PROMOTION" else None
    if not efektif:
        return None
    # "Son N günün en düşük fiyatı" bilgisi: üstü çizili fiyat = son N günün en düşüğü
    dusuk_gun = None
    etiketler = tek.get("priceLabels") if isinstance(tek.get("priceLabels"), dict) else {}
    for e in etiketler.values():
        if isinstance(e, dict) and e.get("name") == "lowestPriceDuration":
            dusuk_gun = int(sayi(e.get("value")) or 0) or None
    dusuk_fiyat = sayi(oneri.get("lowestRecentPriceNumerized")) or sayi(oneri.get("lowestRecentPrice"))
    dusuk_yuzde = yuzde(oneri.get("lowestRecentPercentage"))
    if dusuk_fiyat and dusuk_fiyat > efektif and not dusuk_yuzde:
        dusuk_yuzde = round((dusuk_fiyat - efektif) * 100 / dusuk_fiyat)
    if not dusuk_fiyat or dusuk_fiyat <= efektif:
        dusuk_fiyat, dusuk_yuzde = None, None
    plus = sayi(tek.get("salePriceNumeric")) if tek.get("componentType") == "TY_PLUS_PROMOTION" else None
    kupon = None
    for r in p.get("simplifiedBadges") or []:
        if isinstance(r, dict) and r.get("type") in ("COUPON_DISCOUNT", "COLLECTABLE_COUPON"):
            kupon = temizle(r.get("title"))
    puan = yol(p, "ratingScore", "averageRating")
    reklam = p.get("advert") if isinstance(p.get("advert"), dict) else {}
    marka = p.get("brand") if isinstance(p.get("brand"), str) else yol(p, "webBrands", 0, "name")
    return {
        "kaynak": "trendyol",
        "anahtar": f"ty:{no}",
        "no": str(no),
        "ad": temizle(p.get("name")),
        "marka": temizle(marka),
        "url": urun_linki(p.get("url") or no),
        "resim": resim(p.get("image") or (p.get("images") or [None])[0]),
        "fiyat": round(efektif, 2),
        "liste_fiyat": round(max(x for x in (satis, efektif) if x), 2),
        "dusuk_gun": dusuk_gun if dusuk_fiyat else None,
        "dusuk_fiyat": dusuk_fiyat,
        "dusuk_yuzde": dusuk_yuzde,
        "plus_fiyat": plus if plus and plus < efektif else None,
        "kupon": kupon,
        "puan": float(puan) if isinstance(puan, (int, float)) else None,
        "yorum": int(yol(p, "ratingScore", "totalCount") or 0) or None,
        "kargo_bedava": bool(p.get("freeCargo")),
        "kategori": temizle(yol(p, "category", "name")),
        "tukendi": bool(yol(p, "tagStockBar", "isSoldOut")),
        "reklam": bool(reklam.get("advertId")) or p.get("advertType") not in (None, "", "DEFAULT"),
        "firsat_rozeti": p.get("dealBadge"),
        "tek_beden": bool(p.get("isOneSize")),
    }


def filtreleri_al(istemci, kelime, en_yuksek=None):
    r = istemci.get(FILTRELER, basliklar=API_BASLIK, cerezler=CEREZ,
                    parametreler={"channelId": 1, "pathModel": "sr", "q": kelime,
                                  **({"prc": f"0-{int(en_yuksek)}"} if en_yuksek else {})})
    return r.json()


# ---------------------------------------------------------------- ürün sayfası
def urun_sayfasi(istemci, url):
    r = istemci.get(urun_linki(url), basliklar=SAYFA_BASLIK, cerezler=CEREZ, zaman_asimi=35)
    if "select-country" in (str(r.url) or ""):
        from .ag import Engel
        raise Engel("trendyol: ülke seçme sayfasına yönlendirildi")
    d = sayfa_cozumle(r.text)
    if d:
        d["url"] = str(r.url) if "trendyol.com" in str(r.url) else urun_linki(url)
        mid = parse_qs(urlparse(url).query).get("merchantId")
        if mid and "merchantId" not in d["url"]:
            d["url"] += ("&" if "?" in d["url"] else "?") + f"merchantId={mid[0]}"
    return d


def sayfa_cozumle(html):
    """Ürün sayfasından fiyat, puan, satıcı, beden ve kargo bilgilerini çıkarır."""
    props = json_isaretten_sonra(html, 'window["__envoy__SHARED_PROPS"]=')
    p = yol(props, "product") if isinstance(props, dict) else None
    if not isinstance(p, dict) or not p.get("id"):
        ml = json_isaretten_sonra(html, '"merchantListing":')
        p = {"merchantListing": ml} if isinstance(ml, dict) else None
    if not isinstance(p, dict):
        return _ld_json_yedek(html)
    ml = p.get("merchantListing") if isinstance(p.get("merchantListing"), dict) else {}
    kazanan = ml.get("winnerVariant") if isinstance(ml.get("winnerVariant"), dict) else {}
    if not kazanan and isinstance(ml.get("variants"), list) and ml["variants"]:
        kazanan = ml["variants"][0] if isinstance(ml["variants"][0], dict) else {}
    fy = kazanan.get("price") if isinstance(kazanan.get("price"), dict) else {}
    satis = sayi(fy.get("sellingPrice"))
    sepette = sayi(fy.get("discountedPrice"))
    efektif = sepette or satis
    kupon_fiyat = sayi(fy.get("couponApplicablePrice"))
    satici = ml.get("merchant") if isinstance(ml.get("merchant"), dict) else {}
    nitelik = (kazanan.get("variantAttributes") or [{}])
    nitelik = nitelik[0] if nitelik and isinstance(nitelik[0], dict) else {}
    bedenler = []
    for v in p.get("variants") or []:
        if isinstance(v, dict) and v.get("value"):
            bedenler.append({"deger": temizle(v.get("value")), "stok": bool(v.get("inStock")),
                             "fiyat": sayi(v.get("price"))})
    puan = yol(p, "ratingScore", "averageRating")
    d = {
        "ad": temizle(p.get("name")),
        "marka": temizle(yol(p, "brand", "name") or yol(p, "webBrand", "name")),
        "fiyat": round(efektif, 2) if efektif else None,
        "liste_fiyat": round(max(x for x in (satis, efektif) if x), 2) if efektif else None,
        "kupon_fiyat": round(kupon_fiyat, 2) if kupon_fiyat and efektif and kupon_fiyat < efektif else None,
        "puan": round(float(puan), 2) if isinstance(puan, (int, float)) else None,
        "yorum": int(yol(p, "ratingScore", "totalCount") or 0) or None,
        "satici": temizle(satici.get("name")),
        "satici_puani": sayi(yol(satici, "sellerScore", "value")),
        "kargo_bedava": bool(kazanan.get("freeCargo")),
        "stokta": bool(kazanan.get("inStock", p.get("inStock", True))),
        "cinsiyet": temizle(yol(p, "webGender", "name") or yol(p, "gender", "name")),
        "kategori": temizle(yol(p, "category", "hierarchy") or yol(p, "category", "name")),
        "beden_adi": temizle(nitelik.get("attributeName")),
        "beden_tipi": temizle(nitelik.get("attributeType")),
        "bedenler": bedenler,
        "resim": resim((p.get("images") or [None])[0]),
    }
    if not d["fiyat"]:
        yedek = _ld_json_yedek(html)
        if yedek:
            for k, v in yedek.items():
                if not d.get(k):
                    d[k] = v
    return d if d.get("fiyat") else None


def _ld_json_yedek(html):
    for n in ld_json_nesneleri(html):
        if str(n.get("@type", "")).lower() not in ("product", "productgroup"):
            continue
        fiyat = sayi(ilk_deger(n.get("offers"), "price", "lowPrice"))
        if not fiyat:
            continue
        return {
            "ad": temizle(n.get("name")),
            "marka": temizle(yol(n, "brand", "name") or n.get("brand")),
            "fiyat": fiyat,
            "liste_fiyat": fiyat,
            "puan": sayi(yol(n, "aggregateRating", "ratingValue")),
            "yorum": int(sayi(yol(n, "aggregateRating", "ratingCount") or yol(n, "aggregateRating", "reviewCount"))
                         or 0) or None,
            "stokta": "outofstock" not in str(ilk_deger(n.get("offers"), "availability") or "").lower(),
            "bedenler": [],
            "resim": resim(n.get("image")[0] if isinstance(n.get("image"), list) else n.get("image")),
        }
    return None
