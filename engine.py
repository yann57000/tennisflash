"""Moteur commun des sites d'actu automatiques (canfoot.live, site tennis…).

Tout est décrit dans site.json (nom, couleurs, langues, recherches Google Actualités, rubriques)
et dans le dossier pages/ (pages fixes, une par langue : pages/<langue>/<page>.html).

Lancer :  python engine.py            -> récupère l'actu et génère _site/
          python engine.py --offline  -> génère sans rien télécharger (test)
Aucune dépendance : uniquement la bibliothèque standard de Python.
"""
import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
OUT = os.path.join(ROOT, "_site")
DATA = os.path.join(ROOT, "data")
NOW = dt.datetime.now(dt.timezone.utc)
UA = "Mozilla/5.0 (compatible; actu-bot/1.0)"
e = lambda s: html.escape(str(s or ""), quote=True)

T = {  # textes de l'interface
    "fr": {"latest": "Dernières actus", "updated": "mis à jour", "articles": "articles", "today": "Aujourd'hui",
           "yesterday": "Hier", "days": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"],
           "months": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."],
           "all": "Tout", "more": "Voir plus d'actus", "none": "Pas encore d'article.", "home": "Accueil",
           "src": "Articles repris des médias : cliquer ouvre le site d'origine.", "lang": "Langue"},
    "en": {"latest": "Latest news", "updated": "updated", "articles": "articles", "today": "Today",
           "yesterday": "Yesterday", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
           "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
           "all": "All", "more": "More news", "none": "No articles yet.", "home": "Home",
           "src": "Headlines from the media: tapping opens the original site.", "lang": "Language"},
    "es": {"latest": "Últimas noticias", "updated": "actualizado", "articles": "artículos", "today": "Hoy",
           "yesterday": "Ayer", "days": ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"],
           "months": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"],
           "all": "Todo", "more": "Más noticias", "none": "Aún no hay artículos.", "home": "Inicio",
           "src": "Titulares de los medios: al tocar se abre el sitio original.", "lang": "Idioma"},
}
LANG_NAMES = {"fr": "Français", "en": "English", "es": "Español", "pt": "Português", "it": "Italiano", "de": "Deutsch", "ar": "العربية"}


def tz():
    off = CFG.get("utc_offset_h", 0)
    return dt.timezone(dt.timedelta(hours=off))


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def parse_feed(raw):
    out = []
    root = ET.fromstring(raw)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src = (it.findtext("source") or "").strip()
        try:
            d = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            d = None
        if title and link and d:
            for sep in (" - ", " – "):
                if src and title.endswith(sep + src):
                    title = title[: -len(sep + src)]
            m = re.match(r"(.*\S)\s+[-–]\s+([^-–]{2,60})$", title)
            if m:
                title, src = m.group(1), src or m.group(2).strip()
            out.append({"t": title, "u": link, "s": src, "d": d.astimezone(dt.timezone.utc).isoformat()})
    return out


GN = {"fr": "hl=fr&gl=FR&ceid=FR:fr", "en": "hl=en-GB&gl=GB&ceid=GB:en", "es": "hl=es&gl=ES&ceid=ES:es",
      "pt": "hl=pt-PT&gl=PT&ceid=PT:pt-150", "it": "hl=it&gl=IT&ceid=IT:it", "de": "hl=de&gl=DE&ceid=DE:de"}


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def update_news(lang, offline):
    """Actus d'une langue : on garde tout ce qui a été vu depuis KEEP jours (data/news_<lang>.json)."""
    path = os.path.join(DATA, f"news_{lang}.json")
    try:
        store = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        store = []
    if not offline:
        seen = {n["u"] for n in store} | {re.sub(r"\W+", "", n["t"].lower()) for n in store}
        for q in CFG["queries"][lang]:
            qs = q["q"] if isinstance(q, dict) else q
            cat = q.get("cat", "") if isinstance(q, dict) else ""
            url = f"https://news.google.com/rss/search?q={urllib.parse.quote(qs)}+when:7d&{GN.get(lang, GN['en'])}"
            try:
                items = parse_feed(fetch(url))
            except Exception as ex:
                print(f"   {lang} « {qs} » :", ex)
                continue
            for n in items:
                k = re.sub(r"\W+", "", n["t"].lower())
                if n["u"] in seen or k in seen:
                    continue
                if any(norm(b) in norm(n["t"]) for b in CFG.get("block", [])):
                    continue
                if CFG.get("must") and not any(norm(m) in norm(n["t"]) for m in CFG["must"].get(lang, [])):
                    continue
                n["c"] = cat or classify(n["t"], lang)
                seen.update((n["u"], k))
                store.append(n)
    keep = NOW - dt.timedelta(days=CFG.get("keep_days", 21))
    store = sorted((n for n in store if dt.datetime.fromisoformat(n["d"]) >= keep), key=lambda n: n["d"], reverse=True)
    store = store[:CFG.get("max_items", 600)]
    os.makedirs(DATA, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, separators=(",", ":"))
    return store


