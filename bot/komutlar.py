"""Telegram komutları: ayarları sohbetten değiştirmek için."""
import re

from . import ayarlar as A
from .ortak import binlik, gun_no, html_kacis, ondalik, sade, sayi, tl

MENU = [
    ("yardim", "Komutları göster"),
    ("ayarlar", "Şu anki ayarlar"),
    ("durum", "Botun son durumu"),
    ("fiyat", "Fiyat sınırı, örn: /fiyat 1500"),
    ("minfiyat", "En düşük fiyat, örn: /minfiyat 100"),
    ("indirim", "En az indirim yüzdesi, örn: /indirim 40"),
    ("gecmis", "Kaç ayın en düşüğü, örn: /gecmis 6"),
    ("puan", "En az ürün puanı, örn: /puan 4.3"),
    ("yorum", "En az değerlendirme, örn: /yorum 100"),
    ("satici", "En az satıcı puanı, örn: /satici 9"),
    ("limit", "Günde en fazla fırsat, örn: /limit 10"),
    ("beden", "Bedenler, örn: /beden ust XL"),
    ("ara", "Arama kelimeleri, örn: /ara ekle kamp sandalyesi"),
    ("yasakla", "Kelime yasakla, örn: /yasakla kılıf"),
    ("yasakkaldir", "Yasağı kaldır, örn: /yasakkaldir kılıf"),
    ("magaza", "Mağazalar, örn: /magaza ekle Amazon"),
    ("sessiz", "Sessiz saatler, örn: /sessiz 00:00-08:00"),
    ("duraklat", "Fırsat göndermeyi durdur"),
    ("devam", "Fırsat göndermeye devam et"),
]

YARDIM = """<b>Komutlar</b>
/ayarlar – şu anki kurallar
/durum – botun son durumu
/fiyat 1500 – fiyat sınırı (TL, kargo dahil)
/minfiyat 100 – bundan ucuz ürünleri gösterme
/indirim 40 – en az indirim yüzdesi
/gecmis 6 – fiyat son kaç ayın en düşüğü olsun
/tolerans 5 – en düşükten en fazla yüzde kaç yukarıda olabilir
/puan 4.3 – en az ürün puanı (5 üzerinden)
/yorum 100 – en az değerlendirme sayısı
/satici 9 – en az satıcı puanı (10 üzerinden)
/kargo 60 – kargo bedava değilse eklenecek tahmini ücret
/limit 10 – günde en fazla kaç fırsat
/beden ust XL – üst beden (alt, ayakkabi, oversize, slim de olur)
/ara – arama kelimelerini göster
/ara ekle kamp sandalyesi – arama kelimesi ekle
/ara sil powerbank – arama kelimesini sil
/yasakla kılıf – başlığında bu kelime geçenleri gösterme
/yasakkaldir kılıf – yasağı kaldır
/magaza ekle Amazon – mağaza ekle (sil de olur)
/sessiz 00:00-08:00 – bu saatlerde sessiz bildirim (kapat da olur)
/duraklat ve /devam – fırsat göndermeyi durdur ya da başlat

Komutlara genelde yarım saat içinde, bir sonraki taramada cevap veririm."""

_SAYISAL = {
    "fiyat": ("en_yuksek_fiyat", "Fiyat sınırı", lambda v: tl(v)),
    "minfiyat": ("en_dusuk_fiyat", "En düşük fiyat", lambda v: tl(v)),
    "indirim": ("en_az_indirim", "En az indirim", lambda v: f"%{int(v)}"),
    "gecmis": ("gecmis_ay", "Fiyat geçmişi", lambda v: f"son {int(v)} ay"),
    "tolerans": ("tolerans", "Tolerans", lambda v: f"%{int(v)}"),
    "puan": ("en_az_puan", "En az ürün puanı", lambda v: ondalik(v)),
    "yorum": ("en_az_yorum", "En az değerlendirme", lambda v: binlik(v)),
    "satici": ("en_az_satici_puani", "En az satıcı puanı", lambda v: ondalik(v)),
    "kargo": ("kargo_tahmini", "Tahmini kargo ücreti", lambda v: tl(v)),
    "limit": ("gunluk_limit", "Günlük fırsat sınırı", lambda v: f"{int(v)}"),
}
_BEDEN_ADLARI = {"ust": "ust", "alt": "alt", "ayakkabi": "ayakkabi", "numara": "ayakkabi",
                 "oversize": "ust_oversize", "slim": "ust_slim", "slimfit": "ust_slim"}


def komutu_ayir(metin):
    metin = (metin or "").strip()
    if not metin.startswith("/"):
        return None, metin
    parca = metin[1:].split(None, 1)
    komut = sade(parca[0].split("@")[0]).replace(" ", "")
    return komut, (parca[1].strip() if len(parca) > 1 else "")


