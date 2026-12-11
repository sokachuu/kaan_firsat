"""Haber kaynakları: büyük spor sitelerinin haber akışlarını (RSS/Atom) ve haber site haritalarını okur.

Bot haberin tamamını almaz; başlığı, sitenin habere yazdığı kısa özeti, tarihi ve linki alır.
"""
import html as _html
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse

from bot.ortak import TR_SAAT, sade, temizle

# Her site için önce bu adresler denenir; hiçbiri çalışmazsa sitenin ana sayfasındaki
# RSS bağlantıları ve robots.txt içindeki haber site haritaları aranır.
KAYNAKLAR = [
    {"ad": "Fenerbahçe resmi sitesi", "ana": "https://www.fenerbahce.org", "hepsi_fb": True,
     "adaylar": ["https://www.fenerbahce.org/rss", "https://www.fenerbahce.org/haberler/rss",
                 "https://www.fenerbahce.org/rss/haberler"]},
    {"ad": "Fanatik", "ana": "https://www.fanatik.com.tr",
     "adaylar": ["https://www.fanatik.com.tr/rss/fenerbahce", "https://www.fanatik.com.tr/rss/futbol",
                 "https://www.fanatik.com.tr/rss/anasayfa", "https://www.fanatik.com.tr/rss"]},
    {"ad": "Fotomaç", "ana": "https://www.fotomac.com.tr",
     "adaylar": ["https://www.fotomac.com.tr/rss/fenerbahce.xml", "https://www.fotomac.com.tr/rss/futbol.xml",
                 "https://www.fotomac.com.tr/rss/anasayfa.xml"]},
    {"ad": "A Spor", "ana": "https://www.aspor.com.tr",
     "adaylar": ["https://www.aspor.com.tr/rss/fenerbahce.xml", "https://www.aspor.com.tr/rss/futbol.xml",
                 "https://www.aspor.com.tr/rss/anasayfa.xml"]},
    {"ad": "NTV Spor", "ana": "https://www.ntvspor.net",
     "adaylar": ["https://www.ntvspor.net/rss/futbol", "https://www.ntvspor.net/rss",
                 "https://www.ntv.com.tr/sporskor.rss", "https://www.ntv.com.tr/spor.rss"]},
    {"ad": "TRT Spor", "ana": "https://www.trtspor.com.tr",
     "adaylar": ["https://www.trtspor.com.tr/rss/futbol.rss", "https://www.trtspor.com.tr/rss/anasayfa.rss",
                 "https://www.trthaber.com/spor_articles.rss"]},
    {"ad": "beIN Sports", "ana": "https://beinsports.com.tr",
     "adaylar": ["https://beinsports.com.tr/server-sitemap.xml/news", "https://beinsports.com.tr/server-sitemap.xml",
                 "https://beinsports.com.tr/rss/rss.xml"]},
    {"ad": "Sporx", "ana": "https://www.sporx.com",
     "adaylar": ["https://www.sporx.com/rss/fenerbahce.xml", "https://www.sporx.com/rss/futbol.xml",
                 "https://www.sporx.com/rss"]},
    {"ad": "Hürriyet", "ana": "https://www.hurriyet.com.tr",
     "adaylar": ["https://www.hurriyet.com.tr/rss/sporarena", "https://www.hurriyet.com.tr/rss/spor"]},
    {"ad": "Milliyet", "ana": "https://www.milliyet.com.tr",
     "adaylar": ["https://www.milliyet.com.tr/rss/rssnew/skorer.xml", "https://www.milliyet.com.tr/rss/spor",
                 "https://www.milliyet.com.tr/rss/skorer"]},
    {"ad": "Sabah", "ana": "https://www.sabah.com.tr",
     "adaylar": ["https://www.sabah.com.tr/rss/fenerbahce.xml", "https://www.sabah.com.tr/rss/spor.xml"]},
    {"ad": "Anadolu Ajansı", "ana": "https://www.aa.com.tr",
     "adaylar": ["https://www.aa.com.tr/tr/rss/default?cat=spor"]},
]

# Akış bulunamayan sitelerde denenecek yaygın haber site haritası adresleri.
GENEL_HARITALAR = ["/sitemap/news.xml", "/sitemaps/news.xml", "/news-sitemap.xml", "/sitemap-news.xml",
                   "/sitemaps/sitemap-news.xml", "/sitemap_news.xml", "/sitemap.xml"]

_BLOK = re.compile(r"<(item|entry)\b[^>]*>(.*?)</\1\s*>", re.S | re.I)
_URL_BLOK = re.compile(r"<url\b[^>]*>(.*?)</url\s*>", re.S | re.I)
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)


