"""Botun yerel testleri: ağa çıkmadan, örnek sayfalarla bütün akışı dener."""
import json
import shutil
from pathlib import Path

import pytest

from bot import ayarlar as A
from bot import calistir as C
from bot import kaynak_akakce as AK
from bot import kaynak_trendyol as TY
from bot import komutlar as K
from bot import kurallar as R
from bot.ag import AgHatasi
from bot.durum import Durum
from bot.ortak import gun_no, gunler_once, sayi, tarih_coz, tl
from bot.telegram import firsat_mesaji

KOK = Path(__file__).resolve().parent.parent
BUGUN = gun_no()


def _tarih(gun_once):
    g = str(gunler_once(gun_once, BUGUN))
    return f"{g[6:8]}.{g[4:6]}.{g[:4]}"


# ---------------------------------------------------------------- örnek sayfalar
def ak_liste_html():
    urunler = [
        ("111", "Anker", "Anker PowerCore 20000 mAh Powerbank", "/powerbank/en-ucuz-anker-powercore-fiyati,111.html", "899,00", 35),
        ("222", "Mavi", "Erkek Oversize Kapüşonlu Sweatshirt", "/sweatshirt/en-ucuz-erkek-sweat-fiyati,222.html", "499,00", 40),
        ("333", "Koton", "Kadın Kapüşonlu Sweatshirt", "/sweatshirt/en-ucuz-kadin-sweat-fiyati,333.html", "399,00", 45),
        ("444", "Sony", "Sony Pahalı Kulaklık", "/kulaklik/en-ucuz-sony-fiyati,444.html", "9.999,00", 50),
    ]
    li = "".join(
        f'<li data-pr="{no}" data-mk="{mk}"><a href="{href}" title="{ad}"><img src="//cdn.akakce.com/{no}.jpg">'
        f'<h3 class="pn_v8">{ad}</h3></a><span class="pt_v8">{fiyat} TL</span><i>%{ind}</i> +5 FİYAT</li>'
        for no, mk, ad, href, fiyat, ind in urunler)
    meta = ('<script>var x={"countOfProducts":4,"subCategories":[{"ctCode":10,"ctName":"Elektronik"},'
            '{"ctCode":20,"ctName":"Giyim, Ayakkabı"},{"ctCode":30,"ctName":"Anne, Bebek, Oyuncak"}],'
            '"filters":[{"name":"Cinsiyet","filters":[{"id":"e1","name":"Erkek"},{"id":"k1","name":"Kadın"}]}]};'
            '</script>')
    meta = meta.replace('"filters":[{"name":"Cinsiyet","filters":', '"name":"Cinsiyet","filters":').replace("]}]};", "]};")
    return f"<html><body>{meta}<ul id='APL'>{li}</ul></body></html>"


def ak_urun_html(teklifler, gecmis, ad="Ürün"):
    li = "".join(
        f'<li><a href="{link}"><span class="v_v8"><img alt="{mag}"></span><span class="pn_v8">{ad}</span>'
        f'<span class="pt_v8">{fiyat} TL</span><em class="uk_v8">Ücretsiz kargo</em></a></li>'
        for mag, fiyat, link in teklifler)
    satirlar = "".join(f"<tr><td>{t}</td><td>{f} TL</td><td>-</td><td>%0</td></tr>" for t, f in gecmis)
    return (f"<html><h1>{ad}</h1><ul id=\"PL\">{li}</ul>"
            f"<table class=\"graph_table\"><tbody>{satirlar}</tbody></table></html>")


