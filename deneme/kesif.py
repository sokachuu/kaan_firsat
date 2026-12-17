"""Kaynak keşfi: GitHub'ın makinesinden hangi ilan kaynakları okunabiliyor? (geçici deneme dosyası)"""
import re, subprocess, sys, time, html
from curl_cffi import requests as creq

UA = "Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; +https://github.com/sokachuu/kaan_firsat)"
s = creq.Session()

def getir(u):
    time.sleep(1)
    try:
        r = s.get(u, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}, timeout=30)
        return r.status_code, r.headers.get("content-type", ""), r.text
    except Exception as e:
        return None, type(e).__name__, str(e)[:200]

def metin(h):
    h = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()

URLLER = [
 "https://www.ilan.gov.tr/robots.txt",
 "https://www.ilan.gov.tr/sitemap/ads.xml",
 "https://www.ilan.gov.tr/ilan/2324575",
 "https://cte.adalet.gov.tr/robots.txt",
 "https://cte.adalet.gov.tr/",
 "https://cte.adalet.gov.tr/Home/TumHaberler/1",
 "https://www.ogm.gov.tr/robots.txt",
 "https://www.ogm.gov.tr/tr/duyurular",
 "https://www.iskur.gov.tr/robots.txt",
 "https://www.iskur.gov.tr/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/",
 "https://esube.iskur.gov.tr/",
 "https://www.memurlar.net/robots.txt",
 "https://www.memurlar.net/rss/",
 "https://ilan.memurlar.net/robots.txt",
 "https://ilan.memurlar.net/",
 "https://ilan.memurlar.net/kategori/4/kamu-ilanlari.html",
 "https://kamuilan.sbb.gov.tr/",
 "https://www.isinolsa.com/robots.txt",
 "https://www.isinolsa.com/feed/",
 "https://www.kamuilantakvimi.com/robots.txt",
 "https://www.kamuilantakvimi.com/",
 "https://www.kamuilantakvimi.com/feed/",
 "https://www.memurjet.com/robots.txt",
 "https://www.memurjet.com/is-ilanlari",
 "https://www.pa.edu.tr/",
 "https://personeltemin.msb.gov.tr/",
 "https://vatandas.jandarma.gov.tr/",
 "https://www.resmigazete.gov.tr/",
]
for u in URLLER:
    kod, tur, g = getir(u)
    baslik = re.search(r"(?is)<title[^>]*>(.*?)</title>", g or "")
    print(f"\n### {u}\n  kod={kod} tur={tur} boyut={len(g or '')} baslik={html.unescape(baslik.group(1)).strip()[:120] if baslik else ''}")
    if u.endswith("robots.txt"):
        print("  " + (g or "")[:700].replace("\n", "\n  "))
    elif "xml" in tur or (g or "").lstrip().startswith("<?xml"):
        print("  öğe sayısı:", len(re.findall(r"<(item|entry|url|sitemap)[ >]", g)))
        for m in re.findall(r"(?is)<item>(.*?)</item>", g)[:4]:
            print("   •", re.sub(r"\s+", " ", m)[:500])
        for m in re.findall(r"<loc>(.*?)</loc>", g)[:6]:
            print("   loc", m)
    else:
        print("  metin:", metin(g or "")[:400])
    sys.stdout.flush()

print("\n=========== ilan.gov.tr tarayıcıyla")
for u in ["https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari", "https://www.ilan.gov.tr/ilan/2324575"]:
    t = time.time()
    p = subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox", "--virtual-time-budget=20000", "--dump-dom", u],
                       capture_output=True, text=True, timeout=120)
    d = p.stdout
    print(f"\n### {u}\n  süre={time.time()-t:.1f}s boyut={len(d)}")
    print("  ilan linkleri:", len(set(re.findall(r'/ilan/\d+/[a-z0-9-]+', d))))
    print("  metin:", metin(d)[:1200])
