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


def tidy(n, lang):
    """Nettoie un titre (« | Page 852 | ») ; renvoie None si l'article est hors sujet ou inutilisable."""
    t = re.sub(r"\s*\|\s*(?:Page \d+\s*)?\|?\s*$", "", re.sub(r"\s*\|\s*Page \d+\s*\|?", "", n["t"])).strip()
    if len(re.findall(r"\w{2,}", t)) < 3 or any(b.lower() in (n.get("s") or "").lower() for b in CFG.get("block_src", [])):
        return None
    if any(norm(b) in norm(t) for b in CFG.get("block", [])):
        return None
    bl = CFG.get("block_lang", {}).get(lang, {})       # filtre propre à une langue (ex. sites de paris en italien)
    if any(b in norm(n.get("s") or "") for b in bl.get("src", [])) or any(b in norm(t) for b in bl.get("title", [])):
        return None
    rx = CFG.get("must_re", {}).get(lang)              # expression exacte : voir must_re dans site.json
    if rx and not re.search(rx, t):
        return None
    return {**n, "t": t}


def tidy_all(store, lang):
    out, seen = [], set()
    for n in store:
        n = tidy(n, lang)
        k = n and re.sub(r"\W+", "", n["t"].lower())
        if n and k not in seen:
            seen.add(k)
            out.append(n)
    return out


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
    store = tidy_all(store, lang)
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


_CRX = {}


def countries_of(title):
    """Pays cités dans un titre (mots entiers, sans accents)."""
    t = norm(title).replace("’", "'")
    out = []
    for c in CFG.get("countries", []):
        rx = _CRX.get(c["k"])
        if rx is None:
            rx = _CRX[c["k"]] = re.compile(r"\b(" + "|".join(re.escape(w.strip()) for w in c["w"]) + r")\b")
        if rx.search(t):
            out.append(c["k"])
    return out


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
        out.append(f'<li data-c="{e(n.get("c", ""))}" data-k=" {" ".join(countries_of(n["t"]))} "><time>{d.astimezone(tz()):%H:%M}</time><div>'
                   f'<a href="{e(n["u"])}" target="_blank" rel="noopener">{e(n["t"])}</a>'
                   f'<small>{e(n["s"])}{" · " + e(n["c"]) if n.get("c") else ""}</small></div></li>')
    out.append("</ul>")
    return "".join(out)


def lang_prefix(lang):
    return "" if lang == CFG["langs"][0] else f"{lang}/"


SEARCH = {}
UI = {"fr": {"q": "Chercher un joueur, un pays, une info…", "pages": "Fiches", "news": "Actus", "none": "Aucun résultat", "share": "Partager sur WhatsApp",
             "install": "📲 Installer l'appli", "pref": "★ Ajouter à mes sources Google", "ago": ["à l'instant", "il y a {} min", "il y a {} h"],
             "kind": {"stars": "Star", "legends": "Légende", "pays": "Pays", "joueurs": "Joueur", "tournois": "Tournoi", "": "Page"}, "une": "À la une", "media": "médias en parlent"},
      "en": {"q": "Search a player, a country, a story…", "pages": "Pages", "news": "News", "none": "No results", "share": "Share on WhatsApp",
             "install": "📲 Install the app", "pref": "★ Add to my Google sources", "ago": ["just now", "{} min ago", "{} h ago"],
             "kind": {"stars": "Star", "legends": "Legend", "pays": "Nation", "joueurs": "Player", "tournois": "Tournament", "": "Page"}, "une": "Top story", "media": "outlets covering it"},
      "es": {"q": "Buscar un jugador, un torneo, una noticia…", "pages": "Fichas", "news": "Noticias", "none": "Sin resultados", "share": "Compartir en WhatsApp",
             "install": "📲 Instalar la app", "pref": "★ Añadir a mis fuentes de Google", "ago": ["ahora", "hace {} min", "hace {} h"],
             "kind": {"stars": "Estrella", "legends": "Leyenda", "pays": "País", "joueurs": "Jugador", "tournois": "Torneo", "": "Página"}, "une": "En portada", "media": "medios lo cuentan"}}


def ui(lang):
    u = dict(UI.get(lang, UI["en"]))
    u.update(CFG.get("ui", {}).get(lang, {}))
    return u


SECTIONS = {"joueurs": "joueurs.html", "stars": "stars.html", "legends": "legends.html", "pays": "pays.html", "eliminatoires": "eliminatoires.html", "tournois": "calendrier.html"}


def crumbs(lang, rel):
    """Fil d'Ariane : Accueil > Rubrique > Page."""
    nav = {it["href"]: it["label"] for it in CFG["nav"][lang]}
    out = [(T.get(lang, T["en"])["home"], "")]
    if "/" in rel:
        sec = SECTIONS.get(rel.split("/")[0])
        if sec:
            out.append((nav.get(sec, sec), sec))
    elif rel in ("buteurs.html",):
        out.append((nav.get("eliminatoires.html", ""), "eliminatoires.html"))
    return out


