"""Geçen alımlarda lise mezunlarının (KPSS P94) sınava çağrılma tabanları.

Yalnızca komisyonların duyurduğu puanlar vardır; burada olmayan alım için mesaja taban yazılmaz.
Dönem : Haziran 2026 Adalet Bakanlığı alımları (cezaevleri 5.766, adliyeler 7.615 kişi), genel kontenjan.
Derleme kaynakları:
  cezaevleri : https://www.infazvekoruma.net/dosyalar/cte-2026-yili-5766-personel-alimi-aradiginiz-tum-branslara-h2621.html
  adliyeler  : https://katiprehberi.com.tr/blog/zabit-katipligi-basvuru-sartlari-ve-kpss-taban-puanlari
Örnekle doğrulanan resmî sayfalar: ankara, ceyhan, igdir, erzurum, konya, osmaniye .adalet.gov.tr
Klavye sayıları (sözlüye çağrılan son adayın 3 dakikada yazdığı doğru kelime) komisyon duyurularındandır.
"""
import re

from bot.ortak import sade

DONEM = "Haziran 2026"

# ilçe adliyelerinin illeri (il adıyla aynı olanlar yazılmaz)
ILCE = {"Elmalı": "Antalya", "Manavgat": "Antalya", "Nazilli": "Aydın", "Söke": "Aydın", "Bandırma": "Balıkesir",
        "Burhaniye": "Balıkesir", "Patnos": "Ağrı", "Dinar": "Afyonkarahisar", "Ceyhan": "Adana",
        "Ankara Batı": "Ankara", "İstanbul Anadolu": "İstanbul", "Bakırköy": "İstanbul", "Kadirli": "Osmaniye",
        "Kozan": "Adana", "Dörtyol": "Hatay", "İskenderun": "Hatay", "Kırıkhan": "Hatay", "Reyhanlı": "Hatay",
        "Elbistan": "Kahramanmaraş", "İslahiye": "Gaziantep", "Nizip": "Gaziantep", "Anamur": "Mersin",
        "Silifke": "Mersin", "Tarsus": "Mersin"}

IKM_ERKEK = {
    "Adana": 80.18, "Amasya": 75.36, "Ankara": 82.32, "Ankara Batı": 76.41, "Antalya": 74.12, "Elmalı": 75.85,
    "Manavgat": 70.06, "Artvin": 75.54, "Nazilli": 72.25, "Söke": 70.31, "Balıkesir": 76.45, "Bandırma": 73.25,
    "Bilecik": 74.63, "Çorum": 79.21, "Bolu": 77.34, "Bitlis": 78.76, "Erzurum": 79.21, "Eskişehir": 74.60,
    "Gaziantep": 78.24, "Hatay": 74.85, "Iğdır": 74.38, "İstanbul Anadolu": 74.75, "Bakırköy": 75.10,
    "İzmir": 74.63, "Kars": 74.23, "Kayseri": 78.95, "Kırıkkale": 79.24, "Kırklareli": 70.14, "Kırşehir": 77.30,
    "Kocaeli": 73.99, "Konya": 76.22, "Muğla": 75.40, "Şanlıurfa": 79.05, "Tokat": 70.24, "Van": 77.87,
    "Yozgat": 75.23}
CEZAEVI_SOFOR = {
    "Patnos": 70.14, "Ankara": 70.06, "Ankara Batı": 70.25, "Elmalı": 70.00, "Balıkesir": 70.76, "Burhaniye": 72.37,
    "Çorum": 70.08, "Erzincan": 71.36, "Erzurum": 71.23, "Eskişehir": 70.42, "Gaziantep": 70.20,
    "İstanbul Anadolu": 70.07, "Bakırköy": 70.26, "İzmir": 70.00, "Kayseri": 70.54, "Kırıkkale": 70.06,
    "Kırklareli": 76.05, "Kırşehir": 70.06, "Kocaeli": 70.09, "Muğla": 75.80, "Van": 70.05}
