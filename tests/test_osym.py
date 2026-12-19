"""ÖSYM KPSS tercih kılavuzu testleri. Tablolar ÖSYM biçiminde uydurma satırlardır, profil de uydurmadır."""
import re
from datetime import date, timedelta

import pytest

from ilan import calistir as C, osym as O
from ilan.profil import Profil, guncelle

BUGUN = date.today()
BILGI = ("puan=71,5 boy=178 kilo=95 dogum=05.05.2005 il=Adana cinsiyet=erkek ehliyet=B askerlik=tecilli "
         "universite=orgun belge=yok")


def profil(**ek):
    p = Profil()
    assert guncelle(p, BILGI)[1] == []
    for k, v in ek.items():
        setattr(p, k, v)
    return p


def satir(kod, kurum, ist, unvan, il, ilce, adet, nit, tes="MERKEZ", sinif="", derece=""):
    """pypdf'in düzenli (layout) metnine benzeyen bir tablo satırı."""
    return (f"  {kod}          {kod[-5:]}       {kurum:<46}{ist:<30}{unvan:<26}{il:<17}{ilce:<15}{tes:<10}"
            f"{sinif:<5}{derece:<5}{adet:<6}" + "  ".join(nit))


BASLIK = ["                     TABLO-1. Ortaöğretim Mezunlarının Tercihleri Arasında Gösterebileceği Kadro ve Pozisyonlar",
          " ÖSYM KODU    SBB KAYIT NO      KURUM ADI          İSTİHDAM ŞEKLİ      KADRO-ÜNVANI    İL    İLÇE    ADET  Nit1",
          "                                                                                          SINIFI"]
TABLO = "\n".join(BASLIK + [
    satir("102010101", "ÖRNEK ÜNİVERSİTESİ", "SÖZLEŞMELİ PERSONEL", "DESTEK PERSONELİ", "ADANA", "MERKEZ", 12,
          ["2001", "6262", "7348"]),
    satir("102010108", "ÖRNEK ÜNİVERSİTESİ", "SÖZLEŞMELİ PERSONEL", "DESTEK PERSONELİ", "MERSİN", "TÜM İLÇELER", 2,
          ["2001", "6514", "7302", "7348"]),
    satir("102010115", "ÖRNEK ÜNİVERSİTESİ", "SÖZLEŞMELİ PERSONEL", "DESTEK PERSONELİ", "VAN", "MERKEZ", 3,
          ["1103", "2001", "7348"]),
    satir("102010122", "DENEME SU İŞLERİ GENEL MÜDÜRLÜĞÜ", "SÖZLEŞMELİ PERSONEL", "DESTEK PERSONELİ", "VAN",
          "MERKEZ", 1, ["2001", "6251", "7347", "7348"]),
    satir("102010129", "DENEME GELİR İDARESİ BAŞKANLIĞI", "MEMUR", "HİZMETLİ", "ANKARA", "", 4, ["2001", "7325"],
          sinif="YH", derece="11"),
    satir("102010136", "DENEME DEMİRYOLU A.Ş. GENEL MÜDÜRLÜĞÜ", "KİT SÖZLEŞMELİ PERSONEL", "TEKNİSYEN", "HATAY",
          "TÜM İLÇELER", 5, ["2086", "7300", "7368"], tes="TAŞRA"),
    "                                 ÖRNEK KAMU GÖZETİMİ, MUHASEBE VE",
    satir("102010143", "DENETİM KURUMU", "MEMUR", "ŞOFÖR", "ANKARA", "", 2, ["2001", "6506", "7302"],
          sinif="GİH", derece="12"),
    satir("102010150", "DENEME CEZA İNFAZ KURUMU", "MEMUR", "İNFAZ VE KORUMA MEMURU", "SİVAS", "MERKEZ", 6,
          ["1101", "2001", "7771"], sinif="GİH", derece="10"),
    satir("102010157", "DENEME ADLİYESİ", "MEMUR", "İCRA MEMURU", "MERSİN", "MERKEZ", 1, ["2001", "7315"],
          sinif="GİH", derece="10"),
    "*Aranan Nitelikleri mutlaka okuyunuz.",
    "   1",
])
OZEL = """Kodu Nitelik Adı
1101 Cinsiyeti erkek olmak.
1103 Cinsiyeti kadın olmak.
6251 MEB onaylı Doğalgaz Kalorifer Ateşçiliği Sertifikası sahibi olmak.
6262 Bakınız: Başvurma Özel Şartları - Temizlik
6506 B Sınıfı Sürücü Belgesi sahibi olmak.
6514 D Sınıfı Sürücü Belgesi sahibi olmak.
7300 Bu kadro/pozisyonda vardiya sistemi uygulanmaktadır.
7302 Bakınız: Başvurma Özel Şartları - Şoför
7315 Bakınız: Başvurma Özel Şartları - İcra Memuru
7325 Bakınız: Başvurma Özel Şartları - Gelir İdaresi Başkanlığı
7347 Bakınız: Başvurma Özel Şartları - Kaloriferci
7348 Bakınız: Başvurma Özel Şartları - Destek Personeli
7368 Bakınız: Başvurma Özel Şartları - T.C. Devlet Demiryolları Taşımacılık A.Ş. Genel Müdürlüğü
7771 Bakınız: Başvurma Özel Şartları (6191 Sayılı Kanun)-İnfaz ve Koruma Memuru"""
NITELIK = """NİTELİK KODU ÖĞRENİM KOŞULLARI
2001 Ortaöğretim Kurumlarının herhangi bir alanından mezun olmak.
2086 Ortaöğretim Kurumlarının Raylı Sistemler Teknolojisi Alanından mezun olmak."""
SON = BUGUN + timedelta(days=5)
AY = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def yazi(t):
    return f"{t.day} {AY[t.month - 1]} {t.year}"