def ty_urun_html(no, ad, fiyat, liste, puan, yorum, skor, cinsiyet="", bedenler=None, kargo=True):
    varyantlar = [{"value": b, "inStock": s, "price": {"value": fiyat}} for b, s in (bedenler or [])]
    urun = {"id": no, "name": ad, "brand": {"name": ad.split()[0]}, "inStock": True,
            "ratingScore": {"averageRating": puan, "totalCount": yorum},
            "category": {"hierarchy": "Giyim/Sweatshirt" if bedenler else "Elektronik/Aksesuar"},
            "webGender": {"name": cinsiyet} if cinsiyet else {},
            "images": [f"/ty1/prod/{no}/1_org_zoom.jpg"], "variants": varyantlar,
            "merchantListing": {"merchant": {"name": "Örnek Mağaza", "sellerScore": {"value": skor}},
                                "winnerVariant": {"price": {"discountedPrice": {"value": fiyat},
                                                            "sellingPrice": {"value": liste}},
                                                  "freeCargo": kargo, "inStock": True,
                                                  "variantAttributes": [{"attributeName": "Beden"}] if bedenler else []}}}
    return f'<html><script>window["__envoy__SHARED_PROPS"]={json.dumps({"product": urun})};</script></html>'


def ty_arama_json():
    def kart(no, ad, fiyat, liste, puan, yorum, dusuk=None, gun=None):
        k = {"id": no, "name": ad, "brand": ad.split()[0], "url": f"/x/{ad.lower().replace(' ', '-')}-p-{no}",
             "image": f"/ty1/prod/{no}/1_org_zoom.jpg", "freeCargo": True,
             "price": {"current": liste, "discountedPrice": fiyat},
             "ratingScore": {"averageRating": puan, "totalCount": yorum},
             "singlePrice": {"salePriceNumeric": fiyat, "componentType": "DISCOUNTED" if dusuk else "DEFAULT",
                             "priceLabels": {"1": {"name": "lowestPriceDuration", "value": str(gun)}} if dusuk else {}},
             "recommendedRetailPrice": {"lowestRecentPriceNumerized": dusuk} if dusuk else {}}
        return k
    return {"products": [kart(888, "Logitech G102 Oyuncu Mouse", 650, 1200, 4.5, 500, dusuk=1190, gun=30),
                         kart(889, "Bayan Çanta Seti", 300, 900, 4.6, 900, dusuk=880, gun=30),
                         kart(890, "Xiaomi Kulaklık Basit", 400, 450, 3.9, 80)],
            "total": 3}


class Cevap:
    def __init__(self, metin, url, durum=200):
        self.text, self.url, self.status_code = metin, url, durum

    def json(self):
        return json.loads(self.text)


class SahteIstemci:
    def __init__(self):
        self.istekler = []
        self.sayac = {}

    def get(self, url, parametreler=None, **kw):
        self.istekler.append(url)
        if url.startswith(TY.ARAMA):
            return Cevap(json.dumps(ty_arama_json()), url)
        if url.startswith(TY.FILTRELER):
            return Cevap(json.dumps({"aggregation": []}), url)
        if "trendyol.com" in url and "-p-555" in url:
            return Cevap(ty_urun_html(555, "Anker PowerCore 20000 mAh Powerbank", 899, 1399, 4.6, 2000, 9.2), url)
        if "trendyol.com" in url and "-p-777" in url:
            return Cevap(ty_urun_html(777, "Mavi Erkek Oversize Kapüşonlu Sweatshirt", 499, 899, 4.4, 300, 8.9,
                                      cinsiyet="Erkek", bedenler=[("L", True), ("XL", False), ("XXL", True)]), url)
        if "trendyol.com" in url and "-p-888" in url:
            return Cevap(ty_urun_html(888, "Logitech G102 Oyuncu Mouse", 650, 1200, 4.5, 500, 9.0), url)
        if url.startswith(AK.LISTE):
            return Cevap(ak_liste_html(), url)
        if ",111.html" in url:
            return Cevap(ak_urun_html([("Trendyol", "899,00", "https://www.trendyol.com/anker/powercore-p-555?merchantId=9"),
                                       ("Amazon", "950,00", "/c/?amazon")],
                                      [(_tarih(190), "1.499"), (_tarih(100), "1.399"), (_tarih(40), "1.350"),
                                       (_tarih(1), "899")], "Anker PowerCore 20000"), url)
        if ",222.html" in url:
            return Cevap(ak_urun_html([("Trendyol", "499,00", "https://www.trendyol.com/mavi/sweat-p-777")],
                                      [(_tarih(60), "899"), (_tarih(1), "499")], "Erkek Oversize Sweatshirt"), url)
        if url.startswith(AK.OTOMATIK):
            return Cevap(json.dumps({"result": {"groups": [{"items": [
                {"text": "Logitech G102 Oyuncu Mouse", "action": {"type": "p", "url": "/mouse/en-ucuz-g102,999.html"}}]}]}}), url)
        if ",999.html" in url:
            return Cevap(ak_urun_html([("Hepsiburada", "640,00", "https://www.hepsiburada.com/g102-p-HBC0000ABC")],
                                      [(_tarih(200), "1.100"), (_tarih(90), "540"), (_tarih(60), "1.150")],
                                      "Logitech G102"), url)
        if "hepsiburada.com/ara" in url:
            ld = {"@type": "ItemList", "itemListElement": [{"item": {
                "@type": "Product", "name": "Philips Tıraş Makinesi", "url": "https://www.hepsiburada.com/philips-p-HBC00001XYZ",
                "offers": {"price": "1299.90"}, "aggregateRating": {"ratingValue": 4.7, "reviewCount": 1200}}}]}
            return Cevap(f'<script type="application/ld+json">{json.dumps(ld)}</script>', url)
        raise AgHatasi("sahte istemci: tanımsız adres " + url)

    def kapat(self):
        pass