def page(lang, rel, title, desc, body, active="", ld=None, og=None):
    """rel : chemin de la page depuis la racine de la langue (index.html, stars.html…)."""
    c = CFG["colors"]
    if rel != "index.html":
        kind = rel.split("/")[0] if "/" in rel else ""
        short = re.split(r"\s+(?:·|:|\|)\s+", re.sub(r"\s*\|\s*" + re.escape(CFG["name"]) + r"$", "", title))[0]
        rank = {"pays": 0, "stars": 1, "joueurs": 1, "legends": 2}.get(kind, 3)
        SEARCH.setdefault(lang, []).append({"t": short, "u": rel, "k": ui(lang)["kind"].get(kind, ui(lang)["kind"][""]), "r": rank})
    sub = "../" * rel.count("/")                      # pages dans un sous-dossier (stars/…, legends/…)
    depth = (0 if lang == CFG["langs"][0] else 1) + rel.count("/")
    up = "../" * depth
    base = CFG["site"]
    canon = base + lang_prefix(lang) + ("" if rel == "index.html" else rel)
    alts = "".join(f'<link rel="alternate" hreflang="{l}" href="{base}{lang_prefix(l)}{"" if rel == "index.html" else rel}">' for l in CFG["langs"])
    alts += f'<link rel="alternate" hreflang="x-default" href="{base}{"" if rel == "index.html" else rel}">'
    ogimg = og_image(lang, rel, title, desc, og) or (base + "og.png")
    graph = list(ld or [])
    cr = crumbs(lang, rel) if rel != "index.html" else []
    bc = ""
    if cr:
        cr = cr + [(re.split(r"\s+(?:·|:|\|)\s+", title)[0], None)]
        graph.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, **({"item": base + lang_prefix(lang) + h} if h is not None else {})} for i, (n, h) in enumerate(cr)]})
        bc = '<nav class="bc" aria-label="breadcrumb">' + " › ".join(
            (f'<a href="{"../" * rel.count("/")}{h or "./"}">{e(n)}</a>' if h is not None else f"<span>{e(n)}</span>") for n, h in cr) + "</nav>"
    if rel == "index.html":
        graph += [{"@type": "WebSite", "@id": base + "#site", "name": CFG["name"], "url": base, "inLanguage": lang,
                   "potentialAction": {"@type": "SearchAction", "target": base + lang_prefix(lang) + "?q={q}", "query-input": "required name=q"}},
                  {"@type": "Organization", "@id": base + "#org", "name": CFG["name"], "url": base, "logo": base + "icon-512.png"}]
    ldtag = f'<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)}</script>' if graph else ""
    nav = "".join(f'<a{" class=on" if it["href"] == active else ""} href="{it["href"] if it["href"].startswith("http") else sub + (it["href"] if it["href"] != "index.html" else "./")}">{e(it["label"])}</a>'
                  for it in CFG["nav"][lang])
    langs = "".join(f'<a{" class=on" if l == lang else ""} href="{up}{lang_prefix(l)}{"" if rel == "index.html" else rel}" hreflang="{l}">{l.upper()}</a>'
                    for l in CFG["langs"])
    foot = CFG["footer"][lang]
    ga = ""
    if CFG.get("ga"):
        ga = (f'<script async src="https://www.googletagmanager.com/gtag/js?id={CFG["ga"]}"></script><script>window.dataLayer=window.dataLayer||[];'
              f'function gtag(){{dataLayer.push(arguments)}}gtag("js",new Date());gtag("config","{CFG["ga"]}");</script>')
    if CFG.get("goatcounter"):   # compteur gratuit sans cookies (nom du compte goatcounter.com dans site.json)
        ga += (f'<script data-goatcounter="https://{CFG["goatcounter"]}.goatcounter.com/count" '
               'async src="https://gc.zgo.at/count.js"></script>')
    verif = f'<meta name="google-site-verification" content="{e(CFG["gsc"])}">' if CFG.get("gsc") else ""
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{canon}">{alts}{verif}
<meta name="robots" content="index,follow,max-image-preview:large"><meta name="theme-color" content="{c['bg']}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{canon}"><meta property="og:type" content="website">
<meta property="og:image" content="{ogimg}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:site_name" content="{CFG['name']}"><meta property="og:locale" content="{ {'fr': 'fr_FR', 'en': 'en_GB', 'es': 'es_ES', 'it': 'it_IT'}.get(lang, 'en_GB') }">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{ogimg}">{ldtag}<link rel="icon" href="{up}icon.svg"><link rel="manifest" href="{up}manifest.webmanifest"><link rel="apple-touch-icon" href="{up}icon-192.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>{css()}</style>{ga}</head><body>
<header><div class="in"><a class="lg" href="{sub}./">{CFG['logo_html']}</a><nav class="lang" aria-label="{T[lang]['lang']}">{langs}</nav></div>
<div class="srch"><input id="q" type="search" placeholder="{e(ui(lang)['q'])}" aria-label="{e(ui(lang)['q'])}" autocomplete="off"><div id="sug" hidden></div></div>
<nav class="rub">{nav}</nav></header>
<main>{bc}{body}{share_bar(canon, title, lang) if "/" in rel else ""}</main>
<footer><div class="in">{foot}<p class="fx"><button type="button" data-install hidden>{ui(lang)['install']}</button>
<a href="https://www.google.com/preferences/source?q={CFG['site'].split('//')[1].strip('/')}" target="_blank" rel="noopener">{ui(lang)['pref']}</a></p></div></footer>
{site_js(sub, lang, up)}</body></html>"""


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
.tabs{{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 0}}.ctab{{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;padding-bottom:2px}}.ctab button{{flex:none}}.tabs small{{opacity:.6;font-weight:700}}.pfiche{{display:block;margin:10px 0 0;background:{c['bg']};color:#fff;font-weight:700;padding:11px 14px;border-radius:12px;text-decoration:none}}.pfiche[hidden]{{display:none}}.tabs button{{color:#151a22;border:1px solid #d5d9e0;background:#fff;border-radius:99px;padding:5px 12px;font:600 13px Inter;cursor:pointer}}.tabs button.on{{background:{c['bg']};color:#fff;border-color:{c['bg']}}}
.nl{{list-style:none;margin:0;padding:0}}[hidden]{{display:none!important}}.nl li{{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid #e6e8ec}}
.nl time{{flex:none;width:44px;font:700 13px Inter;color:#5b6472;padding-top:2px}}.nl a{{color:#151a22;text-decoration:none;font-weight:600}}.nl a:hover{{color:{c['link']}}}
.nl small{{display:block;color:#5b6472;font-size:12px;text-transform:uppercase;letter-spacing:.03em;margin-top:2px}}
.art{{background:#fff;border-radius:16px;padding:4px 20px 16px;box-shadow:0 1px 2px #0000000d;margin-top:14px}}.art h2{{font-size:20px}}
.art table{{border-collapse:collapse;width:100%;font-size:15px}}.art td,.art th{{border-bottom:1px solid #eef0f3;padding:7px 6px;text-align:left;vertical-align:top}}.art th{{font-size:12px;text-transform:uppercase;color:#5b6472}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px;margin-top:12px}}.card{{background:#fff;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px #0000000d}}
.card b{{display:block;font:800 18px 'Inter Tight',Inter,sans-serif}}.card i{{font-style:normal;font-size:12px;font-weight:700;color:{c['link']};text-transform:uppercase;letter-spacing:.04em}}.card p{{margin:6px 0 0;font-size:15px}}
.none{{color:#5b6472}}.cta{{display:inline-block;margin-top:12px;background:{c['accent']};color:{c['bg']};font-weight:800;padding:9px 16px;border-radius:99px;text-decoration:none}}
.av{{width:84px;height:84px;border-radius:22px;background:linear-gradient(135deg,{c['bg2']},{c['bg']});display:flex;flex-direction:column;align-items:center;justify-content:center;color:#fff;flex:none;position:relative}}
.av b{{font:800 30px 'Inter Tight',Inter,sans-serif;color:{c['accent']}}}.av i{{position:absolute;top:-6px;right:-6px;font-style:normal;font-size:24px}}.av small{{font:700 11px Inter;opacity:.8}}
.ph{{display:flex;gap:16px;align-items:center}}.ph h1{{margin:0}}.keys{{margin:12px 0 0;padding:0;list-style:none;display:flex;flex-wrap:wrap;gap:6px}}.keys li{{background:#ffffff1f;border-radius:99px;padding:4px 10px;font-size:13px;font-weight:600}}
a.card{{text-decoration:none;color:#151a22;display:flex;gap:12px;align-items:center}}a.card:hover{{outline:2px solid {c['link']}}}a.card .av{{width:56px;height:56px;border-radius:16px}}a.card .av b{{font-size:20px}}a.card .av i{{font-size:18px}}
.pic{{margin:14px 0 0;border-radius:18px;overflow:hidden;background:#0b2545}}.pic img{{display:block;width:100%;height:auto;max-height:560px;object-fit:cover;object-position:50% 20%}}
.pic figcaption{{font-size:12px;color:#ffffffb3;padding:6px 12px}}a.card img.mini{{width:56px;height:56px;border-radius:16px;object-fit:cover;object-position:50% 15%;flex:none}}
.pal{{padding-left:18px}}.pal li{{margin:4px 0}}h2.ctry{{display:flex;gap:8px;align-items:center}}
.srch{{max-width:860px;margin:12px auto 0;position:relative}}.srch input{{width:100%;box-sizing:border-box;height:42px;border-radius:21px;border:0;padding:0 16px;font:16px Inter,sans-serif;background:#ffffff1f;color:#fff}}
.srch input::placeholder{{color:#ffffffa6}}.srch input:focus{{outline:3px solid {c['accent']};background:#ffffff2e}}
#sug{{position:absolute;left:0;right:0;top:48px;z-index:9;background:#fff;border-radius:14px;box-shadow:0 10px 30px #0006;overflow:hidden;max-height:70vh;overflow-y:auto}}
#sug .h{{font-size:11px;color:#5b6472;padding:8px 14px 2px;text-transform:uppercase;letter-spacing:.05em;font-weight:700}}
#sug a{{display:flex;justify-content:space-between;gap:10px;padding:10px 14px;border-top:1px solid #eef0f3;color:#151a22;text-decoration:none}}#sug a b{{font-weight:600;font-size:15px}}#sug a span{{color:#5b6472;font-size:12px;flex:none}}#sug a:hover{{background:#f2f4f7}}
.une{{display:block;background:#fff;border-radius:16px;padding:16px 18px;margin-top:18px;box-shadow:0 1px 2px #0000000d;border-left:5px solid {c['accent']};text-decoration:none;color:#151a22}}
.une .kick{{display:inline-flex;align-items:center;gap:6px;color:#e31b23;text-transform:uppercase;letter-spacing:.08em;font:800 11px Inter}}.une .kick i{{width:7px;height:7px;border-radius:50%;background:#e31b23}}
.une .un{{margin-left:10px;font-size:12px;color:#5b6472}}.une .ut{{display:block;margin-top:8px;font:700 20px/1.25 Inter,sans-serif}}.une .ub{{display:block;margin-top:8px;font-size:12px;color:#5b6472}}.une:hover .ut{{text-decoration:underline}}
.share a{{display:inline-block;background:#25d366;color:#07361b;font-weight:700;padding:9px 15px;border-radius:99px;text-decoration:none;margin-top:16px}}
.fx{{display:flex;gap:12px;flex-wrap:wrap;margin:12px 0 0}}.fx a,.fx button{{color:#fff;background:#ffffff1f;border:0;border-radius:99px;padding:7px 13px;font:600 13px Inter;text-decoration:none;cursor:pointer}}.fx [hidden]{{display:none}}
.st{{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden;font-size:14px}}.st th{{font-size:11px;text-transform:uppercase;color:#5b6472;text-align:left;padding:6px 8px}}
.st td{{padding:7px 8px;border-top:1px solid #eef0f3}}.st td a{{color:#151a22;text-decoration:none;font-weight:600}}.st tr.ok td{{background:#f1f8ec}}.qb,.hb{{font-size:10px;font-weight:700;text-transform:uppercase;padding:1px 6px;border-radius:99px;background:#2e7d32;color:#fff}}.hb{{background:{c['bg2']}}}
.ggrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px}}.gcard{{background:#fff;border-radius:14px;padding:10px 12px;box-shadow:0 1px 2px #0000000d}}.gcard h3{{margin:4px 4px 6px;font:800 17px 'Inter Tight',Inter,sans-serif}}.gcard .st{{box-shadow:none}}.more{{display:block;margin:8px 4px 2px;font-weight:700;font-size:14px}}
.ml{{list-style:none;margin:0;padding:0;display:grid;gap:8px}}.mt{{background:#fff;border-radius:12px;padding:10px 12px;box-shadow:0 1px 2px #0000000d}}.mh{{font-size:12px;color:#5b6472}}.gtag{{font-weight:700}}
.mr{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:10px;margin-top:4px}}.mr .h{{text-align:right}}.mr a{{color:#151a22;text-decoration:none;font-weight:600}}.sc{{font:800 18px 'Inter Tight',Inter,sans-serif;min-width:54px;text-align:center}}.vs{{color:#5b6472}}
.gl{{display:grid;grid-template-columns:1fr 1fr;gap:16px;font-size:12px;color:#5b6472;margin-top:4px}}.gl span:first-child{{text-align:right}}.chips{{display:flex;flex-wrap:wrap;gap:6px}}.chip{{background:#f1f8ec;border-radius:99px;padding:4px 10px;font-size:14px}}.chip a{{color:#151a22;text-decoration:none;font-weight:600}}
.bc{{font-size:13px;color:#5b6472;margin:12px 0 0}}.bc a{{color:#5b6472}}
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
    """Filtres combinés : rubrique (data-c) et pays (data-k), avec #pays=sn dans l'adresse pour partager."""
    return ("<script>(function(){var f={c:'',k:''};function apply(){document.querySelectorAll('.nl li').forEach(function(li){"
            "li.hidden=(f.c&&li.dataset.c!==f.c)||(f.k&&li.dataset.k.indexOf(' '+f.k+' ')<0)});"
            "document.querySelectorAll('h3.day').forEach(function(h){var u=h.nextElementSibling;h.hidden=u&&![].some.call(u.children,function(li){return!li.hidden})})}"
            "document.querySelectorAll('.tabs').forEach(function(t){t.querySelectorAll('button').forEach(function(b){b.onclick=function(){"
            "t.querySelectorAll('button').forEach(function(x){x.classList.remove('on')});b.classList.add('on');f[t.dataset.f]=b.dataset.v;"
            "if(t.dataset.f==='k'){try{history.replaceState(null,'',b.dataset.v?'#pays='+b.dataset.v:location.pathname)}catch(e){}"
            "var a=document.getElementById('pfiche');if(a){a.hidden=!b.dataset.v;if(b.dataset.v){a.href='pays/'+b.dataset.v+'.html';a.textContent=a.dataset.l+' '+b.dataset.n+' →'}}}apply()}})});"
            "var m=location.hash.match(/pays=([a-z]{2})/);if(m){var b=document.querySelector('.ctab button[data-v='+m[1]+']');if(b)b.click()}})()</script>")


