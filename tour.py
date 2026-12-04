"""Circuit ATP et WTA : classements (top 20) et calendrier de la saison, avec les vainqueurs.

Source : les pages Wikipédia en anglais (saison ATP/WTA et classements), tenues à jour par des bénévoles.
Le robot les relit au plus toutes les 3 heures et garde le résultat dans data/tour.json.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.request

URL = "https://en.wikipedia.org/api/rest_v1/page/html/{}"
WIKI = "https://en.wikipedia.org/wiki/{}"
UA = "TennisFlashBot/1.0 (https://tennisflash.live; xibaarfoot@gmail.com)"
MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}

# code CIO -> code ISO à 2 lettres (pour les drapeaux)
IOC = {
    "ARG": "AR", "AUS": "AU", "AUT": "AT", "BEL": "BE", "BIH": "BA", "BLR": "BY", "BOL": "BO", "BRA": "BR", "BUL": "BG",
    "CAN": "CA", "CHI": "CL", "CHN": "CN", "COL": "CO", "CRO": "HR", "CYP": "CY", "CZE": "CZ", "DEN": "DK", "ECU": "EC",
    "EGY": "EG", "ESP": "ES", "EST": "EE", "FIN": "FI", "FRA": "FR", "GBR": "GB", "GEO": "GE", "GER": "DE", "GRE": "GR",
    "HKG": "HK", "HUN": "HU", "IND": "IN", "INA": "ID", "IRL": "IE", "ISR": "IL", "ITA": "IT", "JPN": "JP", "KAZ": "KZ",
    "KOR": "KR", "LAT": "LV", "LTU": "LT", "LUX": "LU", "MAR": "MA", "MDA": "MD", "MEX": "MX", "MON": "MC", "NED": "NL",
    "NOR": "NO", "NZL": "NZ", "PAR": "PY", "PER": "PE", "PHI": "PH", "POL": "PL", "POR": "PT", "QAT": "QA", "ROU": "RO",
    "RSA": "ZA", "RUS": "RU", "SRB": "RS", "SLO": "SI", "SUI": "CH", "SVK": "SK", "SWE": "SE", "THA": "TH", "TPE": "TW",
    "TUN": "TN", "TUR": "TR", "UKR": "UA", "URU": "UY", "USA": "US", "UZB": "UZ", "VEN": "VE", "KSA": "SA", "UAE": "AE",
    "PHL": "PH", "IDN": "ID", "DEU": "DE", "NLD": "NL", "CHE": "CH", "PRT": "PT", "HRV": "HR", "SVN": "SI", "GRC": "GR", "DNK": "DK",
    "SGP": "SG", "MAS": "MY", "VIE": "VN", "SEN": "SN", "CIV": "CI", "ARM": "AM", "AZE": "AZ", "MKD": "MK", "MNE": "ME",
}


CATS = {"ATP Masters 1000": "ATP 1000", "Year-end championships": "WTA Finals"}


def flag(code):
    iso = IOC.get(code or "")
    return "".join(chr(0x1F1E6 + ord(ch) - 65) for ch in iso) if iso else ""


def _txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _clean(h):
    h = re.sub(r"<style.*?</style>", "", h, flags=re.S)
    return re.sub(r"<sup[^>]*class=\"[^\"]*reference[^\"]*\".*?</sup>", "", h, flags=re.S)


def _player(cell):
    """premier joueur d'une cellule : (nom, code pays, reste du texte)."""
    m = re.search(r'"flagicon".*?"params":\{"1":\{"wt":"([A-Z]{3})"', cell, re.S)
    code = m.group(1) if m else ""
    links = re.findall(r'<a rel="mw:WikiLink"[^>]*>(.*?)</a>', cell, re.S)
    name = _txt(links[0]) if links else ""
    if not code:
        m = re.search(r"\(\s*([A-Z]{3})\s*\)", _txt(cell))
        code = m.group(1) if m else ""
    parts = re.split(r"<br[^>]*>", cell, maxsplit=1)
    rest = _txt(parts[1]) if len(parts) > 1 else ""
    rest = re.sub(r"\s+,", ",", rest).replace("( ", "(").replace(" )", ")")
    return name, code, rest


