"""Bir ürünün "gerçekten alınmaya değer" olup olmadığına karar veren kurallar."""
import math
import re

from .ortak import binlik, bulunma, kelime_gecer, ondalik, sade, tl

HARF_BEDENLER = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL", "5XL"]
_AYAKKABI = ("ayakkabi", "sneaker", "bot", "botu", "terlik", "krampon", "cizme", "sandalet", "loafer",
             "kosu ayakkabisi", "spor ayakkabi")
_ALT = ("pantolon", "jean", "kot", "sort", "esofman alti", "jogger", "tayt", "chino", "kargo pantolon",
        "bermuda", "alt esofman")
_GIYIM_IPUCU = ("tisort", "t shirt", "sweatshirt", "hoodie", "kazak", "gomlek", "mont", "ceket", "yelek",
                "polo yaka", "esofman", "pantolon", "jean", "sort", "hirka", "kaban", "parka", "atlet",
                "pijama", "triko", "sweat")


# ---------------------------------------------------------------- beden
def beden_sade(deger):
    s = str(deger or "").upper().replace(" ", "").replace("⅓", "1/3").replace("⅔", "2/3").replace(",", ".")
    s = {"XXXL": "3XL", "XXXXL": "4XL", "2XL": "XXL", "XXXXXL": "5XL", "XLARGE": "XL", "X-LARGE": "XL",
         "LARGE": "L", "MEDIUM": "M", "SMALL": "S"}.get(s, s)
    if re.fullmatch(r"W\d{2}(/L?\d{2})?", s):
        s = s[1:]
    return s


def _ana_beden(s):
    """'36/32' -> '36' (bel ölçüsü)."""
    return s.split("/")[0] if re.fullmatch(r"\d{2}/L?\d{2}", s) else s


def beden_turu(ad, kategori, beden_adi, degerler):
    metin = sade(f"{ad} {kategori}")
    sayisal = [d for d in (beden_sade(x) for x in degerler) if re.fullmatch(r"\d{2}(\.\d|1/3|2/3)?", d)]
    if "numara" in sade(beden_adi) or any(re.search(r"(?<![a-z])" + k + r"(?![a-z])", metin) for k in _AYAKKABI):
        return "ayakkabi"
    if any(re.search(r"(?<![a-z])" + k, metin) for k in _ALT):
        return "alt"
    if sayisal and len(sayisal) == len(degerler) and all(35 <= float(re.sub(r"1/3|2/3", "", d)) <= 50 for d in sayisal):
        return "ayakkabi"
    return "ust"


def kabul_bedenleri(tur, ad, bedenler_ayari):
    if tur == "ayakkabi":
        return bedenler_ayari.get("ayakkabi", [])
    if tur == "alt":
        return bedenler_ayari.get("alt", [])
    kabul = list(bedenler_ayari.get("ust", []))
    m = sade(ad)
    if "oversize" in m or "over size" in m or "bol kesim" in m:
        kabul += bedenler_ayari.get("ust_oversize", [])
    if "slim fit" in m or "slimfit" in m or "dar kesim" in m:
        kabul += bedenler_ayari.get("ust_slim", [])
    return kabul


def _beden_gibi(degerler):
    """Seçenekler giyim/ayakkabı bedenine benziyor mu (S, XL, 43, 43 1/3, 36/32)?
    Kapasite (64 GB), ağırlık (10 kg), top numarası (5) gibi seçenekler beden sayılmaz."""
    for x in degerler:
        s = beden_sade(x)
        if s in HARF_BEDENLER:
            continue
        m = re.fullmatch(r"(\d{2})(\.\d|1/3|2/3)?(/L?\d{2})?", s)
        if m and 24 <= int(m.group(1)) <= 62:
            continue
        return False
    return bool(degerler)


