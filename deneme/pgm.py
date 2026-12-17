import base64, io, sys, tarfile
sys.path.insert(0, ".")
from ilan.kaynaklar import Ag
ag = Ag()
for u in ["https://pgm.adalet.gov.tr/robots.txt", "https://www.sg.gov.tr/robots.txt", "https://www.ogm.gov.tr/robots.txt",
          "https://www.ilan.gov.tr/robots.txt", "https://personeltemin.msb.gov.tr/robots.txt"]:
    try:
        r = ag.oturum.get(u, timeout=40); print("ROBOTS", u, r.status_code, r.headers.get("content-type"))
        if r.status_code == 200 and "text/plain" in (r.headers.get("content-type") or ""):
            print("\n".join(x for x in r.text.splitlines() if x.strip())[:700])
    except Exception as e: print("ROBOTS", u, type(e).__name__)
dosyalar = {}
for ad, u in [("ogm_kgg.html", None), ("egm_isci.html", None)]:
    pass
from ilan.kaynaklar import kurum_kaynaklari
for k in kurum_kaynaklari():
    try:
        og, _ = k.liste(ag)
        for o in og[:3]:
            h = ag.krom(o.url) if k.kod == "msb" else ag.sayfa(o.url)
            dosyalar[f"canli_{k.kod}_{len(dosyalar)}.html"] = h.encode(); print("SAYFA", k.kod, o.tarih, o.baslik[:80], len(h))
    except Exception as e: print("HATA", k.kod, type(e).__name__, e)
b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
print("TESHIS-BASLA")
from ilan.teshis import calistir
calistir()