def initials(name):
    parts = [p for p in re.split(r"[\s-]+", name.replace("'", "")) if p]
    return (parts[0][0] + parts[-1][0]).upper() if len(parts) > 1 else name[:2].upper()


def avatar(p, small=False):
    return f'<div class="av"><i>{p["flag"]}</i><b>{e(initials(p["name"]))}</b>{"" if small or not p.get("num") else f"<small>#{e(p[chr(110)+chr(117)+chr(109)])}</small>"}</div>'


def picture(p, root, lang):
    if not p.get("img"):
        return ""
    cap = "Illustration" if lang == "fr" else "Illustration"
    return f'<figure class="pic"><img src="{root}{p["img"]}" alt="{e(p["name"])}" loading="lazy"><figcaption>{cap}</figcaption></figure>'


def update_people_news(people, lang, offline, per_run=4):
    """Actu de chaque star (Google Actualités, quelques joueurs par passage, à tour de rôle)."""
    path = os.path.join(DATA, f"people_{lang}.json")
    try:
        store = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        store = {}
    if not offline:
        todo = sorted(people, key=lambda p: store.get(p["slug"], {}).get("ts", ""))[:per_run]
        for p in todo:
            ent = store.setdefault(p["slug"], {"items": []})
            ent["ts"] = NOW.isoformat()
            url = f"https://news.google.com/rss/search?q={urllib.parse.quote(chr(34) + p['name'] + chr(34))}+when:30d&{GN.get(lang, GN['en'])}"
            try:
                items = parse_feed(fetch(url))
            except Exception as ex:
                print("   joueur", p["name"], ex)
                continue
            seen = {n["u"] for n in ent["items"]}
            ent["items"] += [n for n in items if n["u"] not in seen]
    keep = NOW - dt.timedelta(days=45)
    for ent in store.values():
        ent["items"] = sorted((n for n in ent["items"] if dt.datetime.fromisoformat(n["d"]) >= keep), key=lambda n: n["d"], reverse=True)[:40]
    os.makedirs(DATA, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, separators=(",", ":"))
    return store


PT = {"fr": {"stars": "Les stars de la CAN 2027", "stars_sub": "Les joueurs à suivre, sous réserve de la qualification de leur pays. Clique pour la fiche complète et l'actu du joueur.",
             "legends": "Les légendes de la CAN", "legends_sub": "Les joueurs qui ont écrit l'histoire de la Coupe d'Afrique, pays par pays. Clique pour savoir pourquoi ils sont entrés dans la légende.",
             "news": "Son actu", "why": "Pourquoi c'est une légende", "pal": "Palmarès et records", "allstars": "← Toutes les stars", "alllegends": "← Toutes les légendes",
             "others": "Les autres stars", "same": "Autres légendes"},
      "en": {"stars": "AFCON 2027 stars", "stars_sub": "The players to watch, subject to their country qualifying. Tap for the full profile and the player's latest news.",
             "legends": "AFCON legends", "legends_sub": "The players who wrote Africa Cup of Nations history, country by country. Tap to find out why they became legends.",
             "news": "Latest news", "why": "Why he is a legend", "pal": "Honours and records", "allstars": "← All stars", "alllegends": "← All legends",
             "others": "Other stars", "same": "More legends"}}


