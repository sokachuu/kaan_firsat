import socket, time, json, urllib.request
from curl_cffi import requests as creq
try:
    j = json.loads(urllib.request.urlopen("http://169.254.169.254/metadata/instance/compute/location?api-version=2021-02-01&format=text", timeout=3).read() or b"{}")
except Exception as e: j = type(e).__name__
try: ip = urllib.request.urlopen("https://api.ipify.org", timeout=10).read().decode()
except Exception as e: ip = type(e).__name__
print("KOSUCU", ip.rsplit(".", 2)[0] + ".x.x", j)
for h in ["cte.adalet.gov.tr", "pgm.adalet.gov.tr", "www.ogm.gov.tr", "personeltemin.msb.gov.tr", "www.egm.gov.tr", "www.jsga.edu.tr", "esube.iskur.gov.tr", "www.ilan.gov.tr"]:
    b = time.time()
    try: adres = socket.gethostbyname(h)
    except Exception as e: adres = type(e).__name__
    try:
        r = creq.get(f"https://{h}/", timeout=(12, 30), headers={"User-Agent": "Mozilla/5.0 (compatible; IlanTakipBotu/1.0; kisisel ilan takibi; +https://github.com/sokachuu/kaan_firsat)"})
        s = f"HTTP {r.status_code} {len(r.content)}"
    except Exception as e: s = type(e).__name__ + " " + str(e)[:90]
    print("YOKLAMA", h, adres, s, f"{time.time()-b:.1f} sn")