def _cdata(metin):
    return _CDATA.sub(lambda m: m.group(1), metin or "").strip()


def _etiket(blok, *adlar):
    for ad in adlar:
        m = re.search(rf"<{re.escape(ad)}\b[^>]*>(.*?)</{re.escape(ad)}\s*>", blok, re.S | re.I)
        if m and _cdata(m.group(1)):
            return _cdata(m.group(1))
    return ""


def metin_temizle(metin):
    """CDATA, kaçışlı HTML (&lt;p&gt;) ve etiketleri temizleyip düz metin yapar."""
    metin = _html.unescape(_cdata(metin))
    metin = re.sub(r"<(script|style)\b.*?</\1\s*>", " ", metin, flags=re.S | re.I)
    return temizle(metin)


def _link(blok):
    m = re.search(r"<link\b[^>]*>(.*?)</link\s*>", blok, re.S | re.I)
    if m and _cdata(m.group(1)).startswith("http"):
        return _html.unescape(_cdata(m.group(1)))
    for m in re.finditer(r"<link\b([^>]*?)/?>", blok, re.I):
        nit = m.group(1)
        rel = re.search(r'rel=["\']([^"\']+)', nit)
        if rel and rel.group(1).lower() != "alternate":
            continue
        h = re.search(r'href=["\']([^"\']+)', nit)
        if h:
            return _html.unescape(h.group(1))
    guid = _etiket(blok, "guid", "id")
    return _html.unescape(guid) if guid.startswith("http") else ""


# ---------------------------------------------------------------- tarih
_AYLAR = {"oca": 1, "sub": 2, "mar": 3, "nis": 4, "may": 5, "haz": 6, "tem": 7, "agu": 8, "eyl": 9,
          "eki": 10, "kas": 11, "ara": 12, "jan": 1, "feb": 2, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def tarih_oku(metin):
    """RSS/Atom/site haritası tarihlerini (Türkçe ay adları dahil) saat dilimli datetime'a çevirir."""
    metin = (metin or "").strip()
    if not metin:
        return None
    try:
        dt = parsedate_to_datetime(metin)
        if dt:
            return dt if dt.tzinfo else dt.replace(tzinfo=TR_SAAT)
    except Exception:  # biçim uymadı, diğerlerini dene
        pass
    try:
        dt = datetime.fromisoformat(metin.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=TR_SAAT)
    except ValueError:
        pass
    s = sade(metin)
    m = re.search(r"(\d{1,2}) ([a-z]{3})[a-z]* (\d{4}) (\d{1,2}) (\d{2})", s)
    if m and m.group(2) in _AYLAR:
        try:
            return datetime(int(m.group(3)), _AYLAR[m.group(2)], int(m.group(1)), int(m.group(4)),
                            int(m.group(5)), tzinfo=TR_SAAT)
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})\D+(\d{1,2}):(\d{2})", metin)
    if m:
        try:
            return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), int(m.group(4)),
                            int(m.group(5)), tzinfo=TR_SAAT)
        except ValueError:
            return None
    return None


# ---------------------------------------------------------------- akış
def site_haritasi_dizini_mi(metin):
    return "<sitemapindex" in (metin or "")[:3000].lower()


def dizin_adresleri(metin):
    return [_html.unescape(_cdata(u)) for u in re.findall(r"<loc>\s*(.*?)\s*</loc>", metin or "", re.S)]


def akisi_coz(metin, url=""):
    """RSS, Atom ya da Google Haberler site haritasından haber listesi çıkarır."""
    ogeler = []
    bloklar = [b for _, b in _BLOK.findall(metin or "")]
    harita = False
    if not bloklar:
        bloklar = _URL_BLOK.findall(metin or "")
        harita = True
    for b in bloklar:
        if harita:
            baslik = metin_temizle(_etiket(b, "news:title"))
            link = _html.unescape(_etiket(b, "loc"))
            tarih = tarih_oku(_etiket(b, "news:publication_date", "lastmod"))
            ozet = ""
        else:
            baslik = metin_temizle(_etiket(b, "title"))
            link = _link(b)
            ozet = metin_temizle(_etiket(b, "description", "summary", "media:description"))
            tarih = tarih_oku(_etiket(b, "pubDate", "dc:date", "published", "updated", "a10:updated"))
        if not baslik or not link:
            continue
        ogeler.append({"baslik": baslik, "link": urljoin(url, link.strip()), "ozet": ozet, "tarih": tarih})
    return ogeler