def people_pages(lang, offline, urls, base_out):
    path = os.path.join(ROOT, "people.json")
    if not os.path.exists(path):
        return
    P = json.load(open(path, encoding="utf-8"))
    L, t = {**PT.get(lang, PT["en"]), **CFG.get("people_text", {}).get(lang, {})}, T.get(lang, T["en"])
    name = CFG["name"]
    stars, legends = P.get("stars", []), P.get("legends", [])
    pn = update_people_news(stars, lang, offline)
    if stars:
        os.makedirs(os.path.join(base_out, "stars"), exist_ok=True)
    os.makedirs(os.path.join(base_out, "legends"), exist_ok=True)
    root0 = "../" * (0 if lang == CFG["langs"][0] else 1)
    card = lambda p, href, sub, r=root0: (f'<a class="card" href="{href}">' + (f'<img class="mini" src="{r}{p["img"]}" alt="" loading="lazy">' if p.get("img") else avatar(p, True))
                                         + f'<div><i>{e(sub)}</i><b>{e(p["name"])}</b></div></a>')
    # index stars
    if not stars:
        pass
    grid = "".join(card(p, f'stars/{p["slug"]}.html', f'{p["country"][lang]} · {p["role"][lang]}') for p in stars)
    body = f'<section class="hero"><h1>{L["stars"]}</h1><p>{L["stars_sub"]}</p></section><div class="grid">{grid}</div>'
    if stars:
        with open(os.path.join(base_out, "stars.html"), "w", encoding="utf-8") as f:
            f.write(page(lang, "stars.html", f'{L["stars"]} | {name}', L["stars_sub"], body, "stars.html"))
        urls.append(CFG["site"] + lang_prefix(lang) + "stars.html")
    for p in stars:
        news = pn.get(p["slug"], {}).get("items", [])
        others = "".join(card(q, f'{q["slug"]}.html', q["country"][lang], root0 + "../") for q in stars if q is not p)
        keys = "".join(f"<li>{e(k)}</li>" for k in p["keys"][lang])
        body = (f'<section class="hero"><div class="ph">{avatar(p)}<div><h1>{e(p["name"])}</h1><p>{p["flag"]} {e(p["country"][lang])} · {e(p["role"][lang])}</p></div></div>'
                f'<ul class="keys">{keys}</ul></section><article class="art"><p>{e(p["bio"][lang])}</p></article>'
                f'<h2>{L["news"]}</h2>{news_list(news, lang, 25)}<h2>{L["others"]}</h2><div class="grid">{others}</div>'
                f'<p><a href="../stars.html">{L["allstars"]}</a></p>')
        rel = f'stars/{p["slug"]}.html'
        desc = f'{p["name"]} ({p["country"][lang]}) : {p["bio"][lang][:140]}…'
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(page(lang, rel, L.get("star_title", "{n} · CAN 2027 · {c}").format(n=p["name"], c=p["country"][lang]) + f" | {name}", desc, body, "stars.html",
                         ld=[{"@type": "ProfilePage", "mainEntity": {"@type": "Person", "name": p["name"], "description": p["bio"][lang], "jobTitle": p["role"][lang],
                              "nationality": {"@type": "Country", "name": p["country"][lang]}}}]))
        urls.append(CFG["site"] + lang_prefix(lang) + rel)
    # index légendes, par pays
    for p in legends:
        if isinstance(p.get("era"), dict):
            p = p.update(era=p["era"][lang]) or p
    by = {}
    for p in legends:
        by.setdefault(p["country"][lang], []).append(p)
    sec = "".join(f'<h2 class="ctry">{CFG.get("group_icon") or grp[0]["flag"]} {e(c)}</h2><div class="grid">'
                  + "".join(card(p, f'legends/{p["slug"]}.html', p["era"]) for p in grp) + "</div>" for c, grp in by.items())
    body = f'<section class="hero"><h1>{L["legends"]}</h1><p>{L["legends_sub"]}</p></section>{sec}'
    with open(os.path.join(base_out, "legends.html"), "w", encoding="utf-8") as f:
        f.write(page(lang, "legends.html", f'{L["legends"]} | {name}', L["legends_sub"], body, "legends.html"))
    urls.append(CFG["site"] + lang_prefix(lang) + "legends.html")
    for p in legends:
        pal = "".join(f"<li>{e(k)}</li>" for k in p["palmares"][lang])
        same = [q for q in legends if q is not p and q["country"][lang] == p["country"][lang]] + [q for q in legends if q["country"][lang] != p["country"][lang]]
        more = "".join(card(q, f'{q["slug"]}.html', q["country"][lang], root0 + "../") for q in same[:6])
        body = (f'<section class="hero"><div class="ph">{avatar(p)}<div><h1>{e(p["name"])}</h1><p>{p["flag"]} {e(p["country"][lang])} · {e(p["era"])}</p></div></div>{picture(p, root0 + "../", lang)}</section>'
                f'<article class="art"><h2>{L["why"]}</h2><p>{e(p["why"][lang])}</p><h2>{L["pal"]}</h2><ul class="pal">{pal}</ul></article>'
                f'<h2>{L["same"]}</h2><div class="grid">{more}</div><p><a href="../legends.html">{L["alllegends"]}</a></p>')
        rel = f'legends/{p["slug"]}.html'
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(page(lang, rel, L.get("leg_title", "{n} : légende de la CAN · {c}" if lang == "fr" else "{n}: AFCON legend · {c}").format(n=p["name"], c=p["country"][lang]) + f" | {name}",
                         p["why"][lang][:155], body, "legends.html", og=p.get("img"),
                         ld=[{"@type": "ProfilePage", "mainEntity": {"@type": "Person", "name": p["name"], "description": p["why"][lang],
                              "nationality": {"@type": "Country", "name": p["country"][lang]}, "award": p["palmares"][lang]}}]))
        urls.append(CFG["site"] + lang_prefix(lang) + rel)


TT = {"fr": {"idx": "Les sélections de la CAN", "idx_sub": "Le surnom de chaque équipe, son histoire et son palmarès dans la compétition, et toute son actu.",
              "nick": "Pourquoi ce surnom ?", "pal": "Palmarès à la CAN", "titles": "Titres", "finals": "Finales perdues", "none": "Aucun", "hist": "Son histoire dans la compétition",
              "leg": "Ses légendes", "stars": "Ses stars", "news": "Son actu", "all": "← Toutes les sélections"},
      "en": {"idx": "AFCON nations", "idx_sub": "Each team's nickname, its history and record in the competition, and all its news.",
              "nick": "Where does the nickname come from?", "pal": "AFCON record", "titles": "Titles", "finals": "Lost finals", "none": "None", "hist": "Its AFCON story",
              "leg": "Its legends", "stars": "Its stars", "news": "Latest news", "all": "← All nations"}}


def team_quals(key, lang):
    """Sur la fiche pays : son groupe des éliminatoires et ses matchs."""
    Q = QDATA.get(lang) or {}
    try:
        import quals
    except ImportError:
        return ""
    en = next((n for n, v in quals.TEAMS.items() if v[2] == key), None)
    for gname, g in sorted(Q.get("groups", {}).items()):
        if any(r["team"] == en for r in g["table"]):
            L = QT.get(lang, QT["en"])
            pos = next(i + 1 for i, r in enumerate(g["table"]) if r["team"] == en)
            r = g["table"][pos - 1]
            ms = sorted([m for m in g["matches"] if en in (m["home"], m["away"]) and m["date"]], key=lambda m: m["date"])
            nm = lambda x: (quals.TEAMS.get(x, (x, "", ""))[0] if lang == "fr" else x)
            fl = lambda x: quals.TEAMS.get(x, ("", "", ""))[1]
            rows = "".join(f'<tr><td>{dt.datetime.fromisoformat(m["date"]).strftime("%d/%m")}</td><td>{fl(m["home"])} {e(nm(m["home"]))}</td>'
                           f'<td><b>{(str(m["hs"]) + " – " + str(m["as"])) if m["hs"] is not None else "–"}</b></td><td>{fl(m["away"])} {e(nm(m["away"]))}</td></tr>' for m in ms)
            head = {"fr": "Éliminatoires CAN 2027", "en": "AFCON 2027 qualifiers"}.get(lang, "Qualifiers")
            st = (f'{pos}{"er" if pos == 1 else "e"}' if lang == "fr" else f'{pos}{"st" if pos == 1 else "nd" if pos == 2 else "rd" if pos == 3 else "th"}')
            return (f'<h2>{head} · <a href="../eliminatoires/groupe-{gname.lower()}.html">{L["group"]} {gname}</a></h2>'
                    f'<p class="meta">{st} · {r["pts"]} pts · {r["w"]}-{r["d"]}-{r["l"]}{" · ✅ " + L["q"] if r["q"] else ""}</p><table class="st">{rows}</table>')
    return ""


