"""Gerçek sayfaları indirip kayda sıkıştırılmış olarak yazar (geçici deneme dosyası)."""
import base64, io, json, re, subprocess, sys, tarfile, time
from curl_cffi import requests as creq

UA = "Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; +https://github.com/sokachuu/kaan_firsat)"
s = creq.Session()
dosyalar = {}

def getir(ad, u):
    time.sleep(1.2)
    try:
        r = s.get(u, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}, timeout=40)
        dosyalar[ad] = r.content
        print(ad, r.status_code, len(r.content), u)
        return r
    except Exception as e:
        print(ad, "HATA", type(e).__name__, str(e)[:150], u)

def krom(u, butce=15000):
    p = subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox", f"--virtual-time-budget={butce}", "--dump-dom", u],
                       capture_output=True, text=True, timeout=120)
    d = re.sub(r"(?is)<(script|style|svg|noscript)[^>]*>.*?</\1>", "", p.stdout)
    return d

getir("iskur_kurumdisi.html", "https://www.iskur.gov.tr/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/")
getir("esube_ana.html", "https://esube.iskur.gov.tr/")
getir("esube_ara.html", "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx")
getir("cte_ana.html", "https://cte.adalet.gov.tr/")
getir("cte_tum.html", "https://cte.adalet.gov.tr/Home/TumHaberler/1")
getir("cte_5766.html", "https://cte.adalet.gov.tr/Home/SayfaDetay/5766-sozlesmeli-personel-komisyon-alim-ilani05062026050723")
getir("ogm_duyurular.html", "https://www.ogm.gov.tr/tr/duyurular")
getir("ogm_gecici.html", "https://www.ogm.gov.tr/tr/duyurular/orman-genel-mudurlugu-gecici-isci-alim-ilani")
getir("ogm_gecici_daimi.html", "https://www.ogm.gov.tr/tr/duyurular/orman-genel-mudurlugu-gecici-ve-daimi-isci-alim-ilani")
getir("memurjet_liste.html", "https://www.memurjet.com/is-ilanlari")
getir("memurlar_ilan.html", "https://ilan.memurlar.net/")
getir("isinolsa_feed.xml", "https://www.isinolsa.com/feed/")
getir("kit_ana.html", "https://www.kamuilantakvimi.com/")
getir("msb.html", "https://personeltemin.msb.gov.tr/")
dosyalar["msb_krom.html"] = krom("https://personeltemin.msb.gov.tr/").encode()

linkler = []
for sayfa in range(1, 9):
    u = "https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari" + (f"?currentPage={sayfa}" if sayfa > 1 else "")
    d = krom(u)
    dosyalar[f"ilan_liste_{sayfa}.html"] = d.encode()
    yeni = [x for x in dict.fromkeys(re.findall(r'/ilan/\d+/kamu-akademik[a-z0-9-]+', d)) if x not in linkler]
    print("liste", sayfa, len(d), "yeni link", len(yeni))
    linkler += yeni
    if not yeni:
        break
print("toplam ilan", len(linkler))
for l in linkler:
    no = re.search(r"/ilan/(\d+)", l).group(1)
    try:
        d = krom("https://www.ilan.gov.tr" + l, 9000)
        m = re.search(r"(?is)<main.*?</main>", d)
        dosyalar[f"ilan/{no}.html"] = (m.group(0) if m else d).encode()
    except Exception as e:
        print(no, "HATA", type(e).__name__)
    time.sleep(0.8)
print("ilan sayfaları:", sum(1 for k in dosyalar if k.startswith("ilan/")))

b = io.BytesIO()
with tarfile.open(fileobj=b, mode="w:xz") as t:
    for ad, icerik in dosyalar.items():
        ti = tarfile.TarInfo(ad); ti.size = len(icerik); t.addfile(ti, io.BytesIO(icerik))
kod = base64.b64encode(b.getvalue()).decode()
print("PAKET boyutu", len(kod))
print("PAKET-BASLA")
for i in range(0, len(kod), 4000):
    print("P|" + kod[i:i+4000])
print("PAKET-BITTI")
