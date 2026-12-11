"""Hangi haberin gönderileceğine karar verir: Fenerbahçe ile ilgili mi, futbol mu, aynı haber daha önce geldi mi."""
import re

from bot.ortak import kelime_gecer, sade

_FB = re.compile(r"(?<![a-z0-9])(fenerbahce[a-z]*|fener|f bahce[a-z]*|fb|sari lacivert[a-z]*|kanarya[a-z]*)(?![a-z0-9])")

# Futbol dışı branşlar ve kadın takımları (Fenerbahçe Beko/Opet basketbol, Medicana voleybol,
# Petrol Ofisi kadın futbolu). Başlıkta ya da özetin başında geçerse haber gelmez.
DIGER_BRANSLAR = [
    "basketbol", "beko", "opet", "euroleague", "eurocup", "nba", "voleybol", "medicana", "tarfin",
    "kadin futbol", "kadin futbolu", "kadinlar", "kadin takimi", "petrol ofisi", "hentbol", "atletizm",
    "yuzme", "kurek", "yelken", "boks", "masa tenisi", "e spor", "espor", "satranc", "su topu", "judo",
    "tekvando", "gures", "u19", "u17", "u16", "altyapi",
]

# Her maç için onlarca site tarafından tekrarlanan "saat kaçta, hangi kanalda, canlı izle" haberleri.
TEKRAR_KALIPLARI = [
    "hangi kanalda", "saat kacta", "canli izle", "sifresiz", "kac kac", "canli anlatim", "canli yayin",
    "nereden izlenir", "nasil izlenir", "maci izle",
]


def _gecer(sade_metin, ifade):
    return re.search(r"(?<![a-z0-9])" + re.escape(ifade) + r"(?![a-z0-9])", sade_metin) is not None


def fb_ile_ilgili(baslik, ozet=""):
    """Başlıkta ya da özetin başında Fenerbahçe geçiyor mu."""
    return bool(_FB.search(sade(baslik)) or _FB.search(sade((ozet or "")[:250])))


def elenme_nedeni(oge, yasakli_kelimeler=()):
    """Haber gönderilmeyecekse nedenini, gönderilecekse None döner."""
    baslik, ozet = oge.get("baslik", ""), oge.get("ozet", "")
    # Genel spor akışlarında takım adı başlıkta geçmeli; yalnızca özette geçen haberler
    # çoğunlukla lig toplu haberleridir (fikstür, puan durumu).
    if not oge.get("fb_akisi") and not fb_ile_ilgili(baslik):
        return "Fenerbahçe ile ilgili değil"
    s = sade(baslik + " " + (ozet or "")[:300])
    brans = next((b for b in DIGER_BRANSLAR if _gecer(s, b)), None)
    if brans:
        return f"futbol dışı ({brans})"
    kalip = next((k for k in TEKRAR_KALIPLARI if _gecer(sade(baslik), k)), None)
    if kalip:
        return f"tekrarlanan maç bilgisi ({kalip})"
    yasak = next((k for k in yasakli_kelimeler or () if kelime_gecer(baslik + " " + (ozet or ""), k)), None)
    if yasak:
        return f"yasaklı kelime ({yasak})"
    return None


# ---------------------------------------------------------------- aynı haber
_DOLGU = set(
    "ve ile de da ki bu bir icin mi mu mi son dakika flas iste haber haberi haberleri aciklama aciklamasi "
    "gelisme gelismesi resmi super lig mac maci macinda takim takimi transfer transferi soku sok bomba "
    "buyuk yeni geldi oldu var yok sonra once".split())
_TAKIM_ON_EKLERI = ("fenerbah", "fener", "laciver", "kanary", "sari")


def kokler(baslik):
    """Başlığın anlamlı kelimelerinin ilk 5 harfi (Türkçe eklerden etkilenmemek için)."""
    sonuc = set()
    for k in sade(baslik).split():
        if len(k) < 3 or k.isdigit() or k in _DOLGU or k.startswith(_TAKIM_ON_EKLERI) or k == "fb":
            continue
        sonuc.add(k[:5])
    return sonuc


def ayni_haber(a, b):
    """İki başlığın kökleri aynı haberi anlatacak kadar örtüşüyor mu."""
    a, b = set(a), set(b)
    if not a or not b:
        return False
    ortak = len(a & b)
    return ortak >= 2 and ortak / min(len(a), len(b)) >= 0.6
