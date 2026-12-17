"""Bir kadronun bot sahibine uyup uymadığına karar verir.

Sonuç üç çeşittir:
  uygun  : okunan bütün şartlar tutuyor
  notlu  : başvuru mümkün olabilir ama dikkat edilecek bir şart var ya da bir şart okunamadı
  elendi : tutmayan kesin bir şart var
"""
import re
from dataclasses import dataclass, field
from datetime import date

from bot.ortak import kisalt, sade

from .metin import gun_yaz, iller, maddeler, tarihler
from .profil import BELGELER


@dataclass
class Sonuc:
    durum: str = "uygun"
    nedenler: list = field(default_factory=list)     # [(kod, açıklama)]
    notlar: list = field(default_factory=list)       # [(kod, açıklama)]

    def ele(self, kod, aciklama):
        self.durum = "elendi"
        if kod not in {k for k, _ in self.nedenler}:
            self.nedenler.append((kod, aciklama))

    def not_et(self, kod, aciklama):
        if self.durum == "uygun":
            self.durum = "notlu"
        if kod not in {k for k, _ in self.notlar}:
            self.notlar.append((kod, aciklama))


# ---------------------------------------------------------------- öğrenim düzeyi ve bölüm
_LISE = re.compile(r"\bp ?94\b|kpssp94|\bortaogretim|\blise|meslek lise")
_UST = re.compile(r"\bp ?93\b|\bp ?3\b|kpssp93|kpssp3|\bon ?lisans|\blisans|yuksekokul|fakulte|yuksekogretim|"
                  r"universitelerin")
_ALT = re.compile(r"\b(ilkogretim|ilkokul|ortaokul|okur yazar)")
_GENEL_OKUL = re.compile(
    r"herhangi bir (?:ortaogretim|lise|okul|alan|bolum|program|dal)"
    r"|\ben az (?:lise|ortaogretim|ilkogretim|ilkokul|ortaokul)"
    r"|(?:\bortaogretim|\blise)(?: lise)?(?: (?:ve|veya|ya da) dengi)?(?: (?:okul|kurum|duzey|seviye)\w*)*"
    r"(?: (?:ve|veya) dengi(?: okul\w*)?)? mezun"
    r"|\b(?:ilkogretim|ilkokul|ortaokul) (?:veya \w+ )?mezun")
_OZEL_ALAN = re.compile(r"\b(?:alan|dal|bolum|program)(?:i|in|inin|indan|inden|lar|ler|lari|leri|larinin|lerinin|"
                        r"larindan|lerinden|larinda|lerinde|u|unun|undan)?\b")
_MEZUN_DISI = re.compile(r"ogrenci|basvuru yapamaz|mezun(?:u|iyeti)? (?:olma|bulunma)mak|mezun olma(?:mak|yan)|"
                         r"kpss|puan|diploma|denklik|bir ust ogrenim|ust ogrenim")


def lise_duzeyi(kadro, ilan):
    """Kadro lise mezununa açık mı: True / False / None (anlaşılamadı)."""
    oz = sade(kadro.ad + "\n" + kadro.metin)
    for s in (oz, sade(ilan.genel)):
        if re.search(r"\bp ?94\b|kpss ?p? ?94", s):
            return True
        lise, ust, alt = bool(_LISE.search(s)), bool(_UST.search(s)), bool(_ALT.search(s))
        if lise and re.search(r"(?:ortaogretim|lise)(?: \w+){0,12} mezun|mezun(?: \w+){0,4} (?:ortaogretim|lise)|"
                              r"^(?:\w+ ){0,12}ortaogretim\b", s):
            return True
        if alt and not re.search(r"en fazla (?:ilkogretim|ilkokul|ortaokul)", s):
            return True
        if lise and not ust:
            return True
        if ust:
            return False
    return None


