"""Fenerbahçe haber botu testleri (sahte siteler ve sahte Telegram ile)."""
import shutil
from datetime import datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

import pytest

from bot.ag import AgHatasi
from bot.ortak import TR_SAAT
from fb import ayar as FA
from fb import calistir as FC
from fb import kaynaklar as FK
from fb import suzgec as FS

KOK = Path(__file__).resolve().parent.parent


def _once(dakika):
    return format_datetime(datetime.now(TR_SAAT) - timedelta(minutes=dakika))


def rss(ogeler):
    parcalar = []
    for baslik, link, ozet, dakika in ogeler:
        parcalar.append(f"<item><title><![CDATA[{baslik}]]></title><link>{link}</link>"
                        f"<description><![CDATA[{ozet}]]></description><pubDate>{_once(dakika)}</pubDate></item>")
    return f'<?xml version="1.0"?><rss><channel><title>x</title>{"".join(parcalar)}</channel></rss>'


# ---------------------------------------------------------------- ayrıştırma
def test_akis_cozumleme():
    metin = rss([("Fenerbahçe'de Fred sakatlandı", "https://a.com/fred-1",
                  "&lt;p&gt;Sarı-lacivertlilerde Fred antrenmanda sakatlandı. Haberin devamı için tıklayın&lt;/p&gt;", 10)])
    o = FK.akisi_coz(metin, "https://a.com/rss")
    assert len(o) == 1 and o[0]["baslik"] == "Fenerbahçe'de Fred sakatlandı" and o[0]["link"] == "https://a.com/fred-1"
    assert FK.ozet_hazirla(o[0]["ozet"], o[0]["baslik"]) == "Sarı-lacivertlilerde Fred antrenmanda sakatlandı."
    assert o[0]["tarih"] is not None

    atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Fenerbahçe kazandı</title>'
            '<link rel="alternate" href="https://b.com/haber/1"/><summary>Kadıköy\'de 3-1</summary>'
            '<updated>2026-12-11T10:00:00Z</updated></entry></feed>')
    o = FK.akisi_coz(atom, "https://b.com/atom")
    assert o[0]["link"] == "https://b.com/haber/1" and o[0]["tarih"].hour == 10

    harita = ('<urlset xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"><url>'
              '<loc>https://c.com/spor/fb-1</loc><news:news><news:publication_date>2026-12-11T12:30:00+03:00'
              '</news:publication_date><news:title>Fenerbahçe\'den transfer açıklaması</news:title></news:news></url></urlset>')
    o = FK.akisi_coz(harita, "https://c.com/news.xml")
    assert o[0]["baslik"] == "Fenerbahçe'den transfer açıklaması" and o[0]["ozet"] == ""


def test_ozet_ve_baslik_temizligi():
    b = "F.Bahçe'den G.Saray'a dev çalım! Mourinho devrede"
    assert FK.ozet_hazirla(f'"{b}" haberi için lütfen tıklayın...', b) == ""
    assert FK.ozet_hazirla("Son dakika Fenerbahçe haberleri: Takım bugün Samandıra'da çalıştı.", "x") \
        == "Takım bugün Samandıra'da çalıştı."
    assert FK.ozet_hazirla("Tadic İstanbul'dan ayrıldı. İşte detaylar... | Son dakika", "y") == "Tadic İstanbul'dan ayrıldı."
    assert FK.baslik_temizle("FENERBAHÇE HABERİ | Dusan Tadic İstanbul'dan ayrıldı!") == "Dusan Tadic İstanbul'dan ayrıldı!"
    assert FK.baslik_temizle("Fenerbahçe'de Fred sakatlandı") == "Fenerbahçe'de Fred sakatlandı"


def test_tarih_ve_sayfa_ozeti():
    assert FK.tarih_oku("Cum, 11 Ara 2026 14:05:00 +0300").month == 12
    assert FK.tarih_oku("11.12.2026 14:05").hour == 14
    assert FK.tarih_oku("bozuk") is None
    html = '<meta content="Fenerbahçe\'nin yıldızı sözleşme imzaladı ve takımda kaldı." property="og:description">'
    assert FK.sayfa_ozeti(html) == "Fenerbahçe'nin yıldızı sözleşme imzaladı ve takımda kaldı."