def classify(title, lang):
    t = " " + norm(title) + " "
    for cat in CFG.get("cats", {}).get(lang, []):
        if any(norm(w) in t for w in cat["w"]):
            return cat["n"]
    return ""


# ---------------------------------------------------------------- rendu
def day_label(d, lang):
    tt = T.get(lang, T["en"])
    d = d.astimezone(tz())
    today = NOW.astimezone(tz()).date()
    if d.date() == today:
        return tt["today"]
    if d.date() == today - dt.timedelta(days=1):
        return tt["yesterday"]
    return f'{tt["days"][d.weekday()].capitalize()} {d.day} {tt["months"][d.month - 1]}'


def news_list(items, lang, limit=None):
    if not items:
        return f'<p class="none">{T[lang]["none"]}</p>'
    out, last = [], None
    for i, n in enumerate(items[:limit] if limit else items):
        d = dt.datetime.fromisoformat(n["d"])
        lab = day_label(d, lang)
        if lab != last:
            if last is not None:
                out.append("</ul>")
            out.append(f'<h3 class="day">{e(lab)}</h3><ul class="nl">')
            last = lab
        out.append(f'<li data-c="{e(n.get("c", ""))}"><time>{d.astimezone(tz()):%H:%M}</time><div>'
                   f'<a href="{e(n["u"])}" target="_blank" rel="noopener">{e(n["t"])}</a>'
                   f'<small>{e(n["s"])}{" · " + e(n["c"]) if n.get("c") else ""}</small></div></li>')
    out.append("</ul>")
    return "".join(out)


def lang_prefix(lang):
    return "" if lang == CFG["langs"][0] else f"{lang}/"