def parse_rankings(raw):
    h = _clean(raw)
    i = h.find('id="Current_rankings"')
    if i < 0:
        return {}
    for t in re.findall(r"<table.*?</table>", h[i:], re.S)[:4]:
        rows = re.findall(r"<tr.*?</tr>", t, re.S)
        head = _txt(rows[0]) if rows else ""
        if "rankings (singles)" not in head:
            continue
        m = re.search(r"as of (\d{1,2} \w+ \d{4})", head)
        out, last = [], 0
        for r in rows[1:]:
            cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)
            if len(cells) < 3:
                continue
            rk = _txt(cells[0])
            rk = last if rk == "=" else (int(rk) if rk.isdigit() else 0)
            if not rk:
                continue
            last = rk
            name, code, _ = _player(cells[1])
            pts = re.sub(r"\D", "", _txt(cells[2]))
            move = _txt(cells[3]) if len(cells) > 3 else ""
            if name and pts:
                out.append({"r": rk, "n": name, "c": code, "p": int(pts), "m": move})
        return {"date": m.group(1) if m else "", "list": out[:20]}
    return {}


def parse_season(raw, year):
    h = _clean(raw)
    s = h.find('id="January"')
    h = h[s:] if s >= 0 else h
    out = []
    nt = 0
    for t in re.findall(r"<table.*?</table>", h, re.S):
        rows = re.findall(r"<tr.*?</tr>", t, re.S)
        if not rows or not _txt(rows[0]).startswith("Week"):
            continue
        nt += 1
        yr = lambda mo: year - 1 if nt == 1 and mo == 12 else year     # semaine de fin décembre avant la saison
        week = week2 = None
        for r in rows[1:]:
            cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
            for k, c in enumerate(cells):
                tx = _txt(c)
                m = (re.match(r"^(\d{1,2}) ([A-Z][a-z]{2})(?: (\d{1,2}) ([A-Z][a-z]{2}))?$", tx)
                     or re.match(r"^([A-Z][a-z]{2}) (\d{1,2})(?: ([A-Z][a-z]{2}) (\d{1,2}))?$", tx))
                if m:
                    g = m.groups()
                    if not g[0].isdigit():
                        g = (g[1], g[0], g[3], g[2])
                    if g[1] in MONTHS:
                        week = dt.date(yr(MONTHS[g[1]]), MONTHS[g[1]], int(g[0]))
                        week2 = dt.date(yr(MONTHS[g[3]]), MONTHS[g[3]], int(g[2])) if g[2] and g[3] in MONTHS else None
                    continue
                lines = [x for x in (_txt(y) for y in re.split(r"<br[^>]*>", re.sub(r"</?p[^>]*>|\n", "<br>", c))) if x]
                if len(lines) < 4 or not re.search(r"\b(Hard|Clay|Grass|Carpet)\b", lines[3]) or not week:
                    continue
                name = re.sub(r"\s*\[\s*\d+\s*\]", "", lines[0]).strip()
                surf = re.sub(r"\s*\((red|maroon|green|blue)\)", "", lines[3].split("–")[0]).strip()
                draw = re.search(r"(\d+)S\b", lines[3])
                draw = int(draw.group(1)) if draw else 0
                cat = lines[2]
                cat = CATS.get(cat, cat)
                if week2 and (draw >= 128 or cat == "Grand Slam"):          # Grand Chelem : du dimanche au dimanche, deux semaines plus tard
                    d1, d2 = week - dt.timedelta(days=1), week2 + dt.timedelta(days=6)
                elif week2:                        # Masters / WTA 1000 sur 12 jours
                    d1, d2 = week + dt.timedelta(days=2), week2 + dt.timedelta(days=6)
                else:
                    d1, d2 = week, week + dt.timedelta(days=6)
                ev = {"d": d1.isoformat(), "e": d2.isoformat(), "n": name, "l": re.sub(r"\s+,", ",", lines[1]),
                      "k": cat, "s": surf}
                if k + 2 < len(cells):
                    wn, wc, score = _player(cells[k + 1])
                    rn, rc, _ = _player(cells[k + 2])
                    if wn and "Cup" not in cat:
                        ev.update({"w": wn, "wc": wc, "sc": score, "f": rn, "fc": rc})
                out.append(ev)
    # tri, sans doublons
    seen, res = set(), []
    for ev in sorted(out, key=lambda x: x["d"]):
        key = (ev["d"], ev["n"])
        if key not in seen:
            seen.add(key)
            res.append(ev)
    return res


