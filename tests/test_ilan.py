"""İlan botu testleri (örnek sayfalar ve sahte Telegram ile). Buradaki profil uydurmadır."""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from bot.ortak import TR_SAAT
from bot.telegram import TelegramHatasi
from ilan import asker, calistir as C, kaynaklar as N, mesaj as M
from ilan.durum import Durum
from ilan.kurallar import boy_kilo_sartlari, ehliyet_siniflari, ilani_degerlendir, secim_yontemi
from ilan.metin import maddeler, son_basvuru, tarihler, temiz_url
from ilan.profil import Profil, guncelle
from ilan.sartlar import Ilan, baslik_kadrosu, duyuru_coz, il_kontenjani, ilan_gov_coz, taban_oku

BUGUN = date.today()
SON = BUGUN + timedelta(days=12)
SON_YAZI = f"{SON:%d.%m.%Y}"
BILGI = ("puan=71,5 boy=178 kilo=95 dogum=05.05.2005 il=Adana cinsiyet=erkek ehliyet=B askerlik=tecilli "
         "universite=orgun belge=yok")


def profil(**ek):
    p = Profil()
    assert guncelle(p, BILGI)[1] == []
    for k, v in ek.items():
        setattr(p, k, v)
    return p


def sayfa(govde, baslik="Örnek Üniversitesi Sözleşmeli Personel Alım İlanı", kurum="ÖRNEK ÜNİVERSİTESİ", sehir="BURSA"):
    return (f"<html><body><h1>{baslik}</h1><div>İlan Metni |</div>{govde}<div>İlan Bilgileri</div>"
            f"<div>İlan Sahibi</div><div>{kurum}</div><div>Şehir</div><div>{sehir}</div></body></html>")


def tablo(satirlar):
    return "<table>" + "".join("<tr>" + "".join(f"<td>{h}</td>" for h in s) + "</tr>" for s in satirlar) + "</table>"


GENEL = ("<p>1) Erkek adaylar için askerlik hizmetini yapmış, muaf ya da ertelenmiş olmak.</p>"
         "<p>2) Son başvuru tarihi itibarıyla 18 yaşını tamamlamış ve 35 yaşını doldurmamış olmak.</p>"
         f"<p>Başvurular 01.01.2026 tarihinde başlayıp</p><p>Son başvuru tarihi: {SON_YAZI} - 13.00</p>"
         "<p>Yazılı ve sözlü sınav yapılmaksızın KPSS puan sıralamasına göre yerleştirilir.</p>")
BASLIK = ["Kod", "Pozisyon", "Adet", "Cinsiyet", "KPSS Puan Türü", "Aranan Nitelikler"]
LISE = "- Ortaöğretim (lise ve dengi) mezunu olmak. - 2026 KPSS (P94) en az 60 puan almış olmak."


def degerlendir(satirlar, genel=GENEL, p=None, **kw):
    i = ilan_gov_coz(sayfa(tablo([BASLIK] + satirlar) + genel, **kw), "1", "https://x/1")
    return {k.ad: s for k, s in ilani_degerlendir(i, p or profil())}, i


# ---------------------------------------------------------------- tarih ve metin
@pytest.mark.parametrize("satir, gun, saat", [
    ("Başvurular 14.12.2026 – 29.12.2026 tarihleri arasında yapılacaktır.", date(2026, 12, 29), None),
    ("Başvurular, 14 Aralık 2026 - 25 Aralık 2026 tarihleri arasında alınır.", date(2026, 12, 25), None),
    ("Başvuru 23 Kasım – 07 Aralık 2026 (saat 23.59’a kadar) tarihleri arasında yapılacaktır.", date(2026, 12, 7), "23:59"),
    ("Son Başvuru Tarihi ve Saati : 23.12.2026 - 13.00", date(2026, 12, 23), "13:00"),
    ("Başvurular 08/12/2026 tarihinde saat 09.00'da başlayacak olup, 22/12/2026 tarihinde saat 13:00'te sona erecektir.",
     date(2026, 12, 22), "13:00"),
    ("alım ilanının başvuru süresi 18 Aralık 2026 tarihi saat 16.00’ya kadar uzatılmıştır.", date(2026, 12, 18), "16:00"),
    ("Nihai başvurular 16-21 Aralık 2026 tarihleri arasında yapılır.", date(2026, 12, 21), None),
])
def test_son_basvuru(satir, gun, saat):
    assert son_basvuru([satir]) == (gun, saat)


def test_son_basvuru_tablodan_ve_odeme_gunu_karismaz():
    assert son_basvuru(["x"], [[["Son Başvuru Tarihi", "29.12.2026"]]])[0] == date(2026, 12, 29)
    assert son_basvuru(["Son başvuru tarihi 28 Aralık 2026 (saat 23.59'a kadar) olup, sınav ücretlerinin en geç "
                        "29 Aralık 2026 tarihine kadar ödenmesi gerekir."])[0] == date(2026, 12, 28)