GENEL = f"""KPSS-2099/2 TERCİH KILAVUZU
1.5 İlgili Yönetmelik hükümleri çerçevesinde yapılan merkezi yerleştirme sonucu B grubuna ait herhangi bir kadro
veya pozisyona yerleştirilen adaylar, daha sonraki personel alımları için yerleştirmelerine esas alınan puanla
başvuruda bulunamazlar.
3.1 Adaylar tercihlerini {BUGUN.day}-{yazi(SON)} tarihleri arasında internet yoluyla ÖSYM’ye gönderebileceklerdir.
İnternetten tercih gönderme işlemleri {yazi(SON)} günü, saat 23.59’da sona erecektir.
3.4 Tercih yapmak istediğiniz kadro ve pozisyonları belirleyiniz ve 30’u geçmemek üzere istek sıranıza göre yazınız.
ÖSYM tarafından yerleştirilen adaylar, başka bir sınav veya mülakat yapılmaksızın doğrudan atanacaklardır.
2. BAŞVURMA ÖZEL ŞARTLARI
2.4. DESTEK PERSONELİ (7348)
Destek Personeli pozisyonlarından;
a) “6262: Bakınız: Başvurma Özel Şartları - Temizlik” şartı istenen pozisyona atanacak adaylar, kurumlarında
öncelikli olarak temizlik hizmetlerinde görevlendirilecektir.
b) Sürücü belgesi şartı istenen pozisyona atanacak adaylar, kurumlarında öncelikli olarak şoförlük
hizmetlerinde görevlendirilecektir.
2.9. GELİR İDARESİ BAŞKANLIĞI (7325)
Gelir İdaresi Başkanlığının kadrolarını tercih edecek adayların, atandıkları yerlerde fiilen 2
yıl görev yapma zorunluluğunu göz önünde bulundurmaları gerekmektedir.
2.11. İCRA MEMURU (7315)
İcra Memuru kadrolarına atanacakların başvuru tarihi itibarıyla 30 yaşını doldurmamış olmaları gerekmektedir.
3. DİĞER HUSUSLAR
3.1. Örnek: 40 yaşını doldurmamış olmaları gerekmektedir.
"""
TABAN = "\n".join([
    "KPSS-2099/2 Yerleştirme Sonuçlarına İlişkin En Küçük ve En Büyük Puanlar (Ortaöğretim)",
    " 102010101     ÖRNEK ÜNİVERSİTESİ / ADANA / MERKEZ        DESTEK PERSONELİ     12    12    0    70,12345   88,50000",
    " 102010129     DENEME GELİR İDARESİ BAŞKANLIĞI / ANKARA    HİZMETLİ             4     4    0    93,00000   95,10000",
    " 102010143     ÖRNEK KAMU GÖZETİMİ / ANKARA               ŞOFÖR                2     0    2    -          -",
])