def _bolum(oz, sonuc, genel_metinden=False):
    genel, ozel = False, None
    for m in oz:
        s = sade(m)
        if "mezun" not in s or _MEZUN_DISI.search(s) or (
                genel_metinden and re.search(r"gosterir ogrenim belge|basari listesi|siralamayi takiben", s)):
            continue                                   # belge ve sıralama maddeleri başvuru şartı değildir
        lise = re.search(r"\bortaogretim|\blise", s)
        if _GENEL_OKUL.search(s) and (lise or _ALT.search(s)):
            genel = True
        elif not lise and re.search(r"on ?lisans|\blisans|yuksekokul|fakulte|yuksekogretim|universite", s):
            continue
        elif _OZEL_ALAN.search(s):
            ozel = m
    if ozel and not (genel and genel_metinden):     # genel metinde ikisi birden geçiyorsa kesin sayılmaz
        sonuc.ele("bolum", "Belirli bir lise bölümü/alanı istiyor")
        return True
    return genel and not ozel


# ---------------------------------------------------------------- belgeler
_BELGE = [
    ("guvenlik", re.compile(r"guvenlik gorevlisi kimlik|ozel guvenlik (?:\w+ ){0,2}(?:kimlik|kart|sertifika)|"
                            r"silahli ozel guvenlik|guvenlik kimlik kart")),
    ("src", re.compile(r"\bsrc\b")),
    ("hijyen", re.compile(r"\bhijyen\b.*\b(?:belge|sertifika|egitim)")),
    ("bilgisayar", re.compile(r"(?:bilgisayar|daktilo|operatorluk|isletmenli[gk])\w*(?: \w+){0,8} "
                              r"(?:sertifika|belge|kurs)")),
    ("operator", re.compile(r"operator\w* (?:\w+ )?(?:belge|sertifika|ehliyet)|is makine\w* (?:operator|kullan)")),
    ("ustalik", re.compile(r"\bustalik|\bkalfalik|mesleki yeterlilik|\bmyk\b|ascilik (?:belge|sertifika)|"
                           r"atesci\w* (?:belge|sertifika)|bonservis")),
]
_BELGE_GENEL = re.compile(r"\b(?:sertifika\w*|belge(?:si|sine|sini|lerine)?)(?: \w+){0,3} (?:sahi[pb]|ibraz|belgelendir)")
_BELGE_DISI = re.compile(r"saglik|surucu|denkli|mezuniyet|diploma|askerlik|terhis|adli sicil|hizmet dokum|"
                         r"tercih sebebi|tercih edil|tercihen|oncelik|gercege aykiri|sisteme|yuklen|e devlet|"
                         r"fotokopi|ornegi|suret|noter|\basli|onaylan|\bbu belge|ikamet|ogrenim|sonuc belge|kpss|"
                         r"kimlik|nufus|eksiksiz|teslim")
_SART = re.compile(r"sahi[pb]|sart|gerek|zorunlu|belgelendir|ibraz|olmak|almis")


def _belgeler(maddeler_, profil, sonuc):
    for m in maddeler_:
        s = sade(m)
        if not _SART.search(s) or re.search(r"tercih sebebi|tercih edil|tercihen|oncelik", s):
            continue
        bulundu = False
        for kod, desen in _BELGE:
            if not desen.search(s):
                continue
            if kod != "guvenlik" and re.search(r"gercege aykiri|sisteme|yuklen|fotokopi|suret|\basli", s):
                continue
            bulundu = True
            if kod in profil.belge:
                break
            if kod in ("src", "hijyen"):
                sonuc.not_et("belge_" + kod, f"{BELGELER[kod][0].upper() + BELGELER[kod][1:]} istiyor")
            else:
                sonuc.ele("belge_" + kod, f"{BELGELER[kod]} istiyor")
            break
        if not bulundu and _BELGE_GENEL.search(s) and not _BELGE_DISI.search(s):
            # türü bilinmeyen belge: sertifika/kurs açıkça isteniyorsa elenir, yoksa yazısı nota konur
            if re.search(r"sertifika|\bkurs", s):
                sonuc.ele("belge_diger", "Özel bir sertifika istiyor")
            else:
                sonuc.not_et("belge_diger", f"Belge istiyor: «{kisalt(m, 110)}»")


_SAYI = r"(?:\d{1,2}|bir|iki|uc|dort|bes|alti|yedi|sekiz|dokuz|on)"
_DENEYIM = re.compile(rf"\b{_SAYI}(?: \w+)? (?:yil|yillik|ay|aylik)\b.*\b(?:tecrube|deneyim|calismis|calisti|"
                      rf"calistig|gorev yapmis)|\b(?:tecrube|deneyim)\w*\b.*\b{_SAYI}(?: \w+)? (?:yil|yillik)\b")