def test_sinav_gunleri_son_basvuru_sanilmaz():
    satirlar = ["Başvurular Kariyer Kapısı üzerinden yapılacak olup, adaylar 07.06.2026 ila 22.06.2026 tarihi saat "
                "23:59:59’a kadar başvuruları gerçekleştireceklerdir.",
                "Uygulamalı sınava girmeye hak kazananlar ile sınav yerleri 16.07.2026 – 20.07.2026 tarihleri arasında "
                "komisyonların sitesinde yayınlanacaktır. Hakkı elde edemeyen başvuru sahiplerine bildirim yapılmaz.",
                "Başvuru sonuçları 24.07.2026 – 28.07.2026 tarihleri arasında ilan edilecektir."]
    assert son_basvuru(satirlar) == (date(2026, 6, 22), "23:59")
    assert son_basvuru(["İş gücü taleplerimiz 14.12.2026-18.12.2026 tarihleri arasında İŞKUR’da yayımlanacaktır. "
                        "Başvuru yapmak isteyen adaylar e-Şube'yi kullanır."])[0] == date(2026, 12, 18)


def test_maddeler():
    assert len(maddeler("1- Lise mezunu olmak. 2- En az (B) sınıfı ehliyet. 3- 14.12.2026 tarihinde")) == 3
    assert maddeler("\uf0b7 Birinci madde \uf0b7 İkinci madde") == ["Birinci madde", "İkinci madde"]
    assert [t for t, _, _ in tarihler("01.02.2026 ve 3 Mart 2027")] == [date(2026, 2, 1), date(2027, 3, 3)]


# ---------------------------------------------------------------- kurallar
def test_kadrolar_ayri_ayri_degerlendirilir():
    s, i = degerlendir([
        ["1", "Destek Personeli (Temizlik)", "3", "Erkek", "P94", LISE],
        ["2", "Destek Personeli (Büro)", "2", "Kadın", "P94", LISE],
        ["3", "Teknisyen", "1", "Erkek/Kadın", "P94",
         "- Ortaöğretim kurumlarının Makine Teknolojisi alanından mezun olmak. - P94 en az 60 puan"],
        ["4", "Koruma ve Güvenlik Görevlisi", "4", "Erkek", "P94",
         LISE + " - Silahlı özel güvenlik görevlisi kimlik kartına sahip olmak."],
        ["5", "Destek Personeli (Aşçı)", "1", "Erkek", "P94", LISE + " - En az 2 (iki) yıl aşçı olarak çalışmış olmak."],
        ["6", "Destek Personeli (Şoför)", "1", "Erkek", "P94", LISE + " - En az D1 sınıfı sürücü belgesine sahip olmak."],
        ["7", "Hemşire", "9", "Kadın/Erkek", "P3", "- Hemşirelik lisans mezunu olmak. - KPSS P3 en az 70 puan"],
        ["8", "Destek Personeli (Kat)", "1", "Erkek", "P94", LISE.replace("60", "80")],
    ])
    assert s["Destek Personeli (Temizlik)"].durum == "uygun"
    neden = {a: [k for k, _ in x.nedenler] for a, x in s.items()}
    assert neden["Destek Personeli (Büro)"] == ["cinsiyet"]
    assert neden["Teknisyen"] == ["bolum"]
    assert neden["Koruma ve Güvenlik Görevlisi"] == ["belge_guvenlik"]
    assert neden["Destek Personeli (Aşçı)"] == ["deneyim"]
    assert neden["Destek Personeli (Şoför)"] == ["ehliyet"]
    assert neden["Destek Personeli (Kat)"] == ["puan"]
    assert "Hemşire" not in s                       # lise düzeyi değil
    assert (i.son_gun, i.son_saat) == (SON, "13:00")
    assert secim_yontemi(i).startswith("Sınav yok")


def test_word_madde_isaretiyle_yazilan_bolum_sarti_kacmaz():
    s, _ = degerlendir([["1", "Destek Personeli", "2", "Erkek", "P94",
                         "\uf0b7 Ortaöğretim kurumlarının Hasta ve Yaşlı Hizmetleri alanı ve dallarından mezun olmak. "
                         "\uf0b7 2026 KPSS (P94) en az 60 puan almış olmak."]])
    assert s["Destek Personeli"].durum == "elendi"


def test_ogrenci_sarti_not_olur_ilk_basvuru_gunu_ise_eler():
    sart = LISE + " - Yükseköğretim kurumlarında aktif örgün eğitim öğrencisi olarak kaydı bulunmamak."
    satir = [["1", "Destek Personeli", "2", "Erkek", "P94", sart]]
    s, _ = degerlendir(satir)
    assert s["Destek Personeli"].durum == "notlu" and s["Destek Personeli"].notlar[0][0] == "ogrenci"
    assert degerlendir(satir, p=profil(universite="yok"))[0]["Destek Personeli"].durum == "uygun"
    gec = GENEL + "<p>3) İlk başvuru tarihi itibarıyla örgün eğitim öğrencisi olarak kaydı bulunmamak.</p>"
    s, _ = degerlendir([["1", "Destek Personeli", "2", "Erkek", "P94", LISE]], genel=gec)
    assert s["Destek Personeli"].durum == "elendi"