def kayit_yap():
    kayit = {"donem": "2099/2", "url": "https://osym.gov.tr/k", "tablo": "https://dokuman.osym.gov.tr/t1.pdf",
             **O.tercih_tarihleri(GENEL)}
    satirlar = O.tablo_coz(TABLO)
    anlam = {**O.kod_anlamlari(NITELIK), **O.kod_anlamlari(OZEL)}
    genel = O.genel_kodlar(anlam)
    acik = [s for s in satirlar if genel & set(s.nit)]
    kayit.update({"toplam_kod": len(satirlar), "toplam_kadro": sum(s.adet for s in satirlar),
                  "genel_kadro": sum(s.adet for s in acik), "genel": sorted(genel),
                  "satirlar": [s.liste() for s in acik], "anlam": anlam, "kural": O.ozel_kurallar(GENEL),
                  "gorev": O.gorevler(GENEL), "uyari": O.genel_uyarilar(GENEL)})
    return kayit


# ---------------------------------------------------------------- okuma
def test_tablo_satirlari_ve_bolunmus_kurum_adi():
    satirlar = {s.kod: s for s in O.tablo_coz(TABLO)}
    assert len(satirlar) == 9
    s = satirlar["102010101"]
    assert (s.kurum, s.ist, s.unvan, s.il, s.ilce, s.adet, s.nit) == (
        "ÖRNEK ÜNİVERSİTESİ", "SÖZLEŞMELİ PERSONEL", "DESTEK PERSONELİ", "ADANA", "MERKEZ", 12, ["2001", "6262", "7348"])
    assert satirlar["102010129"].ilce == "" and satirlar["102010129"].adet == 4          # memur: sınıf ve derece atlanır
    assert satirlar["102010136"].ist == "KİT SÖZLEŞMELİ PERSONEL" and satirlar["102010136"].ilce == "TÜM İLÇELER"
    assert satirlar["102010143"].kurum == "ÖRNEK KAMU GÖZETİMİ, MUHASEBE VE DENETİM KURUMU"   # üst satırdaki parça


def test_kod_anlamlari_kurallar_ve_tarihler():
    anlam = O.kod_anlamlari(OZEL)
    assert anlam["6506"] == "B Sınıfı Sürücü Belgesi sahibi olmak." and O.genel_kodlar(O.kod_anlamlari(NITELIK)) == {"2001"}
    assert O.genel_kodlar({}) == {"2001"}
    kural = O.ozel_kurallar(GENEL)
    assert kural["7325"] == {"yil": 2} and kural["7315"] == {"yas_ust": 30} and "7348" in kural
    assert O.gorevler(GENEL) == {"6262": "temizlik", "ehliyet": "şoförlük"}
    assert O.genel_uyarilar(GENEL) == {"tercih_sayisi": 30, "puan_kullanilir": True, "mulakat_yok": True}
    t = O.tercih_tarihleri(GENEL)
    assert t["son"] == SON.isoformat() and t["saat"] == "23:59" and t["bas"] == SON.replace(day=BUGUN.day).isoformat()
    tab = O.taban_coz(TABAN)
    assert tab["102010101"] == [70.12345, 88.5, 12, 12] and tab["102010143"] == [None, None, 0, 2]


def test_liste_ve_belgeler():
    liste = ('<a href="/kpss-20992-tercih">17 Aralık 2099 KPSS-2099/2: Bazı Kamu Kurum ve Kuruluşlarının Kadro ve '
             'Pozisyonlarına Yerleştirme Yapmak İçin Tercih Kılavuzu ve Tablolar</a>'
             '<a href="/kpss-20992-tercih">KPSS-2099/2 tekrar</a>'
             '<a href="/kpss-20995">2 Mayıs 2099 KPSS-2099/5: Sağlık Bakanlığının Sözleşmeli Pozisyonlarına '
             'Yerleştirme Yapmak İçin Tercih Kılavuzu ve Tablolar</a><a href="/x">EKPSS duyurusu</a>')
    d = O.liste_coz(liste, "kilavuz")
    assert [(x.kod, x.tarih, x.genel_mi) for x in d] == [("2099/2", date(2099, 12, 17), True),
                                                         ("2099/5", date(2099, 5, 2), False)]
    assert d[0].url == "https://osym.gov.tr/kpss-20992-tercih"
    sayfa = ('<a href="https://dokuman.osym.gov.tr/g.pdf">Genel Bilgiler</a>'
             '<a href="/t1.pdf">TABLO-1. Ortaöğretim Mezunlarının Tercihleri Arasında Gösterebileceği Kadro</a>'
             '<a href="/t2.pdf">TABLO-2. Ön Lisans Mezunlarının Tercihleri Arasında</a>'
             '<a href="/o.pdf">Özel Koşullar</a><a href="/n.pdf">Ortaöğretim Mezunları İçin Nitelik Kodları</a>'
             '<a href="/m.pdf">KPSS-2099/2 Yerleştirme Sonuçlarına İlişkin En Küçük ve En Büyük Puanlar '
             '(ORTAÖĞRETİM)</a><a href="/m2.pdf">... En Küçük ve En Büyük Puanlar (LİSANS)</a>')
    b = O.belgeler(sayfa, "https://osym.gov.tr/k")
    assert b == {"genel": "https://dokuman.osym.gov.tr/g.pdf", "tablo": "https://osym.gov.tr/t1.pdf",
                 "ozel": "https://osym.gov.tr/o.pdf", "nitelik": "https://osym.gov.tr/n.pdf",
                 "taban": "https://osym.gov.tr/m.pdf"}