def _deneyim(maddeler_, sonuc):
    for m in maddeler_:
        s = sade(m)
        if _DENEYIM.search(s) and not re.search(
                r"sozlesme|fesh|fesih|atanamay|memur kadro|tercih sebebi|tercihen|tercih edil", s):
            sonuc.ele("deneyim", "İş deneyimi istiyor")
            return


_SINIF_ADI = r"(?:m|a[12]?|b1?e?|c1?e?|d1?e?|f|g|e)"
_SINIF_LISTE = re.compile(rf"\b({_SINIF_ADI}(?: (?:(?:ve|veya|ya da|yahut) )?{_SINIF_ADI})*) (?:\w+ ){{0,2}}?(?:sinif|tipi?\b|surucu|ehliyet)")


def ehliyet_siniflari(metin, yeni=False):
    """'(E) ve (G) sınıfı' -> (['e','g'], True); 'B veya E sınıfı ... D sınıfı' -> (['b','e','d'], False)."""
    s = sade(metin)
    # "1 Ocak 2016 öncesi B, sonrası D1": ehliyetini 2016'dan sonra alanlar için sonraki sınıf geçerlidir
    if yeni and "2016" in s and "oncesi" in s and "sonrasi" in s:
        s = s[s.index("sonrasi"):]
    siniflar, hepsi = [], False
    for m in _SINIF_LISTE.finditer(s):
        parca = m.group(1)
        for x in re.findall(rf"\b{_SINIF_ADI}\b", parca):
            if x not in siniflar:
                siniflar.append(x)
        hepsi = hepsi or re.search(rf"\b{_SINIF_ADI} ve {_SINIF_ADI}\b", parca) is not None
    return siniflar, hepsi


def _ehliyet(maddeler_, profil, sonuc, oncelikli):
    belirsiz = False
    for m in maddeler_:
        s = sade(m)
        if not re.search(r"surucu bel|ehliyet(?!siz)", s):
            continue
        if re.search(r"tercih sebebi|tercih edil|tercihen|sisteme|yuklen|fotokopi|suret|ornegi|\basli|saglik rapor", s):
            continue
        siniflar, hepsi = ehliyet_siniflari(m, yeni=bool(profil.dogum and profil.dogum.year >= 1998))
        kapsam = profil.ehliyet_kapsami()
        if not siniflar:
            belirsiz = True
            continue
        tamam = set(siniflar) <= kapsam if hepsi else bool(set(siniflar) & kapsam)
        if not tamam:
            ad = (" ve " if hepsi else " / ").join(x.upper() for x in siniflar[:3])
            if oncelikli:
                sonuc.not_et("ehliyet", f"{ad} sınıfı ehliyet şart; sende yok")
            else:
                sonuc.ele("ehliyet", f"{ad} sınıfı ehliyet istiyor")
        return
    if belirsiz:
        if not profil.ehliyet:
            sonuc.ele("ehliyet", "Sürücü belgesi istiyor")
        else:
            sonuc.not_et("ehliyet", "Sürücü belgesi istiyor; hangi sınıf olduğunu ilandan kontrol et")


# ---------------------------------------------------------------- askerlik, yaş, öğrencilik, ikamet
_BELGE_LISTESI = re.compile(r"gosterir belge|otomatik|e ?devlet|yuklen|yuklem|askerlik subesi|terhis belgesi|"
                            r"askerlik (?:bilgi|durum belge)|kimlik bilgi|belgesi asl|veri")
_TECIL_OLUR = re.compile(r"ertele|ertelet|tecil|tehir|cagina gelme|sarti aranma|baslamamis|henuz yapma|"
                         r"ilgisi bulunma|ilgisi olma")


def _askerlik(maddeler_, profil, sonuc):
    if profil.cinsiyet == "kadin" or profil.askerlik != "tecilli":
        return
    for m in maddeler_:
        s = sade(m)
        if "askerli" not in s or _BELGE_LISTESI.search(s):
            continue
        if _TECIL_OLUR.search(s):
            return
        if re.search(r"askerli\w*(?: \w+){0,5} (?:yapmis|tamamlamis|bitirmis|yapiyor|terhis|muaf)", s):
            sonuc.ele("askerlik", "Askerliğini yapmış olmanı istiyor")
            return
        if re.search(r"ilisi[gk]", s):
            sonuc.not_et("askerlik", "«Askerlikle ilişiği bulunmamak» yazıyor; tecilin kabul edilip edilmediğini "
                                     "kuruma sor")