def beden_kontrol(detay, ad, bedenler_ayari):
    """-> (durum, açıklama, eşleşen varyantlar).
    durum: None = beden yok/gerekmez, True = bedenin stokta, False = yok."""
    detay = detay or {}
    varyantlar = [v for v in detay.get("bedenler") or [] if v.get("deger")]
    tek = [v for v in varyantlar if sade(v["deger"]) in ("tek ebat", "standart", "std", "tek beden")]
    if not varyantlar or len(tek) == len(varyantlar):
        return None, "", []
    degerler = [v["deger"] for v in varyantlar]
    # Giyim/ayakkabı değilse seçenekler kapasite, ağırlık, ölçü gibi şeylerdir; beden aranmaz.
    if not giyim_mi(ad, detay.get("kategori", ""), detay.get("moda")) and not _beden_gibi(degerler):
        return None, "", []
    tur = beden_turu(ad, detay.get("kategori", ""), detay.get("beden_adi", ""), degerler)
    kabul = {_ana_beden(beden_sade(b)) for b in kabul_bedenleri(tur, ad, bedenler_ayari)}
    if not kabul:
        return None, "", []
    eslesen = [v for v in varyantlar if v.get("stok") and _ana_beden(beden_sade(v["deger"])) in kabul]
    if eslesen:
        return True, ", ".join(dict.fromkeys(v["deger"] for v in eslesen)), eslesen
    istenen = ", ".join(kabul_bedenleri(tur, ad, bedenler_ayari))
    stokta = ", ".join(dict.fromkeys(v["deger"] for v in varyantlar if v.get("stok")))[:60] or "hiçbiri"
    return False, f"bedenin ({istenen}) stokta yok (stoktakiler: {stokta})", []


_GIYIM_KATEGORI = ("giyim", "ayakkabi", "sweatshirt", "tisort", "pantolon", "mont", "ceket", "esofman", "sneaker",
                   "gomlek", "kazak", "hirka", "jean", "sort", "terlik", "bot", "elbise", "etek", "ic giyim")


def giyim_mi(ad, kategori="", moda=None):
    """Beden kontrolü gereken bir giyim/ayakkabı ürünü mü? Önce sitenin kendi kategorisine bakar."""
    if moda is not None:
        return bool(moda)
    k = sade(kategori)
    if k:
        return any(re.search(r"(?<![a-z])" + t + r"(?![a-z])", k) or (len(t) > 4 and t in k) for t in _GIYIM_KATEGORI)
    m = sade(ad)
    for t in _GIYIM_IPUCU + _AYAKKABI:
        desen = r"(?<![a-z])" + t + (r"(?![a-z])" if len(t) <= 4 else "")
        if re.search(desen, m):
            return True
    return False


# ---------------------------------------------------------------- ürün süzgeci
def cinsiyet_sorunu(ad, cinsiyet_alani=""):
    c = sade(cinsiyet_alani)
    if c in ("kiz cocuk", "erkek cocuk", "cocuk", "bebek", "kiz bebek", "erkek bebek") or \
            any(kelime_gecer(ad, k) for k in ("çocuk", "bebek", "kids", "junior")):
        return "çocuk ürünü"
    # başlıkta açıkça "erkek" ya da "unisex" yazıyorsa sitenin cinsiyet alanı "Kadın" olsa da kabul edilir
    erkek = kelime_gecer(ad, "erkek") or kelime_gecer(ad, "unisex") or kelime_gecer(ad, "men")
    if erkek:
        return None
    if c in ("kadin", "kiz"):
        return f"{cinsiyet_alani} ürünü"
    if any(kelime_gecer(ad, k) for k in ("kadın", "bayan", "kız", "women", "woman")):
        return "kadın ürünü"
    return None


def yasakli_kelime(ad, ayar):
    for k in ayar.get("yasakli_kelimeler") or []:
        if kelime_gecer(ad, k):
            return k
    return None


def on_suzgec(ad, ayar, cinsiyet_alani=""):
    """Sayfa açmadan önce elenecek ürünler (neden döner, geçerse None)."""
    k = yasakli_kelime(ad, ayar)
    if k:
        return f"yasaklı kelime: {k}"
    if ayar.get("kadin_cocuk_urunlerini_gizle", True):
        return cinsiyet_sorunu(ad, cinsiyet_alani)
    return None


# ---------------------------------------------------------------- fiyat kanıtı
def _kanit(etiket, kapsam, en_dusuk, ortanca=None, kesin=False):
    return {"etiket": etiket, "kapsam": int(kapsam or 0), "en_dusuk": en_dusuk, "ortanca": ortanca, "kesin": kesin}


