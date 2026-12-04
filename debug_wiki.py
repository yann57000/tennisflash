"""Temporaire : récupère les pages Wikipédia (calendrier, classements) pour mettre au point leur lecture."""
import os, urllib.request
os.makedirs("data/raw", exist_ok=True)
for p in ["2027_ATP_Tour", "2027_WTA_Tour", "2026_ATP_Tour", "2026_WTA_Tour", "ATP_rankings", "WTA_rankings"]:
    try:
        req = urllib.request.Request(f"https://en.wikipedia.org/api/rest_v1/page/html/{p}", headers={"User-Agent": "TennisFlashBot/1.0 (https://tennisflash.live; xibaarfoot@gmail.com)"})
        raw = urllib.request.urlopen(req, timeout=30).read()
        open(f"data/raw/{p}.html", "wb").write(raw)
        print("ok", p, len(raw))
    except Exception as ex:
        print("ko", p, ex)
