"""Bot sahibinin bilgileri. Bu dosyada kişisel bilgi YOKTUR; değerler Telegram'dan gelir, şifreli saklanır."""
import re
from dataclasses import dataclass, field
from datetime import date

from bot.ortak import sade

from .metin import IL_SADE, gun_yaz, tarihler

EHLIYETLER = {"m", "a", "a1", "a2", "b", "b1", "be", "c", "c1", "ce", "c1e", "d", "d1", "de", "d1e", "f", "g", "e"}
# Bir sınıfın kendiliğinden kapsadığı sınıflar (Karayolları Trafik Yönetmeliği)
_KAPSAR = {"b": {"b", "b1", "f", "m"}, "c": {"c", "c1", "b", "b1", "f", "m"}, "c1": {"c1", "b", "b1", "f", "m"},
           "d": {"d", "d1", "b", "b1", "f", "m"}, "d1": {"d1", "b", "b1", "f", "m"}}
BELGELER = {"guvenlik": "özel güvenlik kimlik kartı", "bilgisayar": "bilgisayar işletmenliği sertifikası",
            "src": "SRC belgesi", "operator": "operatör belgesi", "ustalik": "ustalık/mesleki yeterlilik belgesi",
            "hijyen": "hijyen eğitimi belgesi"}
ASKERLIK = {"tecilli": "tecilli", "erteletmis": "tecilli", "yapmadim": "tecilli", "yapti": "yaptı",
            "yaptim": "yaptı", "muaf": "muaf"}
UNIVERSITE = {"orgun": "örgün okuyor", "acik": "açıköğretim okuyor", "yok": "kayıtlı değil",
              "dondurdum": "kaydı dondurulmuş"}
ANAHTARLAR = ("puan", "boy", "kilo", "dogum", "il", "cinsiyet", "ehliyet", "askerlik", "universite", "belge")


@dataclass
class Profil:
    puan: float = None
    boy: int = None
    kilo: float = None
    dogum: date = None
    il: str = ""
    cinsiyet: str = ""
    ehliyet: set = field(default_factory=set)
    askerlik: str = ""
    universite: str = ""
    belge: set = field(default_factory=set)

    def ehliyet_kapsami(self):
        kapsam = set()
        for e in self.ehliyet:
            kapsam |= _KAPSAR.get(e, {e})
        return kapsam

    def yas(self, gun=None):
        if not self.dogum:
            return None
        gun = gun or date.today()
        return gun.year - self.dogum.year - ((gun.month, gun.day) < (self.dogum.month, self.dogum.day))

    def eksikler(self):
        return [a for a in ("puan", "dogum", "il", "cinsiyet", "askerlik", "universite") if not getattr(self, a)]

    def sozluk(self):
        return {"puan": self.puan, "boy": self.boy, "kilo": self.kilo,
                "dogum": self.dogum.isoformat() if self.dogum else None, "il": self.il, "cinsiyet": self.cinsiyet,
                "ehliyet": sorted(self.ehliyet), "askerlik": self.askerlik, "universite": self.universite,
                "belge": sorted(self.belge)}

    @classmethod
    def sozlukten(cls, v):
        v = v or {}
        return cls(puan=v.get("puan"), boy=v.get("boy"), kilo=v.get("kilo"),
                   dogum=date.fromisoformat(v["dogum"]) if v.get("dogum") else None, il=v.get("il") or "",
                   cinsiyet=v.get("cinsiyet") or "", ehliyet=set(v.get("ehliyet") or []),
                   askerlik=v.get("askerlik") or "", universite=v.get("universite") or "",
                   belge=set(v.get("belge") or []))


def _ondalik(metin, alt, ust):
    m = re.fullmatch(r"\s*(\d{1,3})(?:[.,](\d{1,5}))?\s*(?:kg|cm)?\s*", metin or "", re.I)
    if not m:
        return None
    x = float(f"{m.group(1)}.{m.group(2) or 0}")
    return x if alt <= x <= ust else None