_YAZI_SAYI = r"(?: [a-z]+){0,3}"


def _yas(maddeler_, profil, ilan, sonuc):
    if not profil.dogum:
        return
    son = ilan.son_gun or date.today()
    for m in maddeler_:
        s = sade(m)
        if not re.search(r"\byas|dogum|dogan|dogmus", s) or re.search(r"saglik|rapor|emekli|yaslilik", s):
            continue
        if re.search(r"askerlik hizmetini (?:\w+ ){0,4}tamamlamis olanlar", s):
            continue
        gun = date(son.year, 1, 1) if re.search(r"ocak ayinin (?:birinci|ilk|1)", s) else son
        yas = profil.yas(gun)
        for k in re.finditer(rf"\b(\d{{2}}){_YAZI_SAYI} yasini (?:[a-z]+ )??((?:doldur|tamamla|bitir|as|gec)[a-z]+)", s):
            n, fiil = int(k.group(1)), k.group(2)
            olumsuz = re.search(r"m[ae](?:mis|mak|yan)", fiil) is not None
            if olumsuz and yas >= n:
                sonuc.ele("yas", f"{n} yaşını doldurmamış olmanı istiyor")
            elif not olumsuz and yas < n:
                sonuc.ele("yas", f"En az {n} yaşında olmanı istiyor")
        for k in re.finditer(rf"\b(\d{{2}}){_YAZI_SAYI} yasindan gun (\w+)", s):
            n, fiil = int(k.group(1)), k.group(2)
            if fiil.startswith("alma") and fiil != "almak" and yas >= n - 1:
                sonuc.ele("yas", f"{n} yaşından gün almamış olmanı istiyor")
            elif fiil in ("almis", "almak") and yas < n - 1:
                sonuc.ele("yas", f"{n} yaşından gün almış olmanı istiyor")
        ts = [t for t, _, _ in tarihler(m) if 1950 <= t.year <= date.today().year - 10]
        if ts and re.search(r"dog(?:um|an|mus)", s):
            if len(ts) >= 2 and re.search(r"arasinda", s):
                a, b = min(ts[:2]), max(ts[:2])
                if not a <= profil.dogum <= b:
                    sonuc.ele("yas", f"{gun_yaz(a)} – {gun_yaz(b)} arası doğumluları istiyor")
            elif re.search(r"sonra", s) and profil.dogum < ts[0]:
                sonuc.ele("yas", f"{gun_yaz(ts[0])} ve sonrası doğumluları istiyor")


def _ogrencilik(maddeler_, profil, sonuc):
    if profil.universite not in ("orgun", "dondurdum", "acik"):
        return
    for m in maddeler_:
        s = sade(m)
        if not re.search(r"ogrenci|yuksekogretim\w*(?: \w+){0,12} kay[di]", s):
            continue
        if not re.search(r"(?:kayd|kayit|ogrenci)", s) or \
                not re.search(r"bulunmamak|olmamak|bulunmama|olmama|basvuru yapamaz|basvuramaz|bulunmayan|olmayan", s):
            continue
        if re.search(r"askeri ogrenci|disiplin", s):
            continue
        pasif = "pasif" in s
        orgun = re.search(r"orgun|acik|uzaktan", s)
        if profil.universite == "acik" and orgun:
            continue
        if profil.universite == "dondurdum" and orgun and not pasif and "aktif" in s:
            continue
        if re.search(r"ilk basvuru (?:tarih|gun)|basvurunun ilk gun|ilan tarihi itibar", s):
            sonuc.ele("ogrenci", "Başvurular açıldığında üniversite kaydının olmamasını istiyordu")
        elif pasif:
            sonuc.not_et("ogrenci", "Örgün üniversite kaydın açıkken başvuramazsın; pasif (dondurulmuş) kaydı da "
                                    "kabul etmiyor")
        elif orgun:
            sonuc.not_et("ogrenci", "Örgün üniversite kaydın açıkken başvuramazsın")
        else:
            sonuc.not_et("ogrenci", "Üniversite öğrencisi olmamanı istiyor")
        return