def _get(page):
    req = urllib.request.Request(URL.format(page), headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


def update(data_dir, offline):
    path = os.path.join(data_dir, "tour.json")
    try:
        cur = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    now = dt.datetime.now(dt.timezone.utc)
    fresh = cur.get("ts") and now - dt.datetime.fromisoformat(cur["ts"]) < dt.timedelta(hours=3)
    if offline or fresh:
        return cur
    out = dict(cur)
    for tour in ("ATP", "WTA"):
        try:
            rk = parse_rankings(_get(f"{tour}_rankings"))
            if rk.get("list"):
                out[f"rk_{tour}"] = rk
        except Exception as ex:
            print("   classement", tour, ex)
        for y in (now.year, now.year + 1):
            try:
                cal = parse_season(_get(f"{y}_{tour}_Tour"), y)
                if cal:
                    out[f"cal_{tour}_{y}"] = cal
            except Exception as ex:
                print("   calendrier", tour, y, ex)
    out["ts"] = now.isoformat()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    return out



# ---------------------------------------------------------------- pages du site

TX = {
    "fr": {"week": "Cette semaine sur le circuit", "next": "Pas de tournoi cette semaine. Les prochains :", "upcoming": "Prochains tournois",
           "last": "Derniers vainqueurs", "rk": "Classement {t}", "rk_full": "Classement complet →", "cal": "Calendrier {y}",
           "rk_title": "Classement {t} {y} : le top 20 mondial", "rk_sub": "Le classement {t} en simple, mis à jour automatiquement chaque semaine.",
           "rk_desc": "Classement {t} à jour : le top 20 mondial du tennis en simple, avec les points de chaque joueur. Mis à jour chaque semaine.",
           "asof": "Au {d}", "pts": "Points", "player": "Joueur", "player_w": "Joueuse", "other": "Voir le classement {t} →",
           "cal_title": "Calendrier tennis {y} : tous les tournois ATP et WTA", "cal_sub": "Les Grands Chelems, Masters 1000, WTA 1000, 500 et 250 de la saison, semaine par semaine, avec les vainqueurs.",
           "cal_desc": "Le calendrier tennis {y} complet : dates des tournois ATP et WTA, Grands Chelems, Masters 1000, surfaces et vainqueurs.",
           "res_title": "Palmarès {y} : tous les vainqueurs des tournois ATP et WTA", "res_sub": "Qui a gagné quoi cette saison, des Grands Chelems aux ATP 250, avec le score de la finale.",
           "res_desc": "Tous les vainqueurs des tournois de tennis {y} (ATP et WTA) : Grands Chelems, Masters 1000, scores des finales.",
           "all": "Tous", "slams": "Grands Chelems", "date": "Dates", "tourn": "Tournoi", "surf": "Surface", "win": "Vainqueur",
           "final": "Finale", "src": "Source : Wikipédia (classements ATP/WTA officiels), relu automatiquement.", "res_link": "Tous les vainqueurs {y} →",
           "cal_link": "Le calendrier complet →", "now": "En cours", "done": "Terminé", "bt": "contre",
           "m": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.", "mf": "Janvier Février Mars Avril Mai Juin Juillet Août Septembre Octobre Novembre Décembre",
           "S": {"Hard": "Dur", "Clay": "Terre battue", "Grass": "Gazon", "Carpet": "Moquette"}, "in": "int.",
           "N": {"French Open": "Roland-Garros", "Australian Open": "Open d'Australie", "Italian Open": "Masters de Rome"},
           "K": {"Grand Slam": "Grand Chelem", "ATP 1000": "Masters 1000"}},
    "en": {"week": "This week on tour", "next": "No tournament this week. Coming up:", "upcoming": "Upcoming tournaments",
           "last": "Latest winners", "rk": "{t} rankings", "rk_full": "Full rankings →", "cal": "{y} calendar",
           "rk_title": "{t} rankings {y}: the world top 20", "rk_sub": "The {t} singles rankings, updated automatically every week.",
           "rk_desc": "Live {t} rankings: the world top 20 in singles tennis with every player's points. Updated weekly.",
           "asof": "As of {d}", "pts": "Points", "player": "Player", "player_w": "Player", "other": "See the {t} rankings →",
           "cal_title": "Tennis calendar {y}: every ATP and WTA tournament", "cal_sub": "Grand Slams, Masters 1000, WTA 1000, 500 and 250 events of the season, week by week, with the winners.",
           "cal_desc": "The full {y} tennis calendar: ATP and WTA tournament dates, Grand Slams, Masters 1000, surfaces and champions.",
           "res_title": "{y} champions: every ATP and WTA tournament winner", "res_sub": "Who won what this season, from the Grand Slams to the ATP 250s, with the final score.",
           "res_desc": "Every {y} tennis tournament winner (ATP and WTA): Grand Slams, Masters 1000 and final scores.",
           "all": "All", "slams": "Grand Slams", "date": "Dates", "tourn": "Tournament", "surf": "Surface", "win": "Champion",
           "final": "Final", "src": "Source: Wikipedia (official ATP/WTA rankings), read automatically.", "res_link": "All {y} champions →",
           "cal_link": "Full calendar →", "now": "Live", "done": "Finished", "bt": "beat",
           "m": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec", "mf": "January February March April May June July August September October November December",
           "S": {"Hard": "Hard", "Clay": "Clay", "Grass": "Grass", "Carpet": "Carpet"}, "in": "indoor",
           "N": {}, "K": {"ATP 1000": "Masters 1000"}},
    "es": {"week": "Esta semana en el circuito", "next": "No hay torneo esta semana. Los próximos:", "upcoming": "Próximos torneos",
           "last": "Últimos campeones", "rk": "Ranking {t}", "rk_full": "Ranking completo →", "cal": "Calendario {y}",
           "rk_title": "Ranking {t} {y}: el top 20 mundial", "rk_sub": "El ranking {t} individual, actualizado automáticamente cada semana.",
           "rk_desc": "Ranking {t} actualizado: el top 20 mundial del tenis individual con los puntos de cada jugador. Cada semana.",
           "asof": "Al {d}", "pts": "Puntos", "player": "Jugador", "player_w": "Jugadora", "other": "Ver el ranking {t} →",
           "cal_title": "Calendario de tenis {y}: todos los torneos ATP y WTA", "cal_sub": "Grand Slams, Masters 1000, WTA 1000, 500 y 250 de la temporada, semana a semana, con los campeones.",
           "cal_desc": "El calendario de tenis {y} completo: fechas de los torneos ATP y WTA, Grand Slams, Masters 1000, superficies y campeones.",
           "res_title": "Campeones {y}: todos los ganadores de torneos ATP y WTA", "res_sub": "Quién ganó qué esta temporada, de los Grand Slams a los ATP 250, con el marcador de la final.",
           "res_desc": "Todos los campeones de los torneos de tenis {y} (ATP y WTA): Grand Slams, Masters 1000 y resultados de las finales.",
           "all": "Todos", "slams": "Grand Slams", "date": "Fechas", "tourn": "Torneo", "surf": "Superficie", "win": "Campeón",
           "final": "Final", "src": "Fuente: Wikipedia (rankings oficiales ATP/WTA), leída automáticamente.", "res_link": "Todos los campeones {y} →",
           "cal_link": "Calendario completo →", "now": "En juego", "done": "Terminado", "bt": "venció a",
           "m": "ene. feb. mar. abr. may. jun. jul. ago. sep. oct. nov. dic.", "mf": "Enero Febrero Marzo Abril Mayo Junio Julio Agosto Septiembre Octubre Noviembre Diciembre",
           "S": {"Hard": "Dura", "Clay": "Tierra batida", "Grass": "Hierba", "Carpet": "Moqueta"}, "in": "cub.",
           "N": {"French Open": "Roland Garros", "Australian Open": "Abierto de Australia", "Italian Open": "Masters de Roma"},
           "K": {"ATP 1000": "Masters 1000"}},
}

CSS = ("<style>.tb{display:inline-block;font-size:10px;font-weight:800;padding:1px 6px;border-radius:6px;background:#123d2a;color:#d7f64a;vertical-align:2px}"
       ".tb.w{background:#6b2fa3;color:#fff}.ev{background:#fff;border-radius:14px;padding:12px 14px;box-shadow:0 1px 2px #0000000d;margin:8px 0}"
       ".ev b{font:800 17px 'Inter Tight',Inter,sans-serif}.ev .meta{margin:2px 0 0}.ev .wn{margin-top:4px;font-size:15px}.live{color:#c62828;font-weight:800;font-size:12px;text-transform:uppercase}"
       ".cal td:first-child{white-space:nowrap;color:#5b6472;font-size:13px}.cal small{color:#5b6472}.st td.n{text-align:right;font-variant-numeric:tabular-nums}"
       ".slam td{background:#fbfde9}.fl{margin-right:4px}</style>")


def _e(s):
    return html.escape(str(s), quote=True)


def _d(iso):
    return dt.date.fromisoformat(iso)


def _dates(ev, L):
    m = L["m"].split()
    a, b = _d(ev["d"]), _d(ev["e"])
    return f"{a.day}–{b.day} {m[b.month - 1]}" if a.month == b.month else f"{a.day} {m[a.month - 1]} – {b.day} {m[b.month - 1]}"


def _rkdate(d, L):
    m = re.match(r"(\d{1,2}) (\w+) (\d{4})", d or "")
    full = "January February March April May June July August September October November December".split()
    if not m or m.group(2) not in full:
        return d or ""
    return f"{m.group(1)} {L['mf'].split()[full.index(m.group(2))].lower() if L is not TX['en'] else m.group(2)} {m.group(3)}"


def _surf(s, L):
    base = s.replace("(i)", "").strip()
    return L["S"].get(base, base) + (f" ({L['in']})" if "(i)" in s else "")


def _name(n, L):
    return L["N"].get(n, n)


def _cat(k, L):
    return L["K"].get(k, k)


def _who(n, c):
    f = flag(c)
    return (f'<span class="fl">{f}</span>' if f else "") + _e(n)


def _events(Q, years):
    out = []
    for y in years:
        for t in ("ATP", "WTA"):
            for ev in Q.get(f"cal_{t}_{y}", []):
                if ev["k"] == "United Cup" and t == "WTA":
                    continue                # événement mixte : une seule fois
                out.append(dict(ev, t=t))
    return sorted(out, key=lambda x: (x["d"], x["t"]))


def _badge(t):
    return f'<span class="tb{" w" if t == "WTA" else ""}">{t}</span>'


def _evcard(ev, L, today):
    live = _d(ev["d"]) <= today <= _d(ev["e"])
    win = ""
    if ev.get("w"):
        win = f'<div class="wn">🏆 {_who(ev["w"], ev.get("wc"))} <small>{L["bt"]} {_who(ev["f"], ev.get("fc"))} · {_e(ev.get("sc", ""))}</small></div>'
    return (f'<div class="ev">{_badge(ev["t"])} <b>{_e(_name(ev["n"], L))}</b>{" <span class=live>● " + L["now"] + "</span>" if live and not ev.get("w") else ""}'
            f'<p class="meta">{_dates(ev, L)} · {_e(ev["l"].split(",")[0])} · {_e(_cat(ev["k"], L))} · {_e(_surf(ev["s"], L))}</p>{win}</div>')


def _mini(Q, t, L, n=5):
    rk = Q.get(f"rk_{t}") or {}
    rows = "".join(f'<tr><td>{p["r"]}</td><td>{_who(p["n"], p["c"])}</td><td class="n">{p["p"]:,}</td></tr>'.replace(",", " ") for p in rk.get("list", [])[:n])
    if not rows:
        return ""
    return (f'<div class="gcard"><h3>{_badge(t)} {_e(L["rk"].format(t=t))}</h3><table class="st">{rows}</table>'
            f'<a class="more" href="classement-{t.lower()}.html">{L["rk_full"]}</a></div>')


def home(E, lang):
    """bloc de la page d'accueil : tournois de la semaine, derniers vainqueurs, top 5."""
    Q = update(E.DATA, E.OFFLINE)
    if not Q:
        return ""
    L = TX.get(lang, TX["en"])
    today = E.NOW.date()
    evs = _events(Q, (today.year - 1, today.year, today.year + 1))
    cur = [x for x in evs if _d(x["d"]) <= today <= _d(x["e"]) + dt.timedelta(days=1)]
    nxt = [x for x in evs if _d(x["d"]) > today][:4]
    done = sorted([x for x in evs if x.get("w") and _d(x["e"]) <= today + dt.timedelta(days=1)], key=lambda x: x["e"], reverse=True)[:4]
    h = CSS + f'<h2>🎾 {L["week"]}</h2>'
    if cur:
        h += "".join(_evcard(x, L, today) for x in cur)
        if len(cur) < 3 and nxt:
            h += f'<h3>{L["upcoming"]}</h3>' + "".join(_evcard(x, L, today) for x in nxt[:2])
    else:
        h += f'<p class="meta">{L["next"]}</p>' + "".join(_evcard(x, L, today) for x in nxt)
    h += f'<p><a href="calendrier.html">{L["cal_link"]}</a></p>'
    h += f'<div class="ggrid">{_mini(Q, "ATP", L)}{_mini(Q, "WTA", L)}</div>'
    if done:
        h += f'<h2>🏆 {L["last"]}</h2>' + "".join(_evcard(x, L, today) for x in done) + f'<p><a href="resultats.html">{L["res_link"].format(y=_d(done[0]["e"]).year)}</a></p>'
    return h


def _filters(L, cats):
    b = lambda f, v, t, on=False: f'<button{" class=on" if on else ""} data-v="{v}">{t}</button>'
    return (f'<div class="tabs" data-g="t">{b("t", "", L["all"], True)}{b("t", "ATP", "ATP")}{b("t", "WTA", "WTA")}</div>'
            f'<div class="tabs" data-g="k">{b("k", "", L["all"], True)}' + "".join(b("k", v, t) for v, t in cats) + "</div>"
            "<script>(function(){var f={t:'',k:''};document.querySelectorAll('.tabs[data-g]').forEach(function(t){t.querySelectorAll('button').forEach(function(b){b.onclick=function(){"
            "t.querySelectorAll('button').forEach(function(x){x.classList.remove('on')});b.classList.add('on');f[t.dataset.g]=b.dataset.v;"
            "document.querySelectorAll('tr[data-t]').forEach(function(r){r.hidden=(f.t&&r.dataset.t!==f.t)||(f.k&&r.dataset.k!==f.k)});"
            "document.querySelectorAll('.mo').forEach(function(m){m.hidden=![].some.call(m.querySelectorAll('tr[data-t]'),function(r){return!r.hidden})})}})})})()</script>")


def _kkey(k):
    return "gs" if k == "Grand Slam" else "1000" if "1000" in k else "500" if "500" in k else "250" if "250" in k else "x"


def pages(E, lang, urls, base_out):
    Q = update(E.DATA, E.OFFLINE)
    if not Q:
        return
    L = TX.get(lang, TX["en"])
    today = E.NOW.date()
    site, pre, name = E.CFG["site"], E.lang_prefix(lang), E.CFG["name"]
    src = f'<p class="meta" style="margin-top:14px">{L["src"]}</p>'

    def write(rel, title, desc, body, active, ld=None):
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(E.page(lang, rel, title, desc, body, active, ld=ld))
        urls.append(site + pre + rel)

    # classements
    for t in ("ATP", "WTA"):
        rk = Q.get(f"rk_{t}") or {}
        if not rk.get("list"):
            continue
        top = rk["list"][0]["p"]
        rows = "".join(f'<tr><td>{p["r"]}</td><td>{_who(p["n"], p["c"])}</td><td class="n">{p["p"]:,}</td><td class="n"><small>{"" if i == 0 else "−" + format(top - p["p"], ",")}</small></td></tr>'.replace(",", " ")
                       for i, p in enumerate(rk["list"]))
        o = "WTA" if t == "ATP" else "ATP"
        y = rk["date"][-4:] if rk.get("date") else today.year
        body = (CSS + f'<section class="hero"><h1>{_e(L["rk_title"].format(t=t, y=y))}</h1><p>{_e(L["rk_sub"].format(t=t))}</p></section>'
                f'<p class="meta">{L["asof"].format(d=_e(_rkdate(rk.get("date"), L)))}</p>'
                f'<table class="st"><tr><th>#</th><th>{L["player_w"] if t == "WTA" else L["player"]}</th><th class="n">{L["pts"]}</th><th></th></tr>{rows}</table>'
                f'<p><a href="classement-{o.lower()}.html">{L["other"].format(t=o)}</a> · <a href="calendrier.html">{L["cal_link"]}</a></p>{src}')
        ld = [{"@type": "ItemList", "name": L["rk_title"].format(t=t, y=y), "itemListElement": [
            {"@type": "ListItem", "position": p["r"], "item": {"@type": "Person", "name": p["n"]}} for p in rk["list"]]}]
        write(f"classement-{t.lower()}.html", f'{L["rk_title"].format(t=t, y=y)} | {name}', L["rk_desc"].format(t=t), body, "classement-atp.html", ld)

    # calendrier : saison en cours (la suivante à partir de décembre)
    season = today.year + 1 if today.month == 12 and Q.get(f"cal_ATP_{today.year + 1}") else today.year
    evs = _events(Q, (season,))
    cats = [("gs", L["slams"]), ("1000", "1000"), ("500", "500"), ("250", "250")]

    def table(rows_evs, by_month=True):
        out, cur = "", None
        mf = L["mf"].split()
        for ev in rows_evs:
            mo = _d(ev["d"]).month
            if by_month and mo != cur:
                out += ("</table></div>" if cur else "") + f'<div class="mo"><h3>{mf[mo - 1]}</h3><table class="st cal">'
                cur = mo
            live = _d(ev["d"]) <= today <= _d(ev["e"]) and not ev.get("w")
            win = (f'{_who(ev["w"], ev.get("wc"))}<br><small>{L["final"]} : {_who(ev["f"], ev.get("fc"))} {_e(ev.get("sc", ""))}</small>' if ev.get("w")
                   else (f'<span class="live">● {L["now"]}</span>' if live else ""))
            out += (f'<tr data-t="{ev["t"]}" data-k="{_kkey(ev["k"])}"{" class=slam" if ev["k"] == "Grand Slam" else ""}><td>{_dates(ev, L)}</td>'
                    f'<td>{_badge(ev["t"])} <b>{_e(_name(ev["n"], L))}</b><br><small>{_e(ev["l"].split(",")[0])} · {_e(_cat(ev["k"], L))} · {_e(_surf(ev["s"], L))}</small></td><td>{win}</td></tr>')
        return out + ("</table></div>" if cur else "")

    if evs:
        body = (CSS + f'<section class="hero"><h1>{_e(L["cal_title"].format(y=season))}</h1><p>{_e(L["cal_sub"])}</p></section>'
                + _filters(L, cats) + table(evs) + f'<p><a href="resultats.html">{L["res_link"].format(y=today.year if season != today.year else season)}</a></p>{src}')
        ld = [{"@type": "SportsEvent", "name": _name(x["n"], L) + f" {season}", "startDate": x["d"], "endDate": x["e"], "sport": "Tennis",
               "eventStatus": "https://schema.org/EventScheduled", "location": {"@type": "Place", "name": x["l"], "address": x["l"]}}
              for x in evs if x["k"] in ("Grand Slam", "ATP 1000", "WTA 1000", "ATP Finals", "WTA Finals")]
        write("calendrier.html", f'{L["cal_title"].format(y=season)} | {name}', L["cal_desc"].format(y=season), body, "calendrier.html", ld)

    # palmarès de la dernière saison jouée
    yrs = [y for y in (today.year, today.year - 1) if any(x.get("w") for x in _events(Q, (y,)))]
    if yrs:
        y = yrs[0]
        won = sorted([x for x in _events(Q, (y,)) if x.get("w")], key=lambda x: x["e"], reverse=True)
        slams = [x for x in won if x["k"] in ("Grand Slam", "ATP Finals", "WTA Finals")]
        sl = "".join(f'<tr><td>{_badge(x["t"])} <b>{_e(_name(x["n"], L))}</b></td><td>{_who(x["w"], x.get("wc"))}</td></tr>' for x in sorted(slams, key=lambda x: (x["t"], x["d"])))
        body = (CSS + f'<section class="hero"><h1>{_e(L["res_title"].format(y=y))}</h1><p>{_e(L["res_sub"])}</p></section>'
                + (f'<h2>{L["slams"]}</h2><table class="st">{sl}</table>' if sl else "")
                + f'<h2>{L["all"]}</h2>' + _filters(L, cats) + table(won, by_month=False).join(['<div class="mo"><table class="st cal">', "</table></div>"]) + src)
        write("resultats.html", f'{L["res_title"].format(y=y)} | {name}', L["res_desc"].format(y=y), body, "calendrier.html")


if __name__ == "__main__":     # test hors ligne sur data/raw
    for tour in ("ATP", "WTA"):
        rk = parse_rankings(open(f"data/raw/{tour}_rankings.html", encoding="utf-8").read())
        print(tour, rk.get("date"), rk["list"][:3], len(rk["list"]))
        for y in (2026, 2027):
            cal = parse_season(open(f"data/raw/{y}_{tour}_Tour.html", encoding="utf-8").read(), y)
            print(" ", y, len(cal), cal[:2], cal[-2:])
