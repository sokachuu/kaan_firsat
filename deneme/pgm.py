import base64, io, re, tarfile, time, sys
sys.path.insert(0, ".")
from ilan.kaynaklar import Ag
ag = Ag(); dosyalar = {}
for ad, u in [("pgm_tum.html", "https://pgm.adalet.gov.tr/Home/TumHaberler/1"), ("pgm_ana.html", "https://pgm.adalet.gov.tr/"),
              ("pgm_2026.html", "https://pgm.adalet.gov.tr/Home/SayfaDetay/2026sozlesmelitasra"),
              ("pgm_2025.html", "https://pgm.adalet.gov.tr/Home/SayfaDetay/sozlesmeli-zabit-katibi-alimi-ilani30072025051208"),
              ("cte_334.html", "https://cte.adalet.gov.tr/Home/SayfaDetay/334-sozlesmeli-personel-komisyon-alim-ilani05062026051122"),
              ("osm1.html", "https://osmaniye.adalet.gov.tr/2026-yili-sozlesmeli-zabit-katipligi-sozlu-sinava-katilacaklarin-ilani"),
              ("sg_memur.html", "https://www.sg.gov.tr/sahil-guvenlik-komutanligi-2026-yili-aciktan-devlet-memuru-temini-basvuru-kilavuzu")]:
    try:
        t = ag.sayfa(u); dosyalar[ad] = t.encode(); print("SAYFA", ad, len(t))
    except Exception as e: print("SAYFA", ad, e)
try:
    from ilan.kaynaklar import Duyuru; from ilan import asker
    a = Duyuru.kilavuz_adresi(dosyalar["sg_memur.html"].decode(), "https://www.sg.gov.tr/x"); print("SG PDF", a)
    dosyalar["sg_memur.txt"] = asker.pdf_metni(ag.dosya(a)).encode()
except Exception as e: print("SG", type(e).__name__, e)
b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
