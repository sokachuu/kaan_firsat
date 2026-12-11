"""Fenerbahçe haber botunun Telegram komutları."""
from bot.ortak import html_kacis, sade

from . import ayar as A

MENU = [
    ("durum", "Botun son durumu"),
    ("duraklat", "Haberleri durdur"),
    ("devam", "Haberleri yeniden başlat"),
    ("yasakla", "Kelime yasakla, örn: /yasakla iddia"),
    ("yasakkaldir", "Yasağı kaldır, örn: /yasakkaldir iddia"),
    ("yardim", "Komut listesi"),
]

YARDIM = """<b>Komutlar</b>
/durum – botun son durumu
/duraklat – haberleri durdur
/devam – haberleri yeniden başlat
/yasakla iddia – içinde "iddia" geçen haberler gelmesin
/yasakkaldir iddia – yasağı kaldır
/yardim – bu liste"""


def komutu_ayir(metin):
    metin = (metin or "").strip()
    if not metin.startswith("/"):
        return None, metin
    parca = metin[1:].split(None, 1)
    komut = sade(parca[0].split("@")[0]).replace(" ", "")
    return komut, (parca[1].strip() if len(parca) > 1 else "")


def hosgeldin(ad):
    selam = f"Merhaba {html_kacis(ad)}!" if ad else "Merhaba!"
    return (f"{selam} ⚽ Fenerbahçe haber botu hazır.\n\n"
            "Büyük spor sitelerindeki Fenerbahçe futbol haberlerini kısa özetleriyle sana göndereceğim. "
            "Yaklaşık yarım saatte bir yeni haberlere bakarım. Aynı haberi birkaç site yazarsa tek mesaj gelir. "
            "Gece 00:00–08:00 arası mesajlar sessiz gelir.\n\n"
            "Bundan sonra çıkan haberler gelecek; eski haberleri göndermeyeceğim.\n\n" + YARDIM)


def isle(komut, arguman, belge, ayar, durum_metni):
    """-> (cevap, ayar_degisti)."""
    if komut in ("yardim", "help", "komutlar"):
        return YARDIM, False
    if komut == "durum":
        return durum_metni(), False
    if belge is None:
        return "Ayar dosyası okunamadığı için şu an ayar değiştirilemiyor.", False
    if komut == "duraklat":
        if ayar["duraklat"]:
            return "Bot zaten duraklatılmış. Yeniden başlatmak için /devam yaz.", False
        A.deger_ata(belge, "duraklat", True)
        return "⏸ Haberler durduruldu. Yeniden başlatmak için /devam yaz.", True
    if komut == "devam":
        if not ayar["duraklat"]:
            return "Bot zaten çalışıyor.", False
        A.deger_ata(belge, "duraklat", False)
        return "▶️ Haberler yeniden başladı. Bundan sonra çıkan haberler gelecek.", True
    if komut == "yasakla":
        kelime = arguman.strip()
        if not kelime:
            return "Hangi kelimeyi yasaklayayım? Örnek: /yasakla iddia", False
        if not A.listeye_ekle(belge, "yasakli_kelimeler", kelime):
            return f"«{html_kacis(kelime)}» zaten yasaklı.", False
        return f"🚫 İçinde «{html_kacis(kelime)}» geçen haberler artık gelmeyecek.", True
    if komut == "yasakkaldir":
        kelime = arguman.strip()
        if not kelime:
            return "Hangi kelimenin yasağını kaldırayım? Örnek: /yasakkaldir iddia", False
        if not A.listeden_cikar(belge, "yasakli_kelimeler", kelime):
            return f"«{html_kacis(kelime)}» yasaklı kelimeler arasında yok.", False
        return f"✅ «{html_kacis(kelime)}» yasağı kaldırıldı.", True
    return "Bu komutu tanımıyorum. Komutların listesi için /yardim yaz.", False
