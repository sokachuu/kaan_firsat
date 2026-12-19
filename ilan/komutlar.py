"""İlan botunun Telegram komutları."""
import re

from bot.ortak import html_kacis, sade

from .profil import guncelle, profil_metni

MENU = [
    ("ilanlar", "Şu an başvurabileceğin ilanlar"),
    ("kpss", "KPSS merkezi atamada sana uyan kadrolar"),
    ("bilgi", "Bilgilerini gör ya da değiştir: /bilgi kilo=80"),
    ("durum", "Bot çalışıyor mu, neler elendi"),
    ("duraklat", "İlanları durdur"),
    ("devam", "İlanları yeniden başlat"),
    ("yardim", "Komut listesi"),
]
ORNEK = ("/bilgi puan=75,5 boy=175 kilo=75 dogum=01.02.2005 il=Adana cinsiyet=erkek ehliyet=B askerlik=tecilli "
         "universite=orgun belge=yok")
YARDIM = """<b>Komutlar</b>
/ilanlar – şu an başvurabileceğin ilanlar
/kpss – KPSS merkezi atamada (ÖSYM tercihi) sana uyan kadrolar
/bilgi – kayıtlı bilgilerin
/bilgi kilo=80 – bir bilgiyi değiştir
/durum – bot çalışıyor mu, ilanlar neden elendi
/duraklat – ilanları durdur
/devam – yeniden başlat

<b>Değiştirebileceğin bilgiler</b>
puan, boy, kilo, dogum, il, cinsiyet, ehliyet (B, D1, yok), askerlik (tecilli, yaptım, muaf), universite (orgun, acik, dondurdum, yok), belge (guvenlik, bilgisayar, src, operator, ustalik, hijyen, yok)"""
AD = {"puan": "KPSS puanı", "dogum": "doğum tarihi", "il": "ikamet ili", "cinsiyet": "cinsiyet",
      "askerlik": "askerlik", "universite": "üniversite", "boy": "boy", "kilo": "kilo", "ehliyet": "ehliyet",
      "belge": "belge"}


def komutu_ayir(metin):
    metin = (metin or "").strip()
    if metin.startswith("/"):
        parca = metin[1:].split(None, 1)
        return sade(parca[0].split("@")[0]).replace(" ", ""), (parca[1].strip() if len(parca) > 1 else "")
    if re.search(r"[A-Za-zçğıöşü]+\s*=\s*\S", metin):
        return "bilgi", metin
    return None, metin


def hosgeldin(ad, profil):
    selam = f"Merhaba {html_kacis(ad)}!" if ad else "Merhaba!"
    metin = (f"{selam} Kamu ilan botu hazır.\n\nResmî siteleri yaklaşık saatte bir tarayıp yalnızca "
             "başvurabileceğin ilanları göndereceğim. ")
    if profil.eksikler():
        return metin + ("Önce seni tanımam lazım. Bilgilerini tek mesajda şu biçimde yaz:\n\n"
                        f"<code>{ORNEK}</code>\n\nBilgilerin şifreli saklanır, kimse göremez.")
    return metin + "Bilgilerin kayıtlı. Görmek için /bilgi yaz."


def eksik_metni(profil):
    return ("Şunlar eksik olduğu için henüz tarama yapamıyorum: "
            + ", ".join(AD[a] for a in profil.eksikler()) + f"\n\nÖrnek:\n<code>{ORNEK}</code>")


def isle(komut, arguman, durum, cevaplar):
    """-> cevap metni. cevaplar: {'durum': fn, 'ilanlar': fn}."""
    if komut in ("yardim", "help", "komutlar"):
        return YARDIM
    if komut in ("durum", "ilanlar"):
        return cevaplar[komut]()
    if komut in ("bilgi", "bilgilerim"):
        profil = durum.profil
        if not arguman:
            ek = "\n\nDeğiştirmek için örnek: /bilgi kilo=80"
            return "<b>Bilgilerin</b>\n" + profil_metni(profil) + (
                "\n\n" + eksik_metni(profil) if profil.eksikler() else ek)
        degisen, hatalar = guncelle(profil, arguman)
        if degisen:
            durum.profil_kaydet(profil)
            durum.yeniden_bak()
        satirlar = []
        if degisen:
            satirlar.append("✅ Kaydettim: " + ", ".join(AD[a] for a in degisen))
        satirlar += ["⚠️ " + html_kacis(h) for h in hatalar]
        if not degisen and not hatalar:
            satirlar.append("Zaten böyle kayıtlıydı.")
        satirlar.append("\n" + (eksik_metni(profil) if profil.eksikler() else
                                profil_metni(profil) + ("\n\nİlanlara bu bilgilerle yeniden bakıyorum."
                                                        if degisen else "")))
        return "\n".join(satirlar)
    if komut == "duraklat":
        durum.v["duraklat"] = True
        return "⏸ İlanlar durduruldu. Başlatmak için /devam yaz."
    if komut == "devam":
        durum.v["duraklat"] = False
        durum.hemen_tara()
        return "▶️ Yeniden başladı."
    return "Bu komutu tanımıyorum. Liste için /yardim yaz."