def page(lang, rel, title, desc, body, active=""):
    """rel : chemin de la page depuis la racine de la langue (index.html, stars.html…)."""
    c = CFG["colors"]
    depth = 0 if lang == CFG["langs"][0] else 1
    up = "../" * depth
    base = CFG["site"]
    canon = base + lang_prefix(lang) + ("" if rel == "index.html" else rel)
    alts = "".join(f'<link rel="alternate" hreflang="{l}" href="{base}{lang_prefix(l)}{"" if rel == "index.html" else rel}">' for l in CFG["langs"])
    nav = "".join(f'<a{" class=on" if it["href"] == active else ""} href="{it["href"] if it["href"] != "index.html" else "./"}">{e(it["label"])}</a>'
                  for it in CFG["nav"][lang])
    langs = "".join(f'<a{" class=on" if l == lang else ""} href="{up}{lang_prefix(l)}{"" if rel == "index.html" else rel}" hreflang="{l}">{l.upper()}</a>'
                    for l in CFG["langs"])
    foot = CFG["footer"][lang]
    ga = ""
    if CFG.get("ga"):
        ga = (f'<script async src="https://www.googletagmanager.com/gtag/js?id={CFG["ga"]}"></script><script>window.dataLayer=window.dataLayer||[];'
              f'function gtag(){{dataLayer.push(arguments)}}gtag("js",new Date());gtag("config","{CFG["ga"]}");</script>')
    verif = f'<meta name="google-site-verification" content="{e(CFG["gsc"])}">' if CFG.get("gsc") else ""
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{canon}">{alts}{verif}
<meta name="robots" content="index,follow,max-image-preview:large"><meta name="theme-color" content="{c['bg']}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{canon}"><meta property="og:type" content="website">
<meta property="og:image" content="{base}og.png"><link rel="icon" href="{up}icon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>{css()}</style>{ga}</head><body>
<header><div class="in"><a class="lg" href="{up}{lang_prefix(lang) or './'}">{CFG['logo_html']}</a><nav class="lang" aria-label="{T[lang]['lang']}">{langs}</nav></div>
<nav class="rub">{nav}</nav></header>
<main>{body}</main>
<footer><div class="in">{foot}</div></footer></body></html>"""


def css():
    c = CFG["colors"]
    return f"""body{{margin:0;background:{c['page']};color:#151a22;font:16px/1.55 Inter,system-ui,sans-serif}}a{{color:{c['link']}}}
header{{background:{c['bg']};padding:14px 16px 12px;position:relative}}header .in{{max-width:860px;margin:0 auto;display:flex;align-items:center;justify-content:space-between;gap:10px}}
.lg{{color:#fff;text-decoration:none;font:800 26px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}.lg span{{color:{c['accent']}}}
.lang{{display:flex;gap:4px}}.lang a{{color:#fff;opacity:.7;text-decoration:none;font:700 12px Inter;padding:4px 7px;border-radius:6px;border:1px solid #ffffff40}}.lang a.on{{opacity:1;background:#ffffff26}}
.rub{{display:flex;gap:8px;overflow-x:auto;max-width:860px;margin:12px auto 0;scrollbar-width:none}}
.rub a{{flex:none;color:#fff;background:#ffffff1f;border-radius:99px;padding:6px 13px;font:600 14px Inter;text-decoration:none}}.rub a.on{{background:{c['accent']};color:{c['bg']}}}
main{{max-width:860px;margin:0 auto;padding:6px 16px 40px}}
.hero{{background:linear-gradient(135deg,{c['bg']},{c['bg2']});color:#fff;border-radius:18px;padding:18px 20px;margin-top:14px}}
.hero h1{{margin:0;font:800 28px/1.1 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}.hero p{{margin:6px 0 0;color:#ffffffcc}}
.cd{{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}}.cd div{{background:#ffffff1a;border-radius:12px;padding:8px 12px;text-align:center;min-width:58px}}
.cd b{{display:block;font:800 24px 'Inter Tight',Inter,sans-serif;color:{c['accent']}}}.cd span{{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#ffffffb3}}
.facts{{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin-top:12px}}.facts div{{background:#fff;border-radius:12px;padding:10px 12px;box-shadow:0 1px 2px #0000000d}}
.facts b{{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:#5b6472}}.facts span{{font-weight:700}}
h2{{font:800 22px/1.2 'Inter Tight',Inter,sans-serif;margin:26px 0 6px}}h3.day{{font:800 15px 'Inter Tight',Inter,sans-serif;color:{c['link']};margin:18px 0 4px;text-transform:capitalize}}
.meta{{font-size:13px;color:#5b6472;margin:0}}
.tabs{{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 0}}.tabs button{{border:1px solid #d5d9e0;background:#fff;border-radius:99px;padding:5px 12px;font:600 13px Inter;cursor:pointer}}.tabs button.on{{background:{c['bg']};color:#fff;border-color:{c['bg']}}}
.nl{{list-style:none;margin:0;padding:0}}.nl li{{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid #e6e8ec}}
.nl time{{flex:none;width:44px;font:700 13px Inter;color:#5b6472;padding-top:2px}}.nl a{{color:#151a22;text-decoration:none;font-weight:600}}.nl a:hover{{color:{c['link']}}}
.nl small{{display:block;color:#5b6472;font-size:12px;text-transform:uppercase;letter-spacing:.03em;margin-top:2px}}
.art{{background:#fff;border-radius:16px;padding:4px 20px 16px;box-shadow:0 1px 2px #0000000d;margin-top:14px}}.art h2{{font-size:20px}}
.art table{{border-collapse:collapse;width:100%;font-size:15px}}.art td,.art th{{border-bottom:1px solid #eef0f3;padding:7px 6px;text-align:left;vertical-align:top}}.art th{{font-size:12px;text-transform:uppercase;color:#5b6472}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px;margin-top:12px}}.card{{background:#fff;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px #0000000d}}
.card b{{display:block;font:800 18px 'Inter Tight',Inter,sans-serif}}.card i{{font-style:normal;font-size:12px;font-weight:700;color:{c['link']};text-transform:uppercase;letter-spacing:.04em}}.card p{{margin:6px 0 0;font-size:15px}}
.none{{color:#5b6472}}.cta{{display:inline-block;margin-top:12px;background:{c['accent']};color:{c['bg']};font-weight:800;padding:9px 16px;border-radius:99px;text-decoration:none}}
footer{{background:{c['bg']};color:#ffffffb3;font-size:13px;padding:18px 16px 26px}}footer .in{{max-width:860px;margin:0 auto}}footer a{{color:#fff}}"""


def countdown(lang):
    if not CFG.get("countdown"):
        return ""
    lab = CFG["countdown"]["labels"][lang]
    tgt = CFG["countdown"]["date"]
    return (f'<div class="cd" data-t="{tgt}"><div><b data-k="d">–</b><span>{lab[0]}</span></div><div><b data-k="h">–</b><span>{lab[1]}</span></div>'
            f'<div><b data-k="m">–</b><span>{lab[2]}</span></div></div>'
            "<script>(function(){var c=document.querySelector('.cd'),t=new Date(c.dataset.t).getTime();function f(){var s=Math.max(0,(t-Date.now())/1000);"
            "c.querySelector('[data-k=d]').textContent=Math.floor(s/86400);c.querySelector('[data-k=h]').textContent=Math.floor(s%86400/3600);"
            "c.querySelector('[data-k=m]').textContent=Math.floor(s%3600/60)}f();setInterval(f,30000)})()</script>")


def tabs_js():
    return ("<script>document.querySelectorAll('.tabs button').forEach(function(b){b.onclick=function(){document.querySelectorAll('.tabs button').forEach(function(x){x.classList.remove('on')});"
            "b.classList.add('on');var c=b.dataset.c;document.querySelectorAll('.nl li').forEach(function(li){li.hidden=c&&li.dataset.c!==c});"
            "document.querySelectorAll('h3.day').forEach(function(h){var u=h.nextElementSibling;h.hidden=u&&![].some.call(u.children,function(li){return!li.hidden})})}})</script>")


def build(offline=False):
    import shutil
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    st = os.path.join(ROOT, "static")
    if os.path.isdir(st):
        shutil.copytree(st, OUT, dirs_exist_ok=True)
    urls = []
    for lang in CFG["langs"]:
        news = update_news(lang, offline)
        L = T.get(lang, T["en"])
        H = CFG["home"][lang]
        base_out = os.path.join(OUT, lang_prefix(lang))
        os.makedirs(base_out, exist_ok=True)
        cats = [c["n"] for c in CFG.get("cats", {}).get(lang, [])]
        present = [c for c in cats if any(n.get("c") == c for n in news)]
        tabs = (f'<div class="tabs"><button class="on" data-c="">{L["all"]}</button>'
                + "".join(f'<button data-c="{e(c)}">{e(c)}</button>' for c in present) + "</div>") if present else ""
        facts = "".join(f'<div><b>{e(k)}</b><span>{v}</span></div>' for k, v in H.get("facts", []))
        body = (f'<section class="hero"><h1>{e(H["h1"])}</h1><p>{e(H["sub"])}</p>{countdown(lang)}</section>'
                + (f'<div class="facts">{facts}</div>' if facts else "")
                + H.get("extra_html", "")
                + f'<h2>{L["latest"]}</h2><p class="meta">{len(news)} {L["articles"]} · {L["updated"]} {NOW.astimezone(tz()):%H:%M}</p>{tabs}'
                + news_list(news, lang, 250) + f'<p class="meta" style="margin-top:14px">{L["src"]}</p>' + tabs_js())
        with open(os.path.join(base_out, "index.html"), "w", encoding="utf-8") as f:
            f.write(page(lang, "index.html", H["title"], H["desc"], body, "index.html"))
        urls.append(CFG["site"] + lang_prefix(lang))
        # pages fixes
        pdir = os.path.join(ROOT, "pages", lang)
        for fn in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
            raw = open(os.path.join(pdir, fn), encoding="utf-8").read()
            m = re.match(r"<!--\s*title:(.*?)\n\s*desc:(.*?)\n\s*-->\s*", raw, re.S)
            title, desc = (m.group(1).strip(), m.group(2).strip()) if m else (fn, "")
            body = raw[m.end():] if m else raw
            with open(os.path.join(base_out, fn), "w", encoding="utf-8") as f:
                f.write(page(lang, fn, title, desc, body, fn))
            urls.append(CFG["site"] + lang_prefix(lang) + fn)
    with open(os.path.join(OUT, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "".join(f"<url><loc>{u}</loc><lastmod>{NOW.date().isoformat()}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    with open(os.path.join(OUT, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {CFG['site']}sitemap.xml\n")
    if CFG.get("cname"):
        with open(os.path.join(OUT, "CNAME"), "w") as f:
            f.write(CFG["cname"] + "\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    print(f"OK : {len(urls)} pages")


if __name__ == "__main__":
    build("--offline" in sys.argv)
