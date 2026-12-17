"""Sözleşmeli er / uzman erbaş alımları: şartlar sayfada değil, PDF başvuru kılavuzunda yazar."""
import io
import re
from datetime import date

from bot.ortak import sade

from .kurallar import Sonuc, kilo_notu
from .metin import duz, gun_yaz, son_basvuru, tarihler

_ISARET = re.compile(r"^(?:\(?\d{1,2}\)|\(?[a-zçğıöşü]{1,2}\)|\([IVX]+\)|[a-zçğıöşü]{1,2}\.|\d{1,2}\.)\s")
_DOGUM = re.compile(r"(?:doğanlar|doğmuş|doğumlu)")


def pdf_metni(icerik):
    from pypdf import PdfReader
    sayfalar = PdfReader(io.BytesIO(icerik)).pages
    return "\n".join((s.extract_text() or "") for s in sayfalar)


def _satir_maddeleri(metin):
    """PDF'te bölünmüş satırları maddeler hâlinde birleştirir."""
    cikan = []
    for s in (duz(x) for x in metin.split("\n")):
        if not s or re.match(r"^(?:[-–]?\s*\d{1,3}\s*[-–]?|\d{1,2}/\d{1,2}|ÖZEL.*|HİZMETE ÖZEL.*)$", s):
            continue
        if _ISARET.match(s) or not cikan:
            cikan.append(s)
        else:
            cikan[-1] += " " + s
    return cikan


def kilavuz_oku(metin):
    """Kılavuz metninden şartları çıkarır; okunamayan her şey None kalır."""
    v = {"dogum": None, "askerlik": None, "boy_kilo": {}, "tolerans": 0, "en_az_boy": None, "kpss": None,
         "adet": None, "son_gun": None, "son_saat": None, "ucret": None, "bilgi": []}
    maddeler = _satir_maddeleri(metin)
    butun = " ".join(maddeler)
    s = sade(butun)

    # --- doğum aralığı: askerliğini yapmamışlar için ayrı bir aralık varsa o geçerlidir
    araliklar = []
    for m in _DOGUM.finditer(butun):
        onceki = butun[max(0, m.start() - 110):m.start()]
        ts = [t for t, _, _ in tarihler(onceki) if 1970 <= t.year <= date.today().year - 14]
        if not ts:
            continue
        cevre = sade(butun[max(0, m.start() - 420):m.start()])
        yapmis = cevre.rfind("tamamlamis olanlar")
        yapmamis = cevre.rfind("baslamamis")
        tip = "yapmamis" if yapmamis > yapmis else "yapmis" if yapmis >= 0 else "hepsi"
        if "aras" in sade(onceki) and len(ts) >= 2:
            araliklar.append((tip, min(ts[-2:]), max(ts[-2:])))
        elif "sonra" in sade(onceki):
            araliklar.append((tip, ts[-1], None))
    if araliklar:
        v["dogum"] = araliklar

    # --- askerlik
    if re.search(r"askerlik hizmetini yapma sarti aranma|askerlik hizmetine baslamamis|"
                 r"askerli(?:gini|k hizmetini) (?:henuz )?yapmamis", s):
        v["askerlik"] = "gerekmez"
    elif re.search(r"askerlik (?:gorevini|hizmetini) (?:yapiyor|yapmis|yapmakta|tamamlamis)"
                   r"(?: \w+){0,4} (?:terhis|tamamlamis|yapmis|muaf)", s):
        v["askerlik"] = "sart"

    # --- boy / kilo
    for m in re.finditer(r"(?m)^\s*(?:\d{1,2}\s+)?(1[5-9]\d|20\d|210)\s+(\d{2,3})\s+(\d{2,3})\s*$", metin):
        boy, alt, ust = (int(x) for x in m.groups())
        if 35 <= alt < ust <= 140 and boy not in v["boy_kilo"]:
            v["boy_kilo"][boy] = (alt, ust)
    m = re.search(r"ust sinir\w* (?:\w+ ){0,3}(\d{1,2}) kg fazla olabilir", s)
    if m:
        v["tolerans"] = int(m.group(1))
    m = re.search(r"en az (1[5-8]\d) cm", s)
    if m:
        v["en_az_boy"] = int(m.group(1))

    # --- KPSS
    m = re.search(r"kpss (?:taban )?puan\w*(?: \w+){0,6}? en az (\d{2})\b", s)
    if m and 40 <= int(m.group(1)) <= 90:
        v["kpss"] = float(m.group(1))

    # --- sayılar ve takvim
    m = re.search(r"toplam(?: temin)?\s+([\d.]{3,7})\s+(?:uzman erbaş|sözleşmeli er)", butun)
    if m:
        v["adet"] = int(m.group(1).replace(".", ""))
    v["son_gun"], v["son_saat"] = son_basvuru(maddeler)
    m = re.search(r"en az (üç|dört|beş|iki|\d) yıllık sözleşme", butun)
    if m:
        n = {"iki": 2, "üç": 3, "dört": 4, "beş": 5}.get(m.group(1), m.group(1))
        ek = " Süre bitmeden tek taraflı ayrılamıyorsun." if "tek tarafli olarak feshedemez" in s else ""
        v["bilgi"].append(f"En az {n} yıllık sözleşme imzalanıyor.{ek}")
    if re.search(r"gorev suresince kislada iskan", s):
        v["bilgi"].append("Görev süresince kışlada kalınıyor.")
    return v


def degerlendir(veri, profil):
    """Kılavuz bilgilerini profile göre değerlendirir -> Sonuc."""
    sonuc = Sonuc()
    if profil.cinsiyet == "kadin":
        sonuc.ele("cinsiyet", "Yalnızca erkek alıyor")
    if not veri:
        sonuc.not_et("kilavuz", "Şartlar PDF kılavuzda; bot okuyamadı, kılavuzu aç")
        return sonuc

    if veri.get("askerlik") == "sart" and profil.askerlik == "tecilli":
        sonuc.ele("askerlik", "Askerliğini yapıyor ya da yapmış olmanı istiyor")
    elif veri.get("askerlik") is None and profil.askerlik == "tecilli":
        sonuc.not_et("askerlik", "Askerlik şartını kılavuzdan kontrol et")

    if veri.get("dogum") and profil.dogum:
        bizim = "yapmamis" if profil.askerlik == "tecilli" else "yapmis"
        uygun = [a for a in veri["dogum"] if a[0] in (bizim, "hepsi")] or veri["dogum"]
        if not any(alt <= profil.dogum and (ust is None or profil.dogum <= ust) for _, alt, ust in uygun):
            _, alt, ust = uygun[0]
            sonuc.ele("yas", f"{gun_yaz(alt)}" + (f" – {gun_yaz(ust)} arası" if ust else " ve sonrası")
                      + " doğumluları alıyor")
    else:
        sonuc.not_et("yas", "Yaş şartını kılavuzdan kontrol et")

    if veri.get("kpss") and profil.puan and profil.puan < veri["kpss"]:
        sonuc.ele("puan", f"KPSS en az {veri['kpss']:g} istiyor")

    tablo = veri.get("boy_kilo") or {}
    if profil.boy:
        en_az = veri.get("en_az_boy") or (min(tablo) if tablo else None)
        if en_az and profil.boy < en_az:
            sonuc.ele("boy", f"En az {en_az} cm boy istiyor")
        elif profil.boy in tablo:
            alt, ust = tablo[profil.boy]
            kilo_notu(profil, alt, ust + (veri.get("tolerans") or 0), sonuc)
        elif not tablo:
            sonuc.not_et("kilo", "Boy-kilo tablosunu kılavuzdan kontrol et")
    return sonuc
