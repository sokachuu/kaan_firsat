"""Jandarma, polis akademisi ve MSB kılavuzu denemesi (geçici deneme dosyası)."""
import base64, io, re, tarfile, time, subprocess
from curl_cffi import requests as creq
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; +https://github.com/sokachuu/kaan_firsat)"
B = {"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}
dosyalar = {}
metin = lambda h: re.sub(r"\s+", " ", BeautifulSoup(h, "lxml").get_text(" ", strip=True))
def krom(u, butce=15000):
    p = subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox", f"--virtual-time-budget={butce}", "--dump-dom", u], capture_output=True, text=True, timeout=120)
    return re.sub(r"(?is)<(script|style|svg)[^>]*>.*?</\1>", "", p.stdout)

s = creq.Session()
for ad, u in [("jsga_duyurular.html", "https://www.jsga.edu.tr/duyurular"), ("jsga_uzman.html", "https://www.jsga.edu.tr/2027-yili-uzman-erbas-temini"),
              ("jandarma_temin.html", "https://personeltemin.jandarma.gov.tr/"), ("jandarma_temin_robots.txt", "https://personeltemin.jandarma.gov.tr/robots.txt"),
              ("sg_duyurular.html", "https://www.sg.gov.tr/duyurular"), ("icisleri_uzatma.html", "https://www.icisleri.gov.tr/bakanlik-merkez-ve-tasra-teskilatinda-calistirilmak-uzere-4b-sozlesmeli-personel-alimina-iliskin-basvuru-suresinin-uzatilmasi-hakkinda-duyuru"),
              ("egm_hizmetli.html", "https://www.egm.gov.tr/egm-sozlesmeli-destek-personeli-hizmetli-alim-ilani-2026---1-donem"),
              ("egm_robots.txt", "https://www.egm.gov.tr/robots.txt"), ("jsga_robots.txt", "https://www.jsga.edu.tr/robots.txt"), ("msb_robots.txt", "https://personeltemin.msb.gov.tr/robots.txt"), ("cte_robots.txt", "https://cte.adalet.gov.tr/robots.txt")]:
    try:
        r = s.get(u, headers=B, timeout=30); dosyalar[ad] = r.content
        print("SAYFA", ad, r.status_code, len(r.content), (r.text[:300].replace("\n", " | ") if ad.endswith("txt") else metin(r.text)[:120]))
    except Exception as e: print("SAYFA", ad, type(e).__name__, str(e)[:120])
    time.sleep(1)

for ad, u in [("pa.html", "https://www.pa.edu.tr/"), ("pa_duyuru.html", "https://www.pa.edu.tr/duyurular"), ("jandarma_temin_krom.html", "https://personeltemin.jandarma.gov.tr/")]:
    try:
        d = krom(u); dosyalar[ad] = d.encode(); print("KROM", ad, len(d), metin(d)[:200])
    except Exception as e: print("KROM", ad, type(e).__name__)

for ad, u in [("msb_er.html", "https://personeltemin.msb.gov.tr/AnaSayfa/DuyuruDetay/?id=1847e026-a92e-4416-b30b-ef1e8e20a6ba"), ("msb_uzman.html", "https://personeltemin.msb.gov.tr/AnaSayfa/DuyuruDetay/?id=6793313b-94eb-4b92-beb7-690cc4137f61")]:
    d = krom(u)
    for a in BeautifulSoup(d, "lxml").find_all("a", href=True):
        if re.search(r"(?i)\.pdf|dosya|indir", a["href"]) and "Dilekce" not in a["href"]:
            h = a["href"]; h = h if h.startswith("http") else "https://personeltemin.msb.gov.tr" + h
            print("PDF", ad, h)
            try:
                r = s.get(h, headers=B, timeout=60); print("   ", r.status_code, len(r.content), r.content[:8])
                if r.content[:4] == b"%PDF":
                    open("/tmp/k.pdf", "wb").write(r.content)
                    import pypdf
                    t = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader("/tmp/k.pdf").pages); dosyalar[ad.replace(".html", "_kilavuz.txt")] = t.encode(); print("    metin", len(t))
            except Exception as e: print("   ", type(e).__name__, str(e)[:100])

b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
