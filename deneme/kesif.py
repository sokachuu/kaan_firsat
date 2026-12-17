"""İŞKUR e-Şube herkese açık ilan araması + MSB ayrıntı denemesi (geçici deneme dosyası)."""
import base64, io, re, sys, tarfile, time, html, subprocess
from curl_cffi import requests as creq
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; +https://github.com/sokachuu/kaan_firsat)"
B = {"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}
dosyalar = {}
def metin(h):
    return re.sub(r"\s+", " ", BeautifulSoup(h, "lxml").get_text(" ", strip=True))

s = creq.Session()
r = s.get("https://esube.iskur.gov.tr/robots.txt", headers=B, timeout=30)
print("robots", r.status_code, (r.text or "")[:400].replace("\n", " | "))
ARA = "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx"

def ara(ek, ad):
    s = creq.Session()
    r = s.get(ARA, headers=B, timeout=40)
    soup = BeautifulSoup(r.text, "lxml")
    f = soup.find("form")
    veri = {}
    for e in f.find_all(["input", "select"]):
        n = e.get("name")
        if not n: continue
        if e.name == "select":
            o = e.find("option", selected=True) or e.find("option")
            veri[n] = (o.get("value") if o is not None else "") or ""
        elif e.get("type") in ("hidden", "text"):
            veri[n] = e.get("value") or ""
    veri.update(ek)
    veri["__EVENTTARGET"] = "ctl04$ctlAcikIsPageCommand$CommandItem_Search"
    veri["__EVENTARGUMENT"] = ""
    time.sleep(2)
    r = s.post(ARA, data=veri, headers={**B, "Referer": ARA, "Origin": "https://esube.iskur.gov.tr"}, timeout=60)
    dosyalar[ad] = r.content
    t = metin(r.text)
    i = t.find("ZONGULDAK")
    print("\n####", ad, r.status_code, len(r.content), "reddedildi" if "reddedildi" in t else "")
    tb = BeautifulSoup(r.text, "lxml")
    satir = [re.sub(r"\s+", " ", tr.get_text(" | ", strip=True)) for tr in tb.find_all("tr")]
    print("satır", len(satir)); print("\n".join(x[:260] for x in satir[:12]))
    det = sorted(set(re.findall(r"AcikIsIlanDetay[^\"'&<> ]*", r.text)))
    print("detay bağlantıları", len(det), det[:5])
    return r

KAMU = {"ctl04$IsyeriTuruRadios": "kamuRadio"}
ara({**KAMU, "ctl04$ctlIl": "80", "ctl04$ulkeGeneliChk": "on", "ctl04$tercihEdilenIkametChk": "on"}, "esube_osmaniye.html")
time.sleep(3)
ara({**KAMU}, "esube_kamu_hepsi.html")

def krom(u, butce=15000):
    p = subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox", f"--virtual-time-budget={butce}", "--dump-dom", u], capture_output=True, text=True, timeout=120)
    return p.stdout
d = krom("https://personeltemin.msb.gov.tr/")
dosyalar["msb2.html"] = d.encode()
print("MSB linkleri", sorted(set(re.findall(r"/[A-Za-z]+/[A-Za-z]*(?:Temin|temin|Ilan|ilan)[A-Za-z]*[^\"' <>]*", d)))[:30])

b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