def _sayi_oku(metin):
    m = re.search(r"\d[\d.,]*", metin or "")
    return sayi(m.group(0).rstrip(".,")) if m else None


def hosgeldin(ad, ayar):
    ad = html_kacis(ad or "")
    return (f"👋 Merhaba{(' ' + ad) if ad else ''}! Fırsat botun hazır.\n\n"
            "Yaklaşık yarım saatte bir Akakçe, Trendyol ve Hepsiburada'yı tarayıp yalnızca kurallarına "
            "uyan fırsatları gönderirim.\n\n"
            f"<b>Şu anki kurallar</b>\n{A.ozet(ayar)}\n\n"
            "Ayarları değiştirmek için /yardim yaz. Komutlarına genelde yarım saat içinde cevap veririm.\n\n"
            "İlk taramaya şimdi başlıyorum, bitince haber vereceğim.")


def durum_metni(durum, ayar):
    v = durum.v
    b = v.get("bilgi", {})
    bugun = v.get("gunluk", {}).get(str(gun_no()), {})
    satirlar = ["<b>Botun durumu</b>"]
    if b.get("son_tarama"):
        satirlar.append(f"• Son tarama: {b['son_tarama']}")
    satirlar.append(f"• Bugün incelenen ürün: {binlik(bugun.get('incelenen', 0))}")
    satirlar.append(f"• Bugün gönderilen fırsat: {bugun.get('gonderilen', 0)} / {ayar['gunluk_limit']}")
    satirlar.append(f"• Fiyat geçmişi tutulan ürün: {binlik(len(v.get('urunler', {})))}")
    satirlar.append(f"• Şimdiye kadar gönderilen fırsat: {binlik(b.get('toplam_gonderilen', 0))}")
    for kaynak, ad in (("akakce", "Akakçe"), ("trendyol", "Trendyol"), ("hepsiburada", "Hepsiburada")):
        s = v.get("saglik", {}).get(kaynak)
        if not s:
            continue
        isaret = "✅" if s.get("ardisik_hata", 0) == 0 else ("⚠️" if s.get("ardisik_hata", 0) < 6 else "❌")
        satirlar.append(f"• {ad}: {isaret}" + (f" ({s.get('ardisik_hata')} turdur erişilemiyor)"
                                              if s.get("ardisik_hata") else ""))
    if b.get("son_redler"):
        satirlar.append(f"• Son turda elenme nedenleri: {html_kacis(b['son_redler'])}")
    if ayar["duraklat"]:
        satirlar.append("⏸ Fırsat gönderimi duraklatıldı (/devam ile aç)")
    return "\n".join(satirlar)