def _ikamet(maddeler_, profil, sonuc):
    for m in maddeler_:
        s = sade(m)
        if not re.search(r"\bikamet (?:et|edi|eden)|ikamet sarti|ikametgahi|\bikameti\b", s):
            continue
        if re.search(r"iskan|kisla|belgesi|adres bilgi|ikamet ed(?:ebil|ecek)|ikamet etmeyi|engel", s):
            continue
        yerler = iller(m)
        if not profil.il:
            sonuc.not_et("ikamet", "İkamet şartı var")
        elif yerler and profil.il not in yerler:
            sonuc.ele("ikamet", f"{', '.join(yerler[:3])} ilinde oturma şartı var")
        elif not yerler:
            sonuc.not_et("ikamet", "İkamet şartı var; senin ilçen/ilin kapsamda mı ilandan bak")
        return


# ---------------------------------------------------------------- boy ve kilo
def _cinsiyet_parcasi(s, cinsiyet):
    """'erkeklerde 170 cm kadinlarda 160 cm' -> istenen cinsiyetin parçası."""
    bizim, oteki = ("kadin", "erkek") if cinsiyet == "kadin" else ("erkek", "kadin")
    i, j = s.find(bizim), s.find(oteki)
    if i < 0 or j < 0:
        return s
    return s[i:j] if i < j else s[i:]


_BOY = [re.compile(r"\b(\d{3}) (?:cm|santimetre)\w*(?: den| dan)?(?: daha)? (?:kisa|az)"),
        re.compile(r"en az (\d{3}) (?:cm|santim)"), re.compile(r"en az (\d) (\d{2}) (?:m\b|metre|cm)"),
        re.compile(r"\b(\d{3}) (?:cm|santimetre)")]
_FARK_IKI = re.compile(r"(\d{1,2}) ?(?:ten|den|dan|tan)?(?: kg| kilogram)?\w*(?: ?dan| ?den)? fazla (?:ve |veya )?"
                       r"(\d{1,2}) ?(?:ten|den|dan|tan)?(?: kg| kilogram)?\w*(?: ?dan| ?den)? (?:az|eksik) ol")
_FARK_TEK = [re.compile(r"fark\w* (?:en (?:cok|fazla) )?(\d{1,2}) ?(?:i|u|yi|ten|den|dan|tan)?(?: kg| kilogram)?\w* ?"
                        r"(?:dan |den )?(?:fazla|asma|gecme|olma)"),
             re.compile(r"(\d{1,2}) ?(?:kg|kilogram)\w*(?: dan| den)? fazla fark"),
             re.compile(r"(\d{1,2}) ?(?:kg|kilogram)\w*(?: dan| den)? fazla olma")]


def boy_kilo_sartlari(metin, cinsiyet):
    """-> (en az boy cm, kilo üst farkı, kilo alt farkı); fark = boy-100'e göre."""
    en_az = ust = alt = None
    for m in maddeler(metin):
        s = sade(m)
        if not re.search(r"\bboy|\bkilo", s):
            continue
        parca = _cinsiyet_parcasi(s, cinsiyet)
        if en_az is None:
            for d in _BOY:
                k = d.search(parca)
                if k:
                    n = int(k.group(1)) if len(k.groups()) == 1 else int(k.group(1)) * 100 + int(k.group(2))
                    if 140 <= n <= 200 and not re.search(r"ornegin|ornek", parca[:k.start()]):
                        en_az = n
                        break
        if ust is None:
            k = _FARK_IKI.search(s)
            if k:
                ust, alt = int(k.group(1)), int(k.group(2))
                continue
            for d in _FARK_TEK:
                k = d.search(s)
                if k:
                    ust = alt = int(k.group(1))
                    break
    return en_az, ust, alt