def team_pages(lang, urls, base_out, news):
    path = os.path.join(ROOT, "teams.json")
    if not os.path.exists(path):
        return
    TM = json.load(open(path, encoding="utf-8"))
    P = json.load(open(os.path.join(ROOT, "people.json"), encoding="utf-8")) if os.path.exists(os.path.join(ROOT, "people.json")) else {}
    L, name = TT.get(lang, TT["en"]), CFG["name"]
    cmap = {c["k"]: c for c in CFG.get("countries", [])}
    order = [k for k in CFG.get("country_order", {}).get(lang, list(TM)) if k in TM]
    os.makedirs(os.path.join(base_out, "pays"), exist_ok=True)
    cards = []
    for k in order:
        c, t = cmap[k], TM[k]
        cname = c.get(lang, c["en"])
        nt = len(t["titles"])
        cards.append(f'<a class="card" href="pays/{k}.html"><div class="av"><i></i><b style="font-size:30px">{c["flag"]}</b></div><div><i>{e(t["nick"][lang])}</i><b>{e(cname)}</b>'
                     f'<span style="font-size:13px;color:#5b6472">{"🏆" * nt if nt else ""}</span></div></a>')
        mine = [n for n in news if k in countries_of(n["t"])][:20]
        ctry_fr = c["fr"]
        legs = [p for p in P.get("legends", []) if p["flag"] == c["flag"] and p["country"]["fr"] != "Entraîneurs"]
        stars = [p for p in P.get("stars", []) if p["flag"] == c["flag"]]
        lk = lambda p, d: f'<a class="card" href="../{d}/{p["slug"]}.html">' + (f'<img class="mini" src="{"../" * (0 if lang == CFG["langs"][0] else 1)}../{p["img"]}" alt="">' if p.get("img") else avatar(p, True)) + f'<div><b>{e(p["name"])}</b></div></a>'
        titles = ", ".join(str(y) for y in t["titles"]) or L["none"]
        finals = ", ".join(str(y) for y in t["finals"]) or L["none"]
        body = (f'<section class="hero"><div class="ph"><div class="av"><b style="font-size:44px">{c["flag"]}</b></div><div><h1>{e(cname)}</h1><p>{e(t["nick"][lang])}</p></div></div>'
                f'<ul class="keys"><li>🏆 {L["titles"]} : {nt}</li></ul></section>'
                f'<article class="art"><h2>{L["nick"]}</h2><p>{e(t["nick_why"][lang])}</p>'
                f'<h2>{L["pal"]}</h2><table><tr><th>{L["titles"]}</th><td>{titles}</td></tr><tr><th>{L["finals"]}</th><td>{finals}</td></tr></table>'
                f'<h2>{L["hist"]}</h2><p>{e(t["hist"][lang])}</p></article>'
                + (f'<h2>{L["stars"]}</h2><div class="grid">{"".join(lk(p, "stars") for p in stars)}</div>' if stars else "")
                + (f'<h2>{L["leg"]}</h2><div class="grid">{"".join(lk(p, "legends") for p in legs)}</div>' if legs else "")
                + team_quals(k, lang)
                + f'<h2>{L["news"]}</h2>{news_list(mine, lang)}<p><a href="../pays.html">{L["all"]}</a></p>')
        rel = f"pays/{k}.html"
        title = (f'{cname} à la CAN : surnom ({t["nick"][lang]}), palmarès, histoire | {name}' if lang == "fr"
                 else f'{cname} at AFCON: nickname ({t["nick"][lang]}), record, history | {name}')
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(page(lang, rel, title, f'{t["nick"][lang]} — {t["nick_why"][lang][:120]}', body, "pays.html",
                         ld=[{"@type": "SportsTeam", "name": cname, "alternateName": t["nick"][lang], "sport": "Football", "description": t["hist"][lang],
                              "memberOf": {"@type": "SportsOrganization", "name": "CAF"}}]))
        urls.append(CFG["site"] + lang_prefix(lang) + rel)
    body = f'<section class="hero"><h1>{L["idx"]}</h1><p>{L["idx_sub"]}</p></section><div class="grid">{"".join(cards)}</div>'
    with open(os.path.join(base_out, "pays.html"), "w", encoding="utf-8") as f:
        f.write(page(lang, "pays.html", f'{L["idx"]} | {name}', L["idx_sub"], body, "pays.html"))
    urls.append(CFG["site"] + lang_prefix(lang) + "pays.html")


OGDONE = {}