@pytest.mark.parametrize("sart, beklenen", [
    ("Askerlik hizmetini yapmış olmak.", "elendi"),
    ("Muvazzaf askerlik hizmetini yapmış yahut ertelenmiş olmak.", "uygun"),
    ("Askerlikle ilişiği bulunmamak.", "notlu"),
    ("Yapılacak sınav için 25 yaşını tamamlamış ve 35 yaşını tamamlamamış olmak.", "elendi"),
    ("01.01.1991 ve sonrasında doğmuş olmak.", "uygun"),
    ("Ankara ili sınırları içinde ikamet ediyor olmak.", "elendi"),
    ("Adana ilinde ikamet ediyor olmak.", "uygun"),
    ("SRC belgesine sahip olmak.", "notlu"),
])
def test_tek_sart(sart, beklenen):
    s, _ = degerlendir([["1", "Destek Personeli", "2", "Erkek", "P94", LISE + " - " + sart]],
                       genel=f"<p>Son başvuru tarihi: {SON_YAZI}</p>")
    assert s["Destek Personeli"].durum == beklenen


def test_engelli_alimi_elenir():
    s, _ = degerlendir([["1", "Sürekli İşçi", "2", "Erkek", "", "Ortaöğretim mezunu olmak."]],
                       baslik="Örnek Müdürlüğü Engelli ve Eski Hükümlü İşçi Alım İlanı")
    assert [k for k, _ in s["Sürekli İşçi"].nedenler] == ["ozel_grup"]


def test_boy_kilo():
    ikm = ("Erkeklerde 170 cm, kadınlarda 160 cm’den kısa boylu olmamak (Boy uzunluğunun santimetre cinsinden son iki "
           "rakamı ile kilosu arasındaki fark 13’ten fazla, 17’den az olmamak")
    assert boy_kilo_sartlari(ikm, "erkek") == (170, 13, 17)
    assert boy_kilo_sartlari(ikm, "kadin")[0] == 160
    ogm = ("en az 1.67 metre boyunda olmak ve boyun 1 metreden fazla olan kısmı ile kilosu arasında (±) 10 kilogramdan "
           "fazla fark olmaması")
    assert boy_kilo_sartlari(ogm, "erkek") == (167, 10, 10)
    assert boy_kilo_sartlari("boy ile kilogram cinsinden ağırlığı arasındaki mutlak farkın 15’i aşmaması gerekir.",
                             "erkek")[1:] == (15, 15)


def test_ehliyet_ve_puan_okuma():
    assert ehliyet_siniflari("E ve G Sınıfı sürücü belgelerine sahip olmak") == (["e", "g"], True)
    assert ehliyet_siniflari("B veya E sınıfı sürücü belgesine") == (["b", "e"], False)
    eski_yeni = "1 Ocak 2016 tarihi öncesi en az (B) sınıfı, 1 Ocak 2016 tarihi sonrası ise en az (D1) sınıfı sürücü belgesi"
    assert ehliyet_siniflari(eski_yeni, yeni=True)[0] == ["d1"]
    assert taban_oku("2026 KPSS P94 puan türünden 50 ve üzeri puan") == 50
    assert taban_oku("70 ve daha yukarı puan almış olmak") == 70


# ---------------------------------------------------------------- ilan biçimleri
def test_baslikli_metin_kadrolari():
    g = ("<p>MÜ-1- MÜHENDİS (Bilgisayar) - (Erkek/Kadın) - (1 Kişi)</p><p>a- Lisans mezunu olmak.</p><p>b- KPSS P3 en az 60</p>"
         "<p>MÜ-2- DESTEK PERSONELİ (Temizlik) -(Erkek) - (4 Kişi)</p><p>a- Herhangi bir ortaöğretim kurumundan mezun olmak;</p>"
         "<p>b- 2026 KPSS P94 Puan Türünde En az 60 Puan almış olmak.</p><p>4- BAŞVURU ŞEKLİ</p>"
         f"<p>Son başvuru tarihi: {SON_YAZI}</p>")
    i = ilan_gov_coz(sayfa(g), "1", "u")
    (k, s), = ilani_degerlendir(i, profil())
    assert (k.ad, k.adet, k.cinsiyet, k.taban, s.durum) == ("Destek Personeli (Temizlik)", 4, "erkek", 60.0, "uygun")


ZABIT = (f"<h2>X</h2><p>5.259 zabıt kâtibi (Ek-1/A) alınacaktır. Başvurular {BUGUN:%d.%m.%Y} - {SON_YAZI} tarihleri arasındadır.</p>"
         "<p>g) 2026 yılı Kamu Personel Seçme Sınavında (KPSS-2026) ortaöğretim mezunları için KPSSP94 puan türünden;</p>"
         "<p>- Zabıt kâtibi pozisyonları için 70 ve daha yukarı puan almış olmak,</p><p>II) Özel Şartlar</p>"
         "<p>A- Zabıt kâtibi pozisyonunda istihdam edilebilmek için;</p>"
         "<p>1- Öncelikli mezuniyet kontenjanına başvuracaklar için;</p><p>a) Meslek liselerinin adalet alanı mezunu olmak,</p>"
         "<p>2-Genel mezuniyet kontenjanına başvuracaklar için;</p><p>a) En az lise veya dengi okul mezunu olmak,</p>"
         "<p>b) bilgisayar ile üç dakikada yanlışsız ve tekrarsız en az doksan kelime yazmak.</p>"
         "<p>III) Başvuru Şekli ve Tarihi</p><p>Zabıt kâtibi ünvanı için;</p><p>a) adalet alanı mezuniyet belgesi</p>"
         "<p>pozisyonlardan sadece bir ünvan için bir adalet komisyonuna başvuru yapabileceklerdir.</p>")


