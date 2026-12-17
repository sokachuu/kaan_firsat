import base64, io, sys, tarfile
sys.path.insert(0, ".")
from ilan.kaynaklar import Ag
ag = Ag(); dosyalar = {}
for ad, u in [("iidb_ana.html", "https://iidb.adalet.gov.tr/"), ("iidb_tum.html", "https://iidb.adalet.gov.tr/Home/TumHaberler/1"),
              ("iidb_duyuru.html", "https://iidb.adalet.gov.tr/Home/TumDuyurular/1"), ("pgm_duyuru.html", "https://pgm.adalet.gov.tr/Home/TumDuyurular/1")]:
    try:
        h = ag.sayfa(u); dosyalar[ad] = h.encode(); print("SAYFA", u, len(h))
    except Exception as e: print("SAYFA", u, type(e).__name__, e)
b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