# ---------------------------------------------------------------- süzme ve mesaj
def test_profile_gore_suzme():
    kayit = kayit_yap()
    assert {x[0] for x in kayit["satirlar"]} == {"102010101", "102010108", "102010115", "102010122", "102010129",
                                                 "102010143", "102010150", "102010157"}   # bölüm şartlı TCDD yok
    uyanlar, elenen = O.degerlendir(kayit, profil())
    u = {x.satir.kod: x for x in uyanlar}
    assert set(u) == {"102010101", "102010129", "102010143", "102010150", "102010157"}
    assert elenen == {"ehliyet": 2, "cinsiyet": 3, "belge": 1}
    assert u["102010101"].gorev == "temizlik" and u["102010129"].notlar == ["atandığın yerde 2 yıl çalışma zorunluluğu"]
    assert u["102010150"].kontrol and u["102010150"].oncelik == "cezaevi"
    yasli, _ = O.degerlendir(kayit, profil(dogum=date(BUGUN.year - 40, 1, 1)))
    assert "102010157" not in {x.satir.kod for x in yasli}                     # 30 yaş sınırı
    kadin, e2 = O.degerlendir(kayit, profil(cinsiyet="kadin", ehliyet={"de"}))
    assert {"102010115", "102010108"} <= {x.satir.kod for x in kadin} and "102010150" not in {x.satir.kod for x in kadin}
    assert e2 == {"cinsiyet": 6, "belge": 1}                                    # DE ehliyeti D isteyeni de karşılar


def test_kilavuz_mesaji():
    mesajlar = O.kilavuz_mesajlari(kayit_yap(), profil(), [{"donem": "2099/1", "en_dusuk": 90.1, "ortanca": 93.07,
                                                            "kod": 25}], BUGUN)
    metin, butonlar = mesajlar[0]
    assert butonlar[1][1] == "https://dokuman.osym.gov.tr/t1.pdf" and all(b is None for _, b in mesajlar[1:])
    assert "KPSS-2099/2" in metin and "5 gün kaldı" in metin and "en fazla 30 tercih" in metin
    assert "Sınav ya da mülakat yok" in metin and "bu puanla sonraki alımlara başvuramazsın" in metin
    assert "Cezaevi kadrosu var" in metin and "KPSS-2099/1 en düşük 90,10, ortanca 93,07" in metin
    assert "Senin puanın: <b>71,5</b>" in metin
    yakin = metin.index("Sana yakın")
    assert metin.index("<code>102010101</code>") > yakin and "Destek Personeli (temizlik)" in metin
    assert metin.index("<code>102010157</code>") > yakin                        # Mersin yakın sayılır
    assert "🔎 Özel şartı var" in metin and "İnfaz ve Koruma Memuru" in metin
    assert metin.index("<code>102010129</code>") > metin.index("Sana uyan diğer kadrolar") and "memur" in metin
    assert "<code>102010108</code>" not in metin                               # D ehliyeti yok