def test_suzgec():
    e = FS.elenme_nedeni
    assert e({"baslik": "Fenerbahçe'de Fred sakatlandı", "ozet": ""}) is None
    assert e({"baslik": "F.Bahçe deplasmanda kazandı", "ozet": ""}) is None
    assert e({"baslik": "Sarı-lacivertliler Kadıköy'de", "ozet": ""}) is None
    assert "ilgili değil" in e({"baslik": "Galatasaray kazandı", "ozet": "Cimbom 3 puanı aldı"})
    assert "ilgili değil" in e({"baslik": "Kamp için şarjlı el feneri önerileri", "ozet": ""})
    assert "ilgili değil" in e({"baslik": "Süper Lig'de 15. hafta fikstürü", "ozet": "Zirvede Fenerbahçe ve Galatasaray..."})
    assert e({"baslik": "Takım kampa girdi", "ozet": "Fenerbahçe...", "fb_akisi": True}) is None
    assert "futbol dışı" in e({"baslik": "Fenerbahçe Beko, Real Madrid'i yendi", "ozet": ""})
    assert "futbol dışı" in e({"baslik": "Fenerbahçe kazandı", "ozet": "THY EuroLeague'de sarı-lacivertliler..."})
    assert "futbol dışı" in e({"baslik": "Fenerbahçe Medicana set vermedi", "ozet": ""})
    assert "futbol dışı" in e({"baslik": "Fenerbahçe Petrol Ofisi liderliğini sürdürdü", "ozet": ""})
    assert "tekrarlanan" in e({"baslik": "Fenerbahçe maçı hangi kanalda, saat kaçta?", "ozet": ""})
    assert "yasaklı" in e({"baslik": "Fenerbahçe'ye iddia: yıldız golcü geliyor", "ozet": ""}, ["iddia"])
    # kulübün kendi sitesi ve Fenerbahçe akışlarında başlıkta takım adı geçmese de haber sayılır
    assert e({"baslik": "Futbol A Takımımız hazırlıklarını sürdürdü", "ozet": "", "fb_akisi": True}) is None
    assert "futbol dışı" in e({"baslik": "Basketbol takımımız kazandı", "ozet": "", "fb_akisi": True})


def test_ayni_haber():
    a = FS.kokler("Fenerbahçe'de Fred sakatlandı, derbide yok")
    b = FS.kokler("Sarı-lacivertlilerde Fred şoku! Sakatlığı nedeniyle derbide forma giyemeyecek")
    c = FS.kokler("Fred'in sözleşmesi 2 yıl uzatıldı")
    assert FS.ayni_haber(a, b)
    assert not FS.ayni_haber(a, c)


def test_kesif_baglantilari():
    html = ('<link rel="alternate" type="application/rss+xml" href="/rss/anasayfa.xml">'
            '<a href="https://www.x.com/rss/fenerbahce.xml">FB RSS</a><a href="https://baska.com/rss">dış</a>')
    assert FK.rss_baglantilari(html, "https://www.x.com") == ["https://www.x.com/rss/fenerbahce.xml",
                                                              "https://www.x.com/rss/anasayfa.xml"]
    assert FK.robots_haritalari("User-agent: *\nSitemap: https://x.com/sitemap.xml\nSitemap: https://x.com/news.xml") \
        == ["https://x.com/news.xml"]


def test_sessiz_saat():
    gece = datetime(2026, 12, 11, 3, 0, tzinfo=TR_SAAT)
    ogle = datetime(2026, 12, 11, 13, 0, tzinfo=TR_SAAT)
    assert FC.sessiz_mi("00:00-08:00", gece) and not FC.sessiz_mi("00:00-08:00", ogle)
    assert FC.sessiz_mi("23:00-07:00", gece) and not FC.sessiz_mi("", gece)


# ---------------------------------------------------------------- uçtan uca
class Cevap:
    def __init__(self, metin, durum=200):
        self.text, self.status_code = metin, durum


SAYFALAR = {}


class SahteIstemci:
    def __init__(self, *a, **k):
        pass

    def get(self, url, **k):
        if url in SAYFALAR:
            return Cevap(SAYFALAR[url])
        if url.endswith("robots.txt"):
            return Cevap("", 404)
        raise AgHatasi(f"tanımsız adres {url}")

    def kapat(self):
        pass


