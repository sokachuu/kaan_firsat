"""fb/ayarlar.yml dosyasını okur, doğrular ve yorumları bozmadan kaydeder."""
import copy
import io
import re

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedSeq

VARSAYILAN = {
    "duraklat": False,
    "sessiz_saatler": "00:00-08:00",
    "tur_basina_en_fazla": 8,
    "yasakli_kelimeler": [],
}


def _yaml():
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    y.indent(mapping=2, sequence=4, offset=2)
    return y


def dogrula(belge):
    ayar, hatalar = copy.deepcopy(VARSAYILAN), []
    if not isinstance(belge, dict):
        return ayar, ["ayar dosyası boş ya da bozuk"]
    v = belge.get("duraklat", False)
    if isinstance(v, bool):
        ayar["duraklat"] = v
    else:
        hatalar.append("duraklat true ya da false olmalı")
    v = belge.get("sessiz_saatler", "")
    v = "" if v is None else str(v).strip()
    if v and not re.fullmatch(r"\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}", v):
        hatalar.append("sessiz_saatler 00:00-08:00 biçiminde olmalı")
    else:
        ayar["sessiz_saatler"] = v
    v = belge.get("tur_basina_en_fazla", 8)
    if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 30:
        ayar["tur_basina_en_fazla"] = v
    else:
        hatalar.append("tur_basina_en_fazla 1 ile 30 arasında bir sayı olmalı")
    v = belge.get("yasakli_kelimeler") or []
    if isinstance(v, list):
        ayar["yasakli_kelimeler"] = [str(k).strip() for k in v if str(k).strip()]
    else:
        hatalar.append("yasakli_kelimeler bir liste olmalı")
    return ayar, hatalar


def yukle(yol):
    """-> (belge, ayar, hatalar). Dosya okunamazsa belge None olur ve ayar varsayılandır."""
    try:
        metin = open(yol, encoding="utf-8").read()
    except FileNotFoundError:
        return None, copy.deepcopy(VARSAYILAN), ["ayar dosyası bulunamadı, varsayılan ayarlar kullanılıyor"]
    try:
        belge = _yaml().load(metin)
    except Exception:
        return None, copy.deepcopy(VARSAYILAN), ["ayar dosyası okunamadı: yazım hatası olabilir"]
    ayar, hatalar = dogrula(belge)
    return belge, ayar, hatalar


def kaydet(belge, yol):
    tampon = io.StringIO()
    _yaml().dump(belge, tampon)
    with open(yol, "w", encoding="utf-8") as f:
        f.write(tampon.getvalue())


def deger_ata(belge, anahtar, deger):
    belge[anahtar] = deger


def listeye_ekle(belge, anahtar, deger):
    liste = belge.get(anahtar)
    if not isinstance(liste, list):
        liste = CommentedSeq()
        belge[anahtar] = liste
    if any(str(x).strip().lower() == deger.strip().lower() for x in liste):
        return False
    if isinstance(liste, CommentedSeq):
        liste.fa.set_block_style()
    liste.append(deger)
    return True


def listeden_cikar(belge, anahtar, deger):
    liste = belge.get(anahtar)
    if not isinstance(liste, list):
        return False
    for i, x in enumerate(liste):
        if str(x).strip().lower() == deger.strip().lower():
            del liste[i]
            return True
    return False
