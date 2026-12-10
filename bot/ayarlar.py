"""ayarlar.yml dosyasını okur, denetler ve (yorumları bozmadan) değiştirir."""
import copy
import io
import re

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from .ortak import binlik, ondalik, sade, tl

VARSAYILAN = {
    "en_yuksek_fiyat": 2000,
    "en_dusuk_fiyat": 100,
    "en_az_indirim": 30,
    "gecmis_ay": 6,
    "tolerans": 5,
    "erken_donem": True,
    "en_az_puan": 4.2,
    "en_az_yorum": 50,
    "en_az_satici_puani": 8.5,
    "kargo_tahmini": 60,
    "gunluk_limit": 15,
    "sessiz_saatler": "00:00-08:00",
    "duraklat": False,
    "magazalar": ["Trendyol", "Hepsiburada"],
    "kaynaklar": {"akakce_6_ay": True, "trendyol_arama": True, "hepsiburada_arama": True},
    "bedenler": {
        "ust": ["XL"], "ust_oversize": ["L", "XL"], "ust_slim": ["XL", "XXL"],
        "alt": ["36", "38", "XL"], "ayakkabi": ["43", "43 1/3"],
    },
    "akakce_kategorileri": ["Elektronik", "Bilgisayar", "Telefon", "Oyun", "Spor", "Outdoor", "Kamp",
                            "Giyim", "Ayakkabı", "Saat", "Aksesuar", "Kişisel Bakım", "Hobi", "Oto"],
    "akakce_haric_kategoriler": ["Anne", "Bebek", "Oyuncak", "Kadın"],
    "akakce_haric_urun_turleri": ["kitap", "dergi", "plak", "bebek", "cocuk", "kadin", "oyuncak", "makyaj"],
    "aramalar": {"Genel": ["bluetooth kulaklık", "powerbank", "erkek sweatshirt", "erkek spor ayakkabı"]},
    "yasakli_kelimeler": ["makyaj", "ruj", "oje", "rimel", "maskara", "fondöten", "allık", "eyeliner",
                          "kapatıcı", "epilasyon", "ağda", "sütyen", "bebek bezi", "emzik", "biberon"],
    "kadin_cocuk_urunlerini_gizle": True,
    "tarama": {"arama_sayisi": 6, "akakce_sayfa": 6, "dogrulama_sayisi": 16},
}

# (anahtar, tür, en az, en çok)
SAYILAR = [
    ("en_yuksek_fiyat", float, 50, 1_000_000),
    ("en_dusuk_fiyat", float, 0, 100_000),
    ("en_az_indirim", float, 0, 95),
    ("gecmis_ay", int, 1, 12),
    ("tolerans", float, 0, 50),
    ("en_az_puan", float, 0, 5),
    ("en_az_yorum", int, 0, 1_000_000),
    ("en_az_satici_puani", float, 0, 10),
    ("kargo_tahmini", float, 0, 2000),
    ("gunluk_limit", int, 1, 200),
]
MANTIKSAL = ["erken_donem", "duraklat", "kadin_cocuk_urunlerini_gizle"]
BEDEN_ANAHTARLARI = ["ust", "ust_oversize", "ust_slim", "alt", "ayakkabi"]
TARAMA_SINIRLARI = {"arama_sayisi": (0, 40), "akakce_sayfa": (0, 40), "dogrulama_sayisi": (0, 60)}


def _yaml():
    y = YAML()
    y.preserve_quotes = True
    y.width = 120
    y.indent(mapping=2, sequence=4, offset=2)
    return y


def yukle(yol):
    """-> (belge, ayar, hatalar). Belge okunamazsa belge None olur ve ayar varsayılandır."""
    try:
        metin = open(yol, encoding="utf-8").read()
    except FileNotFoundError:
        return None, copy.deepcopy(VARSAYILAN), ["ayarlar.yml bulunamadı, varsayılan ayarlar kullanılıyor"]
    try:
        belge = _yaml().load(metin)
    except Exception as e:
        satir = re.search(r"line (\d+)", str(e))
        yer = f" ({satir.group(1)}. satır civarı)" if satir else ""
        return None, copy.deepcopy(VARSAYILAN), [f"ayarlar.yml okunamadı{yer}: yazım hatası olabilir"]
    if not isinstance(belge, dict):
        return None, copy.deepcopy(VARSAYILAN), ["ayarlar.yml boş ya da bozuk"]
    ayar, hatalar = dogrula(belge)
    return belge, ayar, hatalar


def _bool(v):
    if isinstance(v, bool):
        return v
    s = sade(str(v))
    if s in ("true", "evet", "acik", "1", "on", "yes"):
        return True
    if s in ("false", "hayir", "kapali", "0", "off", "no"):
        return False
    raise ValueError