def test_genel_kontenjan_secilir_tekrarlar_kadro_sayilmaz():
    i = duyuru_coz(ZABIT, "z", "u", "X", "Adalet Bakanlığı Personel Genel Müdürlüğü", "pgm")
    (k, s), = ilani_degerlendir(i, profil(), True)
    assert (k.ad, k.adet, k.taban, s.durum) == ("Zabıt kâtibi", 5259, 70.0, "uygun")
    assert N.oncelikli_mi(i) == "katip" and N.grup_bul(i) == "pgm"


def test_yeni_ilanin_basligi_alttaki_listede_de_gecer():
    baslik = "Sözleşmeli Zabıt Kâtibi Alımı İlanı"
    dip = f"<h3>Son Duyurular</h3><p>{baslik}</p><p>29 Ekim Töreni</p><p>Duyuru Arşivi</p><p>Ankara</p>"
    i = duyuru_coz(f"<p>Menü</p><h1>{baslik}</h1>" + ZABIT + dip, "z", "u", baslik, "Adalet Bakanlığı", "pgm")
    (k, s), = ilani_degerlendir(i, profil(), True)
    assert (k.ad, k.adet, s.durum, i.son_gun) == ("Zabıt kâtibi", 5259, "uygun", SON)
    assert "29 Ekim" not in i.genel


def test_siralama_onceligi_dogru_kadroya_yazilir():
    oncelik = "<p>{} mezunları en yüksek puan alan adaydan başlamak üzere sıralanacaktır. Diğer adaylar ise bu " \
              "sıralamayı takiben kendi aralarında sıralanacaktır.</p>"
    kat = ("<p>İlan edilen sayının on katı aday uygulamalı sınava çağrılır.</p>"
           "<p>En fazla doğru kelime yazanlardan üç katı aday sözlü sınava çağrılır.</p>")
    for metin, var in ((oncelik.format("Hukuk fakültesi, adalet alanı"), True),
                       (oncelik.format("Ceza infaz ve güvenlik hizmetleri programı"), False)):
        i = duyuru_coz(ZABIT + kat + metin, "z", "u", "Zabıt Kâtibi Alımı", "Adalet Bakanlığı", "pgm")
        uyan = [x for x in ilani_degerlendir(i, profil(), True) if x[1].durum != "elendi"]
        C.Calisma.ek_bilgi(i, uyan, profil(), "pgm")
        assert any("adalet ve hukuk mezunları" in b for b in i.ozel["bilgi"]) is var
        assert not any("Gardiyanlıkta" in b for b in i.ozel["bilgi"])
        assert secim_yontemi(i).endswith("(önce kontenjanın 10, sonra 3 katı)")


def test_icra_katibi_ilani_tekrar_sayilmaz():
    """Aynı gün biten adliye ve icra kâtibi alımları iki ayrı ilandır."""
    icra = Ilan("1", "u", baslik="Sözleşmeli İcra Kâtibi Personel İstihdamı Sınav İlanı", kurum="Adalet Bakanlığı")
    assert N.alim_duyurusu_mu(icra.baslik) and N.oncelikli_mi(icra) == "katip" and N.grup_bul(icra) == "iidb"
    assert baslik_kadrosu(icra.baslik).ad == "İcra Kâtibi"
    assert not N.alim_duyurusu_mu("Sözleşmeli İcra Kâtipliği Uygulamalı Sınav Metinleri ve Değerlendirme Kriterleri")
    assert not N.alim_duyurusu_mu("2026 Yılı Açıktan İcra Müdür ve İcra Müdür Yardımcılığı Sınav İlanı")


def test_baslikta_tek_kadro_ve_il_dagilimi():
    assert baslik_kadrosu("Sözleşmeli Zabıt Kâtibi Alımı İlanı").ad == "Zabıt Kâtibi"
    assert baslik_kadrosu("Örnek Üniversitesi Rektörlüğünden Sözleşmeli Personel Alım İlanı") is None
    i = Ilan("1", "u", tablolar=[[["İL", "ORMAN İŞÇİSİ", "TOPLAM"], ["ADANA", "96", "142"], ["BURSA", "93", "146"]]])
    assert il_kontenjani(i, "Adana") == "Orman İşçisi 96"


def test_yayindan_kalkan_ilan():
    assert ilan_gov_coz("<h1>Aradığınız sayfa bulunamadı</h1>", "1", "u") is None


KILAVUZ = """Başvuru Koşulları:
(1) Türk vatandaşı ve erkek olmak,
(3) Askerlik hizmetini erbaş ve er olarak tamamlamış olanlardan 25 yaşını bitirmemiş olmak (01 Ocak
2001 tarihinden sonra doğanlar),
 Askerlik hizmetine başlamamış veya tamamlamamış olanlardan (01 Ocak 2001 tarihi ile 31 Aralık 2006 tarihleri arasında doğanlar),
(12) Ağırlık üst sınırı tablodaki üst sınırdan 10 kg fazla olabilir.
1 164 51 72
15 178 60 82
"""


