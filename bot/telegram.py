"""Telegram: mesaj gönderme, gelen komutları alma ve fırsat mesajının biçimi."""
import time

from curl_cffi import requests as creq

from .ortak import binlik, bulunma, html_kacis, kisalt, log, ondalik, tl


class TelegramHatasi(Exception):
    pass


class Telegram:
    def __init__(self, token):
        self._token = token
        self._taban = f"https://api.telegram.org/bot{token}/"
        self._oturum = creq.Session()

    def _gizle(self, metin):
        return str(metin).replace(self._token, "***")

    def api(self, yontem, **veri):
        son = None
        for deneme in range(3):
            try:
                r = self._oturum.post(self._taban + yontem, json=veri, timeout=40)
                j = r.json()
            except Exception as e:
                son = self._gizle(f"{type(e).__name__}: {e}")
                time.sleep(2 + 3 * deneme)
                continue
            if j.get("ok"):
                return j.get("result")
            if r.status_code == 429:
                time.sleep(min(int((j.get("parameters") or {}).get("retry_after", 5)) + 1, 60))
                continue
            raise TelegramHatasi(self._gizle(j.get("description") or f"HTTP {r.status_code}"))
        raise TelegramHatasi(son or "Telegram'a ulaşılamadı")

    def guncellemeler(self, offset=None):
        veri = {"timeout": 0, "allowed_updates": ["message"]}
        if offset:
            veri["offset"] = offset
        return self.api("getUpdates", **veri) or []

    def mesaj(self, sohbet, metin, sessiz=False, buton=None):
        veri = {"chat_id": sohbet, "text": metin, "parse_mode": "HTML", "disable_notification": bool(sessiz),
                "link_preview_options": {"is_disabled": True}}
        if buton:
            veri["reply_markup"] = {"inline_keyboard": [[{"text": buton[0], "url": buton[1]}]]}
        return self.api("sendMessage", **veri)

    def foto(self, sohbet, foto_url, aciklama, sessiz=False, buton=None):
        if foto_url:
            veri = {"chat_id": sohbet, "photo": foto_url, "caption": aciklama, "parse_mode": "HTML",
                    "disable_notification": bool(sessiz)}
            if buton:
                veri["reply_markup"] = {"inline_keyboard": [[{"text": buton[0], "url": buton[1]}]]}
            try:
                return self.api("sendPhoto", **veri)
            except TelegramHatasi as e:
                log("fotoğraf gönderilemedi, yazı olarak gönderiliyor:", e)
        return self.mesaj(sohbet, aciklama, sessiz=sessiz, buton=buton)

    def komut_menusu(self, komutlar):
        self.api("setMyCommands", commands=[{"command": k, "description": a} for k, a in komutlar])


# ---------------------------------------------------------------- fırsat mesajı
def firsat_mesaji(aday, sonuc, ayar):
    """Fırsat için fotoğraf altı yazısı (en fazla ~1000 karakter) ve buton döner."""
    magaza = aday.get("magaza") or "Mağaza"
    satirlar = [f"🔥 <b>%{sonuc['indirim']} indirim</b> · {html_kacis(magaza)}",
                f"<b>{html_kacis(kisalt(sonuc.get('ad') or aday.get('ad'), 140))}</b>", ""]

    fiyat_satiri = f"💰 <b>{tl(sonuc['fiyat'])}</b>"
    normal = sonuc.get("normal_fiyat")
    if normal and normal > sonuc["fiyat"]:
        fiyat_satiri += f" (normalde ~{tl(round(normal, -1) if normal >= 100 else normal)})"
    elif (sonuc.get("liste_fiyat") or 0) > sonuc["fiyat"]:
        fiyat_satiri += f"  <s>{tl(sonuc['liste_fiyat'])}</s>"
    satirlar.append(fiyat_satiri)
    if sonuc.get("kargo_bedava"):
        satirlar.append("🚚 Kargo bedava")
    else:
        satirlar.append(f"🚚 Kargo ücretli (tahmini +{tl(sonuc.get('kargo', 0))})")

    from .kurallar import sure_eki
    k = sonuc.get("kanit") or {}
    if sonuc.get("kanit_tam"):
        satirlar.append(f"📉 Son {ayar['gecmis_ay']} ayın en düşük fiyatı")
    else:
        satirlar.append(f"📉 Son {sure_eki(k.get('kapsam', 30), 'un')} en düşük fiyatı "
                        f"({ayar['gecmis_ay']} aylık geçmişi henüz yok)")
    if k.get("etiket"):
        satirlar.append(f"      ↳ {html_kacis(k['etiket'])}")
    if sonuc.get("piyasanin_en_ucuzu"):
        satirlar.append("🏆 Şu an piyasadaki en ucuz fiyat")

    satirlar.append(f"⭐ {ondalik(sonuc['puan'])} · {binlik(sonuc.get('yorum') or 0)} değerlendirme")
    if sonuc.get("satici"):
        sp = f" ({ondalik(sonuc['satici_puani'])})" if sonuc.get("satici_puani") is not None else ""
        satirlar.append(f"🏪 Satıcı: {html_kacis(kisalt(sonuc['satici'], 40))}{sp}")
    if sonuc.get("beden"):
        satirlar.append(f"👕 Bedenin stokta: {html_kacis(sonuc['beden'])}")
    if sonuc.get("notlar"):
        satirlar.append("💡 " + html_kacis(" · ".join(sonuc["notlar"])))
    metin = "\n".join(satirlar)
    if len(metin) > 1000:
        metin = metin[:990] + "…"
    return metin, (f"🛒 {bulunma(magaza)} aç", sonuc.get("beden_url") or aday["url"])
