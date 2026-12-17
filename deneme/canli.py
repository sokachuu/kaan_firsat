"""Yayındaki kodla gerçek siteler üzerinde son uçtan uca deneme (sahte Telegram, uydurma profil)."""
import re, sys, time
from pathlib import Path
sys.path.insert(0, ".")
from ilan import calistir as C
BILGI = "puan=71,5 boy=178 kilo=95 dogum=05.05.2005 il=Adana cinsiyet=erkek ehliyet=B askerlik=tecilli universite=orgun belge=yok"
class SahteTg:
    def __init__(self): self.gelen, self.giden, self.n = [], [], 0
    def yaz(self, m):
        self.n += 1
        self.gelen.append({"update_id": self.n, "message": {"chat": {"id": 1, "type": "private"}, "text": m, "from": {"first_name": "Deneme"}}})
    def guncellemeler(self, offset=None): g, self.gelen = self.gelen, []; return g
    def api(self, y, **v): self.giden.append(v)
    def mesaj(self, s, m, **k): self.giden.append({"text": m})
    def komut_menusu(self, m): pass
tg = SahteTg(); tg.yaz("/start"); tg.yaz(BILGI)
b = time.time(); c = C.Calisma(veri=Path("/tmp/deneme_veri"), tg=tg, token="DENEME"); c.calistir()
print(f"CANLI === {time.time()-b:.0f} sn, {len(tg.giden)} mesaj")
for g in tg.giden[2:]: print("CANLI |", " / ".join(x for x in re.sub(r"<[^>]+>", "", g["text"]).split("\n") if x)[:420])
print("CANLI kaynaklar:", {k: ("iyi" if v.get("iyi") else "okunamadı") for k, v in c.durum.v["kaynak"].items()})
