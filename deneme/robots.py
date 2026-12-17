import sys; sys.path.insert(0, ".")
from curl_cffi import requests as creq
for u in ["https://pgm.adalet.gov.tr/robots.txt", "https://cte.adalet.gov.tr/robots.txt", "https://www.sg.gov.tr/robots.txt", "https://www.ogm.gov.tr/robots.txt", "https://www.egm.gov.tr/robots.txt", "https://www.jsga.edu.tr/robots.txt", "https://personeltemin.msb.gov.tr/robots.txt", "https://www.ilan.gov.tr/robots.txt", "https://esube.iskur.gov.tr/robots.txt"]:
    try:
        r = creq.get(u, timeout=(12, 30)); print("ROBOTS ==", u, r.status_code, r.headers.get("content-type"))
        if r.status_code == 200 and "<html" not in r.text[:500].lower():
            for x in r.text.splitlines()[:40]:
                if x.strip(): print("ROBOTS   ", x.strip()[:160])
    except Exception as e: print("ROBOTS ==", u, type(e).__name__)