class SahteTelegram:
    def __init__(self, token):
        self.mesajlar = []
        self.fotolar = []
        self.gelenler = [{"update_id": 5, "message": {"chat": {"id": 42, "type": "private"},
                                                     "from": {"first_name": "Kaan"}, "text": "/start"}}]

    def guncellemeler(self, offset=None):
        g, self.gelenler = self.gelenler, []
        return g

    def mesaj(self, sohbet, metin, sessiz=False, buton=None):
        self.mesajlar.append((sohbet, metin))

    def foto(self, sohbet, foto, metin, sessiz=False, buton=None):
        self.fotolar.append((sohbet, foto, metin, buton))

    def komut_menusu(self, komutlar):
        self.menu = komutlar

    def api(self, yontem, **veri):
        return {"getMe": {"username": "kaan_firsat_bot", "first_name": "kaan fırsat"},
                "getWebhookInfo": {"url": "", "pending_update_count": len(self.gelenler)}}.get(yontem, True)


# ---------------------------------------------------------------- birim testleri
def test_sayi_ve_tl():
    assert sayi("1.299,90 TL") == 1299.9
    assert sayi("335.000") == 335000
    assert sayi("4.5") == 4.5
    assert tl(1299.9) == "1.299,90 TL" and tl(2000) == "2.000 TL"
    assert tarih_coz("10 Aralık 2026") == 20261210
    assert tarih_coz("05.11.2026") == 20261105
    assert tarih_coz("Ekim 2026") == 20261015


def test_ayar_komutlari_yorumlari_korur(tmp_path):
    yol = tmp_path / "ayarlar.yml"
    shutil.copy(KOK / "ayarlar.yml", yol)
    belge, ayar, hatalar = A.yukle(yol)
    assert not hatalar
    for komut, arg in [("fiyat", "1.500"), ("beden", "ayakkabi 43 1/3 44"), ("ara", "ekle kamp sandalyesi"),
                       ("yasakla", "kılıf"), ("sessiz", "01:00-07:30"), ("puan", "4,4"), ("magaza", "ekle Amazon")]:
        cevap, degisti = K.isle(komut, arg, belge, ayar, None)
        assert degisti, (komut, cevap)
    A.kaydet(belge, yol)
    metin = yol.read_text(encoding="utf-8")
    assert "# Bundan pahalı ürünler gösterilmez" in metin
    belge, ayar, hatalar = A.yukle(yol)
    assert not hatalar
    assert ayar["en_yuksek_fiyat"] == 1500 and ayar["en_az_puan"] == 4.4
    assert ayar["bedenler"]["ayakkabi"] == ["43 1/3", "44"]
    assert "kamp sandalyesi" in A.tum_aramalar(ayar) and "kılıf" in ayar["yasakli_kelimeler"]
    assert ayar["sessiz_saatler"] == "01:00-07:30" and "Amazon" in ayar["magazalar"]
    cevap, degisti = K.isle("fiyat", "abc", belge, ayar, None)
    assert not degisti and "Fiyat sınırı" in cevap
    cevap, degisti = K.isle("puan", "9", belge, ayar, None)
    assert not degisti and cevap.startswith("⚠️")


