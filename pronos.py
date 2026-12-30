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
CSS = """<style>
.pm{background:#fff;border-radius:18px;margin:14px 0;box-shadow:0 2px 10px #0f2a1c14;overflow:hidden;border:1px solid #e7ebe8}
.pmh{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:12px 16px 0;font:600 12px Inter;color:#5b6472}
.tb{font:800 11px Inter;letter-spacing:.06em;color:#fff;border-radius:6px;padding:3px 7px}.tb.atp{background:#1d4ed8}.tb.wta{background:#9d2a8c}
.pmh .ev{font-weight:700;color:#151a22}.pmh .tm{margin-left:auto;background:#f1f4f2;color:#151a22;border-radius:99px;padding:3px 10px;font-weight:700;white-space:nowrap}
.duel{display:grid;grid-template-columns:1fr auto 1fr;align-items:stretch;gap:8px;padding:12px 16px 4px}
.pl{border-radius:14px;padding:12px 10px;text-align:center;font:800 17px/1.2 'Inter Tight',Inter,sans-serif;color:#7a828e;background:#f5f6f8;border:2px solid transparent;display:flex;flex-direction:column;justify-content:center;gap:6px}
.pl.win{color:#123d2a;background:#eef9d0;border-color:#9fcf2a}
.pl small{font:800 10px Inter;letter-spacing:.08em;text-transform:uppercase;color:#1f6b3f}
.vs{align-self:center;font:800 12px Inter;color:#9aa1ab;text-transform:uppercase}
.pm .an{margin:0;padding:8px 16px 4px;font-size:15px;line-height:1.55;color:#2b313b}
.verdict{margin:10px 12px 12px;background:linear-gradient(135deg,#123d2a,#1f6b3f);color:#fff;border-radius:14px;padding:12px 14px}
.verdict .lb{font:800 11px Inter;letter-spacing:.1em;text-transform:uppercase;color:#d7f64a}
.verdict .nm{font:800 22px/1.15 'Inter Tight',Inter,sans-serif;margin:3px 0 8px}
.gauge{display:flex;align-items:center;gap:10px;font:700 13px Inter}.gauge span{flex:1;height:8px;background:#ffffff33;border-radius:99px;overflow:hidden}
.gauge i{display:block;height:100%;background:#d7f64a;border-radius:99px}
.odds{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.odds span{background:#ffffff1a;border-radius:10px;padding:5px 10px;font:600 13px Inter}.odds span.pk{background:#d7f64a;color:#123d2a;font-weight:800}
.odds small{flex-basis:100%;font:500 11px Inter;color:#ffffffb3}.anj{font-size:12px;color:#5b6472;margin:6px 0 0}
.res{display:inline-block;margin-top:10px;font:700 13px Inter;border-radius:99px;padding:5px 12px}
.ok{background:#e6f4ea;color:#1e6b34}.ko{background:#fde8e8;color:#a3201b}.vd{background:#eef0f3;color:#5b6472}
.aff{display:block;padding:0 16px 14px;font-size:13px}.aff a{font-weight:700}.aff small{display:block;color:#5b6472;margin-top:2px}
.recap{background:#fff;border-radius:18px;margin:14px 0;padding:14px 16px;box-shadow:0 2px 10px #0f2a1c14;border:1px solid #e7ebe8}
.recap h2{margin:0 0 8px;font:800 18px 'Inter Tight',Inter,sans-serif}
.recap a{display:flex;align-items:center;gap:8px;padding:9px 0;border-top:1px solid #eef0f3;text-decoration:none;color:#151a22;font-size:14px}
.recap a:first-of-type{border-top:0}.recap .m{flex:1;min-width:0}.recap .m small{display:block;color:#5b6472;font-size:12px}
.recap .p{background:#123d2a;color:#d7f64a;border-radius:99px;padding:4px 10px;font:800 13px Inter;white-space:nowrap}
.recap .c{font:700 12px Inter;color:#5b6472;width:34px;text-align:right}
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


def fr(x):
    return f"{x:.2f}".replace(".", ",")


def odds_html(E, m):
    o = m.get("odds") or {}
    if not (o.get("a") and o.get("b")):
        return ""
    e, pick = E.e, m.get("pick", "")
    import datetime as dt
    try:
        t = dt.datetime.fromisoformat(o["at"]).astimezone(__import__("zoneinfo").ZoneInfo("Europe/Paris"))
        when = f" · relevé le {t.day}/{t.month:02d} à {t.hour} h {t.minute:02d}"
    except Exception:
        when = ""
    side = lambda k: f'<span class="{"pk" if m[k] == pick else ""}">{e(short(m[k]))} {fr(o[k])}</span>'
    return f'<div class="odds">{side("a")}{side("b")}<small>Cote moyenne de {int(o.get("n", 0))} sites français agréés ANJ{when}</small></div>'


def short(n):
    return n.split()[-1]


def match_html(E, m, aff, i=0):
    e = E.e
    tour = (m.get("tour") or "").upper()
    head = (f'<span class="tb {tour.lower()}">{e(tour)}</span>' if tour else "") + \
           f'<span class="ev">{e(m.get("event", ""))}</span>' + (f'<span>{e(m["round"])}</span>' if m.get("round") else "") + \
           (f'<span class="tm">🕒 {e(m["time"])}</span>' if m.get("time") else "")
    pick = m.get("pick", "")

    def pl(n):
        w = n == pick
        return f'<div class="pl{" win" if w else ""}">{"<small>✓ Notre choix</small>" if w else ""}{e(n)}</div>'
    res = ""
    if m.get("res") in ("a", "b"):
        win = m["a"] if m["res"] == "a" else m["b"]
        good = win == pick
        res = f'<span class="res {"ok" if good else "ko"}">{"✅ Prono gagnant" if good else "❌ Raté"} · {e(win)} {e(m.get("final", ""))}</span>'
    elif m.get("res") == "void":
        res = '<span class="res vd">Match non joué</span>'
    conf = int(m["conf"]) if m.get("conf") else 0
    gauge = f'<div class="gauge"><span><i style="width:{conf}%"></i></span>Confiance {conf} %</div>' if conf else ""
    link = ""
    if aff.get("url"):
        link = (f'<span class="aff"><a href="{e(aff["url"])}" target="_blank" rel="sponsored nofollow noopener">{e(aff.get("label") or "Voir la cote chez notre partenaire")} →</a>'
                f'<small>{e(aff.get("note", ""))}</small></span>')
    return (f'<div class="pm" id="m{i + 1}"><div class="pmh">{head}</div>'
            f'<div class="duel">{pl(m["a"])}<div class="vs">vs</div>{pl(m["b"])}</div>'
            f'<p class="an">{md(E, m.get("text", ""))}</p>'
            f'<div class="verdict"><div class="lb">🎾 Notre prono</div><div class="nm">{e(pick)}</div>{gauge}{odds_html(E, m)}{res}</div>{link}</div>')


def pk_odds(m):
    o = m.get("odds") or {}
    k = "a" if m.get("pick") == m.get("a") else "b"
    return f" · {fr(o[k])}" if o.get(k) else ""


ANJ = "Les cotes sont données à titre indicatif et évoluent jusqu'au match. Interdit aux moins de 18 ans. Jouer comporte des risques : endettement, isolement, dépendance. Pour être aidé, appelez le 09-74-75-13-13 (appel non surtaxé)."


def recap(E, d):
    e = E.e
    rows = "".join(
        f'<a href="#m{i + 1}"><span class="m">{e(short(m["a"]))} – {e(short(m["b"]))}<small>{e(m.get("tour", ""))} · {e(m.get("event", ""))} · {e(m.get("time", ""))}</small></span>'
        f'<span class="p">{e(short(m.get("pick", "")))}{pk_odds(m)}</span><span class="c">{int(m["conf"]) if m.get("conf") else ""}%</span></a>'
        for i, m in enumerate(d.get("matches", [])))
    anj = f'<p class="anj">{E.e(ANJ)}</p>' if any((m.get("odds") or {}).get("a") for m in d.get("matches", [])) else ""
    return f'<div class="recap"><h2>⚡ Nos pronos en un coup d\'œil</h2>{rows}{anj}</div>'


def day_body(E, d, aff, up=""):
    e = E.e
    ed = "".join(f"<p>{md(E, p)}</p>" for p in d.get("edito", []))
    n = len(d.get("matches", []))
    ms = "".join(match_html(E, m, aff, i) for i, m in enumerate(d.get("matches", [])))
    deb = f'<h2>À vous de juger</h2><p>{md(E, d["debate"])}</p>' if d.get("debate") else ""
    src = ("<h2>Sources</h2><ul>" + "".join(f"<li>{e(s)}</li>" for s in d["sources"]) + "</ul>") if d.get("sources") else ""
    return (recap(E, d) + f'<article class="art"><p><b>{e(d.get("chapo", ""))}</b></p>{ed}<h2>Nos {n} affiches</h2></article>{ms}'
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
                + recap(E, d) + "".join(match_html(E, m, aff, i) for i, m in enumerate(d["matches"])))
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
