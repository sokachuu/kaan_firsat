"""Teşhis modu: sitelere GitHub'dan erişilip erişilemediğini ve sayfa yapılarını kontrol eder.

Sonuçlar veri/teshis.json dosyasına yazılır (yedek dalına da gider) ve çalışma kaydına basılır.
"""
import json
import re
import time
import traceback

from . import kaynak_akakce as AK
from . import kaynak_hepsiburada as HB
from . import kaynak_trendyol as TY
from .ag import AgHatasi, Engel
from .ortak import log, simdi

ORNEK_ARAMA = "bluetooth kulaklık"
# Trendyol filtre parametresi adayları: (ad, parametreler)
TY_FILTRE_ADAYLARI = [
    ("dusuk_fiyat", {"lowestPriceDuration": "30"}),
    ("dusuk_fiyat", {"lowestpriceduration": "30"}),
    ("dusuk_fiyat", {"lpd": "30"}),
    ("dusuk_fiyat", {"fh": "30"}),
    ("erkek", {"wg": "2"}),
    ("puan", {"productRating": "4"}),
    ("puan", {"pr": "4"}),
    ("iyi_satici", {"highlyScoredMerchant": "true"}),
    ("iyi_satici", {"ms": "true"}),
]


def _parca(metin, isaret, once=200, sonra=1800):
    i = (metin or "").find(isaret)
    if i < 0:
        return None
    return metin[max(0, i - once): i + sonra]


def _liste_yollari(veri, sinir=8):
    """JSON içinde ürün listesine benzeyen dizilerin yollarını bulur (teşhis için)."""
    bulunan, yigin = [], [((), veri)]
    while yigin and len(bulunan) < sinir:
        yol_, x = yigin.pop()
        if isinstance(x, dict):
            for k, v in x.items():
                if isinstance(v, (dict, list)):
                    yigin.append((yol_ + (str(k),), v))
        elif isinstance(x, list):
            sozluk = [e for e in x if isinstance(e, dict)]
            if len(sozluk) >= 4 and any(k in sozluk[0] for k in ("name", "productName", "title", "sku")):
                bulunan.append({"yol": "/".join(yol_), "adet": len(x), "anahtarlar": sorted(sozluk[0].keys())[:60],
                                "ornek": json.dumps(sozluk[0], ensure_ascii=False)[:1500]})
            else:
                for i, e in enumerate(x[:30]):
                    if isinstance(e, (dict, list)):
                        yigin.append((yol_ + (str(i),), e))
    return bulunan


def _dene(sonuc, ad, fonk):
    t = time.time()
    try:
        sonuc[ad] = fonk()
        sonuc[ad]["ok"] = True
    except Engel as e:
        sonuc[ad] = {"ok": False, "engel": True, "hata": str(e)}
    except AgHatasi as e:
        sonuc[ad] = {"ok": False, "hata": str(e)}
    except Exception as e:
        sonuc[ad] = {"ok": False, "hata": f"{type(e).__name__}: {e}", "iz": traceback.format_exc()[-1500:]}
    sonuc[ad]["sure"] = round(time.time() - t, 1)
    log(f"teşhis {ad}: {'tamam' if sonuc[ad].get('ok') else 'HATA ' + str(sonuc[ad].get('hata'))}")