def test_bozuk_ayar_dosyasi(tmp_path):
    yol = tmp_path / "ayarlar.yml"
    yol.write_text("en_yuksek_fiyat: [\n  bozuk", encoding="utf-8")
    belge, ayar, hatalar = A.yukle(yol)
    assert belge is None and hatalar and ayar["en_yuksek_fiyat"] == 2000
    yol.write_text("en_yuksek_fiyat: yuz\nen_az_puan: 7\n", encoding="utf-8")
    belge, ayar, hatalar = A.yukle(yol)
    assert len(hatalar) == 2 and ayar["en_yuksek_fiyat"] == 2000


def test_beden_kontrolu():
    b = A.VARSAYILAN["bedenler"]
    d = {"bedenler": [{"deger": "L", "stok": True}, {"deger": "XL", "stok": False}], "kategori": "Giyim/Sweatshirt"}
    assert R.beden_kontrol(d, "Erkek Basic Sweatshirt", b)[0] is False
    assert R.beden_kontrol(d, "Erkek Oversize Sweatshirt", b)[:2] == (True, "L")
    d = {"bedenler": [{"deger": "42", "stok": True}, {"deger": "43 1/3", "stok": True}], "kategori": "Ayakkabı"}
    assert R.beden_kontrol(d, "Adidas Erkek Spor Ayakkabı", b)[:2] == (True, "43 1/3")
    d = {"bedenler": [{"deger": "36/32", "stok": True}], "kategori": "Giyim/Jean"}
    assert R.beden_kontrol(d, "Erkek Slim Jean Pantolon", b)[:2] == (True, "36/32")
    assert R.beden_kontrol({"bedenler": [{"deger": "Tek Ebat", "stok": True}]}, "Powerbank", b)[:2] == (None, "")
    # giyim olmayan ürünlerde kapasite, top numarası gibi seçenekler beden sayılmaz
    d = {"bedenler": [{"deger": "32 GB", "stok": True}, {"deger": "64 GB", "stok": True}],
         "kategori": "Elektronik/Bilgisayar/USB Bellek"}
    assert R.beden_kontrol(d, "SanDisk Ultra 64 GB USB Bellek", b)[:2] == (None, "")
    d = {"bedenler": [{"deger": "4", "stok": True}, {"deger": "5", "stok": True}], "kategori": "Spor/Futbol Topu"}
    assert R.beden_kontrol(d, "Adidas Futbol Topu", b)[:2] == (None, "")
    # kategorisi tanınmasa da harf bedeni olan ürünlerde beden yine aranır
    d = {"bedenler": [{"deger": "M", "stok": True}, {"deger": "XL", "stok": False}], "kategori": "Spor/Fitness"}
    assert R.beden_kontrol(d, "Fitness Eldiveni", b)[0] is False


def test_hepsiburada_bedenleri_ayni_renk():
    from bot import kaynak_hepsiburada as HB
    def v(sku, renk, beden, stok, fiyat):
        return {"sku": sku, "isInStock": stok, "price": fiyat, "url": f"https://www.hepsiburada.com/x-p-{sku}",
                "properties": [{"name": "Renk", "valueObject": {"actualValue": renk}},
                               {"name": "Beden", "valueObject": {"actualValue": beden}}]}
    urun = {"sku": "S1", "variants": [v("S1", "Siyah", "L", True, 500), v("S2", "Siyah", "XL", False, 500),
                                       v("G1", "Gri", "XL", True, 450), v("S3", "Siyah", "2XL", True, 520)]}
    bedenler = {b["deger"]: b for b in HB._bedenler(urun)}
    assert set(bedenler) == {"L", "XL", "2XL"} and bedenler["XL"]["stok"] is False
    durum, metin, eslesen = R.beden_kontrol({"bedenler": list(bedenler.values()), "kategori": "Sweatshirt"},
                                             "Erkek Slim Fit Sweatshirt", A.VARSAYILAN["bedenler"])
    assert durum is True and metin == "2XL" and eslesen[0]["fiyat"] == 520


