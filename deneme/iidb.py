import base64, io, sys, tarfile
sys.path.insert(0, ".")
from ilan.kaynaklar import Ag
from ilan.metin import temiz_url
from ilan import asker
ag = Ag(); dosyalar = {}
P = "https://pgm.adalet.gov.tr/Resimler/SayfaDokuman/"
for ad, u in [("ek1a.txt", P + "5062026121156EK-1-A Zabıt Katibi sayı ve yer bilgileri.pdf"), ("ek1.txt", P + "5062026164814Ek-1 Ünvan, sayı, yer ve kontenjan bilgileri.pdf"),
              ("osm_basvuru.html", "https://osmaniye.adalet.gov.tr/2026-yili-sozlesmeli-zabit-katipligi-uygulama-sinav-ilani-basvuru-sonuclari"),
              ("osm_sozlu.html", "https://osmaniye.adalet.gov.tr/2026-yili-sozlesmeli-zabit-katipligi-sozlu-sinava-katilacaklarin-ilani")]:
    try:
        u = temiz_url(u)
        h = asker.pdf_metni(ag.dosya(u)) if ad.endswith(".txt") else ag.sayfa(u)
        dosyalar[ad] = h.encode(); print("SAYFA", ad, len(h))
    except Exception as e: print("SAYFA", ad, type(e).__name__, e)
b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