CEZAEVI_KATIP = {
    "Adana": 72.95, "Ceyhan": 70.06, "Dinar": 70.17, "Patnos": 70.15, "Ankara": 78.24, "Antalya": 79.78,
    "Elmalı": 70.16, "Manavgat": 70.12, "Ardahan": 72.51, "Artvin": 70.12, "Aydın": 70.05, "Nazilli": 71.81,
    "Söke": 71.08, "Burhaniye": 71.95, "Bandırma": 70.17, "Batman": 73.94, "Bursa": 74.12, "Çanakkale": 70.51,
    "Erzincan": 70.07, "Erzurum": 76.89, "Gaziantep": 75.05, "Iğdır": 70.64, "İstanbul Anadolu": 73.91,
    "Bakırköy": 70.01, "İzmir": 75.17, "Kahramanmaraş": 71.74, "Kayseri": 79.76, "Kırıkkale": 72.11,
    "Kırklareli": 70.23, "Kırşehir": 71.04, "Konya": 71.66, "Şanlıurfa": 78.55, "Şırnak": 70.57, "Tokat": 74.53,
    "Van": 71.75, "Yozgat": 71.48}
ZABIT_KATIBI = {
    "Osmaniye": 70.00, "Kadirli": 70.19, "Ceyhan": 70.23, "Kozan": 70.97, "Hatay": 70.01, "İskenderun": 70.00,
    "Dörtyol": 70.09, "Kırıkhan": 70.40, "Reyhanlı": 70.09, "Elbistan": 70.06, "Gaziantep": 70.01,
    "İslahiye": 70.06, "Nizip": 70.07, "Kilis": 70.03, "Anamur": 70.00, "Silifke": 70.21, "Tarsus": 70.00,
    "Ankara": 70.01, "İzmir": 70.00, "Bursa": 70.00, "Antalya": 70.00, "Konya": 70.04, "Kayseri": 70.02}
KLAVYE = {"Osmaniye": 102, "Hatay": 103, "Gaziantep": 122, "Adana": 129, "Sivas": 113, "Konya": 119, "Düzce": 104,
          "Muş": 98}


def _tablo(kadro_adi, grup):
    s = sade(kadro_adi)
    if re.search(r"infaz ve koruma", s):
        return "ikm", IKM_ERKEK
    if re.search(r"infaz kurumu katib", s):
        return "katip", CEZAEVI_KATIP
    if re.search(r"zabit katib", s):
        return "zabit", ZABIT_KATIBI
    if re.search(r"sofor", s) and grup == "cte":
        return "sofor", CEZAEVI_SOFOR
    return None, None


def _p(x):
    return f"{x:.2f}".replace(".", ",")


def taban_satiri(kadro, profil, grup):
    """Adalet Bakanlığı kadroları için geçen alımın lise tabanı; bilinmiyorsa ''."""
    if grup not in ("cte", "pgm"):
        return ""
    tur, tablo = _tablo(kadro.ad, grup)
    if not tablo or (tur == "ikm" and profil.cinsiyet != "erkek"):
        return ""
    kendi = [(y, p) for y, p in tablo.items() if profil.il and ILCE.get(y, y) == profil.il]
    dusuk = [x for x in sorted(tablo.items(), key=lambda x: x[1]) if x not in kendi][:5]
    yerler = " · ".join(f"{y} {_p(p)}" for y, p in kendi + dusuk)
    metin = f"{kadro.ad}: geçen alımda ({DONEM}) lise mezunlarının çağrıldığı en düşük puanlar: {yerler}"
    if tur == "ikm":
        y, p = max(tablo.items(), key=lambda x: x[1])
        metin += f". En yüksek taban {y} {_p(p)}"
    if tur == "zabit":
        n = KLAVYE.get(profil.il)
        metin += (f". Sözlüye klavye sırasıyla çağırıyorlar; {profil.il}'de son çağrılan 3 dakikada {n} doğru kelime "
                  "yazmış" if n else ". Sözlüye KPSS'ye göre değil, klavyede yazılan doğru kelimeye göre çağırıyorlar")
    return metin