def test_trendyol_filtre_parametresi_secimi():
    from bot import teshis
    t = {"trendyol_filtre": {"taban_toplam": 82858, "denemeler": [
        {"ad": "dusuk_fiyat", "param": {"lowestPriceDuration": "30"}, "toplam": 82858},
        {"ad": "dusuk_fiyat", "param": {"lpd": "30"}, "toplam": 1914},
        {"ad": "erkek", "param": {"wg": "2"}, "toplam": 221}]}}
    assert teshis.ty_dusuk_fiyat_parametresi(t) == {"lpd": "30"}
    assert teshis.ty_dusuk_fiyat_parametresi({}) is None


def test_giyim_mi():
    assert R.giyim_mi("Strong Surf Olta Kamışı 420 cm Olta Takımı") is False
    assert R.giyim_mi("Erkek Kapüşonlu Sweatshirt") is True
    assert R.giyim_mi("Anker Powerbank", "Elektronik/Aksesuar") is False
    assert R.giyim_mi("Basic Tee", "Giyim/T-Shirt") is True
    assert R.giyim_mi("Olta Kamışı", "Spor & Outdoor/Balıkçılık/Olta Kamışı") is False
    assert R.giyim_mi("Sneaker", "Ayakkabı/Sneaker") is True
    assert R.giyim_mi("Herhangi", "", moda=True) is True


def test_cinsiyet_ve_yasakli():
    ayar = A.VARSAYILAN
    assert R.on_suzgec("Kadın Kapüşonlu Sweatshirt", ayar) == "kadın ürünü"
    assert R.on_suzgec("Erkek & Kadın Unisex Sweatshirt", ayar) is None
    assert R.on_suzgec("Erkek Çocuk Mont", ayar) == "çocuk ürünü"
    assert R.on_suzgec("Mat Ruj Seti", ayar).startswith("yasaklı")
    assert R.on_suzgec("Basic Sweatshirt", ayar, "Kadın") == "Kadın ürünü"
    assert R.on_suzgec("Small Item Bag Unisex Spor Çanta", ayar, "Kadın") is None
    assert R.on_suzgec("Anker Powerbank", ayar) is None


def test_gecmis_ozeti_ve_sifreleme(tmp_path):
    d = Durum(tmp_path, "abc:token").yukle()
    d.fiyat_kaydet("ty:1", 1000, gunler_once(100, BUGUN))
    d.fiyat_kaydet("ty:1", 800, gunler_once(50, BUGUN))
    d.fiyat_kaydet("ty:1", 1000, gunler_once(49, BUGUN))
    d.fiyat_kaydet("ty:1", 600, BUGUN)
    g = d.gecmis_ozeti("ty:1", 183, BUGUN, haric_bugun=True)
    assert g["en_dusuk"] == 800 and g["ortanca"] == 1000 and 95 <= g["kapsam"] <= 101
    g2 = d.gecmis_ozeti("ty:1", 183, BUGUN)
    assert g2["en_dusuk"] == 600
    d.sahip_ata(42)
    d.kaydet()
    d2 = Durum(tmp_path, "abc:token").yukle()
    assert d2.sahip() == 42
    assert Durum(tmp_path, "baska").yukle().sahip() is None
    d2.gonderildi("ty:1", 600, BUGUN)
    assert d2.daha_once_gonderildi("ty:1", 600, BUGUN)
    assert not d2.daha_once_gonderildi("ty:1", 500, BUGUN)


