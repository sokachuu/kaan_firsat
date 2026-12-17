"""Telegram mesajlarının biçimi."""
import re
from datetime import date

from bot.ortak import html_kacis, kisalt, sade

from .metin import gun_yaz, temiz_url
from .sartlar import ad_duzelt

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
ETIKET = {"cezaevi": "🔴 <b>CEZAEVİ ALIMI</b>", "katip": "⌨️ <b>KÂTİPLİK ALIMI</b>", "orman": "🌲 <b>ORMAN İŞÇİSİ ALIMI</b>"}
NEDEN_ADI = {
    "bolum": "lise bölümü şartı", "belge_guvenlik": "özel güvenlik kartı", "cinsiyet": "yalnızca kadın",
    "deneyim": "iş deneyimi", "belge_bilgisayar": "bilgisayar sertifikası", "belge_operator": "operatör belgesi",
    "belge_ustalik": "ustalık/meslek belgesi", "belge_diger": "başka bir belge", "ehliyet": "ehliyet sınıfı",
    "askerlik": "askerliğini yapmış olmak", "yas": "yaş", "ikamet": "ikamet", "puan": "KPSS puanı", "boy": "boy",
    "ogrenci": "üniversite kaydı", "ozel_grup": "engelli/eski hükümlü/TMY",
}


def baslik_yaz(baslik):
    return kisalt(ad_duzelt(re.sub(r"\s*\[[^\]]*\]\s*$", "", baslik)), 170)


def kalan_gun(gun, bugun=None):
    n = (gun - (bugun or date.today())).days
    return "bugün son gün" if n == 0 else "yarın bitiyor" if n == 1 else f"{n} gün kaldı" if n > 0 else "süresi doldu"


def son_gun_satiri(gun, saat=None, bugun=None):
    if not gun:
        return "🗓 Son başvuru gününü okuyamadım, ilandan bak"
    s = f", saat {saat.replace(':', '.')}" if saat else ""
    return f"🗓 Son başvuru: <b>{gun_yaz(gun)} {GUNLER[gun.weekday()]}{s}</b> ({kalan_gun(gun, bugun)})"


def _kadro_satiri(k, kpss=True):
    ek = []
    if k.adet:
        ek.append(f"{k.adet:,} kişi".replace(",", "."))
    if k.taban and kpss:
        ek.append(f"KPSS en az {k.taban:g}")
    return f"• {html_kacis(kisalt(k.ad, 90))}" + (": " + ", ".join(ek) if ek else "")


def _sehir(metin):
    return " / ".join(ad_duzelt(p) for p in (metin or "").split("/") if p.strip()) if metin else ""


def ilan_mesaji(ilan, uyanlar, oncelik=None, bugun=None):
    """uyanlar: [(kadro, sonuç)] -> (metin, butonlar)."""
    notlu = any(s.durum == "notlu" for _, s in uyanlar)
    satirlar = [ETIKET.get(oncelik) or ("🟡 <b>ŞARTLI İLAN</b>" if notlu else "🟢 <b>SANA UYGUN İLAN</b>")]
    satirlar.append(f"<b>{html_kacis(baslik_yaz(ilan.baslik))}</b>")
    if ilan.ozel.get("iskur") and ilan.kurum:
        satirlar.append(html_kacis(ad_duzelt(ilan.kurum)))
    if ilan.sehir:
        satirlar.append(f"📍 {html_kacis(_sehir(ilan.sehir))}")

    satirlar += ["", "<b>Sana uyan kadrolar</b>" if not notlu else "<b>Bakabileceğin kadrolar</b>"]
    satirlar += [_kadro_satiri(k) for k, _ in uyanlar[:8]]
    if len(uyanlar) > 8:
        satirlar.append(f"• ve {len(uyanlar) - 8} kadro daha")

    notlar = {}
    for k, s in uyanlar:
        for _, aciklama in s.notlar:
            notlar.setdefault(aciklama, []).append(k.ad)
    if notlar:
        satirlar += ["", "<b>Dikkat</b>"]
        for aciklama, adlar in notlar.items():
            kim = "" if len(set(adlar)) == len({k.ad for k, _ in uyanlar}) else \
                f"{', '.join(dict.fromkeys(kisalt(a, 40) for a in adlar))}: "
            satirlar.append(f"⚠️ {html_kacis(kim + aciklama)}")

    satirlar.append("")
    secim = ilan.ozel.get("secim")
    if secim:
        satirlar.append(f"📝 {html_kacis(secim)}")
    satirlar += [f"ℹ️ {html_kacis(b)}" for b in ilan.ozel.get("bilgi") or []]
    satirlar += [f"📊 {html_kacis(b)}" for b in ilan.ozel.get("taban") or []]
    satirlar.append(son_gun_satiri(ilan.son_gun, ilan.son_saat, bugun))
    return _kirp(satirlar), _butonlar(ilan)


def belirsiz_mesaji(ilan, neden, oncelik=None, bugun=None, etiket=None):
    satirlar = [etiket or ETIKET.get(oncelik) or "🔎 <b>KONTROL ET</b>", f"<b>{html_kacis(baslik_yaz(ilan.baslik))}</b>"]
    if ilan.kurum and sade(ilan.kurum)[:12] not in sade(ilan.baslik):
        satirlar.append(html_kacis(ad_duzelt(ilan.kurum)))
    satirlar += ["", html_kacis(neden), "", son_gun_satiri(ilan.son_gun, ilan.son_saat, bugun)]
    return _kirp(satirlar), _butonlar(ilan)


def _butonlar(ilan):
    b = [("📄 Resmî ilanı aç", temiz_url(ilan.url))]
    if ilan.ozel.get("kilavuz"):
        b.append(("📘 Kılavuzu aç", temiz_url(ilan.ozel["kilavuz"])))
    return b


def _kirp(satirlar):
    metin = "\n".join(satirlar)
    while len(metin) > 3900 and len(satirlar) > 4:
        satirlar = satirlar[:-3] + satirlar[-2:]
        metin = "\n".join(satirlar)
    return metin


def liste_mesaji(acik, baslik, bugun=None):
    satirlar = [f"<b>{baslik}</b>"]
    for a in acik[:25]:
        gun = date.fromisoformat(a["son"]) if a.get("son") else None
        kalan = f"{gun.day}.{gun.month:02d} ({kalan_gun(gun, bugun)})" if gun else "son gün okunamadı"
        isaret = {"uygun": "🟢", "notlu": "🟡", "belirsiz": "🔎"}.get(a.get("d"), "•")
        satirlar.append(f"{isaret} <a href=\"{html_kacis(temiz_url(a['url']))}\">{html_kacis(kisalt(a['baslik'], 90))}</a>\n"
                        f"     {html_kacis(kisalt(a.get('kadro') or '', 80))} · {kalan}")
    return "\n\n".join(satirlar)


def elenme_ozeti(elenme, en_fazla=6):
    sayac = {}
    for _, k in elenme:
        sayac[k] = sayac.get(k, 0) + 1
    return [f"• {NEDEN_ADI.get(k, k)}: {n}" for k, n in sorted(sayac.items(), key=lambda x: -x[1])[:en_fazla]]