def test_asker_kilavuzu():
    v = asker.kilavuz_oku(KILAVUZ)
    assert v["askerlik"] == "gerekmez" and v["boy_kilo"][178] == (60, 82) and v["tolerans"] == 10
    s = asker.degerlendir(v, profil())
    assert s.durum == "notlu" and "60–92 kg" in s.notlar[0][1] and "en az 3 kilo" in s.notlar[0][1]
    assert asker.degerlendir(v, profil(dogum=date(1999, 1, 1))).durum == "elendi"
    sart = asker.kilavuz_oku("(3) Askerlik görevini yapıyor olmak veya terhis olmak,\n(4) 01 Ocak 1999 ve daha sonra doğmuş olanlar")
    assert [k for k, _ in asker.degerlendir(sart, profil()).nedenler] == ["askerlik"]


# ---------------------------------------------------------------- kaynaklar
def test_duyuru_basliklari():
    for b in ["5766 Sözleşmeli Pozisyon İçin Personel Alımı", "2027 Yılı Uzman Erbaş Temini", "Geçici İşçi Alım İlanı",
              "Çarşı ve Mahalle Bekçisi Alımı", "Sözleşmeli Zabıt Kâtibi Alımı İlanı", "KARA KUVVETLERİ SÖZLEŞMELİ ER TEMİNİ"]:
        assert N.alim_duyurusu_mu(b), b
    for b in ["334 Sözleşmeli Personel Alımı Sözlü Sınav Sonuçları", "İşçi Alımı Noter Kurası Hakkında",
              "Muvazzaf Subay Adayı Temini", "Tezli Yüksek Lisans Programına Öğrenci Alımı", "Mal ve Hizmet Alımı",
              "Sözleşmeli Personel Alımı Tercih Yerleri", "29 Ekim Açık Görüş"]:
        assert not N.alim_duyurusu_mu(b), b


ISKUR_SATIR = ('<form><input type="hidden" name="__VIEWSTATE" value="v"><select name="ctl04$ctlIl"><option value="">-</option>'
               '<option value="1">ADANA</option></select><table><tr><td><span id="a_ctlIsverenDL">ÖRNEK BELEDİYESİ</span></td><td>'
               f'<a data-ilanno="0001" data-sontarih="{SON_YAZI}" data-il="İl Geneli Başvuru (ADANA / SEYHAN)" data-acikissayi="3" '
               'data-meslekler="Temizlik Görevlisi"></a></td></tr></table></form>')


def iskur_detay(sart="", deneyim="", okul="En Az Öğrenim Seviyesi : Ortaöğretim (Lise ve Dengi)"):
    return ("<form><p>Kurum Sınavına Tabi Talebe İlişkin</p><p>yasal işlem yapma hakları saklıdır.</p>"
            f"<p>{sart}</p><p>Nitelik ve Beceriler</p><p>Deneyim</p><p>Temizlik Görevlisi</p><p>{deneyim}</p><p>Yıl</p><p>{okul}</p></form>")


def test_iskur():
    k = N.Iskur()
    (o,), sayfa_sayisi = k.sonuclari_coz(ISKUR_SATIR)
    assert (o.kimlik, o.baslik, o.kurum, o.ek["adet"], o.ek["son"], sayfa_sayisi) == \
        ("0001", "Temizlik Görevlisi", "ÖRNEK BELEDİYESİ", 3, SON, 1)
    assert k.sonuclari_coz("<p>Aradığınız kriterlere uygun kayıt bulunamadı</p>") == ([], 1)
    with pytest.raises(N.AgHatasi):
        k.sonuclari_coz("<p>Request Rejected</p>")
    karar = lambda html: ilani_degerlendir(k.coz(html, o), profil())[0][1].durum
    assert karar(iskur_detay("Vardiyalı çalışmaya engeli olmamak.")) == "uygun"
    assert karar(iskur_detay(deneyim="2")) == "elendi"
    assert karar(iskur_detay(okul="Genel Bölüm Adı")) == "elendi"


def test_adalet_listesi_tarihi_tablodan_okur():
    k = next(x for x in N.kurum_kaynaklari() if x.kod == "pgm")
    (o,) = k.ham_liste('<table><tr><td><a href="/Home/SayfaDetay/2026sozlesme">Sözleşmeli Personel Alımı İlanı</a></td>'
                       "<td>6.06.2026</td></tr></table>")
    assert (o.kimlik, o.tarih, o.url) == ("2026sozlesme", date(2026, 6, 6), "https://pgm.adalet.gov.tr/Home/SayfaDetay/2026sozlesme")


# ---------------------------------------------------------------- bilgiler ve hafıza
def test_bilgi_satiri():
    p = profil()
    assert (p.puan, p.boy, p.kilo, p.il, p.ehliyet, p.belge) == (71.5, 178, 95.0, "Adana", {"b"}, set())
    assert guncelle(p, "kilo=88")[0] == ["kilo"] and p.kilo == 88
    assert guncelle(p, "boy=1.80")[0] == ["boy"] and p.boy == 180
    assert guncelle(p, "il=Atlantis")[1] and guncelle(p, "renk=mavi")[1] and guncelle(p, "selam")[1]
    assert Profil.sozlukten(p.sozluk()) == p