def _boy_kilo(metin, profil, sonuc):
    en_az, ust, alt = boy_kilo_sartlari(metin, profil.cinsiyet)
    if en_az is None and ust is None:
        return None
    if not profil.boy:
        sonuc.not_et("boy", "Boy-kilo şartı var")
        return None
    if en_az and profil.boy < en_az:
        sonuc.ele("boy", f"En az {en_az} cm boy istiyor")
    if ust is None:
        return None
    u, a = profil.boy - 100 + ust, profil.boy - 100 - alt
    return kilo_notu(profil, a, u, sonuc)


def kilo_notu(profil, alt, ust, sonuc):
    """Kilo aralığını kontrol eder; tutmuyorsa not düşer (ölçüm başvurudan sonra olduğu için elemez)."""
    if profil.kilo and (profil.kilo > ust or profil.kilo < alt):
        fark = profil.kilo - ust if profil.kilo > ust else alt - profil.kilo
        yon = "vermen" if profil.kilo > ust else "alman"
        sonuc.not_et("kilo", f"Boyuna göre kilo aralığı {alt}–{ust} kg; ölçüm gününe kadar en az {fark:g} kilo "
                             f"{yon} gerekir".replace(".", ","))
    return alt, ust


# ---------------------------------------------------------------- KPSS
def _kpss(kadro, ilan, profil, sonuc):
    from .sartlar import taban_oku
    oz, genel = sade(kadro.metin), sade(ilan.genel)
    if not re.search(r"kpss|\bp ?94\b|kamu personel\w* secme", oz + " " + genel):
        return None
    taban = kadro.taban
    if taban is None:
        ad, adaylar = sade(kadro.ad), []
        for m in maddeler(ilan.genel):
            s = sade(m)
            if "puan" in s and (ad in s or re.search(r"p ?94|kpss|ortaogretim|lise|puan almis ol", s)):
                n = taban_oku(m)
                if n:
                    adaylar.append((0 if ad in s else 1, len(adaylar), n))
        taban = min(adaylar)[2] if adaylar else None
    yillar = set(re.findall(r"(20\d{2})(?: yili)?(?: (?:kpss|kamu personel|yilinda yapilan))", oz + " " + genel))
    yillar |= set(re.findall(r"kpss ?(20\d{2})", oz + " " + genel))
    if yillar and "2026" not in yillar and max(yillar) < "2026":
        sonuc.not_et("kpss_yil", f"{max(yillar)} KPSS puanını istiyor, 2026 değil")
    elif taban and profil.puan and profil.puan < taban:
        sonuc.ele("puan", f"KPSS en az {taban:g} istiyor")
    return taban


def secim_yontemi(ilan):
    s = sade(ilan.genel)
    if re.search(r"sinav yapilmaksizin|sinavsiz", s):
        return "Sınav yok, KPSS puan sırasına göre alıyor"
    if re.search(r"noter\w*(?: \w+){0,4} kura|kura(?: \w+){0,4} noter|kura (?:cekimi|usulu|sonucu)", s):
        return "Kurayla alıyor" + (", sonra sözlü/uygulamalı sınav var"
                                   if re.search(r"sozlu|uygulamali sinav|mulakat", s) else "")
    if re.search(r"sozlu sinav|uygulamali sinav|mulakat", s):
        katlar = {int({"uc": 3, "dort": 4, "bes": 5, "on": 10}.get(k, k)) for k in re.findall(
            r"\b(\d{1,2}|uc|dort|bes|on)(?: \w+)? kati(?: kadar)?(?: \w+){0,10} (?:sozlu|uygulamali|mulakat|sinav)", s)}
        ek = ""
        if len(katlar) == 2 and len(ilan.kadrolar) == 1:
            ek = f" (önce kontenjanın {max(katlar)}, sonra {min(katlar)} katı)"
        elif katlar:
            ek = " (" + ("kadroya göre " if len(katlar) > 1 else "") + "kontenjanın " + \
                " ya da ".join(map(str, sorted(katlar))) + " katı)"
        return "KPSS sırasına göre sözlü/uygulamalı sınava çağırıyor" + ek
    if re.search(r"puan (?:siralama|ustunlug|sirasi)|en yuksek puan", s):
        return "KPSS puan sırasına göre alıyor"
    return ""


# ---------------------------------------------------------------- ana karar
_OZEL_GRUP = re.compile(r"\bengelli\b|eski hukumlu|\btmy\b|\btmsy\b|terorle mucadelede yaralan|gazi yakin|sehit yakin")