def test_uzun_liste_bolunur():
    kayit = kayit_yap()
    ornek = kayit["satirlar"][0]
    kayit["satirlar"] = [[f"10201{n:04d}", *ornek[1:4], il, *ornek[5:]] for n, il in
                         enumerate(["VAN", "ERZURUM", "KARS", "EDİRNE", "İZMİR", "SAMSUN"] * 20)]
    mesajlar = O.kilavuz_mesajlari(kayit, profil(), (), BUGUN)
    assert len(mesajlar) >= 3 and all(len(m) <= O.MESAJ_SINIRI for m, _ in mesajlar)
    assert sum(m.count("<code>") for m, _ in mesajlar) == 120 and "(devamı)" in mesajlar[1][0]
    assert "Adana ve çevresinde sana uyan kadro yok" in mesajlar[0][0]


def test_sonuc_mesaji_ve_gecmis_ozeti():
    kayit = kayit_yap()
    tab = O.taban_coz(TABAN)
    metin = O.sonuc_mesajlari(kayit, tab, profil())[0][0]
    assert "en düşük taban <b>70,12</b>" in metin and "1 tanesinin tabanı puanının altında kaldı" in metin
    assert "taban 70,12" in metin and "Boş kalan (kimsenin yerleşmediği) 1 kod" in metin
    gecmis = {"2099/2": O.gecmis_kaydi(kayit, tab)}
    assert O.son_gecmis(gecmis, "2100/1") == ["2099/2"] and O.son_gecmis(gecmis, "2099/2") == []
    assert O.gecmis_ozeti(gecmis, ["2099/2"], profil()) == [{"donem": "2099/2", "en_dusuk": 70.12345,
                                                             "ortanca": 81.56, "kod": 2}]


# ---------------------------------------------------------------- uçtan uca
class SahteTg:
    def __init__(self):
        self.gelen, self.giden, self.n = [], [], 0

    def yaz(self, metin, sid=42):
        self.n += 1
        self.gelen.append({"update_id": self.n, "message": {"chat": {"id": sid, "type": "private"}, "text": metin,
                                                            "from": {"first_name": "Deneme"}}})

    def guncellemeler(self, offset=None):
        g, self.gelen = self.gelen, []
        return g

    def api(self, yontem, **v):
        self.giden.append(v)

    def komut_menusu(self, m):
        pass


class SahteAg:
    """Sayfalar ve 'PDF'ler (düz metin) bellekten gelir."""

    def __init__(self, yayin):
        self.sayfalar = {
            O.KILAVUZ_LISTESI: (f'<a href="/k20992">{yazi(yayin)} KPSS-2099/2: Bazı Kamu Kurum ve Kuruluşlarının '
                                'Kadro ve Pozisyonlarına Yerleştirme Yapmak İçin Tercih Kılavuzu ve Tablolar</a>'),
            O.SAYISAL_LISTESI: "<p>henüz yok</p>",
            "https://osym.gov.tr/k20992": ('<a href="/g.pdf">Genel Bilgiler</a><a href="/t1.pdf">TABLO-1. Ortaöğretim '
                                           'Mezunlarının Tercihleri Arasında Gösterebileceği Kadro ve Pozisyonlar</a>'
                                           '<a href="/o.pdf">Özel Koşullar</a>'
                                           '<a href="/n.pdf">Ortaöğretim Mezunları İçin Nitelik Kodları</a>'),
        }
        self.dosyalar = {"https://osym.gov.tr/g.pdf": GENEL, "https://osym.gov.tr/t1.pdf": TABLO,
                         "https://osym.gov.tr/o.pdf": OZEL, "https://osym.gov.tr/n.pdf": NITELIK,
                         "https://osym.gov.tr/m.pdf": TABAN}
        self.istek = 0

    def sayfa(self, url, **kw):
        self.istek += 1
        return self.sayfalar[url]

    def dosya(self, url):
        self.istek += 1
        return self.dosyalar[url].encode()

    def kapat(self):
        pass


@pytest.fixture
def osym_ortam(monkeypatch, tmp_path):
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    monkeypatch.setattr(C, "kurum_kaynaklari", lambda: [])
    monkeypatch.setattr(C, "Iskur", lambda: None)
    monkeypatch.setattr(C, "IlanGov", lambda: None)
    monkeypatch.setattr(C.Calisma, "tara", lambda self: None)
    monkeypatch.setattr(O, "pdf_yazi", lambda icerik, duzen=True: icerik.decode())
    tg = SahteTg()
    ag = SahteAg(BUGUN - timedelta(days=2))

    def tur():
        c = C.Calisma(veri=tmp_path, ag=ag, tg=tg, token="GIZLI")
        c.calistir()
        return c
    tg.yaz("/start")
    tg.yaz(BILGI)
    return ag, tg, tur


