"""İŞKUR ilan ayrıntısı, MSB ayrıntısı ve polis/jandarma kaynakları denemesi (geçici deneme dosyası)."""
import base64, io, re, tarfile, time, subprocess
from curl_cffi import requests as creq
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; +https://github.com/sokachuu/kaan_firsat)"
B = {"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}
KOK = "https://esube.iskur.gov.tr"
ARA = KOK + "/Istihdam/AcikIsIlanAra.aspx"
dosyalar = {}
metin = lambda h: re.sub(r"\s+", " ", BeautifulSoup(h, "lxml").get_text(" ", strip=True))

def form(h):
    f = BeautifulSoup(h, "lxml").find("form"); veri = {}
    for e in f.find_all(["input", "select"]):
        n = e.get("name")
        if not n: continue
        if e.name == "select":
            o = e.find("option", selected=True) or e.find("option")
            veri[n] = (o.get("value") if o is not None else "") or ""
        elif e.get("type") in ("hidden", "text"):
            veri[n] = e.get("value") or ""
        elif e.get("type") in ("checkbox", "radio") and e.has_attr("checked"):
            veri[n] = e.get("value") or "on"
    return veri

def gonder(s, veri, hedef):
    veri = {**veri, "__EVENTTARGET": hedef, "__EVENTARGUMENT": ""}
    time.sleep(2)
    return s.post(ARA, data=veri, headers={**B, "Referer": ARA, "Origin": KOK}, timeout=60)

def satirlar(h):
    s = BeautifulSoup(h, "lxml"); cik = []
    for a in s.select("a[data-ilanno]"):
        tr = a.find_parent("tr")
        yer = tr.select_one("span[id$=ctlCalismaYeriDL]") if tr else None
        cik.append((a["data-ilanno"], a.get("data-meslekler", "").strip(), a.get("data-sontarih"), a.get("data-acikissayi"), re.sub(r"\s+", " ", yer.get_text(" ", strip=True)) if yer else a.get("data-il")))
    return cik

s = creq.Session()
r = s.get(ARA, headers=B, timeout=40)
v = form(r.text); v.update({"ctl04$IsyeriTuruRadios": "kamuRadio", "ctl04$ctlOgrenimDurum": "3"})
r = gonder(s, v, "ctl04$ctlAcikIsPageCommand$CommandItem_Search")
hepsi = []; sayfa = 1
while True:
    L = satirlar(r.text); t = metin(r.text)
    top = re.search(r"Toplam Kayıt: (\d+)", t); kac = re.search(r"/ (\d+) Sayfaya Git", t)
    print("sayfa", sayfa, r.status_code, "satir", len(L), "toplam", top and top.group(1), "sayfa sayısı", kac and kac.group(1))
    dosyalar[f"lise_{sayfa}.html"] = r.content
    yeni = [x for x in L if x[0] not in {y[0] for y in hepsi}]
    hepsi += yeni
    if not yeni or not kac or sayfa >= int(kac.group(1)) or sayfa >= 8: break
    sayfa += 1
    r = gonder(s, form(r.text), "ctl04$ctlDataPagerDetay$btnNext")
print("TOPLAM", len(hepsi))
for x in hepsi: print(" | ".join(str(y) for y in x))

# Osmaniye'de oturanların başvurabildikleri (ikamet + ülke geneli)
s = creq.Session(); r = s.get(ARA, headers=B, timeout=40)
v = form(r.text); v.update({"ctl04$IsyeriTuruRadios": "kamuRadio", "ctl04$ctlOgrenimDurum": "3", "ctl04$ctlIl": "80", "ctl04$ulkeGeneliChk": "on", "ctl04$tercihEdilenIkametChk": "on"})
r = gonder(s, v, "ctl04$ctlAcikIsPageCommand$CommandItem_Search"); print("\nOSMANIYE", r.status_code)
for x in satirlar(r.text): print(" | ".join(str(y) for y in x))
print(re.search(r"Toplam Kayıt: (\d+)", metin(r.text)))

# ayrıntılar: farklı mesleklerden örnek
gorulen, secim = set(), []
for x in hepsi:
    if x[1] not in gorulen: gorulen.add(x[1]); secim.append(x[0])
for no in secim[:22]:
    time.sleep(2)
    try:
        r = s.get(f"{KOK}/Istihdam/AcikIsIlanDetay.aspx?uiID={no}", headers={**B, "Referer": ARA}, timeout=40)
        dosyalar[f"detay/{no}.html"] = r.content; print("detay", no, r.status_code, len(r.content))
    except Exception as e: print("detay", no, "HATA", type(e).__name__)

def krom(u, butce=15000):
    return subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox", f"--virtual-time-budget={butce}", "--dump-dom", u], capture_output=True, text=True, timeout=120).stdout
for ad, u in [("msb_er.html", "https://personeltemin.msb.gov.tr/AnaSayfa/DuyuruDetay/?id=1847e026-a92e-4416-b30b-ef1e8e20a6ba"),
              ("msb_uzman.html", "https://personeltemin.msb.gov.tr/AnaSayfa/DuyuruDetay/?id=6793313b-94eb-4b92-beb7-690cc4137f61"),
              ("msb_teminler.html", "https://personeltemin.msb.gov.tr/AnaSayfa/Teminler")]:
    try:
        d = krom(u); d = re.sub(r"(?is)<(script|style|svg)[^>]*>.*?</\1>", "", d); dosyalar[ad] = d.encode(); print("MSB", ad, len(d), metin(d)[300:700])
    except Exception as e: print("MSB", ad, type(e).__name__)

for u in ["https://www.pa.edu.tr/", "https://pa.edu.tr/", "https://www.egm.gov.tr/duyurular", "https://www.egm.gov.tr/", "https://www.egm.gov.tr/personel", "https://www.jandarma.gov.tr/", "https://www.jandarma.gov.tr/duyurular", "https://www.jsga.edu.tr/", "https://www.sg.gov.tr/", "https://www.icisleri.gov.tr/duyurular"]:
    try:
        r = creq.get(u, headers=B, timeout=25); t = metin(r.text); print("KAYNAK", u, r.status_code, len(r.content), t[:160])
        dosyalar["k_" + re.sub(r"\W+", "_", u) + ".html"] = r.content[:600000]
    except Exception as e: print("KAYNAK", u, type(e).__name__, str(e)[:100])

b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET-BASLA")
for i in range(0, len(kod), 4000): print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
