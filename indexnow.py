"""IndexNow : prévient Bing (et Yandex, Seznam, Naver…) dès qu'une page est créée ou mise à jour.
Bing alimente aussi DuckDuckGo, Yahoo, Ecosia et la recherche de ChatGPT.
Usage : python indexnow.py _site HOST KEY  (après la génération du site, avant la mise en ligne)"""
import datetime as dt, json, os, re, sys, urllib.request

out, host, key = sys.argv[1], sys.argv[2], sys.argv[3]
open(os.path.join(out, key + ".txt"), "w").write(key)          # fichier de vérification
urls = re.findall(r"<loc>([^<]+)</loc>", open(os.path.join(out, "sitemap.xml"), encoding="utf-8").read())
state_p = "data/indexnow.json"
try:
    st = json.load(open(state_p))
except Exception:
    st = {}
today = dt.date.today().isoformat()
known = set(st.get("known", []))
# nouvelles pages : tout de suite ; toutes les pages : une fois par jour (contenu mis à jour)
try:                                        # une fois par jour : seulement les pages réellement modifiées depuis la veille
    mod = {u: v[1] for u, v in json.load(open("data/seo.json")).items()}
except Exception:
    mod = {}
since = st.get("day") or "2000-01-01"
send = [u for u in urls if u not in known or mod.get(u, today) >= since] if st.get("day") != today else [u for u in urls if u not in known]
if send:
    body = json.dumps({"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt", "urlList": send[:10000]}).encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                   headers={"Content-Type": "application/json; charset=utf-8"}), timeout=30)
        print("IndexNow :", len(send), "pages envoyées, réponse", r.status)
        st["day"] = today
    except Exception as ex:
        print("IndexNow :", ex)
st["known"] = sorted(set(urls) | known)
os.makedirs("data", exist_ok=True)
json.dump(st, open(state_p, "w"))
