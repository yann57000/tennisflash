"""Pronos du jour (français seulement) : chaque soir, 5 affiches du lendemain, un édito et notre pronostic.

Les textes sont écrits dans data/pronos.json (liste "days", la plus récente en tête) :
  {"slug", "day": "AAAA-MM-JJ" (jour des matchs), "date": ISO de publication, "title", "seo_title", "chapo",
   "edito": [paragraphes], "matches": [{"tour", "event", "round", "time", "a", "b", "pick", "conf", "text",
   "res": null | "a" | "b" | "void", "final": "6-4 6-3"}], "debate", "sources": [...]}
"affiliate" : lien vers un bookmaker partenaire, affiché sous chaque prono seulement s'il est rempli.
Pages produites : pronostics.html (dernier jour + bilan + archives) et pronostics/<slug>.html.
"""
import json
import os
import re

LANG = "fr"
HUB = "pronostics.html"
DIR = "pronostics"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
CSS = """<style>.pm{background:#fff;border-radius:16px;padding:14px 16px;margin:12px 0;box-shadow:0 1px 2px #0000000d}
.pmh{font:700 12px Inter;text-transform:uppercase;letter-spacing:.05em;color:#5b6472}.pmv{font:800 20px/1.25 'Inter Tight',Inter,sans-serif;margin:6px 0}
.pmv i{font-style:normal;color:#5b6472;font-weight:600;font-size:15px;margin:0 6px}.pm p{margin:6px 0}
.pmp{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:8px}.pmp b{background:#123d2a;color:#d7f64a;border-radius:99px;padding:5px 12px;font-size:14px}
.pmp span{font-size:13px;color:#5b6472}.ok{background:#e6f4ea;color:#1e6b34}.ko{background:#fde8e8;color:#a3201b}.vd{background:#eef0f3;color:#5b6472}
.res{font:700 12px Inter;border-radius:99px;padding:4px 10px}.aff{display:block;margin-top:10px;font-size:13px}.aff a{font-weight:700}.aff small{display:block;color:#5b6472;margin-top:2px}
.bil{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}.bil div{background:#fff;border-radius:12px;padding:10px 14px;box-shadow:0 1px 2px #0000000d}
.bil b{display:block;font:800 22px 'Inter Tight',Inter,sans-serif;color:#1f6b3f}.bil span{font-size:12px;color:#5b6472}
.pnote{font-size:13px;color:#5b6472;margin-top:16px}</style>"""
NOTE = ("Nos pronostics sont des avis de la rédaction, pour le plaisir du débat : ce ne sont pas des conseils de paris. "
        "Les horaires sont donnés en heure de Paris et peuvent changer.")


def load(E):
    try:
        return json.load(open(os.path.join(E.DATA, "pronos.json"), encoding="utf-8"))
    except Exception:
        return {"days": []}