class SahteTelegram:
    gelen = []
    mesajlar = []

    def __init__(self, token):
        pass

    def guncellemeler(self, offset=None):
        g, SahteTelegram.gelen = SahteTelegram.gelen, []
        return g

    def mesaj(self, sohbet, metin, sessiz=False, buton=None):
        SahteTelegram.mesajlar.append({"sohbet": sohbet, "metin": metin, "buton": buton})

    def komut_menusu(self, komutlar):
        pass

    def api(self, yontem, **k):
        return {"username": "kaan_fb_haber_bot"} if yontem == "getMe" else {}


def _komut(metin, uid=42, no=[0]):
    no[0] += 1
    return {"update_id": no[0], "message": {"chat": {"id": uid, "type": "private"}, "from": {"first_name": "Kaan"},
                                            "text": metin}}


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    shutil.copy(KOK / "fb" / "ayarlar.yml", tmp_path / "ayarlar.yml")
    monkeypatch.setattr(FC, "VERI", tmp_path / "fb_veri")
    monkeypatch.setattr(FC, "AYAR_DOSYASI", tmp_path / "ayarlar.yml")
    monkeypatch.setattr(FC, "Istemci", SahteIstemci)
    monkeypatch.setattr(FC, "Telegram", SahteTelegram)
    monkeypatch.setattr(FC.time, "sleep", lambda s: None)
    monkeypatch.setattr(FC, "KAYNAKLAR", [
        {"ad": "Fanatik", "ana": "https://www.fanatik.com.tr", "adaylar": ["https://www.fanatik.com.tr/rss/fb"]},
        {"ad": "Fotomaç", "ana": "https://www.fotomac.com.tr", "adaylar": ["https://www.fotomac.com.tr/rss/yok.xml"]},
    ])
    monkeypatch.setenv("FB_TELEGRAM_TOKEN", "123:abc")
    SahteTelegram.gelen, SahteTelegram.mesajlar = [], []
    SAYFALAR.clear()
    SAYFALAR["https://www.fotomac.com.tr"] = ('<html><link rel="alternate" type="application/rss+xml" '
                                              'href="/rss/fenerbahce.xml"></html>')
    return tmp_path


def _eski_haberler():
    SAYFALAR["https://www.fanatik.com.tr/rss/fb"] = rss([
        ("Fenerbahçe'de eski haber", "https://www.fanatik.com.tr/eski-1", "Bu haber zaten vardı ve eskidir.", 30),
        ("Galatasaray antrenmanı", "https://www.fanatik.com.tr/gs-1", "Galatasaray çalıştı ve hazırlandı.", 20),
        ("Fenerbahçe'de kamp başladı", "https://www.fanatik.com.tr/kamp", "Takım kampa girdi ve çalıştı.", 25),
    ])
    SAYFALAR["https://www.fotomac.com.tr/rss/fenerbahce.xml"] = rss([
        ("F.Bahçe'de idman", "https://www.fotomac.com.tr/idman", "Sarı-lacivertliler idmanda çalıştı.", 40),
        ("Fenerbahçe'de hazırlık", "https://www.fotomac.com.tr/hazirlik", "Takım hazırlıklarını sürdürdü.", 50),
        ("Fenerbahçe'de durum", "https://www.fotomac.com.tr/durum", "Kulüpte son durum belli oldu.", 60),
    ])