def og_image(lang, rel, title, desc, pic=None):
    """Image de partage 1200x630 propre à chaque page (Google Discover, WhatsApp, Facebook, X)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None
    fdir = os.path.join(ROOT, "fonts")
    if not os.path.isdir(fdir):
        return None
    name = f"og/{lang}/{rel.replace('/', '-').replace('.html', '')}.jpg"
    path = os.path.join(OUT, name)
    if name not in OGDONE:
        c = CFG["colors"]
        im = Image.new("RGB", (1200, 630), c["bg"])
        d = ImageDraw.Draw(im)
        for i in range(630):          # léger dégradé
            a = i / 630
            d.line([(0, i), (1200, i)], fill=tuple(int(int(c["bg"][k:k + 2], 16) * (1 - a) + int(c["bg2"][k:k + 2], 16) * a) for k in (1, 3, 5)))
        d.rectangle([0, 0, 1200, 12], fill=c["accent"])
        textw = 1060
        if pic and os.path.exists(os.path.join(ROOT, "static", pic)):
            ph = Image.open(os.path.join(ROOT, "static", pic)).convert("RGB")
            r = max(430 / ph.width, 618 / ph.height)
            ph = ph.resize((int(ph.width * r), int(ph.height * r)))
            left = (ph.width - 430) // 2
            ph = ph.crop((left, 0, left + 430, 618))
            im.paste(ph, (770, 12))
            textw = 660
        big = ImageFont.truetype(os.path.join(fdir, "InterDisplay-Black.otf"), 76)
        mid = ImageFont.truetype(os.path.join(fdir, "Inter-SemiBold.otf"), 34)
        logo = ImageFont.truetype(os.path.join(fdir, "InterDisplay-Black.otf"), 44)
        parts = re.split(r"\s+(?:·|:|\|)\s+", re.sub(r"\s*\|\s*" + re.escape(CFG["name"]) + "$", "", title))
        head, sub = parts[0], " · ".join(parts[1:])[:70]
        sub = sub[:1].upper() + sub[1:]
        def wrap(text, font, width, lines):
            out, cur = [], ""
            for w in text.split():
                t_ = (cur + " " + w).strip()
                if d.textlength(t_, font=font) <= width:
                    cur = t_
                else:
                    out.append(cur); cur = w
            out.append(cur)
            return out[:lines]
        y = 150
        for line in wrap(head, big, textw, 3):
            d.text((70, y), line, font=big, fill="white"); y += 90
        if sub:
            for line in wrap(sub, mid, textw, 2):
                d.text((72, y + 16), line, font=mid, fill=c["accent"]); y += 46
        lw = d.textlength(CFG["logo_txt"][0], font=logo)
        d.text((70, 540), CFG["logo_txt"][0], font=logo, fill="white")
        d.text((70 + lw, 540), CFG["logo_txt"][1], font=logo, fill=c["accent"])
        dom = CFG["site"].split("//")[1].strip("/")
        if textw > 700:
            d.text((1130 - d.textlength(dom, font=mid), 548), dom, font=mid, fill="#ffffffb0")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        im.save(path, quality=80, optimize=True)
        OGDONE[name] = True
    return CFG["site"] + name


def share_bar(url, title, lang):
    import urllib.parse as up_
    t = re.sub(r"\s*\|.*$", "", title)
    return (f'<p class="share"><a href="https://wa.me/?text={up_.quote(t + " " + url)}" target="_blank" rel="noopener">💬 {ui(lang)["share"]}</a></p>')


def site_js(sub, lang, up):
    """Recherche instantanée (fiches + actus), heure relative, appli installable."""
    U = ui(lang)
    return ("<script>(function(){var q=document.getElementById('q'),sg=document.getElementById('sug'),ix=null,base='" + sub + "';"
            "function n(s){return(s||'').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'')}"
            "function load(){if(ix)return;ix=[];fetch(base+'search.json').then(function(r){return r.json()}).then(function(d){ix=d;go()}).catch(function(){})}"
            "function esc(s){return String(s).replace(/[&<>\"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]})}"
            "function go(){var v=n(q.value).trim();if(v.length<2||!ix||!ix.p){sg.hidden=true;return}var w=v.split(/\\s+/);"
            "function ok(t){t=n(t);return w.every(function(x){return t.indexOf(x)>=0})}"
            "var p=ix.p.filter(function(x){return ok(x.t)}).slice(0,6),a=ix.n.filter(function(x){return ok(x.t)}).slice(0,8),h='';"
            "if(p.length)h+='<div class=h>" + U["pages"] + "</div>'+p.map(function(x){return '<a href=\"'+base+x.u+'\"><b>'+esc(x.t)+'</b><span>'+esc(x.k)+'</span></a>'}).join('');"
            "if(a.length)h+='<div class=h>" + U["news"] + "</div>'+a.map(function(x){return '<a href=\"'+esc(x.u)+'\" target=_blank rel=noopener><b>'+esc(x.t)+'</b><span>'+esc(x.s)+'</span></a>'}).join('');"
            "sg.innerHTML=h||'<div class=h>" + U["none"] + "</div>';sg.hidden=false}"
            "var u=new URLSearchParams(location.search).get('q');if(u){q.value=u;load()}q.addEventListener('focus',load);q.addEventListener('input',function(){load();go()});"
            "q.addEventListener('keydown',function(ev){if(ev.key==='Enter'){var f=sg.querySelector('a');if(f)f.click()}if(ev.key==='Escape'){sg.hidden=true;q.blur()}});"
            "document.addEventListener('click',function(ev){if(!ev.target.closest('.srch'))sg.hidden=true});"
            "var ago=" + json.dumps(U["ago"], ensure_ascii=False) + ";document.querySelectorAll('[data-upd]').forEach(function(el){var m=Math.round((Date.now()-new Date(el.dataset.upd))/60000);"
            "el.textContent=m<1?ago[0]:m<60?ago[1].replace('{}',m):ago[2].replace('{}',Math.round(m/60))});"
            "if('serviceWorker'in navigator)navigator.serviceWorker.register('" + up + "sw.js').catch(function(){});var dp=null;"
            "window.addEventListener('beforeinstallprompt',function(ev){ev.preventDefault();dp=ev;document.querySelectorAll('[data-install]').forEach(function(b){b.hidden=false})});"
            "document.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('[data-install]');if(b&&dp){dp.prompt();dp=null;b.hidden=true}})})()</script>")


ENT_SKIP = {"can", "afcon", "caf", "coupe", "afrique", "africa", "cup", "nations", "football", "foot", "the", "les", "des", "une", "pour", "avec", "apres",
            "after", "with", "from", "dans", "sur", "elim", "qualifs", "qualification", "qualifications", "qualifiers", "eliminatoires", "groupe", "group",
            "pamoja", "totalenergies", "match", "journee", "officiel", "video", "live", "news", "sport", "sports", "tennis", "atp", "wta", "open", "tour"}


def entities(title):
    """Mots propres d'un titre (majuscule, 4 lettres et plus), hors mots génériques."""
    out = set()
    for w in re.findall(r"\b[A-ZÀ-Ý][\wÀ-ÿ'’-]{3,}", title):
        k = norm(w).strip("'’-")
        if k not in ENT_SKIP and len(k) >= 4:
            out.add(k)
    return out


def headline(news, hours=36, need=3):
    """Le sujet le plus repris par des médias différents ces dernières heures (comme « À la une » sur XibaarFoot)."""
    recent = [n for n in news if dt.datetime.fromisoformat(n["d"]) >= NOW - dt.timedelta(hours=hours)]
    srcs = {}
    for n in recent:
        for k in entities(n["t"]):
            srcs.setdefault(k, set()).add(n["s"])
    if not srcs:
        return None, 0
    best = max(srcs, key=lambda k: len(srcs[k]))
    if len(srcs[best]) < need:
        return None, 0
    hits = [n for n in recent if best in entities(n["t"])]
    pick = sorted(hits, key=lambda n: (len(n["t"]) > 100, -dt.datetime.fromisoformat(n["d"]).timestamp()))[0]
    return pick, len(srcs[best])


def une_card(news, lang):
    n, k = headline(news)
    if not n:
        return ""
    U = ui(lang)
    d = dt.datetime.fromisoformat(n["d"]).astimezone(tz())
    return (f'<a class="une" href="{e(n["u"])}" target="_blank" rel="noopener"><span class="kick"><i></i>{U["une"]}</span>'
            f'<span class="un">{k} {U["media"]}</span><span class="ut">{e(n["t"])}</span><span class="ub">{e(n["s"])} · {d:%H:%M}</span></a>')


