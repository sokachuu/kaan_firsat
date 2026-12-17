import base64, io, sys, tarfile
sys.path.insert(0, ".")
from ilan.kaynaklar import Ag
ag = Ag(); dosyalar = {}
for ad, u in [("iidb_0.html", "https://iidb.adalet.gov.tr/Home/SayfaDetay/sozlesmeli-icra-k-tipligi-uygulamali-sinav-metinleri-ve-degerlendirme-kriterleri14072026104802"), ("iidb_1.html", "https://iidb.adalet.gov.tr/Home/SayfaDetay/sozlesmeli-icra-k-tibi-personel-istihdami-sinav-ilani05062026110033")]:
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