def kanitlari_topla(aday, akakce=None, gecmis=None):
    """Fiyatın en düşük olduğuna dair elde ne varsa toplar (uzun dönemli olan önce)."""
    k = []
    if akakce:
        if akakce.get("liste_6_ay"):
            k.append(_kanit("Akakçe: piyasadaki son 6 ayın en ucuzu", 182, akakce.get("piyasa_fiyat"), kesin=True))
        go = akakce.get("gecmis_ozet")
        if go and go.get("kapsam", 0) >= 14:
            k.append(_kanit(f"Akakçe fiyat geçmişi ({_sure(go['kapsam'])})", go["kapsam"], go["en_dusuk"], go["ortanca"]))
    if gecmis and gecmis.get("kapsam", 0) >= 3:
        k.append(_kanit(f"botun {sure_eki(gecmis['kapsam'], 'luk')} kaydı", gecmis["kapsam"], gecmis["en_dusuk"],
                        gecmis["ortanca"]))
    if aday.get("dusuk_gun") and aday.get("dusuk_fiyat"):
        k.append(_kanit(f"{aday.get('magaza', 'Mağaza')}: son {aday['dusuk_gun']} günün en düşüğünün altında",
                        aday["dusuk_gun"], aday["dusuk_fiyat"], kesin=True))
    k.sort(key=lambda x: -x["kapsam"])
    return k


def _sure(gun):
    """45 -> '45 gün', 92 -> '3 ay'."""
    return f"{round(gun / 30.5)} ay" if gun >= 60 else f"{gun} gün"


def sure_eki(gun, ek):
    """Süreye Türkçe ek getirir: sure_eki(30, 'de') -> '30 günde', sure_eki(183, 'de') -> '6 ayda',
    sure_eki(30, 'un') -> '30 günün', sure_eki(183, 'un') -> '6 ayın', sure_eki(45, 'luk') -> '45 günlük'."""
    ay = gun >= 60
    sayi_ = round(gun / 30.5) if ay else gun
    ekler = {"de": ("ayda", "günde"), "un": ("ayın", "günün"), "luk": ("aylık", "günlük")}[ek]
    return f"{sayi_} {ekler[0] if ay else ekler[1]}"


