"""Polis Akademisi sertifikası, jandarma kılavuzu ve boş İŞKUR sonucu denemesi (geçici deneme dosyası)."""
import base64, io, re, tarfile, time, subprocess
from curl_cffi import requests as creq
from bs4 import BeautifulSoup
UA = "Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; +https://github.com/sokachuu/kaan_firsat)"
B = {"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}
KOK = "https://esube.iskur.gov.tr"; ARA = KOK + "/Istihdam/AcikIsIlanAra.aspx"
dosyalar = {}
metin = lambda h: re.sub(r"\s+", " ", BeautifulSoup(h, "lxml").get_text(" ", strip=True))
def kos(k): 
    p = subprocess.run(k, shell=True, capture_output=True, text=True, timeout=60); return (p.stdout + p.stderr)
print("CERT"); print(kos("echo | openssl s_client -connect www.pa.edu.tr:443 -servername www.pa.edu.tr -showcerts 2>&1 | grep -E 's:|i:|verify|Verify' | head -20"))
print(kos("echo | openssl s_client -connect www.pa.edu.tr:443 -servername www.pa.edu.tr 2>/dev/null | openssl x509 -noout -issuer -subject -dates -ext authorityInfoAccess"))
s = creq.Session()
for ad, u in [("jandarma_kilavuz.pdf", "https://www.jsga.edu.tr/kurumlar/jsga.edu.tr/Duyurular/2026/kasim/uzman-erbas/2027-UZMAN-ERBAS-BASVURU-KILAVUZU.pdf")]:
    r = s.get(u, headers=B, timeout=90); print("PDF", r.status_code, len(r.content))
    if r.content[:4] == b"%PDF":
        import pypdf
        t = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(io.BytesIO(r.content)).pages); dosyalar["jandarma_kilavuz.txt"] = t.encode(); print("metin", len(t))
def form(h):
    f = BeautifulSoup(h, "lxml").find("form"); veri = {}
    for e in f.find_all(["input", "select"]):
        n = e.get("name")
        if not n: continue
        if e.name == "select":
            o = e.find("option", selected=True) or e.find("option"); veri[n] = (o.get("value") if o is not None else "") or ""
        elif e.get("type") in ("hidden", "text"): veri[n] = e.get("value") or ""
    return veri
r = s.get(ARA, headers=B, timeout=40); v = form(r.text)
v.update({"ctl04$IsyeriTuruRadios": "kamuRadio", "ctl04$ctlOgrenimDurum": "3", "ctl04$ctlKisiselDurum": "9", "ctl04$ctlIl": "80", "ctl04$ulkeGeneliChk": "on", "ctl04$tercihEdilenIkametChk": "on", "__EVENTTARGET": "ctl04$ctlAcikIsPageCommand$CommandItem_Search", "__EVENTARGUMENT": ""})
time.sleep(2); r = s.post(ARA, data=v, headers={**B, "Referer": ARA, "Origin": KOK}, timeout=60); dosyalar["esube_bos.html"] = r.content; print("BOS", r.status_code, len(r.content))
t = metin(r.text); print(re.findall(r"[^.]{0,80}bulunama[^.]{0,60}", t)[:5], re.findall(r"Toplam Kay.{0,12}", t))
v2 = form(s.get(ARA, headers=B, timeout=40).text); v2.update({"ctl04$IsyeriTuruRadios": "kamuRadio", "ctl04$ctlOgrenimDurum": "3", "ctl04$ctlKisiselDurum": "9", "__EVENTTARGET": "ctl04$ctlAcikIsPageCommand$CommandItem_Search", "__EVENTARGUMENT": ""})
time.sleep(2); r = s.post(ARA, data=v2, headers={**B, "Referer": ARA, "Origin": KOK}, timeout=60); dosyalar["esube_genel.html"] = r.content; print("GENEL", r.status_code, re.findall(r"Toplam Kay.{0,12}", metin(r.text)))
b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