def test_hafiza_sifreli(tmp_path):
    d = Durum(tmp_path, "ANAHTAR").yukle()
    d.profil_kaydet(profil())
    d.v["sahip"] = 42
    d.kaydet()
    ham = (tmp_path / "durum.bin").read_bytes()
    assert b"Adana" not in ham and b"puan" not in ham
    assert Durum(tmp_path, "ANAHTAR").yukle().profil.il == "Adana"
    assert Durum(tmp_path, "BASKA").yukle().v.get("sahip") is None


# ---------------------------------------------------------------- uçtan uca
class SahteTg:
    def __init__(self):
        self.gelen, self.giden, self.n, self.bozuk = [], [], 0, False

    def yaz(self, metin, sid=42):
        self.n += 1
        self.gelen.append({"update_id": self.n, "message": {"chat": {"id": sid, "type": "private"}, "text": metin,
                                                            "from": {"first_name": "Deneme"}}})

    def guncellemeler(self, offset=None):
        g, self.gelen = self.gelen, []
        return g

    def api(self, yontem, **v):
        if self.bozuk:
            raise TelegramHatasi("kapalı")
        self.giden.append(v)

    def mesaj(self, sid, metin, **k):
        self.giden.append({"chat_id": sid, "text": metin})

    def komut_menusu(self, m):
        pass


class SahteKaynak:
    kod, ad, grup = "ilangov", "ilan.gov.tr", None

    def __init__(self, ilanlar):
        self.ilanlar = ilanlar

    def liste(self, ag, biliniyor, tam=False):
        return [N.Oge(k, b, f"https://x/{k}", self.kod) for k, (b, _) in self.ilanlar.items()], True

    def oku(self, ag, o):
        html = self.ilanlar[o.kimlik][1]
        if isinstance(html, Exception):
            raise html
        return ilan_gov_coz(html, o.kimlik, o.url)


class BosIskur(SahteKaynak):
    kod, ad = "iskur", "İŞKUR"

    def liste(self, ag, il):
        return [], True


@pytest.fixture
def ortam(monkeypatch, tmp_path):
    ilanlar = {}
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    monkeypatch.setattr(C, "kurum_kaynaklari", lambda: [])
    monkeypatch.setattr(C, "Iskur", lambda: BosIskur({}))
    monkeypatch.setattr(C, "IlanGov", lambda: SahteKaynak(ilanlar))
    monkeypatch.setattr(C, "TARAMA_ARALIGI", 0)
    monkeypatch.setattr(C.osym, "BAKIS_ARALIGI", 10 ** 12)      # ÖSYM ayrı testte
    tg = SahteTg()

    class Ag:
        def kapat(self):
            pass

    def tur():
        c = C.Calisma(veri=tmp_path, ag=Ag(), tg=tg, token="GIZLI")
        c.calistir()
        return c
    return ilanlar, tg, tur


def _uygun(baslik="Örnek Üniversitesi Sözleşmeli Personel Alım İlanı", **kw):
    return baslik, sayfa(tablo([BASLIK, ["1", "Destek Personeli (Temizlik)", "3", "Erkek", "P94", LISE]]) + GENEL,
                         baslik=baslik, **kw)


