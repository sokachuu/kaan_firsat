"""Gerçek sitelerle, sahte Telegram ve uydurma bir profille uçtan uca deneme (iki tur)."""
import re, sys, time
from pathlib import Path
sys.path.insert(0, ".")
from ilan import calistir as C
BILGI = ("puan=71,5 boy=178 kilo=95 dogum=05.05.2005 il=Adana cinsiyet=erkek ehliyet=B askerlik=tecilli universite=orgun belge=yok")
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
for tur in (1, 2):
    b = time.time(); tg.giden.clear()
    c = C.Calisma(veri=Path("/tmp/deneme_veri"), tg=tg, token="DENEME"); c.calistir()
    print(f"CANLI === tur {tur}: {time.time()-b:.0f} sn, {len(tg.giden)} mesaj, durum dosyası {(Path('/tmp/deneme_veri')/'durum.bin').stat().st_size} bayt")
    for g in tg.giden[2 if tur == 1 else 0:]:
        for s in re.sub(r"<[^>]+>", "", g["text"]).split("\n"): print("CANLI |", s)
        for sat in (g.get("reply_markup") or {}).get("inline_keyboard", []): print("CANLI |   [", sat[0]["text"], "]", sat[0]["url"])
        print("CANLI -----")
    print("CANLI kaynaklar:", {k: ("iyi" if v.get("iyi") else "okunamadı") for k, v in c.durum.v["kaynak"].items()})
    C.TARAMA_ARALIGI = 0
tg.yaz("/durum"); tg.yaz("/ilanlar"); tg.giden.clear(); C.TARAMA_ARALIGI = 10**9
C.Calisma(veri=Path("/tmp/deneme_veri"), tg=tg, token="DENEME").calistir()
for g in tg.giden:
    for s in re.sub(r"<[^>]+>", "", g["text"]).split("\n"): print("CANLI |", s)
    print("CANLI -----")