def pwa_files():
    m = {"name": CFG["name"], "short_name": CFG["name"], "lang": CFG["langs"][0], "start_url": "/?src=app", "scope": "/", "display": "standalone",
         "background_color": CFG["colors"]["bg"], "theme_color": CFG["colors"]["bg"],
         "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
                   {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
    with open(os.path.join(OUT, "manifest.webmanifest"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False)
    with open(os.path.join(OUT, "sw.js"), "w") as f:
        f.write("self.addEventListener('install',()=>self.skipWaiting());self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));self.addEventListener('fetch',()=>{});\n")


QT = {"fr": {"title": "Éliminatoires de la CAN 2027", "sub": "Classements, résultats, calendrier et buteurs des 12 groupes, mis à jour automatiquement.",
             "qual": "Déjà qualifiés", "hosts": "pays hôte", "groups": "Les 12 groupes", "group": "Groupe", "next": "Prochains matchs", "last": "Derniers résultats",
             "scorers": "Meilleurs buteurs", "allscorers": "Tous les buteurs →", "see": "Fiche du groupe →", "res": "Résultats", "up": "À venir", "goals": "buts",
             "rule": "Les 2 premiers de chaque groupe sont qualifiés. Dans les groupes du Kenya, de la Tanzanie et de l'Ouganda (qualifiés d'office), seule la meilleure équipe hors pays hôte se qualifie. Dernières journées : fin mars 2027.",
             "cols": ["", "Équipe", "J", "G", "N", "P", "Diff", "Pts"], "src": "Source : Wikipédia (classements et résultats tenus à jour par ses contributeurs).",
             "allg": "← Tous les groupes", "btitle": "Buteurs des éliminatoires de la CAN 2027", "nomatch": "Aucun match.", "q": "qualifié"},
      "en": {"title": "AFCON 2027 qualifiers", "sub": "Standings, results, fixtures and scorers for all 12 groups, updated automatically.",
             "qual": "Already qualified", "hosts": "host", "groups": "The 12 groups", "group": "Group", "next": "Upcoming matches", "last": "Latest results",
             "scorers": "Top scorers", "allscorers": "All scorers →", "see": "Group page →", "res": "Results", "up": "Upcoming", "goals": "goals",
             "rule": "The top 2 in each group qualify. In the groups of Kenya, Tanzania and Uganda (qualified as hosts), only the best non-host team goes through. Final matchdays: late March 2027.",
             "cols": ["", "Team", "P", "W", "D", "L", "GD", "Pts"], "src": "Source: Wikipedia (standings and results kept up to date by its contributors).",
             "allg": "← All groups", "btitle": "AFCON 2027 qualifiers top scorers", "nomatch": "No matches.", "q": "qualified"}}


def quals_pages(lang, urls, base_out):
    try:
        import quals
    except ImportError:
        return {}
    Q = quals.update(DATA, OFFLINE)
    G = Q.get("groups", {})
    if not G:
        return {}
    L, name, t = QT.get(lang, QT["en"]), CFG["name"], T.get(lang, T["en"])
    root0 = ""
    def tn(team, depth, link=True):
        fr, flag, key = quals.TEAMS.get(team, (team, "", ""))
        nm = fr if lang == "fr" else team
        return f'<a href="{depth}pays/{key}.html">{flag} {e(nm)}</a>' if (key and link) else f'{flag} {e(nm)}'
    def dlab(iso, withtime=True):
        if not iso:
            return ""
        d = dt.datetime.fromisoformat(iso).astimezone(tz())
        s_ = f'{t["days"][d.weekday()][:3].capitalize()}. {d.day} {t["months"][d.month - 1]}'
        return s_ + (f" · {d:%H:%M}" if withtime and (d.hour or d.minute) else "")
    def table(g, depth, full=True):
        cols = L["cols"] if full else [L["cols"][0], L["cols"][1], L["cols"][2], L["cols"][6], L["cols"][7]]
        rows = ""
        for i, r in enumerate(g["table"]):
            cls = ' class="ok"' if r["q"] else ""
            badge = f' <small class="qb">{L["q"]}</small>' if r["q"] else (f' <small class="hb">{L["hosts"]}</small>' if r["h"] else "")
            vals = [i + 1, tn(r["team"], depth) + badge, r["pld"], r["w"], r["d"], r["l"], f'{r["gd"]:+d}' if r["gd"] else "0", f'<b>{r["pts"]}</b>']
            if not full:
                vals = [vals[0], vals[1], vals[2], vals[6], vals[7]]
            rows += f'<tr{cls}>' + "".join(f"<td>{v}</td>" for v in vals) + "</tr>"
        return f'<table class="st"><tr>{"".join(f"<th>{c}</th>" for c in cols)}</tr>{rows}</table>'
    def mrow(m, depth, goals=False, grp=None):
        sc = f'<b class="sc">{m["hs"]} – {m["as"]}</b>' if m["hs"] is not None else '<span class="sc vs">–</span>'
        gl = ""
        if goals and (m["hg"] or m["ag"]):
            gl = f'<div class="gl"><span>{e(", ".join(m["hg"]))}</span><span>{e(", ".join(m["ag"]))}</span></div>'
        g_ = f'<a class="gtag" href="{depth}eliminatoires/groupe-{grp.lower()}.html">{L["group"]} {grp}</a> · ' if grp else ""
        return (f'<li class="mt"><div class="mh">{g_}{dlab(m["date"])}{(" · " + e(m["venue"])) if m["hs"] is None and m["venue"] else ""}</div>'
                f'<div class="mr"><span class="h">{tn(m["home"], depth)}</span>{sc}<span class="a">{tn(m["away"], depth)}</span></div>{gl}</li>')
    nm_ = lambda x: quals.TEAMS.get(x, (x,))[0] if lang == "fr" else x
    allm = [(gname, m) for gname, g in sorted(G.items()) for m in g["matches"]]
    past = sorted([x for x in allm if x[1]["hs"] is not None and x[1]["date"]], key=lambda x: x[1]["date"], reverse=True)
    fut = sorted([x for x in allm if x[1]["hs"] is None and x[1]["date"]], key=lambda x: x[1]["date"])
    sc = {}
    for gname, g in G.items():
        for s_ in g["scorers"]:
            k = (s_["name"], s_["team"])
            sc[k] = sc.get(k, 0) + s_["goals"]
    top = sorted(sc.items(), key=lambda kv: (-kv[1], kv[0][0]))
    def slist(items, depth, limit=None):
        out, rank, prev = "", 0, None
        for i, ((nm, team), n) in enumerate(items[:limit] if limit else items):
            if n != prev:
                rank, prev = i + 1, n
            out += f'<tr><td>{rank}</td><td><b>{e(nm)}</b> <small>{tn(team, depth, False) if team else ""}</small></td><td><b>{n}</b></td></tr>'
        return f'<table class="st"><tr><th></th><th></th><th>{L["goals"]}</th></tr>{out}</table>'
    qualified = [r["team"] for g in G.values() for r in g["table"] if r["q"] or r["h"]]
    qual_html = " ".join(f'<span class="chip">{tn(x, "")}</span>' for x in sorted(qualified, key=lambda x: quals.TEAMS.get(x, (x,))[0]))
    cards = "".join(f'<div class="gcard"><h3>{L["group"]} {gname}</h3>{table(g, "", False)}<a class="more" href="eliminatoires/groupe-{gname.lower()}.html">{L["see"]}</a></div>'
                    for gname, g in sorted(G.items()))
    body = (f'<section class="hero"><h1>{L["title"]}</h1><p>{L["sub"]}</p></section>'
            f'<article class="art"><p>{L["rule"]}</p><h2>{L["qual"]} ({len(qualified)})</h2><p class="chips">{qual_html}</p></article>'
            + (f'<h2>{L["next"]}</h2><ul class="ml">{"".join(mrow(m, "", False, gname) for gname, m in fut[:12])}</ul>' if fut else "")
            + f'<h2>{L["groups"]}</h2><div class="ggrid">{cards}</div>'
            + f'<h2>{L["last"]}</h2><ul class="ml">{"".join(mrow(m, "", True, gname) for gname, m in past[:12])}</ul>'
            + f'<h2>{L["scorers"]}</h2>{slist(top, "", 10)}<p><a href="buteurs.html">{L["allscorers"]}</a></p>'
            + f'<p class="meta">{L["src"]}</p>')
    with open(os.path.join(base_out, "eliminatoires.html"), "w", encoding="utf-8") as f:
        f.write(page(lang, "eliminatoires.html", f'{L["title"]} : classements, résultats, calendrier | {name}' if lang == "fr" else f'{L["title"]}: standings, results, fixtures | {name}',
                     L["sub"], body, "eliminatoires.html"))
    urls.append(CFG["site"] + lang_prefix(lang) + "eliminatoires.html")
    body = f'<section class="hero"><h1>{L["btitle"]}</h1></section>{slist(top, "")}<p class="meta">{L["src"]}</p>'
    with open(os.path.join(base_out, "buteurs.html"), "w", encoding="utf-8") as f:
        f.write(page(lang, "buteurs.html", f'{L["btitle"]} | {name}', L["btitle"], body, "eliminatoires.html"))
    urls.append(CFG["site"] + lang_prefix(lang) + "buteurs.html")
    os.makedirs(os.path.join(base_out, "eliminatoires"), exist_ok=True)
    for gname, g in sorted(G.items()):
        ms = sorted([m for m in g["matches"] if m["date"]], key=lambda m: m["date"])
        res = [m for m in ms if m["hs"] is not None][::-1]
        up_ = [m for m in ms if m["hs"] is None]
        gsc = sorted(((x["name"], x["team"]), x["goals"]) for x in g["scorers"])
        gsc = sorted(gsc, key=lambda kv: (-kv[1], kv[0][0]))
        teams_ = ", ".join(quals.TEAMS.get(r["team"], (r["team"],))[0] if lang == "fr" else r["team"] for r in g["table"])
        body = (f'<section class="hero"><h1>{L["title"]} · {L["group"]} {gname}</h1><p>{e(teams_)}</p></section>'
                f'<div class="gcard">{table(g, "../")}</div>'
                + (f'<h2>{L["up"]}</h2><ul class="ml">{"".join(mrow(m, "../") for m in up_)}</ul>' if up_ else "")
                + f'<h2>{L["res"]}</h2><ul class="ml">{"".join(mrow(m, "../", True) for m in res) or L["nomatch"]}</ul>'
                + (f'<h2>{L["scorers"]}</h2>{slist(gsc, "../")}' if gsc else "")
                + f'<p><a href="../eliminatoires.html">{L["allg"]}</a></p><p class="meta">{L["src"]} <a href="{quals.WIKI.format(gname)}" rel="nofollow noopener" target="_blank">Wikipedia</a></p>')
        rel = f"eliminatoires/groupe-{gname.lower()}.html"
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            ev = [{"@type": "SportsEvent", "name": f'{nm_(m["home"])} – {nm_(m["away"])}', "startDate": m["date"], "sport": "Football",
                   "eventStatus": "https://schema.org/EventScheduled", "location": {"@type": "Place", "name": m["venue"] or "TBD"},
                   "homeTeam": {"@type": "SportsTeam", "name": nm_(m["home"])}, "awayTeam": {"@type": "SportsTeam", "name": nm_(m["away"])}} for m in up_]
            f.write(page(lang, rel, f'{L["title"]} · {L["group"]} {gname} : {teams_} | {name}', f'{L["group"]} {gname} : {teams_}. {L["sub"]}', body, "eliminatoires.html", ld=ev))
        urls.append(CFG["site"] + lang_prefix(lang) + rel)
    return Q


OFFLINE = False
QDATA = {}
MAIN_NEWS = []
MONO = set()        # pages en une seule langue (pas d'équivalents hreflang dans le sitemap)
EXT = None          # module propre au site (CFG["ext"]), ex. tour.py pour le tennis


def _load_ext():
    global EXT
    if CFG.get("ext"):
        sys.path.insert(0, ROOT)
        EXT = __import__(CFG["ext"])


def _pronos_home(lang):
    if not os.path.exists(os.path.join(ROOT, "pronos.py")):
        return ""
    try:
        import pronos
        return pronos.home(sys.modules[__name__], lang)
    except Exception as ex:
        print("   pronos (accueil) :", ex)
        return ""


def _chances(fn, *a):
    """« Qui va gagner ? », surprises et Buzz-o-mètre (chances.py) : une erreur ne doit jamais casser le site"""
    if not os.path.exists(os.path.join(ROOT, "chances.py")):
        return ""
    try:
        import chances
        return getattr(chances, fn)(sys.modules[__name__], *a) or ""
    except Exception as ex:
        print("   chances", fn, ":", repr(ex)[:300])
        return ""


def build(offline=False):
    if "it" in CFG["langs"]:
        import italian
        italian.install(sys.modules[__name__])
    global OFFLINE
    OFFLINE = offline
    _load_ext()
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
        if lang == CFG.get("social", {}).get("lang", CFG["langs"][0]):
            MAIN_NEWS[:] = news
        L = T.get(lang, T["en"])
        H = CFG["home"][lang]
        base_out = os.path.join(OUT, lang_prefix(lang))
        os.makedirs(base_out, exist_ok=True)
        cats = [c["n"] for c in CFG.get("cats", {}).get(lang, [])]
        present = [c for c in cats if any(n.get("c") == c for n in news)]
        tabs = (f'<div class="tabs" data-f="c"><button class="on" data-v="">{L["all"]}</button>'
                + "".join(f'<button data-v="{e(c)}">{e(c)}</button>' for c in present) + "</div>") if present else ""
        cnt = {}
        for n in news:
            for k in countries_of(n["t"]):
                cnt[k] = cnt.get(k, 0) + 1
        cmap = {c["k"]: c for c in CFG.get("countries", [])}
        order = [k for k in CFG.get("country_order", {}).get(lang, cmap) if cnt.get(k)]
        if order:
            lab = {"fr": "Tous les pays", "en": "All countries", "es": "Todos"}.get(lang, "All")
            tabs += (f'<div class="tabs ctab" data-f="k"><button class="on" data-v="">🌍 {lab}</button>'
                     + "".join(f'<button data-v="{k}" data-n="{cmap[k]["flag"]} {e(cmap[k].get(lang, cmap[k]["en"]))}">{cmap[k]["flag"]} {e(cmap[k].get(lang, cmap[k]["en"]))} <small>{cnt[k]}</small></button>' for k in order) + "</div>")
            see = {"fr": "Voir la fiche", "en": "See the team page", "es": "Ver la ficha"}.get(lang, "See")
            tabs += f'<a class="pfiche" id="pfiche" href="#" hidden data-l="{see}"></a>'
        facts = "".join(f'<div><b>{e(k)}</b><span>{v}</span></div>' for k, v in H.get("facts", []))
        body = (f'<section class="hero"><h1>{e(H["h1"])}</h1><p>{e(H["sub"])}</p>{countdown(lang)}</section>'
                + (f'<div class="facts">{facts}</div>' if facts else "")
                + H.get("extra_html", "")
                + (EXT.home(sys.modules[__name__], lang) if EXT else "")
                + (EXT.buzz(sys.modules[__name__], news, lang) if hasattr(EXT, "buzz") else "")
                + _chances("home", lang)
                + _pronos_home(lang)
                + une_card(news, lang)
                + f'<h2>{L["latest"]}</h2><p class="meta">{len(news)} {L["articles"]} · {L["updated"]} <span data-upd="{NOW.isoformat()}">{NOW.astimezone(tz()):%H:%M}</span></p>{tabs}'
                + news_list(news, lang, 250) + f'<p class="meta" style="margin-top:14px">{L["src"]}</p>' + tabs_js())
        with open(os.path.join(base_out, "index.html"), "w", encoding="utf-8") as f:
            f.write(page(lang, "index.html", H["title"], H["desc"], body, "index.html",
                         ld=[{"@type": "CollectionPage", "name": H["h1"], "url": CFG["site"] + lang_prefix(lang), "inLanguage": lang, "dateModified": NOW.isoformat(),
                              "mainEntity": {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": n["u"], "name": n["t"]} for i, n in enumerate(news[:15])]}}]))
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
        QDATA[lang] = quals_pages(lang, urls, base_out)
        people_pages(lang, offline, urls, base_out)
        team_pages(lang, urls, base_out, news)
        if EXT:
            EXT.pages(sys.modules[__name__], lang, urls, base_out, news)
        _chances("pages", lang, urls, base_out, news)
        try:
            import ao
            ao.build(sys.modules[__name__], lang, urls, base_out, news)
        except Exception as ex:
            print("   Open d'Australie :", ex)
        if os.path.exists(os.path.join(ROOT, "pronos.py")):
            try:
                import pronos
                pronos.build(sys.modules[__name__], lang, urls, base_out, news)
            except Exception as ex:
                print("   pronos :", ex)
        with open(os.path.join(base_out, "search.json"), "w", encoding="utf-8") as f:
            json.dump({"p": sorted(SEARCH.get(lang, []), key=lambda x: x["r"]), "n": [{"t": n["t"], "u": n["u"], "s": n["s"]} for n in news[:400]]}, f, ensure_ascii=False, separators=(",", ":"))
    def alt_urls(u):
        if u in MONO:
            return ""
        rel = u[len(CFG["site"]):]
        for l in CFG["langs"][1:]:
            if rel.startswith(l + "/"):
                rel = rel[len(l) + 1:]
        return "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{CFG["site"]}{lang_prefix(l)}{rel}"/>' for l in CFG["langs"])
    with open(os.path.join(OUT, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
                + "".join(f"<url><loc>{u}</loc><lastmod>{NOW.date().isoformat()}</lastmod>{alt_urls(u)}</url>\n" for u in urls) + "</urlset>\n")
    with open(os.path.join(OUT, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {CFG['site']}sitemap.xml\n")
    if CFG.get("cname"):
        with open(os.path.join(OUT, "CNAME"), "w") as f:
            f.write(CFG["cname"] + "\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    pwa_files()
    try:
        import seo
        seo.finish(OUT, CFG["site"], CFG["name"], DATA, NOW, CFG["langs"][0])
    except Exception as ex:
        print("   seo :", ex)
    if CFG.get("social") and not offline:
        _chances("auto", MAIN_NEWS)            # publications automatiques programmées (jamais au premier passage)
    _chances("copy_cards")                     # visuels gardés dans data/ -> _site/social_special
    if CFG.get("social") and not offline:
        try:
            sys.path.insert(0, ROOT)
            import social
            social.prepare(sys.modules[__name__], MAIN_NEWS)
        except Exception as ex:
            print("   social :", ex)
    print(f"OK : {len(urls)} pages")


if __name__ == "__main__":
    build("--offline" in sys.argv)