def degerlendir(kadro, ilan, profil, oncelikli=False):
    """Kadroyu profile göre değerlendirir. Lise düzeyinde değilse None döner."""
    duzey = lise_duzeyi(kadro, ilan)
    if duzey is False:
        return None
    sonuc = Sonuc()
    if duzey is None:
        sonuc.not_et("duzey", "Öğrenim şartını okuyamadım; ilandan kontrol et")
    if _OZEL_GRUP.search(sade(ilan.baslik + " " + kadro.ad)) \
            or re.search(r"gecerli engelli belgesi olanlar basvurabilir", sade(ilan.genel)):
        sonuc.ele("ozel_grup", "Engelli / eski hükümlü / TMY alımı")
        return sonuc

    oz, genel = maddeler(kadro.metin), maddeler(ilan.genel)
    tek_tip = len({sade(k.ad) for k in ilan.kadrolar}) <= 1
    ad = sade(kadro.ad)

    cins = kadro.cinsiyet
    if not cins:
        for m in oz:
            k = re.search(r"cinsiyeti? (kadin|erkek)|\b(kadin|erkek) olmak\b", sade(m))
            if k:
                cins = k.group(1) or k.group(2)
                break
    if cins in ("erkek", "kadin") and profil.cinsiyet and cins != profil.cinsiyet:
        sonuc.ele("cinsiyet", "Yalnızca kadın alıyor" if cins == "kadin" else "Yalnızca erkek alıyor")

    ozde_okul = any("mezun" in sade(m) for m in oz)
    okul_genel = _bolum(oz if ozde_okul else genel, sonuc, not ozde_okul) if (ozde_okul or tek_tip) else True
    if not okul_genel:
        s = sade(kadro.metin)
        if not re.search(r"^(?:ortaogretim|lise)\b|\bortaogretim (?:p ?94|kpss)", s) \
                or re.search(r"\b(?:alani|alanlari|bolumu|bolumleri|dali|dallari)", s):
            sonuc.not_et("bolum", "Lise bölümü şartı olup olmadığını ilandan kontrol et")

    _belgeler(oz + (genel if tek_tip else []), profil, sonuc)
    _deneyim(oz + (genel if tek_tip else []), sonuc)
    _ehliyet(oz + (genel if tek_tip or "sofor" in ad else []), profil, sonuc, oncelikli)
    _askerlik(oz + genel, profil, sonuc)
    _yas(oz + genel, profil, ilan, sonuc)
    _ogrencilik(oz + genel, profil, sonuc)
    _ikamet(oz + genel, profil, sonuc)
    boy_metni = kadro.metin
    if tek_tip or re.search(r"guvenlik|infaz|zabita|itfaiye|bekci|orman", ad):
        boy_metni += "\n" + ilan.genel
    _boy_kilo(boy_metni, profil, sonuc)
    kadro.taban = _kpss(kadro, ilan, profil, sonuc) or kadro.taban
    return sonuc


def ilani_degerlendir(ilan, profil, oncelikli=False):
    """-> [(kadro, sonuç)] yalnızca lise düzeyindeki kadrolar."""
    cikan = []
    for k in ilan.kadrolar:
        s = degerlendir(k, ilan, profil, oncelikli)
        if s is not None:
            cikan.append((k, s))
    return cikan


def lise_gecer_mi(ilan):
    """Kadroları okunamayan ilanda lise düzeyinden söz ediliyor mu."""
    s = sade(ilan.genel + " " + " ".join(k.metin for k in ilan.kadrolar))
    return bool(re.search(r"\bp ?94\b|kpssp94|(?:ortaogretim|\blise)(?: \w+){0,8} mezun", s))


def okul_yaziyor_mu(ilan):
    """İlanda herhangi bir öğrenim düzeyi geçiyor mu (geçmiyorsa şartlar ekteki kılavuzdadır)."""
    s = sade(ilan.genel + " " + " ".join(k.metin for k in ilan.kadrolar))
    return lise_gecer_mi(ilan) or bool(re.search(
        r"\bp ?0?3\b|kpssp ?0?3\b|\bp ?93\b|kpssp93|lisans|fakulte|yuksekokul|\blise\b|ortaogretim|ilkogretim", s))