# ---------------------------------------------------------------- keşif
def rss_baglantilari(html, taban):
    """Sayfadaki RSS/Atom bağlantıları; Fenerbahçe ve spor akışları öne alınır."""
    bulunan = []
    for m in re.finditer(r"<link\b[^>]*>", html or "", re.I):
        e = m.group(0)
        if re.search(r'type=["\']application/(rss|atom)\+xml', e, re.I):
            h = re.search(r'href=["\']([^"\']+)', e)
            if h:
                bulunan.append(urljoin(taban, _html.unescape(h.group(1))))
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]*rss[^"\'#]*)["\']', html or "", re.I):
        bulunan.append(urljoin(taban, _html.unescape(m.group(1))))
    host = urlparse(taban).hostname or ""
    tekil = []
    for u in bulunan:
        uh = urlparse(u).hostname or ""
        if u not in tekil and (uh == host or uh.endswith("." + host.removeprefix("www."))):
            tekil.append(u)

    def oncelik(u):
        s = sade(u)
        return (0 if "fenerbahce" in s else 1 if ("spor" in s or "futbol" in s) else 2)
    return sorted(tekil, key=oncelik)


def robots_haritalari(metin):
    """robots.txt içindeki site haritalarından haber haritaları (news) önde olmak üzere."""
    haritalar = [satir.split(":", 1)[1].strip() for satir in (metin or "").splitlines()
                 if satir.lower().startswith("sitemap:")]
    return [u for u in haritalar if haber_haritasi_mi(u)]


def haber_haritasi_mi(url):
    s = sade(url)
    return "news" in s or "haber" in s or "gnews" in s


def sayfa_ozeti(html):
    """Haber sayfasının kendi kısa özeti (og:description / description)."""
    for ad in ("og:description", "description", "twitter:description"):
        for m in re.finditer(r"<meta\b[^>]*>", html or "", re.I):
            e = m.group(0)
            if re.search(rf'(property|name)=["\']{re.escape(ad)}["\']', e, re.I):
                c = re.search(r'content=(["\'])(.*?)\1', e, re.S)
                if c and c.group(2).strip():
                    return metin_temizle(c.group(2))
    return ""


_GEREKSIZ = re.compile(
    r"\s*(haberin devam[ıi].*|devam[ıi]n[ıi] oku.*|devam[ıi] i[çc]in t[ıi]kla.*|detaylar haberimizde.*|"
    r"haberi i[çc]in (l[üu]tfen )?t[ıi]klay[ıi]n.*|i[şs]te detaylar.*|\[…\]|\[\.\.\.\]|…$|\.\.\.$)", re.I)
_OZET_ONEKI = re.compile(r"^\s*son dakika[^:|]{0,40}[:|]\s*", re.I)
_BASLIK_ONEKI = re.compile(r"^\s*(son dakika|flaş|özel|[a-zçğıöşü ]{3,25} haber[iİı])\s*[|:]\s*", re.I)
_TIRNAKLAR = " \"'“”‘’«»"


def baslik_temizle(baslik):
    """'FENERBAHÇE HABERİ | Tadic ayrıldı!' -> 'Tadic ayrıldı!'"""
    temiz = _BASLIK_ONEKI.sub("", baslik or "").strip()
    return temiz if len(temiz) >= 10 else (baslik or "").strip()


def ozet_hazirla(ozet, baslik, sinir=320):
    """Sitenin özetini mesaja uygun hâle getirir: başlık tekrarını ve 'devamı' yazılarını atar, kısaltır."""
    o = _OZET_ONEKI.sub("", temizle(ozet)).strip(_TIRNAKLAR)
    sb = sade(baslik)
    if sb and sade(o).startswith(sb):
        # başlığın özetteki karşılığını kelime kelime atla (noktalama farklarına dayanıklı)
        kelime_sayisi = len(sb.split())
        parcalar = re.split(r"(\s+)", o)
        sayac, kes = 0, 0
        for i, p in enumerate(parcalar):
            if p.strip() and sade(p):
                sayac += len(sade(p).split())
            if sayac >= kelime_sayisi:
                kes = i + 1
                break
        o = "".join(parcalar[kes:]).lstrip(_TIRNAKLAR + ".:-–—|!?")
    o = _GEREKSIZ.sub("", o).strip(" -–—|" + _TIRNAKLAR)
    if len(o) < 25 or sade(o) == sade(baslik):
        return ""
    if len(o) > sinir:
        kes = o[:sinir]
        son = max(kes.rfind(". "), kes.rfind("! "), kes.rfind("? "))
        o = kes[:son + 1] if son > sinir * 0.5 else kes.rstrip(" ,;:") + "…"
    return o