def test_kilavuz_bir_kez_gonderilir_sonuclar_cikinca_tabanlar_gelir(osym_ortam, monkeypatch, capsys):
    ag, tg, tur = osym_ortam
    tur()
    kilavuz = [g for g in tg.giden if "TERCİH KILAVUZU" in g["text"]]
    assert len(kilavuz) == 1 and "<code>102010101</code>" in kilavuz[0]["text"]
    assert kilavuz[0]["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://osym.gov.tr/k20992"
    tg.giden.clear()
    istek = ag.istek
    tur()
    assert tg.giden == [] and ag.istek == istek                                # üç saat dolmadan ÖSYM'ye gidilmez
    monkeypatch.setattr(O, "BAKIS_ARALIGI", 0)
    tur()
    assert tg.giden == []                                                      # aynı kılavuz ikinci kez gelmez
    ag.sayfalar[O.SAYISAL_LISTESI] = ('<a href="/s20992">7 Ocak 2100 KPSS-2099/2: Bazı Kamu Kurum ve Kuruluşların '
                                      'Kadro ve Pozisyonlarına Yerleştirme Sonuçlarına İlişkin Sayısal Bilgiler</a>')
    ag.sayfalar["https://osym.gov.tr/s20992"] = ('<a href="/m.pdf">KPSS-2099/2 Yerleştirme Sonuçlarına İlişkin En '
                                                 'Küçük ve En Büyük Puanlar (ORTAÖĞRETİM)</a>')
    tur()
    assert len(tg.giden) == 1 and "SONUÇLARI: TABAN PUANLAR" in tg.giden[0]["text"]
    tg.giden.clear()
    tur()
    assert tg.giden == []                                                      # sonuç da bir kez gelir
    tg.yaz("/kpss")
    tur()
    assert "TERCİH KILAVUZU" in tg.giden[0]["text"]                           # tercih açıkken liste yeniden gelir
    kayit = re.sub(r"\[\d\d:\d\d:\d\d\]", "", capsys.readouterr().err)
    assert "KPSS-2099/2: lise tablosunda 9 satır" in kayit
    for gizli in ("71", "178", "95", "Adana", "ÖRNEK", "Temizlik", "tecilli"):
        assert gizli not in kayit                                              # herkese açık kayda kişisel bilgi düşmez


def test_eski_kilavuz_ve_tercihi_bitmis_kilavuz_gonderilmez(osym_ortam, monkeypatch):
    ag, tg, tur = osym_ortam
    ag.sayfalar[O.KILAVUZ_LISTESI] = ag.sayfalar[O.KILAVUZ_LISTESI].replace(
        yazi(BUGUN - timedelta(days=2)), yazi(BUGUN - timedelta(days=O.YENI_SINIR + 5)))
    tur()
    assert not [g for g in tg.giden if "TERCİH KILAVUZU" in g["text"]]
    monkeypatch.setattr(O, "BAKIS_ARALIGI", 0)
    ag.sayfalar[O.KILAVUZ_LISTESI] = ag.sayfalar[O.KILAVUZ_LISTESI].replace("KPSS-2099/2", "KPSS-2099/3")
    ag.dosyalar["https://osym.gov.tr/g.pdf"] = GENEL.replace(yazi(SON), yazi(BUGUN - timedelta(days=1)))
    ag.sayfalar[O.KILAVUZ_LISTESI] = ag.sayfalar[O.KILAVUZ_LISTESI].replace(
        yazi(BUGUN - timedelta(days=O.YENI_SINIR + 5)), yazi(BUGUN - timedelta(days=9)))
    c = tur()
    assert not [g for g in tg.giden if "TERCİH KILAVUZU" in g["text"]]
    assert c.durum.v["osym"]["donem"]["2099/3"]["durum"] == "gecmis"
    tg.yaz("/kpss")
    tur()
    assert "tercihi açık bir KPSS merkezi ataması yok" in tg.giden[-1]["text"]


def test_osym_okunamazsa_bot_durmaz(osym_ortam):
    ag, tg, tur = osym_ortam
    ag.sayfalar.pop(O.KILAVUZ_LISTESI)
    c = tur()
    assert c.durum.v["kaynak"]["osym"]["ilk_hata"] and "son" not in c.durum.v["osym"]   # sonraki turda yeniden denenir
    assert any("Kaydettim" in g["text"] for g in tg.giden)