def _metin_listesi(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [s.strip() for s in str(v).split(",") if s.strip()]


def sessiz_aralik(metin):
    """'00:00-08:00' -> (0, 480) dakika; boşsa None. Hatalıysa ValueError."""
    metin = (metin or "").strip()
    if not metin:
        return None
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})\s*-\s*(\d{1,2})[:.](\d{2})", metin)
    if not m:
        raise ValueError
    a = int(m.group(1)) * 60 + int(m.group(2))
    b = int(m.group(3)) * 60 + int(m.group(4))
    if not (0 <= a < 1440 and 0 <= b <= 1440):
        raise ValueError
    return a, b


def dogrula(ham):
    ayar = copy.deepcopy(VARSAYILAN)
    hatalar = []
    for anahtar, tur, alt, ust in SAYILAR:
        if anahtar not in ham:
            continue
        try:
            v = tur(float(str(ham[anahtar]).replace(",", ".")))
            if not alt <= v <= ust:
                raise ValueError
            ayar[anahtar] = v
        except (TypeError, ValueError):
            hatalar.append(f"{anahtar}: '{ham[anahtar]}' geçersiz ({alt}–{ust} arası olmalı)")
    if ayar["en_dusuk_fiyat"] >= ayar["en_yuksek_fiyat"]:
        hatalar.append("en_dusuk_fiyat, en_yuksek_fiyat'tan küçük olmalı")
        ayar["en_dusuk_fiyat"] = 0
    for anahtar in MANTIKSAL:
        if anahtar in ham:
            try:
                ayar[anahtar] = _bool(ham[anahtar])
            except ValueError:
                hatalar.append(f"{anahtar}: true ya da false olmalı")
    if "sessiz_saatler" in ham:
        try:
            sessiz_aralik(str(ham["sessiz_saatler"] or ""))
            ayar["sessiz_saatler"] = str(ham["sessiz_saatler"] or "").strip()
        except ValueError:
            hatalar.append("sessiz_saatler: '00:00-08:00' biçiminde olmalı")
    for anahtar in ("magazalar", "akakce_kategorileri", "akakce_haric_kategoriler", "akakce_haric_urun_turleri",
                    "yasakli_kelimeler"):
        if anahtar in ham:
            ayar[anahtar] = _metin_listesi(ham[anahtar])
    if not ayar["magazalar"]:
        ayar["magazalar"] = list(VARSAYILAN["magazalar"])
        hatalar.append("magazalar boş olamaz, Trendyol ve Hepsiburada kullanılıyor")
    if isinstance(ham.get("kaynaklar"), dict):
        for k in VARSAYILAN["kaynaklar"]:
            if k in ham["kaynaklar"]:
                try:
                    ayar["kaynaklar"][k] = _bool(ham["kaynaklar"][k])
                except ValueError:
                    hatalar.append(f"kaynaklar.{k}: true ya da false olmalı")
    if isinstance(ham.get("bedenler"), dict):
        for k in BEDEN_ANAHTARLARI:
            if k in ham["bedenler"]:
                ayar["bedenler"][k] = _metin_listesi(ham["bedenler"][k])
    if "aramalar" in ham:
        ar = ham["aramalar"]
        if isinstance(ar, dict):
            ayar["aramalar"] = {str(g): _metin_listesi(v) for g, v in ar.items()}
        elif isinstance(ar, list):
            ayar["aramalar"] = {"Genel": _metin_listesi(ar)}
        else:
            hatalar.append("aramalar: gruplar halinde liste olmalı")
    if isinstance(ham.get("tarama"), dict):
        for k, (alt, ust) in TARAMA_SINIRLARI.items():
            if k in ham["tarama"]:
                try:
                    v = int(float(str(ham["tarama"][k])))
                    if not alt <= v <= ust:
                        raise ValueError
                    ayar["tarama"][k] = v
                except (TypeError, ValueError):
                    hatalar.append(f"tarama.{k}: {alt}–{ust} arası olmalı")
    return ayar, hatalar


def tum_aramalar(ayar):
    gorulen, liste = set(), []
    for kelimeler in ayar["aramalar"].values():
        for k in kelimeler:
            if sade(k) and sade(k) not in gorulen:
                gorulen.add(sade(k))
                liste.append(k)
    return liste


# ---------------------------------------------------------------- değiştirme (yorumlar korunur)
def kaydet(belge, yol):
    tampon = io.StringIO()
    _yaml().dump(belge, tampon)
    with open(yol, "w", encoding="utf-8") as f:
        f.write(tampon.getvalue())


def _akis_listesi(degerler):
    s = CommentedSeq([str(x) for x in degerler])
    s.fa.set_flow_style()
    return s


def deger_ata(belge, yol_, deger):
    hedef = belge
    for a in yol_[:-1]:
        if not isinstance(hedef.get(a), dict):
            hedef[a] = CommentedMap()
        hedef = hedef[a]
    if isinstance(deger, list) and yol_[0] == "bedenler":
        deger = _akis_listesi(deger)
    hedef[yol_[-1]] = deger


def listeye_ekle(belge, yol_, deger):
    hedef = belge
    for a in yol_[:-1]:
        if not isinstance(hedef.get(a), dict):
            hedef[a] = CommentedMap()
        hedef = hedef[a]
    liste = hedef.get(yol_[-1])
    if not isinstance(liste, list):
        liste = CommentedSeq()
        hedef[yol_[-1]] = liste
    if sade(deger) in {sade(x) for x in liste}:
        return False
    liste.append(deger)
    return True