def test_uctan_uca(ortam):
    # 1. tur: sahip /start yazar; var olan haberler gönderilmez
    _eski_haberler()
    SahteTelegram.gelen = [_komut("/start")]
    c = FC.Calisma()
    c.calistir()
    assert c.durum.sahip() == 42
    assert len(SahteTelegram.mesajlar) == 1 and "Fenerbahçe haber botu hazır" in SahteTelegram.mesajlar[0]["metin"]
    assert c.durum.v["kaynak"]["Fotomaç"]["url"] == "https://www.fotomac.com.tr/rss/fenerbahce.xml"

    # 2. tur: yeni haberler gelir
    SahteTelegram.mesajlar = []
    SAYFALAR["https://www.fanatik.com.tr/rss/fb"] = rss([
        ("Fenerbahçe'de Fred sakatlandı, derbide yok", "https://www.fanatik.com.tr/fred",
         "Sarı-lacivertlilerde Fred antrenmanda sakatlandı ve derbide forma giyemeyecek.", 5),
        ("Fenerbahçe Beko, Real Madrid'i devirdi", "https://www.fanatik.com.tr/beko", "Basketbolda büyük zafer.", 4),
        ("Fenerbahçe maçı hangi kanalda?", "https://www.fanatik.com.tr/kanal", "Maç saat 20.00'de başlayacak.", 3),
        ("Fenerbahçe'de 2 gün öncesinin haberi", "https://www.fanatik.com.tr/cok-eski", "Eski bir haber bu.", 60 * 48),
    ] + [(b, l, o, 30) for b, l, o in [("Fenerbahçe'de eski haber", "https://www.fanatik.com.tr/eski-1", "x")]])
    SAYFALAR["https://www.fotomac.com.tr/rss/fenerbahce.xml"] = rss([
        ("Sarı-lacivertlilerde Fred şoku! Sakatlığı nedeniyle derbide yok", "https://www.fotomac.com.tr/fred",
         "Fred sakatlandı.", 4),
        ("Fenerbahçe'den yeni sponsorluk anlaşması", "https://www.fotomac.com.tr/sponsor", "", 2),
    ])
    SAYFALAR["https://www.fotomac.com.tr/sponsor"] = (
        '<meta property="og:description" content="Kulüp, forma göğüs sponsoru ile 3 yıllık anlaşma imzaladı.">')
    c = FC.Calisma()
    c.calistir()
    metinler = [m["metin"] for m in SahteTelegram.mesajlar]
    assert len(metinler) == 2, metinler
    assert "Fred sakatlandı" in metinler[0] and "Fanatik" in metinler[0]
    assert "sakatlandı ve derbide forma giyemeyecek" in metinler[0]
    assert "sponsorluk" in metinler[1] and "3 yıllık anlaşma" in metinler[1]
    assert SahteTelegram.mesajlar[0]["buton"] == ("📖 Habere git", "https://www.fanatik.com.tr/fred")
    assert not any("Beko" in m or "hangi kanalda" in m or "eski" in m for m in metinler)

    # 3. tur: aynı haberler tekrar gelmez; komutlar işlenir
    SahteTelegram.mesajlar = []
    SahteTelegram.gelen = [_komut("/yasakla iddia"), _komut("/durum"), _komut("/duraklat")]
    c = FC.Calisma()
    c.calistir()
    metinler = [m["metin"] for m in SahteTelegram.mesajlar]
    assert len(metinler) == 3 and "iddia" in metinler[0] and "Bugün gönderilen haber: 2" in metinler[1]
    assert "durduruldu" in metinler[2]
    _, ayar, _ = FA.yukle(ortam / "ayarlar.yml")
    assert ayar["duraklat"] is True and ayar["yasakli_kelimeler"] == ["iddia"]
    assert "# Fenerbahçe haber botu ayarları." in (ortam / "ayarlar.yml").read_text(encoding="utf-8")

    # 4. tur: duraklatılmışken haber gelmez; /devam sonrası yeni haberler gelir
    SahteTelegram.mesajlar = []
    SAYFALAR["https://www.fanatik.com.tr/rss/fb"] = rss([
        ("Fenerbahçe'de teknik direktör açıklaması", "https://www.fanatik.com.tr/hoca", "Yönetim kararını açıkladı.", 1)])
    c = FC.Calisma()
    c.calistir()
    assert SahteTelegram.mesajlar == []
    SahteTelegram.gelen = [_komut("/devam")]
    SAYFALAR["https://www.fanatik.com.tr/rss/fb"] = rss([
        ("Fenerbahçe'ye iddia: yıldız golcü geliyor", "https://www.fanatik.com.tr/iddia", "Transfer iddiası.", 1),
        ("Fenerbahçe'de kaptan konuştu", "https://www.fanatik.com.tr/kaptan", "Kaptan maç öncesi konuştu.", 1)])
    c = FC.Calisma()
    c.calistir()
    metinler = [m["metin"] for m in SahteTelegram.mesajlar]
    assert len(metinler) == 2 and "yeniden başladı" in metinler[0] and "kaptan konuştu" in metinler[1]


def test_baska_kullanici_ve_token_yok(ortam, monkeypatch):
    _eski_haberler()
    SahteTelegram.gelen = [_komut("/start", uid=7)]
    FC.Calisma().calistir()
    SahteTelegram.mesajlar = []
    SahteTelegram.gelen = [_komut("/start", uid=99)]
    FC.Calisma().calistir()
    assert SahteTelegram.mesajlar == [{"sohbet": 99, "metin": "Bu özel bir bottur.", "buton": None}]
    monkeypatch.delenv("FB_TELEGRAM_TOKEN")
    FC.Calisma().calistir()  # token yoksa sessizce çıkar