def test_uctan_uca(ortam, capsys):
    ilanlar, tg, tur = ortam
    ilanlar["1"] = _uygun()
    ilanlar["2"] = ("Uzman Yardımcısı Alım İlanı", AssertionError("üst düzey ilanın sayfası açılmamalı"))
    tg.yaz("/start", sid=7)
    tg.yaz("/start")
    tur()
    assert [g["chat_id"] for g in tg.giden] == [7, 42] and "/bilgi" in tg.giden[0]["text"]
    assert tg.giden[1]["text"] == "Bu özel bir bottur."                        # ilk /start yazan sahip olur
    tg.giden.clear()
    tg.yaz("/start", sid=99)
    tg.yaz(BILGI, sid=7)                                                       # /bilgi yazmadan da anlaşılır
    tur()
    metinler = [g["text"] for g in tg.giden]
    assert metinler[0] == "Bu özel bir bottur." and "Kaydettim" in metinler[1]
    assert "SANA UYGUN İLAN" in metinler[2] and "3 kişi, KPSS en az 60" in metinler[2] and "📍 Bursa" in metinler[2]
    assert tg.giden[2]["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://x/1"
    tg.giden.clear()
    tur()
    assert tg.giden == []                                                      # aynı ilan ikinci kez gelmez
    tg.yaz("/ilanlar", sid=7)
    tg.yaz("/durum", sid=7)
    tur()
    assert "Açık ilanlar (1)" in tg.giden[0]["text"] and "Son tarama" in tg.giden[1]["text"]
    kayit = capsys.readouterr().err
    for gizli in ("71", "178", "95", "Adana", "Temizlik", "Örnek Üniversitesi", "tecilli"):
        assert gizli not in re.sub(r"\[\d\d:\d\d:\d\d\]", "", kayit)           # herkese açık kayda kişisel bilgi düşmez


def test_bilgi_degisince_elenen_ilana_yeniden_bakilir(ortam):
    ilanlar, tg, tur = ortam
    b, html = _uygun()
    ilanlar["1"] = (b, html.replace("en az 60", "en az 75"))
    tg.yaz("/start")
    tg.yaz(BILGI)
    tur()
    assert not any("İLAN</b>" in g["text"] for g in tg.giden)
    tg.yaz("/bilgi puan=76")
    tur()
    assert any("SANA UYGUN İLAN" in g["text"] for g in tg.giden)


def test_telegram_bozuksa_ilan_kaybolmaz(ortam):
    ilanlar, tg, tur = ortam
    tg.yaz("/start")
    tg.yaz(BILGI)
    tur()
    ilanlar["1"] = _uygun()
    tg.giden.clear()
    tg.bozuk = True
    tur()
    tg.bozuk = False
    tur()
    assert sum("SANA UYGUN" in g["text"] for g in tg.giden) == 1


def test_okunamayan_site_sonraki_turda_denenir_okunan_beklenir(ortam, monkeypatch):
    ilanlar, tg, tur = ortam
    denemeler, kapali = [], [True]

    class Kopuk(SahteKaynak):
        kod, ad = "cte", "Kopuk Site"

        def liste(self, ag, biliniyor, tam=False):
            denemeler.append(1)
            if kapali[0]:
                raise N.AgHatasi("bu makineden bağlanılamıyor")
            return [], True

    asil = C.IlanGov
    sayac = []
    monkeypatch.setattr(C, "IlanGov", lambda: sayac.append(1) or asil())
    monkeypatch.setattr(C, "kurum_kaynaklari", lambda: [Kopuk({})])
    monkeypatch.setattr(C, "TARAMA_ARALIGI", 3000)
    tg.yaz("/start")
    tg.yaz(BILGI)
    tur()
    c = tur()
    assert len(denemeler) == 2 and c.durum.v["kaynak"]["ilangov"]["iyi"] and not c.okunamayanlar()
    tg.giden.clear()
    c.durum.v["kaynak"]["cte"]["ilk_hata"] -= 25 * 3600        # bir günü aştı: bir kez haber verilir
    c.durum.kaydet()
    tur()
    c = tur()
    assert [g["text"][:14] for g in tg.giden] == ["⚠️ Kopuk Site "[:14]] and c.okunamayanlar() == ["Kopuk Site"]
    kapali[0] = False
    assert tur().okunamayanlar() == []


def test_baglanilamayan_makinede_beklenmez(monkeypatch):
    sayac = []

    def baglan(adres, timeout):
        sayac.append(adres)
        raise OSError("zaman aşımı")
    monkeypatch.setattr(N.socket, "create_connection", baglan)
    ag = N.Ag(bekleme=0)
    for _ in range(3):
        with pytest.raises(N.AgHatasi):
            ag.sayfa("https://ornek.gov.tr/a")
    with pytest.raises(N.AgHatasi):
        ag.krom("https://ornek.gov.tr/b")
    assert sayac == [("ornek.gov.tr", 443)] * 2                # ilk istekte iki kez denenir, sonra vazgeçilir


def test_bozuk_adres_mesaji_engellemez(ortam):
    assert temiz_url("https://x.gov.tr/ilan/1/gazi universitesi-(silahlı)?a=1&b=%20") == \
        "https://x.gov.tr/ilan/1/gazi%20universitesi-(silahl%C4%B1)?a=1&b=%20"
    ilanlar, tg, tur = ortam
    tg.yaz("/start")
    tg.yaz(BILGI)
    tur()
    asil = tg.api

    def secici(yontem, **v):
        if v.get("reply_markup"):
            raise TelegramHatasi("Bad Request: BUTTON_URL_INVALID")
        return asil(yontem, **v)
    tg.api = secici
    tg.giden.clear()
    ilanlar["1"] = _uygun()
    tur()
    assert len(tg.giden) == 1 and tg.giden[0]["text"].endswith("https://x/1")


class SahteOturum:
    """robots.txt'i /kurumlar altını kapatan site."""
    def __init__(self):
        self.istekler = []

    def _cevap(self, url):
        self.istekler.append(url)
        metin = "User-agent: *\nDisallow: /kurumlar\n" if url.endswith("/robots.txt") else "<p>sayfa</p>"
        return type("R", (), {"status_code": 200, "text": metin, "content": b"pdf", "headers": {}})()

    def get(self, url, **k):
        return self._cevap(url)

    def request(self, yontem, url, **k):
        return self._cevap(url)


def test_sitenin_botlara_kapattigi_dosya_acilmaz(monkeypatch):
    monkeypatch.setattr(N.Ag, "_bagli_mi", lambda self, url: None)
    ag = N.Ag(bekleme=0)
    ag.oturum = SahteOturum()
    assert ag.sayfa("https://x.gov.tr/duyurular") == "<p>sayfa</p>"
    with pytest.raises(N.AgYasak):
        ag.dosya("https://x.gov.tr/kurumlar/x/kilavuz.pdf")
    assert ag.oturum.istekler == ["https://x.gov.tr/robots.txt", "https://x.gov.tr/duyurular"]


def test_kilavuzu_kapali_alim_yine_de_haber_verilir(ortam, monkeypatch):
    ilanlar, tg, tur = ortam

    class Kurum(N.Icisleri):
        def liste(self, ag, biliniyor=None, tam=False):
            return [N.Oge("k1", "2027 Yılı Uzman Erbaş Temini", "https://x.gov.tr/uzman-erbas", self.kod, BUGUN,
                          self.kurum)], True

    class Ag:
        def sayfa(self, url):
            return '<h1>2027 Yılı Uzman Erbaş Temini</h1><a href="/kurumlar/KILAVUZ.pdf">Başvuru Kılavuzu</a>'

        def dosya(self, url):
            raise N.AgYasak("x.gov.tr: site bu adresi botlara kapatmış")
    k = Kurum("jsga", "Jandarma", "Jandarma Genel Komutanlığı", "jandarma", "https://x.gov.tr/duyurular")
    asil = k.oku
    k.oku = lambda ag, o: asil(Ag(), o)
    monkeypatch.setattr(C, "kurum_kaynaklari", lambda: [k])
    tg.yaz("/start")
    tg.yaz(BILGI)
    tg.giden.clear()
    tur()
    m = next(g for g in tg.giden if "Uzman Erbaş" in g["text"])
    assert "botlara kapattığı için okuyamadım" in m["text"]
    assert m["reply_markup"]["inline_keyboard"][1][0]["url"] == "https://x.gov.tr/kurumlar/KILAVUZ.pdf"


def test_acilmayan_ilan_digerlerini_durdurmaz(ortam):
    ilanlar, tg, tur = ortam
    tg.yaz("/start")
    tg.yaz(BILGI)
    ilanlar["1"] = ("Bozuk Sayfa Personel Alım İlanı", N.AgHatasi("x: HTTP 500"))
    ilanlar["2"] = _uygun("İkinci Kurum Sözleşmeli Personel Alım İlanı")
    c = tur()
    assert any("İkinci Kurum" in g["text"] for g in tg.giden) and c.durum.v["acilmayan"] == {"ilangov:1": 1}


def test_sure_uzatimi_onceki_ilanla_eslesir(ortam):
    ilanlar, tg, tur = ortam
    tg.yaz("/start")
    tg.yaz(BILGI)
    ilanlar["1"] = _uygun()
    tur()
    yeni = SON + timedelta(days=5)
    ilanlar["9"] = ("Süre Uzatımı İlanı", sayfa(f"<p>ilanının başvuru süresi {yeni:%d.%m.%Y} tarihine kadar uzatılmıştır.</p>",
                                               baslik="Süre Uzatımı İlanı"))
    tg.giden.clear()
    c = tur()
    assert "İLAN DEĞİŞTİ" in tg.giden[0]["text"] and "süresi uzatıldı" in tg.giden[0]["text"]
    assert c.durum.v["acik"][0]["son"] == yeni.isoformat()


def test_sure_uzatimi_uymayan_ilaninsa_gonderilmez_bilinmiyorsa_gonderilir(ortam):
    ilanlar, tg, tur = ortam
    tg.yaz("/start")
    tg.yaz(BILGI)
    b, html = _uygun()
    ilanlar["1"] = (b, html.replace("en az 60", "en az 85"))
    tur()
    tg.giden.clear()
    govde = f"<p>ilanının başvuru süresi {SON:%d.%m.%Y} tarihine kadar uzatılmıştır.</p>"
    ilanlar["2"] = ("Süre Uzatımı İlanı", sayfa(govde, baslik="Süre Uzatımı İlanı"))
    tur()
    assert tg.giden == []
    ilanlar["3"] = ("Süre Uzatımı İlanı", sayfa(govde, baslik="Süre Uzatımı İlanı", kurum="BAŞKA BAKANLIK"))
    tur()
    assert len(tg.giden) == 1 and "KONTROL ET" in tg.giden[0]["text"]


def test_hatirlatma_ve_haftalik(ortam):
    ilanlar, tg, tur = ortam
    tg.yaz("/start")
    tg.yaz(BILGI)
    ilanlar["1"] = _uygun()
    c = tur()
    tg.giden.clear()
    iki_gun_once = datetime.combine(SON - timedelta(days=2), datetime.min.time(), TR_SAAT).replace(hour=10)
    c.hatirlat(iki_gun_once)
    c.hatirlat(iki_gun_once)
    assert len(tg.giden) == 1 and "Son günleri yaklaşan" in tg.giden[0]["text"]
    pazar = datetime.now(TR_SAAT).replace(hour=19)
    pazar += timedelta(days=(6 - pazar.weekday()) % 7)
    c.haftalik(pazar)
    c.haftalik(pazar)
    assert len(tg.giden) == 2 and "Haftanın özeti" in tg.giden[1]["text"]


def test_mesaj_bicimi():
    i = Ilan("1", "https://x", baslik="ÖRNEK & DENEME BELEDİYESİ ZABITA ALIMI", son_gun=BUGUN)
    s, _ = degerlendir([["1", "Destek Personeli", "2", "Erkek", "P94", LISE]])
    metin, butonlar = M.ilan_mesaji(i, [(i, s["Destek Personeli"])] and [], None)
    assert "Örnek &amp; Deneme Belediyesi Zabıta Alımı" in metin and "bugün son gün" in metin and butonlar[0][1] == "https://x"


def test_kodda_kisisel_bilgi_yok():
    """Depo herkese açık: bot kodunda sahibin bilgileri için varsayılan değer bulunmaz."""
    assert Profil().eksikler() == ["puan", "dogum", "il", "cinsiyet", "askerlik", "universite"]
    kaynak = (Path(C.__file__).parent / "profil.py").read_text(encoding="utf-8")
    assert "dogum: date = None" in kaynak and "il: str = \"\"" in kaynak
