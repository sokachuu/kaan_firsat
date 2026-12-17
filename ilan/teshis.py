"""Teşhis: siteleri dener ve okunan ilanların HERKESE AÇIK şartlarını yazar. Kişisel bilgi kullanmaz."""
import time

from .kaynaklar import Ag, IlanGov, Iskur, kurum_kaynaklari, ust_duzey_mi
from .kurallar import lise_duzeyi, secim_yontemi
from .metin import ILLER

DENEME_ILI = ILLER[6]      # İŞKUR araması bir il ister; denemede başkent kullanılır
EN_FAZLA_ILAN = 12


def calistir():
    ag = Ag()
    for k in kurum_kaynaklari() + [Iskur(), IlanGov()]:
        bas = time.time()
        try:
            if k.kod == "iskur":
                ogeler, tam = k.liste(ag, DENEME_ILI)
            else:
                ogeler, tam = k.liste(ag, lambda o: False, True)
        except Exception as e:
            print(f"✖ {k.ad}: {type(e).__name__}: {e}")
            continue
        print(f"✔ {k.ad}: {len(ogeler)} ilan, tamamı okundu: {tam}, {time.time() - bas:.0f} sn")
        for o in [x for x in ogeler if not ust_duzey_mi(x.baslik)][:EN_FAZLA_ILAN]:
            bas = time.time()
            try:
                i = k.oku(ag, o)
            except Exception as e:
                print(f"   ✖ {o.kimlik} {o.baslik[:70]}: {type(e).__name__}: {e}")
                continue
            if not i:
                print(f"   – {o.kimlik} {o.baslik[:70]}: yayında değil")
                continue
            lise = [x for x in i.kadrolar if lise_duzeyi(x, i) is not False]
            print(f"   • {i.baslik[:80]} | {i.son_gun} {i.son_saat or ''} | {len(i.kadrolar)} kadro, "
                  f"{len(lise)} lise | {i.ozel.get('secim') or secim_yontemi(i)} | {time.time() - bas:.0f} sn")
            for x in lise[:6]:
                print(f"        - {x.ad} | {x.adet} | {x.cinsiyet} | {x.taban}")
            if not i.son_gun or not i.kadrolar:
                satirlar = [s for s in i.genel.split("\n") if "başvur" in s.lower() and any(c.isdigit() for c in s)]
                for s in satirlar[:8]:
                    print(f"        ? {s[:230]}")
    ag.kapat()