def test_akakce_cozumleyiciler():
    l = AK.liste_cozumle(ak_liste_html())
    assert len(l["urunler"]) == 4 and l["toplam"] == 4
    assert l["urunler"][0]["fiyat"] == 899 and l["urunler"][0]["indirim"] == 35
    assert ("20", "Giyim, Ayakkabı") in l["kategoriler"] and ("e1", "Erkek") in l["cinsiyetler"]
    d = AK.urun_cozumle(ak_urun_html([("Trendyol", "899,00", "https://www.trendyol.com/x-p-1")],
                                     [("01.06.2026", "1.499"), ("09.12.2026", "899")]))
    assert d["teklifler"][0]["magaza"] == "Trendyol" and d["teklifler"][0]["kargo_bedava"]
    assert d["gecmis"] == [(20260601, 1499.0), (20261209, 899.0)]
    assert AK.eslesme_puani("Logitech G102 Oyuncu Mouse", "Logitech G102 Lightsync", "Logitech") >= 0.6
    assert AK.eslesme_puani("Logitech G102 Mouse", "Logitech G305 Mouse", "Logitech") == 0


def test_mesaj_bicimi():
    aday = {"magaza": "Trendyol", "ad": "Anker \"PowerCore\" & Şarj", "url": "https://www.trendyol.com/x-p-1"}
    sonuc = {"indirim": 36, "fiyat": 899, "normal_fiyat": 1399, "kargo_bedava": True, "puan": 4.6, "yorum": 2000,
             "satici": "Anker Resmi", "satici_puani": 9.2, "kanit_tam": True, "piyasanin_en_ucuzu": True,
             "kanit": {"etiket": "Akakçe: piyasadaki son 6 ayın en ucuzu"}, "notlar": ["kuponla 849 TL"], "beden": ""}
    metin, buton = firsat_mesaji(aday, sonuc, A.VARSAYILAN)
    assert "\"PowerCore\" &amp; Şarj" in metin and "899 TL" in metin and "(normalde ~1.400 TL)" in metin
    assert len(metin) < 1000 and buton[1].startswith("https://")


# ---------------------------------------------------------------- uçtan uca
@pytest.fixture
def ortam(tmp_path, monkeypatch):
    shutil.copy(KOK / "ayarlar.yml", tmp_path / "ayarlar.yml")
    monkeypatch.setattr(C, "VERI", tmp_path / "veri")
    monkeypatch.setattr(C, "AYAR_DOSYASI", tmp_path / "ayarlar.yml")
    monkeypatch.setattr(C, "DURUM_MD", tmp_path / "durum.md")
    monkeypatch.setattr(C, "Istemci", SahteIstemci)
    monkeypatch.setattr(C, "Telegram", SahteTelegram)
    monkeypatch.setenv("TELEGRAM_TOKEN", "123:abc")
    monkeypatch.setenv("OLAY", "schedule")
    monkeypatch.setattr("time.sleep", lambda s: None)
    return tmp_path


def test_uctan_uca(ortam):
    c = C.Calisma()
    c.calistir()
    c.durum.kaydet()
    tg = c.tg
    assert c.sahip == 42
    assert any("Merhaba Kaan" in m for _, m in tg.mesajlar)
    adlar = [f[2] for f in tg.fotolar]
    assert any("Anker PowerCore" in m for m in adlar), c.red
    assert any("Oversize" in m and "Bedenin stokta: L" in m for m in adlar), c.red
    assert not any("Kadın" in m for m in adlar)
    assert not any("Logitech" in m for m in adlar)          # Akakçe geçmişi daha ucuzunu gösteriyor
    anker = next(m for m in adlar if "Anker" in m)
    assert "Son 6 ayın en düşük fiyatı" in anker and "Şu an piyasadaki en ucuz fiyat" in anker
    assert any("İlk taramayı bitirdim" in m for _, m in tg.mesajlar)
    assert (ortam / "veri" / "teshis.json").exists() and (ortam / "durum.md").exists()
    # ikinci tur: aynı fırsatlar tekrar gönderilmez, komut işlenir
    c2 = C.Calisma()
    c2.tg.gelenler = [{"update_id": 6, "message": {"chat": {"id": 42, "type": "private"}, "text": "/fiyat 1000"}}]
    c2.calistir()
    assert any("Fiyat sınırı: 1.000 TL" in m for _, m in c2.tg.mesajlar)
    assert not c2.tg.fotolar
    assert "en_yuksek_fiyat: 1000" in (ortam / "ayarlar.yml").read_text(encoding="utf-8")