def day_label(iso):
    import datetime as dt
    d = dt.date.fromisoformat(iso)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def md(E, s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", E.e(s))


def bilan(days):
    ok = tot = 0
    for d in days:
        for m in d.get("matches", []):
            if m.get("res") in ("a", "b"):
                tot += 1
                ok += (m["a"] if m["res"] == "a" else m["b"]) == m.get("pick")
    return ok, tot


def match_html(E, m, aff):
    e = E.e
    head = " · ".join(x for x in (m.get("tour"), m.get("event"), m.get("round"), m.get("time")) if x)
    res = ""
    if m.get("res") in ("a", "b"):
        win = m["a"] if m["res"] == "a" else m["b"]
        good = win == m.get("pick")
        res = f'<span class="res {"ok" if good else "ko"}">{"✅ Prono gagnant" if good else "❌ Raté"} · {e(win)} {e(m.get("final", ""))}</span>'
    elif m.get("res") == "void":
        res = '<span class="res vd">Match non joué</span>'
    link = ""
    if aff.get("url"):
        link = (f'<span class="aff"><a href="{e(aff["url"])}" target="_blank" rel="sponsored nofollow noopener">{e(aff.get("label") or "Voir la cote chez notre partenaire")} →</a>'
                f'<small>{e(aff.get("note", ""))}</small></span>')
    return (f'<div class="pm"><div class="pmh">{e(head)}</div><div class="pmv">{e(m["a"])}<i>vs</i>{e(m["b"])}</div>'
            f'<p>{md(E, m.get("text", ""))}</p><div class="pmp"><b>Notre prono : {e(m.get("pick", ""))}</b>'
            f'{f"<span>Confiance {int(m["conf"])} %</span>" if m.get("conf") else ""}{res}</div>{link}</div>')


def day_body(E, d, aff, up=""):
    e = E.e
    ed = "".join(f"<p>{md(E, p)}</p>" for p in d.get("edito", []))
    ms = "".join(match_html(E, m, aff) for m in d.get("matches", []))
    deb = f'<h2>À vous de juger</h2><p>{md(E, d["debate"])}</p>' if d.get("debate") else ""
    src = ("<h2>Sources</h2><ul>" + "".join(f"<li>{e(s)}</li>" for s in d["sources"]) + "</ul>") if d.get("sources") else ""
    return (f'<article class="art"><p><b>{e(d.get("chapo", ""))}</b></p>{ed}<h2>Nos 5 affiches</h2></article>{ms}'
            f'<article class="art">{deb}{src}<p class="pnote">{NOTE} <a href="{up}{HUB}">Tous nos pronos et notre bilan →</a></p></article>')


def mono(html, rel, langs, prefix):
    """Page en français seulement : pas d'équivalents hreflang, le sélecteur de langue renvoie vers l'accueil de chaque langue."""
    html = re.sub(r'<link rel="alternate" hreflang="[^"]+" href="[^"]+">', "", html)
    for l in langs[1:]:
        html = html.replace(f'{prefix(l)}{rel}" hreflang="{l}"', f'{prefix(l)}" hreflang="{l}"')
    return html


def build(E, lang, urls, base_out, news):
    if lang != LANG:
        return
    E.SECTIONS[DIR] = HUB
    P = load(E)
    days = [d for d in P.get("days", []) if d.get("slug") and d.get("matches")]
    aff = P.get("affiliate", {}) or {}
    e = E.e
    os.makedirs(os.path.join(base_out, DIR), exist_ok=True)
    mono_urls = getattr(E, "MONO", set())
    for d in days:
        rel = f"{DIR}/{d['slug']}.html"
        title = d.get("seo_title") or d["title"]
        body = (f'<section class="hero"><p style="margin:0;font:800 12px Inter;letter-spacing:.1em;text-transform:uppercase;color:#d7f64a">Pronos du {e(day_label(d["day"]))}</p>'
                f'<h1>{e(d["title"])}</h1><p>Par la rédaction TennisFlash · publié la veille</p></section>{CSS}' + day_body(E, d, aff, "../"))
        ld = [{"@type": "NewsArticle", "headline": d["title"], "description": d.get("chapo", ""), "datePublished": d.get("date"), "inLanguage": "fr",
               "author": {"@type": "Organization", "name": "TennisFlash"}, "mainEntityOfPage": E.CFG["site"] + rel}]
        html = E.page(lang, rel, f"{title} | TennisFlash", d.get("chapo", "")[:158], body, HUB, ld=ld)
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(mono(html, rel, E.CFG["langs"], E.lang_prefix))
        urls.append(E.CFG["site"] + rel)
        mono_urls.add(E.CFG["site"] + rel)
    ok, tot = bilan(days)
    bil = (f'<div class="bil"><div><b>{ok}/{tot}</b><span>pronos gagnants</span></div><div><b>{round(100 * ok / tot)} %</b><span>de réussite</span></div>'
           f'<div><b>{len(days)}</b><span>{"soirée" if len(days) == 1 else "soirées"} de pronos</span></div></div>') if tot else ""
    if days:
        d = days[0]
        last = (f'<h2>Les pronos du {e(day_label(d["day"]))}</h2><p><a href="{DIR}/{d["slug"]}.html"><b>{e(d["title"])}</b></a></p>'
                + "".join(match_html(E, m, aff) for m in d["matches"]))
        arch = "".join(f'<li><a href="{DIR}/{x["slug"]}.html">{e(day_label(x["day"]).capitalize())} : {e(x["title"])}</a></li>' for x in days[1:60])
        arch = f"<h2>Les pronos précédents</h2><ul>{arch}</ul>" if arch else ""
    else:
        last, arch = "<p>Les premiers pronos arrivent avec la reprise du circuit, début janvier : rendez-vous chaque soir à partir de 20 h.</p>", ""
    body = (f'<section class="hero"><h1>Pronostics tennis : nos 5 affiches du lendemain</h1>'
            f'<p>Chaque soir, la rédaction choisit les 5 matchs ATP et WTA à ne pas manquer le lendemain, avec un édito et son pronostic.</p>{bil}</section>{CSS}'
            + last + arch + f'<p class="pnote">{NOTE}</p>')
    html = E.page(lang, HUB, "Pronostics tennis du jour : nos 5 affiches ATP et WTA | TennisFlash",
                  "Chaque soir, nos pronostics tennis pour les 5 plus belles affiches ATP et WTA du lendemain : édito, favori et indice de confiance, et notre bilan.", body, HUB)
    with open(os.path.join(base_out, HUB), "w", encoding="utf-8") as f:
        f.write(mono(html, HUB, E.CFG["langs"], E.lang_prefix))
    urls.append(E.CFG["site"] + HUB)
    mono_urls.add(E.CFG["site"] + HUB)
    E.MONO = mono_urls


def home(E, lang):
    """Encart sur l'accueil français quand des pronos pour aujourd'hui ou demain existent."""
    import datetime as dt
    if lang != LANG:
        return ""
    days = [d for d in load(E).get("days", []) if d.get("slug") and d.get("matches")]
    today = E.NOW.date()
    d = next((x for x in days if dt.date.fromisoformat(x["day"]) >= today), None)
    if not d:
        return ""
    games = " · ".join(f'{m["a"].split()[-1]}–{m["b"].split()[-1]}' for m in d["matches"][:5])
    return (f'<a class="une" href="pronostics/{E.e(d["slug"])}.html"><span class="kick"><i></i>Pronos du {E.e(day_label(d["day"]))}</span>'
            f'<span class="ut">{E.e(d["title"])}</span><span class="ub">{E.e(games)}</span></a>')