def isle(komut, arguman, belge, ayar, durum):
    """-> (cevap metni, ayar değişti mi)."""
    if komut in ("start", "basla"):
        return hosgeldin("", ayar), False
    if komut in ("yardim", "help", "komutlar"):
        return YARDIM, False
    if komut == "ayarlar":
        return "<b>Şu anki ayarlar</b>\n" + A.ozet(ayar), False
    if komut == "durum":
        return durum_metni(durum, ayar), False
    if belge is None:
        return ("⚠️ ayarlar.yml dosyası şu an okunamıyor, bu yüzden komutla değişiklik yapamıyorum. "
                "Dosyadaki hatayı GitHub'dan düzeltmen gerekiyor."), False

    if komut in _SAYISAL:
        anahtar, ad, bicim = _SAYISAL[komut]
        deger = _sayi_oku(arguman)
        if deger is None:
            return f"{ad}: {bicim(ayar[anahtar])}\nDeğiştirmek için örn: /{komut} {_ornek(komut)}", False
        aday, hatalar = A.dogrula({**ayar, anahtar: deger})
        if hatalar:
            return "⚠️ " + hatalar[0], False
        yeni = aday[anahtar]
        A.deger_ata(belge, [anahtar], int(yeni) if float(yeni).is_integer() else yeni)
        return f"✅ {ad}: {bicim(yeni)}", True

    if komut == "beden":
        parca = arguman.split()
        if not parca:
            b = ayar["bedenler"]
            return ("<b>Bedenler</b>\n" + "\n".join(f"• {k}: {', '.join(v) or '-'}" for k, v in b.items())
                    + "\nÖrn: /beden ust XL · /beden alt 36 38 · /beden ayakkabi 43"), False
        hedef = _BEDEN_ADLARI.get(sade(parca[0]).replace(" ", ""))
        if not hedef or len(parca) < 2:
            return "Örn: /beden ust XL · /beden alt 36 38 XL · /beden ayakkabi 43 · /beden oversize L XL", False
        degerler = [p.upper() for p in parca[1:]]
        if hedef == "ayakkabi":
            degerler = _numaralari_birlestir(parca[1:])
        A.deger_ata(belge, ["bedenler", hedef], degerler)
        return f"✅ {hedef.replace('_', ' ')} bedenleri: {', '.join(degerler)}", True

    if komut == "ara":
        alt, _, kelime = arguman.partition(" ")
        alt, kelime = sade(alt), kelime.strip()
        if alt in ("ekle", "ekle:") and kelime:
            return ((f"✅ Arama eklendi: {html_kacis(kelime)}", True) if A.aramaya_ekle(belge, kelime)
                    else (f"Zaten aranıyor: {html_kacis(kelime)}", False))
        if alt in ("sil", "cikar", "kaldir") and kelime:
            grup = A.aramadan_cikar(belge, kelime)
            return ((f"✅ Arama silindi: {html_kacis(kelime)}", True) if grup
                    else (f"Bu kelime aramalarda yok: {html_kacis(kelime)}", False))
        satirlar = ["<b>Arama kelimeleri</b>"]
        for grup, kelimeler in ayar["aramalar"].items():
            satirlar.append(f"• {html_kacis(grup)}: {html_kacis(', '.join(kelimeler))}")
        satirlar.append("Örn: /ara ekle kamp sandalyesi · /ara sil powerbank")
        return "\n".join(satirlar), False

    if komut == "yasakla":
        if not arguman:
            return "Yasaklı kelimeler: " + html_kacis(", ".join(ayar["yasakli_kelimeler"]) or "-"), False
        return ((f"✅ Yasaklandı: {html_kacis(arguman)}", True)
                if A.listeye_ekle(belge, ["yasakli_kelimeler"], arguman) else ("Bu kelime zaten yasaklı.", False))
    if komut in ("yasakkaldir", "yasaklarikaldir", "yasakcikar"):
        return ((f"✅ Yasak kaldırıldı: {html_kacis(arguman)}", True)
                if arguman and A.listeden_cikar(belge, ["yasakli_kelimeler"], arguman)
                else ("Bu kelime yasaklı listede yok.", False))

    if komut == "magaza":
        alt, _, ad = arguman.partition(" ")
        alt, ad = sade(alt), ad.strip()
        if alt == "ekle" and ad:
            return ((f"✅ Mağaza eklendi: {html_kacis(ad)}", True) if A.listeye_ekle(belge, ["magazalar"], ad)
                    else ("Bu mağaza zaten listede.", False))
        if alt in ("sil", "cikar") and ad:
            if len(ayar["magazalar"]) <= 1:
                return "En az bir mağaza kalmalı.", False
            return ((f"✅ Mağaza silindi: {html_kacis(ad)}", True) if A.listeden_cikar(belge, ["magazalar"], ad)
                    else ("Bu mağaza listede yok.", False))
        return "Mağazalar: " + ", ".join(ayar["magazalar"]) + "\nÖrn: /magaza ekle Amazon · /magaza sil Amazon", False

    if komut == "sessiz":
        if sade(arguman) in ("kapat", "kapali", "yok", "iptal"):
            A.deger_ata(belge, ["sessiz_saatler"], "")
            return "✅ Sessiz saatler kapatıldı.", True
        try:
            if A.sessiz_aralik(arguman) is None:
                raise ValueError
        except ValueError:
            return f"Sessiz saatler: {ayar['sessiz_saatler'] or 'kapalı'}\nÖrn: /sessiz 00:00-08:00 · /sessiz kapat", False
        A.deger_ata(belge, ["sessiz_saatler"], arguman.replace(" ", ""))
        return f"✅ Sessiz saatler: {arguman.replace(' ', '')}", True

    if komut == "duraklat":
        A.deger_ata(belge, ["duraklat"], True)
        return "⏸ Fırsat gönderimi durduruldu. Açmak için /devam yaz.", True
    if komut in ("devam", "baslat"):
        A.deger_ata(belge, ["duraklat"], False)
        return "▶️ Fırsat gönderimi açıldı.", True

    return "Bu komutu tanımıyorum. Komutların listesi için /yardim yaz.", False


def _ornek(komut):
    return {"fiyat": "1500", "minfiyat": "100", "indirim": "40", "gecmis": "6", "tolerans": "5", "puan": "4.3", "yorum": "100",
            "satici": "9", "kargo": "60", "limit": "10"}.get(komut, "")


def _numaralari_birlestir(parcalar):
    """['43', '1/3', '44'] -> ['43 1/3', '44']"""
    sonuc = []
    for p in parcalar:
        if re.fullmatch(r"[12]/3|1/2", p) and sonuc:
            sonuc[-1] = f"{sonuc[-1]} {p}"
        else:
            sonuc.append(p)
    return sonuc