# ---------------------------------------------------------------- karar
def degerlendir(aday, detay, ayar, akakce=None, gecmis=None):
    """-> sonuç sözlüğü; sonuc['gecti'] False ise sonuc['neden'] açıklar."""
    d = detay or {}
    ad = d.get("ad") or aday.get("ad", "")
    s = {"gecti": False, "neden": "", "notlar": []}

    neden = on_suzgec(ad, ayar, d.get("cinsiyet", ""))
    if neden:
        s["neden"] = neden
        return s
    if d and not d.get("stokta", True):
        s["neden"] = "stokta yok"
        return s

    beden_durum, beden_metni, eslesen = beden_kontrol(d, ad, ayar["bedenler"])
    if beden_durum is False:
        s["neden"] = beden_metni
        return s
    if beden_durum is None and giyim_mi(ad, d.get("kategori", ""), d.get("moda")) and not d.get("bedenler") \
            and not aday.get("tek_beden"):
        s["neden"] = "beden bilgisi okunamadı"
        return s
    s["beden"] = beden_metni if beden_durum else ""

    fiyat = d.get("fiyat") or aday.get("fiyat")
    fiyatli = sorted((v for v in eslesen if v.get("fiyat")), key=lambda v: v["fiyat"])
    if fiyatli:                      # bedeninin kendi fiyatı (Hepsiburada'da bedenler ayrı ürün olabilir)
        fiyat = fiyatli[0]["fiyat"]
        if fiyatli[0].get("url"):
            s["beden_url"] = fiyatli[0]["url"]
    if not fiyat:
        s["neden"] = "fiyat okunamadı"
        return s
    kargo_bedava = d.get("kargo_bedava") if d.get("kargo_bedava") is not None else aday.get("kargo_bedava")
    kargo = 0 if kargo_bedava else float(ayar["kargo_tahmini"])
    toplam = fiyat + kargo
    s.update({"fiyat": fiyat, "toplam": toplam, "kargo_bedava": bool(kargo_bedava),
              "kargo": kargo, "liste_fiyat": d.get("liste_fiyat") or aday.get("liste_fiyat")})
    if toplam > ayar["en_yuksek_fiyat"]:
        s["neden"] = f"fiyat sınırının üstünde ({tl(toplam)})"
        return s
    if fiyat < ayar.get("en_dusuk_fiyat", 0):
        s["neden"] = f"çok ucuz ürün ({tl(fiyat)})"
        return s

    puan = d.get("puan") if d.get("puan") is not None else aday.get("puan")
    yorum = d.get("yorum") if d.get("yorum") is not None else aday.get("yorum")
    if puan is None or puan < ayar["en_az_puan"]:
        s["neden"] = f"puan düşük ({ondalik(puan) if puan is not None else 'yok'})"
        return s
    if (yorum or 0) < ayar["en_az_yorum"]:
        s["neden"] = f"değerlendirme az ({yorum or 0})"
        return s
    s.update({"puan": puan, "yorum": yorum})

    satici_puani = d.get("satici_puani")
    if satici_puani is not None and satici_puani < ayar["en_az_satici_puani"]:
        s["neden"] = f"satıcı puanı düşük ({ondalik(satici_puani)})"
        return s
    s["satici"] = d.get("satici") or ""
    s["satici_puani"] = satici_puani
    if satici_puani is None and d.get("satici") and sade(d.get("satici")) not in ("hepsiburada", "trendyol"):
        s["notlar"].append("satıcı puanı okunamadı")

    # ---- en düşük fiyat kuralı
    pencere = int(ayar["gecmis_ay"] * 30.5)
    tolerans = 1 + ayar["tolerans"] / 100
    kanitlar = kanitlari_topla(aday, akakce, gecmis)
    for k in kanitlar:                      # herhangi bir kanıt daha düşük fiyat gösteriyorsa ele
        if k["en_dusuk"] and fiyat > k["en_dusuk"] * tolerans:
            s["neden"] = f"son {sure_eki(k['kapsam'], 'de')} daha ucuzu olmuş ({tl(k['en_dusuk'])})"
            return s
    tam = sorted((k for k in kanitlar if k["kapsam"] >= pencere * 0.95), key=lambda k: (not k["kesin"], -k["kapsam"]))
    if tam:
        s["kanit"] = tam[0]
        s["kanit_tam"] = True
    elif kanitlar and ayar["erken_donem"] and kanitlar[0]["kapsam"] >= 28:
        s["kanit"] = kanitlar[0]
        s["kanit_tam"] = False
    else:
        en_uzun = kanitlar[0]["kapsam"] if kanitlar else 0
        s["neden"] = f"yeterli fiyat geçmişi yok ({en_uzun} gün)"
        return s

    # ---- indirim kuralı: "normal fiyat" uzun geçmişin ortancasıdır
    normal = None
    for k in kanitlar:
        if k.get("ortanca") and k["kapsam"] >= 30:
            normal = k["ortanca"]
            break
    adaylar = []
    if normal and normal > fiyat:
        adaylar.append(round((normal - fiyat) * 100 / normal))
    if not normal:
        if akakce and akakce.get("liste_indirim"):
            adaylar.append(int(akakce["liste_indirim"]))
        if aday.get("dusuk_yuzde"):
            adaylar.append(int(aday["dusuk_yuzde"]))
        if aday.get("dusuk_fiyat"):
            normal = aday["dusuk_fiyat"]
    indirim = max(adaylar) if adaylar else 0
    if indirim < ayar["en_az_indirim"]:
        s["neden"] = f"indirim yetersiz (%{indirim})"
        return s
    s["indirim"] = indirim
    s["normal_fiyat"] = normal

    # ---- piyasa kontrolü
    if akakce and akakce.get("teklifler"):
        tercih = {sade(m) for m in ayar["magazalar"]}
        diger_tercih = [t for t in akakce["teklifler"] if sade(t["magaza"]) in tercih and not t.get("tukendi")
                        and sade(t["magaza"]) != sade(aday.get("magaza", "")) and t["fiyat"] < fiyat * 0.98]
        if diger_tercih:
            t = diger_tercih[0]
            s["neden"] = f"{bulunma(t['magaza'])} daha ucuz ({tl(t['fiyat'])})"
            return s
        diger = [t for t in akakce["teklifler"] if sade(t["magaza"]) not in tercih and not t.get("tukendi")
                 and t["fiyat"] < fiyat * 0.97]
        if diger:
            s["notlar"].append(f"{bulunma(diger[0]['magaza'])} {tl(diger[0]['fiyat'])}")
        else:
            s["piyasanin_en_ucuzu"] = True

    if d.get("kupon_fiyat"):
        s["notlar"].append(f"kuponla {tl(d['kupon_fiyat'])}")
    elif aday.get("kupon"):
        s["notlar"].append(aday["kupon"])

    s["skor"] = (indirim + max(0, (puan - 4)) * 10 + min(math.log10(max(yorum or 1, 1)), 4) * 2
                 + (6 if s["kanit_tam"] else 0) + (3 if s.get("piyasanin_en_ucuzu") else 0))
    s["gecti"] = True
    return s


def neden_ozeti(sayac, n=6):
    """{'puan düşük': 12, ...} -> 'puan düşük 12 · ...'"""
    parcalar = sorted(sayac.items(), key=lambda kv: -kv[1])[:n]
    return " · ".join(f"{k} {binlik(v)}" for k, v in parcalar)