def listeden_cikar(belge, yol_, deger):
    hedef = belge
    for a in yol_[:-1]:
        hedef = hedef.get(a) if isinstance(hedef, dict) else None
        if hedef is None:
            return False
    liste = hedef.get(yol_[-1]) if isinstance(hedef, dict) else None
    if not isinstance(liste, list):
        return False
    for i, x in enumerate(liste):
        if sade(x) == sade(deger):
            del liste[i]
            return True
    return False


def aramadan_cikar(belge, kelime):
    """Kelimeyi hangi gruptaysa oradan siler."""
    ar = belge.get("aramalar")
    if isinstance(ar, dict):
        for grup in list(ar.keys()):
            if isinstance(ar[grup], list) and listeden_cikar(belge, ["aramalar", grup], kelime):
                return grup
    return None


def aramaya_ekle(belge, kelime, grup="Eklediklerim"):
    ar = belge.get("aramalar")
    if not isinstance(ar, dict):
        belge["aramalar"] = CommentedMap()
    return listeye_ekle(belge, ["aramalar", grup], kelime)


# ---------------------------------------------------------------- değişiklik özeti
_ADLAR = {
    "en_yuksek_fiyat": ("Fiyat sınırı", tl), "en_dusuk_fiyat": ("En düşük fiyat", tl),
    "en_az_indirim": ("En az indirim", lambda v: f"%{int(v)}"), "gecmis_ay": ("Fiyat geçmişi", lambda v: f"son {v} ay"),
    "tolerans": ("Tolerans", lambda v: f"%{int(v)}"), "erken_donem": ("Erken dönem kuralı", None),
    "en_az_puan": ("En az ürün puanı", ondalik), "en_az_yorum": ("En az değerlendirme", binlik),
    "en_az_satici_puani": ("En az satıcı puanı", ondalik), "kargo_tahmini": ("Tahmini kargo ücreti", tl),
    "gunluk_limit": ("Günlük fırsat sınırı", str), "sessiz_saatler": ("Sessiz saatler", lambda v: v or "kapalı"),
    "duraklat": ("Fırsat gönderimi", lambda v: "duraklatıldı" if v else "açık"),
    "magazalar": ("Mağazalar", lambda v: ", ".join(v)), "kaynaklar": ("Kaynaklar", None),
    "bedenler": ("Bedenler", None), "akakce_kategorileri": ("Akakçe kategorileri", None),
    "akakce_haric_kategoriler": ("Akakçe'de hariç kategoriler", None),
    "akakce_haric_urun_turleri": ("Akakçe'de hariç ürün türleri", None),
    "aramalar": ("Arama kelimeleri", None), "yasakli_kelimeler": ("Yasaklı kelimeler", None),
    "kadin_cocuk_urunlerini_gizle": ("Kadın ve çocuk ürünlerini gizleme", None),
    "tarama": ("Tarama ayarları", None),
}


def farklar(eski, yeni):
    satirlar = []
    for k, (ad, bicim) in _ADLAR.items():
        if eski.get(k) == yeni.get(k):
            continue
        if bicim and yeni.get(k) is not None:
            satirlar.append(f"• {ad}: {bicim(yeni[k])}")
        elif isinstance(yeni.get(k), bool):
            satirlar.append(f"• {ad}: {'açık' if yeni[k] else 'kapalı'}")
        else:
            satirlar.append(f"• {ad} değişti")
    return satirlar


# ---------------------------------------------------------------- özet metni
def ozet(ayar):
    b = ayar["bedenler"]
    satirlar = [
        f"• Fiyat aralığı: <b>{tl(ayar['en_dusuk_fiyat'])} – {tl(ayar['en_yuksek_fiyat'])}</b> (kargo dahil)",
        f"• En az indirim: <b>%{int(ayar['en_az_indirim'])}</b>",
        f"• Son <b>{ayar['gecmis_ay']} ayın</b> en düşük fiyatı (en fazla %{int(ayar['tolerans'])} üstü)",
        f"• En az <b>{ondalik(ayar['en_az_puan'])}</b> puan ve <b>{binlik(ayar['en_az_yorum'])}</b> değerlendirme",
        f"• Satıcı puanı en az <b>{ondalik(ayar['en_az_satici_puani'])}</b>",
        f"• Bedenler: üst {', '.join(b['ust']) or '-'} · alt {', '.join(b['alt']) or '-'}"
        f" · ayakkabı {', '.join(b['ayakkabi']) or '-'}",
        f"• Mağazalar: {', '.join(ayar['magazalar'])}",
        f"• Günde en fazla <b>{ayar['gunluk_limit']}</b> fırsat",
        f"• Sessiz saatler: {ayar['sessiz_saatler'] or 'kapalı'}",
    ]
    if ayar["duraklat"]:
        satirlar.insert(0, "⏸ <b>Bot duraklatıldı</b> (/devam ile aç)")
    return "\n".join(satirlar)