def calistir(istemci, ayar):
    s = {"zaman": simdi().isoformat(timespec="seconds")}
    ty_urunler = []
    ak_urunler = []
    hb_urunler = []

    # ---- Trendyol arama
    def ty_arama():
        r = istemci.get(TY.ARAMA, basliklar=TY.API_BASLIK, cerezler=TY.CEREZ,
                        parametreler=TY.arama_parametreleri(ORNEK_ARAMA, en_yuksek=ayar["en_yuksek_fiyat"]))
        veri = r.json()
        urunler, toplam = TY.arama_cozumle(veri)
        ty_urunler.extend(urunler)
        ham = (veri.get("data") or veri).get("products") or [{}]
        return {"durum": r.status_code, "toplam": toplam, "urun": len(urunler),
                "dusuk_etiketli": sum(1 for u in urunler if u.get("dusuk_fiyat")),
                "puanli": sum(1 for u in urunler if u.get("puan")),
                "ornek": urunler[0] if urunler else None, "ham_anahtarlar": sorted(ham[0].keys())[:80]}
    _dene(s, "trendyol_arama", ty_arama)

    # ---- Trendyol filtre parametreleri
    def ty_filtre():
        taban = s.get("trendyol_arama", {}).get("toplam")
        f = TY.filtreleri_al(istemci, ORNEK_ARAMA, ayar["en_yuksek_fiyat"])
        faset = {}
        for agg in f.get("aggregation") or []:
            if agg.get("filterField") in ("lowestPriceDuration", "productRating", "highlyScoredMerchant", "gender",
                                          "webGender", "genders"):
                faset[agg.get("filterField")] = [(v.get("id"), v.get("text"), v.get("count"))
                                                 for v in agg.get("values") or []]
        sonuc = {"taban_toplam": taban, "fasetler": faset, "cinsiyet_alani": f.get("searchGender"), "denemeler": []}
        for ad, p in TY_FILTRE_ADAYLARI:
            try:
                _, toplam = TY.ara(istemci, ORNEK_ARAMA, en_yuksek=ayar["en_yuksek_fiyat"], ek=p)
            except Exception as e:
                toplam = f"hata: {e}"
            sonuc["denemeler"].append({"ad": ad, "param": p, "toplam": toplam})
        return sonuc
    _dene(s, "trendyol_filtre", ty_filtre)

    # ---- Trendyol ürün sayfası
    def ty_sayfa():
        if not ty_urunler:
            return {"atlandi": "arama sonucu yok"}
        u = ty_urunler[0]
        r = istemci.get(TY.urun_linki(u["url"]), basliklar=TY.SAYFA_BASLIK, cerezler=TY.CEREZ, zaman_asimi=35)
        d = TY.sayfa_cozumle(r.text)
        return {"durum": r.status_code, "son_url": str(r.url), "uzunluk": len(r.text),
                "envoy_var": "__envoy__SHARED_PROPS" in r.text, "cozuldu": bool(d),
                "detay": {k: v for k, v in (d or {}).items() if k != "bedenler"},
                "beden_sayisi": len((d or {}).get("bedenler") or [])}
    _dene(s, "trendyol_sayfa", ty_sayfa)

    # ---- Akakçe 6 ay listesi
    def ak_liste():
        r = istemci.get(AK.liste_adresi(), basliklar=AK.BASLIK, zaman_asimi=30)
        l = AK.liste_cozumle(r.text)
        ak_urunler.extend(l["urunler"])
        return {"durum": r.status_code, "uzunluk": len(r.text), "urun": len(l["urunler"]), "toplam": l["toplam"],
                "kategoriler": l["kategoriler"], "cinsiyetler": l["cinsiyetler"],
                "ornek": l["urunler"][:2], "li_parca": None if l["urunler"] else _parca(r.text, "data-pr")}
    _dene(s, "akakce_liste", ak_liste)

    def ak_kategori():
        kats = s.get("akakce_liste", {}).get("kategoriler") or []
        cins = s.get("akakce_liste", {}).get("cinsiyetler") or []
        if not kats:
            return {"atlandi": "kategori yok"}
        sonuc = {}
        kod, ad = kats[0]
        l1 = AK.liste_sayfasi(istemci, kategori=kod)
        sonuc["kategori"] = {"ad": ad, "urun": len(l1["urunler"]), "toplam": l1["toplam"], "alt": l1["kategoriler"][:30]}
        erkek = next((c for c in cins if "erkek" in c[1].lower()), None)
        if erkek:
            l2 = AK.liste_sayfasi(istemci, kategori=kod, cinsiyet=erkek[0])
            sonuc["kategori_erkek"] = {"urun": len(l2["urunler"]), "toplam": l2["toplam"]}
        return sonuc
    _dene(s, "akakce_kategori", ak_kategori)

    def ak_sayfa():
        if not ak_urunler:
            return {"atlandi": "liste boş"}
        u = ak_urunler[0]
        r = istemci.get(u["url"], basliklar=AK.BASLIK, zaman_asimi=30)
        d = AK.urun_cozumle(r.text)
        sonuc = {"durum": r.status_code, "url": u["url"], "teklif": len(d["teklifler"]), "gecmis": len(d["gecmis"]),
                 "teklifler": d["teklifler"][:6], "gecmis_ornek": d["gecmis"][:3] + d["gecmis"][-3:],
                 "ld_teklifler": AK.ld_teklifleri(r.text)[:6],
                 "pl_parca": _parca(r.text, 'id="PL"', 100, 2500),
                 "gecmis_parca": _parca(r.text, "graph_table", 300, 1500)}
        hedef = next((t for t in d["teklifler"] if t["magaza"].lower() in ("trendyol", "hepsiburada") and t["link"]), None)
        hedef = hedef or next((t for t in d["teklifler"] if t["link"]), None)
        if hedef:
            try:
                sonuc["cozulen_link"] = {"magaza": hedef["magaza"], "link": hedef["link"],
                                         "son": AK.magaza_linki(istemci, hedef["link"])}
            except Exception as e:
                sonuc["cozulen_link"] = {"hata": str(e), "link": hedef["link"]}
        return sonuc
    _dene(s, "akakce_sayfa", ak_sayfa)

    def ak_otomatik():
        return {"sonuc": AK.otomatik_tamamla(istemci, "qcy t13 anc")[:5]}
    _dene(s, "akakce_otomatik", ak_otomatik)

    # ---- Hepsiburada
    def hb_arama():
        url = f"{HB.SITE}/ara?q={ORNEK_ARAMA.replace(' ', '+')}&siralama=coksatan"
        r = istemci.get(url, basliklar=HB.BASLIK, zaman_asimi=30)
        urunler, yontem = HB.arama_cozumle(r.text)
        hb_urunler.extend(urunler)
        isaretler = {k: (k in r.text) for k in ("reduxStore", "application/ld+json", "productCard", "__NEXT_DATA__",
                                                "VOLTRAN", "voltran", "product-card", "ItemList", "hermes")}
        scriptler = [len(x) for x in re.findall(r"<script[^>]*>(.*?)</script>", r.text, re.S)]
        redux = HB._redux(r.text)
        return {"durum": r.status_code, "uzunluk": len(r.text), "yontem": yontem, "urun": len(urunler),
                "redux_ust": sorted(redux.keys())[:40] if isinstance(redux, dict) else None,
                "redux_listeler": _liste_yollari(redux) if redux else None,
                "ornek": urunler[:2], "isaretler": isaretler, "buyuk_scriptler": sorted(scriptler)[-6:],
                "urun_parca": _parca(r.text, '"products"', 100, 1500) or _parca(r.text, "-p-HB", 600, 900)}
    _dene(s, "hepsiburada_arama", hb_arama)

    def hb_sayfa():
        url = None
        if hb_urunler:
            url = hb_urunler[0]["url"]
        else:
            for t in (s.get("akakce_sayfa") or {}).get("teklifler") or []:
                if "hepsiburada" in t.get("magaza", "").lower():
                    url = AK.magaza_linki(istemci, t["link"])
                    break
        if not url:
            return {"atlandi": "denenecek Hepsiburada ürünü bulunamadı"}
        r = istemci.get(url, basliklar=HB.BASLIK, zaman_asimi=35)
        d = HB.sayfa_cozumle(r.text)
        urun = (HB._redux(r.text) or {}).get("productState", {}).get("product", {})
        return {"durum": r.status_code, "url": str(r.url), "uzunluk": len(r.text), "redux": "reduxStore" in r.text,
                "urun_anahtarlari": sorted(urun.keys())[:120] if isinstance(urun, dict) else None,
                "varyant_ornek": json.dumps({k: urun.get(k) for k in ("variantList", "variants", "allVariants",
                                                                       "properties", "variantListing") if urun.get(k)},
                                            ensure_ascii=False)[:2000] if isinstance(urun, dict) else None,
                "cozuldu": bool(d), "detay": {k: v for k, v in (d or {}).items() if k != "bedenler"},
                "bedenler": (d or {}).get("bedenler"),
                "redux_parca": _parca(r.text, 'id="reduxStore"', 50, 1200)}
    _dene(s, "hepsiburada_sayfa", hb_sayfa)

    def hb_giyim():
        urunler, yontem = HB.ara(istemci, "erkek sweatshirt")
        if not urunler:
            return {"atlandi": f"arama sonucu yok ({yontem})"}
        r = istemci.get(urunler[0]["url"], basliklar=HB.BASLIK, zaman_asimi=35)
        urun = (HB._redux(r.text) or {}).get("productState", {}).get("product", {})
        d = HB.sayfa_cozumle(r.text)
        return {"url": urunler[0]["url"], "arama_urun": len(urunler), "bedenler": (d or {}).get("bedenler"),
                "varyant_alanlari": {k: json.dumps(v, ensure_ascii=False)[:1500] for k, v in urun.items()
                                     if isinstance(v, (list, dict)) and ("variant" in k.lower() or "propert" in k.lower()
                                                                         or "size" in k.lower() or "beden" in k.lower())}
                if isinstance(urun, dict) else None}
    _dene(s, "hepsiburada_giyim", hb_giyim)

    return s


def ty_dusuk_fiyat_parametresi(teshis):
    """Teşhis sonucundan Trendyol'un "son 30 günün en düşüğü" filtresinin parametresini seçer."""
    f = teshis.get("trendyol_filtre") or {}
    taban = f.get("taban_toplam")
    beklenen = None
    for v in (f.get("fasetler") or {}).get("lowestPriceDuration") or []:
        if str(v[0]) == "30":
            beklenen = v[2]
    for d in f.get("denemeler") or []:
        t = d.get("toplam")
        if d.get("ad") != "dusuk_fiyat" or not isinstance(t, int) or not isinstance(taban, int):
            continue
        if beklenen and abs(t - beklenen) <= max(3, beklenen * 0.1):
            return d["param"]
        if 0 < t < taban * 0.8 and not beklenen:
            return d["param"]
    return None


def kaydet(teshis, klasor):
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / "teshis.json").write_text(json.dumps(teshis, ensure_ascii=False, indent=1, default=str)[:900_000],
                                        encoding="utf-8")