def deger_coz(anahtar, metin):
    """-> (değer, hata). 'kilo', '88' -> (88.0, None)."""
    s = sade(metin)
    if anahtar == "puan":
        x = _ondalik(metin, 1, 100)
        return (x, None) if x is not None else (None, "puan 0 ile 100 arasında olmalı, örnek: puan=70,5")
    if anahtar == "boy":
        x = _ondalik(metin, 1, 230)
        if x is not None and x < 3:
            x = round(x * 100)
        return (int(x), None) if x and 120 <= x <= 230 else (None, "boy santimetre olmalı, örnek: boy=176")
    if anahtar == "kilo":
        x = _ondalik(metin, 30, 250)
        return (x, None) if x else (None, "kilo örneği: kilo=85")
    if anahtar == "dogum":
        t = tarihler(metin)
        return (t[0][0], None) if t and 1940 <= t[0][0].year <= date.today().year - 14 \
            else (None, "doğum tarihi gün.ay.yıl olmalı, örnek: dogum=01.02.2005")
    if anahtar == "il":
        return (IL_SADE[s], None) if s in IL_SADE else (None, f"«{metin}» diye bir il bulamadım")
    if anahtar == "cinsiyet":
        return (s, None) if s in ("erkek", "kadin") else (None, "cinsiyet erkek ya da kadın olmalı")
    if anahtar == "ehliyet":
        if s in ("yok", "hayir"):
            return set(), None
        siniflar = set(re.findall(r"[a-z]\d?e?", s))
        return (siniflar, None) if siniflar and siniflar <= EHLIYETLER \
            else (None, "ehliyet örneği: ehliyet=B ya da ehliyet=B,D1 ya da ehliyet=yok")
    if anahtar == "askerlik":
        x = {"tecilli": "tecilli", "erteletmis": "tecilli", "yapmadim": "tecilli", "yapti": "yapti",
             "yaptim": "yapti", "muaf": "muaf"}.get(s)
        return (x, None) if x else (None, "askerlik tecilli, yaptım ya da muaf olmalı")
    if anahtar == "universite":
        x = {"orgun": "orgun", "acik": "acik", "acikogretim": "acik", "yok": "yok", "biraktim": "yok",
             "dondurdum": "dondurdum", "donduruldu": "dondurdum"}.get(s)
        return (x, None) if x else (None, "universite orgun, acik, dondurdum ya da yok olmalı")
    if anahtar == "belge":
        if s in ("yok", "hayir"):
            return set(), None
        secim = set(s.split())
        return (secim, None) if secim and secim <= set(BELGELER) \
            else (None, "belge seçenekleri: " + ", ".join(BELGELER) + " ya da yok")
    return None, f"«{anahtar}» diye bir bilgi yok"


_ESLER = {"dogumtarihi": "dogum", "dogum tarihi": "dogum", "sehir": "il", "ikamet": "il", "kpss": "puan",
          "ehliyetim": "ehliyet", "uni": "universite", "okul": "universite", "belgeler": "belge",
          "sertifika": "belge", "agirlik": "kilo"}


def guncelle(profil, metin):
    """'puan=70 boy=176 ...' satırını profile işler: -> (değişen anahtarlar, hatalar)."""
    degisen, hatalar = [], []
    parcalar = list(re.finditer(r"([A-Za-zÇĞİÖŞÜçğıöşü]+)\s*[=:]\s*", metin or ""))
    if not parcalar:
        return [], ["Bilgiyi şöyle yaz: /bilgi kilo=88"]
    for m, sonraki in zip(parcalar, parcalar[1:] + [None]):
        ham = metin[m.end():sonraki.start() if sonraki else len(metin)].strip(" ,;\n")
        anahtar = sade(m.group(1))
        anahtar = _ESLER.get(anahtar, anahtar)
        if anahtar not in ANAHTARLAR:
            hatalar.append(f"«{m.group(1)}» diye bir bilgi yok")
            continue
        deger, hata = deger_coz(anahtar, ham)
        if hata:
            hatalar.append(hata)
            continue
        if getattr(profil, anahtar) != deger:
            setattr(profil, anahtar, deger)
            degisen.append(anahtar)
    return degisen, hatalar


def _s(x):
    return f"{x:g}".replace(".", ",") if isinstance(x, (int, float)) else x


def profil_metni(p):
    """Telegram'da /bilgi cevabı (yalnızca bot sahibine gider)."""
    satirlar = [
        ("KPSS (lise)", _s(p.puan) if p.puan else None),
        ("Boy", f"{p.boy} cm" if p.boy else None),
        ("Kilo", f"{_s(p.kilo)} kg" if p.kilo else None),
        ("Doğum", gun_yaz(p.dogum) if p.dogum else None),
        ("İkamet", p.il or None),
        ("Cinsiyet", {"erkek": "erkek", "kadin": "kadın"}.get(p.cinsiyet)),
        ("Ehliyet", ", ".join(sorted(e.upper() for e in p.ehliyet)) or "yok"),
        ("Askerlik", {"tecilli": "tecilli", "yapti": "yaptı", "muaf": "muaf"}.get(p.askerlik)),
        ("Üniversite", UNIVERSITE.get(p.universite)),
        ("Belgeler", ", ".join(BELGELER[b] for b in sorted(p.belge)) or "yok"),
    ]
    return "\n".join(f"{a}: <b>{b or '— yazılmamış'}</b>" for a, b in satirlar)
