"""Circuit ATP et WTA : classements (top 20) et calendrier de la saison, avec les vainqueurs.

Source : les pages Wikipédia en anglais (saison ATP/WTA et classements), tenues à jour par des bénévoles.
Le robot les relit au plus toutes les 3 heures et garde le résultat dans data/tour.json.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.parse
import urllib.request

import demand
import draws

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
            w = re.search(r'<a rel="mw:WikiLink" href="\./([^"#?]+)"', cells[1])
            if name and pts:
                out.append({"r": rk, "n": name, "c": code, "p": int(pts), "m": move, "w": html.unescape(w.group(1)) if w else ""})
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
                hr = [urllib.parse.unquote(html.unescape(x)).split("?")[0].replace("_", " ") for x in re.findall(r'href="\./([^"#]+)', c)]
                pg = next((x for x in hr if re.match(r"\d{4} ", x) and " – " not in x), "")          # page du tournoi
                ds = next((x for x in hr if re.search(r"[Ss]ingles", x)), "")                          # page du tableau
                if pg:
                    ev["pg"] = pg
                if ds:
                    ev["ds"] = ds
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
    import urllib.parse
    req = urllib.request.Request(URL.format(urllib.parse.quote(page, safe="")), headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


def parse_infobox(raw):
    """infobox Wikipédia -> {"Section|Libellé": "valeur"}"""
    h = _clean(raw)
    m = re.search(r'<table[^>]*class="[^"]*infobox[^"]*".*?</table>', h, re.S)
    if not m:
        return {}
    out, sec = {}, ""
    for r in re.findall(r"<tr.*?</tr>", m.group(0), re.S):
        th = re.search(r"<th([^>]*)>(.*?)</th>", r, re.S)
        td = re.search(r"<td([^>]*)>(.*?)</td>", r, re.S)
        if th and not td:
            sec = _txt(th.group(2))
        elif th and td:
            val = re.sub(r"<br[^>]*>|</li>", " ; ", td.group(2))
            v = re.sub(r"\s*;\s*(;\s*)*", " ; ", _txt(val)).strip(" ;")
            out[f"{sec}|{_txt(th.group(2))}"] = v[:300]
    return out


def parse_top10(raw):
    """page « X career statistics » : bilan contre les joueurs passés par le top 10."""
    h = _clean(raw)
    m = re.search(r'id="(?:Record|Head)[^"]*(?:[Tt]op[_-]?10|[Tt]op_ten)[^"]*"', h)
    if not m:
        return []
    out = []
    for t in re.findall(r"<table.*?</table>", h[m.end():], re.S)[:1]:
        for r in re.findall(r"<tr.*?</tr>", t, re.S)[1:]:
            cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)
            if len(cells) < 2:
                continue
            name, code, _ = _player(cells[0])
            rec = next((re.search(r"(\d+)\s*[–-]\s*(\d+)", _txt(c)) for c in cells[1:3] if re.search(r"^\s*\d+\s*[–-]\s*\d+", _txt(c))), None)
            if name and rec:
                out.append({"n": name, "c": code, "w": int(rec.group(1)), "l": int(rec.group(2))})
    return out


def _extra():
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "extra_players.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return []


EXTRA = _extra()        # joueurs très recherchés hors du top 20 : [{n, c, t, w}]
PAGED = set()           # joueurs qui ont une fiche


def update_players(data_dir, Q, offline, per_run=30):
    path = os.path.join(data_dir, "players.json")
    try:
        cur = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    if offline:
        return cur
    now = dt.datetime.now(dt.timezone.utc)
    ws = [p["w"] for t in ("ATP", "WTA") for p in (Q.get(f"rk_{t}") or {}).get("list", []) if p.get("w")]
    ws += [x["w"] for x in EXTRA if x["w"] not in ws]
    want = ws          # (les pages « career statistics » n'ont plus de bilans face-à-face exploitables)
    for k in [k for k in cur if k not in want]:
        del cur[k]
    stale = sorted((w for w in want if not cur.get(w, {}).get("ts") or now - dt.datetime.fromisoformat(cur[w]["ts"]) > dt.timedelta(hours=20)),
                   key=lambda w: cur.get(w, {}).get("ts", ""))
    for w in stale[:per_run]:
        try:
            raw = _get(w)
            if w.endswith("_career_statistics"):
                cur[w] = {"ts": now.isoformat(), "h2h": parse_top10(raw) or cur.get(w, {}).get("h2h", [])}
            else:
                cur[w] = {"ts": now.isoformat(), "ib": parse_infobox(raw) or cur.get(w, {}).get("ib", {}), "h2h": parse_top10(raw)}
        except Exception as ex:
            cur[w] = {"ts": now.isoformat(), "ib": cur.get(w, {}).get("ib", {}), "err": str(ex)[:80]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cur, f, ensure_ascii=False, separators=(",", ":"))
    return cur


def update(data_dir, offline):
    path = os.path.join(data_dir, "tour.json")
    try:
        cur = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    now = dt.datetime.now(dt.timezone.utc)
    fresh = (cur.get("ts") and now - dt.datetime.fromisoformat(cur["ts"]) < dt.timedelta(hours=3)
             and all(p.get("w") for p in (cur.get("rk_ATP") or {}).get("list", []))
             and any(x.get("pg") for x in cur.get(f"cal_ATP_{now.year}", [])))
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
    "fr": {"go": "Joueurs, tableau et résultats", "week": "Cette semaine sur le circuit", "next": "Pas de tournoi cette semaine. Les prochains :", "upcoming": "Prochains tournois",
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
    "en": {"go": "Players, draw and results", "week": "This week on tour", "next": "No tournament this week. Coming up:", "upcoming": "Upcoming tournaments",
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
    "es": {"go": "Jugadores, cuadro y resultados", "week": "Esta semana en el circuito", "next": "No hay torneo esta semana. Los próximos:", "upcoming": "Próximos torneos",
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
       "a.evl{display:block;color:inherit;text-decoration:none}a.evl:active{background:#f3f8d8}.ev .go{display:block;margin-top:6px;font-size:14px;font-weight:700;color:#1f6b41}"
       ".el{background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 1px 2px #0000000d;margin:8px 0}.eg{padding:10px 14px 4px}.eg:not(:first-child){border-top:1px solid #e3e7e3}"
       ".er{display:flex;align-items:center;gap:10px;padding:8px 14px;color:inherit;text-decoration:none}a.er:active{background:#f3f8d8}.er+.er{border-top:1px solid #f0f2f0}"
       ".en{flex:1;min-width:0}.en b{display:block;font-size:15px;line-height:1.25}.er small{display:block;color:#5b6472;font-size:12.5px;font-weight:400}.ed{text-align:right;font-size:13px;font-weight:600;white-space:nowrap}.ed i{font-style:normal}.ec{color:#1f6b41;font-size:20px;width:8px}"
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


DRAWS = {}


def load_draws(E, Q):
    """inscrits et tableaux : lus une seule fois par passage, avant la première page"""
    if not DRAWS:
        y = E.NOW.year
        DRAWS.update(draws.update(E.DATA, _events(Q, (y - 1, y, y + 1)), E.NOW.date(), E.OFFLINE, slug, UA) or {"_": {}})


def _href(ev):
    """page du tournoi, si elle existe"""
    k = draws.key(ev, slug)
    return f"tournois/{k}.html" if k in DRAWS else ""


def _events(Q, years):
    out = []
    for y in years:
        for t in ("ATP", "WTA"):
            for ev in Q.get(f"cal_{t}_{y}", []):
                if ev["k"] == "United Cup" and t == "WTA":
                    continue                # événement mixte : une seule fois
                ev = dict(ev, t=t, y=y)
                o = DRAWS.get(draws.key(ev, slug)) or {}
                if o.get("d"):                                 # dates exactes de la page du tournoi
                    ev["d"], ev["e"] = o["d"], o["e"]
                out.append(ev)
    return sorted(out, key=lambda x: (x["d"], x["t"]))


def _badge(t):
    return f'<span class="tb{" w" if t == "WTA" else ""}">{t}</span>'


def _evcard(ev, L, today):
    live = _d(ev["d"]) <= today <= _d(ev["e"])
    win = ""
    if ev.get("w"):
        win = f'<div class="wn">🏆 {_who(ev["w"], ev.get("wc"))} <small>{L["bt"]} {_who(ev["f"], ev.get("fc"))} · {_e(ev.get("sc", ""))}</small></div>'
    u = _href(ev)
    tag = f'a class="ev evl" href="{u}"' if u else 'div class="ev"'
    return (f'<{tag}>{_badge("ATP + WTA" if ev["k"] == "United Cup" else ev["t"])} <b>{_e(_name(ev["n"], L))}</b>{" <span class=live>● " + L["now"] + "</span>" if live and not ev.get("w") else ""}'
            f'<p class="meta">{_dates(ev, L)} · {_e(ev["l"].split(",")[0])} · {_e(_cat(ev["k"], L))} · {_e(_surf(ev["s"], L))}</p>{win}{f'<span class="go">{L["go"]} →</span>' if u else ""}</{"a" if u else "div"}>')


def _evlist(evs, L, today):
    """liste compacte : une seule carte, rangée par circuit (ATP + WTA, ATP, WTA)"""
    out = ""
    for lab, test in (("ATP + WTA", lambda x: x["k"] == "United Cup"), ("ATP", lambda x: x["t"] == "ATP" and x["k"] != "United Cup"), ("WTA", lambda x: x["t"] == "WTA")):
        rows = ""
        for ev in filter(test, evs):
            u = _href(ev)
            live = _d(ev["d"]) <= today <= _d(ev["e"]) and not ev.get("w")
            cat = "" if ev["k"] == "United Cup" else _e(_cat(ev["k"], L))
            sub = f'🏆 {_who(ev["w"], ev.get("wc"))}' if ev.get("w") else f'{_e(ev["l"].split(",")[0])} · {_e(_surf(ev["s"], L))}'
            when = f'<i class="live">● {L["now"]}</i>' if live else _dates(ev, L)
            body = (f'<span class="en"><b>{_e(_name(ev["n"], L))}</b><small>{sub}</small></span>'
                    f'<span class="ed">{when}<small>{cat}</small></span><span class="ec">{"›" if u else ""}</span>')
            rows += f'<a class="er" href="{u}">{body}</a>' if u else f'<div class="er">{body}</div>'
        if rows:
            out += f'<div class="eg">{_badge(lab)}</div>{rows}'
    return f'<div class="el">{out}</div>' if out else ""


def _mini(Q, t, L, n=5):
    rk = Q.get(f"rk_{t}") or {}
    rows = "".join(f'<tr><td>{p["r"]}</td><td><a href="joueurs/{slug(p["n"])}.html">{_who(p["n"], p["c"])}</a></td><td class="n">{p["p"]:,}</td></tr>'.replace(",", " ") for p in rk.get("list", [])[:n])
    if not rows:
        return ""
    return (f'<div class="gcard"><h3>{_badge(t)} {_e(L["rk"].format(t=t))}</h3><table class="st">{rows}</table>'
            f'<a class="more" href="classement-{t.lower()}.html">{L["rk_full"]}</a></div>')


def home(E, lang):
    """bloc de la page d'accueil : tournois de la semaine (classements et vainqueurs : sur leurs pages)."""
    Q = update(E.DATA, E.OFFLINE)
    if not Q:
        return ""
    load_draws(E, Q)
    L = TX.get(lang, TX["en"])
    today = E.NOW.date()
    evs = _events(Q, (today.year - 1, today.year, today.year + 1))
    cur = [x for x in evs if _d(x["d"]) <= today <= _d(x["e"]) + dt.timedelta(days=1)]
    nxt = [x for x in evs if _d(x["d"]) > today]
    nxt = [x for x in nxt if _d(x["d"]) <= _d(nxt[0]["d"]) + dt.timedelta(days=5)]          # toute la prochaine semaine de tournois
    h = CSS + demand.band(E, lang) + f'<h2>🎾 {L["week"]}</h2>'
    if cur:
        h += _evlist(cur, L, today)
        if len(cur) < 3 and nxt:
            h += f'<h3>{L["upcoming"]}</h3>' + _evlist(nxt, L, today)
    else:
        h += f'<p class="meta">{L["next"]}</p>' + _evlist(nxt, L, today)
    h += f'<p><a href="calendrier.html">{L["cal_link"]}</a></p>'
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


def pages(E, lang, urls, base_out, news=()):
    Q = update(E.DATA, E.OFFLINE)
    if not Q:
        return
    load_draws(E, Q)
    player_pages(E, lang, urls, base_out, news, Q)
    event_pages(E, lang, urls, base_out, news, Q)
    import sys
    me = sys.modules[__name__]
    demand.live_page(E, me, lang, urls, base_out, _events(Q, (E.NOW.year, E.NOW.year + 1)))
    try:                                           # « Où regarder » pour chaque tournoi (watch.py)
        import watch
        tvlist = watch.pages(E, me, lang, urls, base_out, _events(Q, (E.NOW.year, E.NOW.year + 1)))
    except Exception as ex:
        print("   watch :", repr(ex)[:200])
        tvlist = ""
    demand.tv_page(E, me, lang, urls, base_out, tvlist)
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
        rows = "".join(f'<tr><td>{p["r"]}</td><td><a href="joueurs/{slug(p["n"])}.html">{_who(p["n"], p["c"])}</a></td><td class="n">{p["p"]:,}</td><td class="n"><small>{"" if i == 0 else "−" + format(top - p["p"], ",")}</small></td></tr>'.replace(",", " ")
                       for i, p in enumerate(rk["list"]))
        o = "WTA" if t == "ATP" else "ATP"
        y = rk["date"][-4:] if rk.get("date") else today.year
        body = (CSS + f'<section class="hero"><h1>{_e(L["rk_title"].format(t=t, y=y))}</h1><p>{_e(L["rk_sub"].format(t=t))}</p></section>' + (LEAD.format(_e(lead_rank(rk, t, L, lang))) if rk.get("date") else "") +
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
                    f'<td>{_badge(ev["t"])} <b>{f'<a href="{_href(ev)}">{_e(_name(ev["n"], L))}</a>' if _href(ev) else _e(_name(ev["n"], L))}</b><br><small>{_e(ev["l"].split(",")[0])} · {_e(_cat(ev["k"], L))} · {_e(_surf(ev["s"], L))}</small></td><td>{win}</td></tr>')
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



# ---------------------------------------------------------------- fiches joueurs

PX = {
    "fr": {"idx": "Les joueurs et joueuses du top 20", "idx_sub": "Palmarès, style de jeu, points forts et points faibles, face-à-face et actu des meilleurs joueurs du monde.",
           "id": "Carte d'identité", "born": "Âge", "height": "Taille", "plays": "Joue", "coach": "Entraîneur", "pro": "Pro depuis", "money": "Gains en carrière",
           "pal": "Palmarès", "titles": "Titres en simple", "best": "Meilleur classement", "record": "Victoires-défaites", "gs": "En Grand Chelem", "season": "Sa saison {y}",
           "won": "Titres", "lost": "Finales perdues", "none": "Pas encore de titre cette saison.", "avis": "Notre avis", "style": "Son style",
           "plus": "Points forts", "minus": "Points faibles", "h2h": "Face-à-face", "news": "Son actu", "others": "Les autres joueurs du top 20",
           "rank": "N°{r} mondial · {p} points", "age": "{a} ans", "all": "← Tous les joueurs", "legend": "Voir aussi sa fiche légende →",
           "R": {"srv": "Service", "ret": "Retour", "fh": "Coup droit", "bh": "Revers", "mv": "Déplacement", "mt": "Mental"},
           "rate": "Notes de la rédaction TennisFlash, sur 10.", "best_srv": "Les meilleurs serveurs", "best_ret": "Les meilleurs relanceurs",
           "best_note": "Selon les notes de la rédaction.", "h2h_title": "Face-à-face : les grandes rivalités du tennis actuel",
           "h2h_sub": "Le bilan des confrontations entre les meilleurs joueurs et joueuses du moment.", "h2h_all": "Toutes les rivalités →",
           "h2h_note": "Son bilan contre les joueurs passés par le top 10 (les plus affrontés).", "lead": "mène", "tie": "égalité", "meet": "{n} matchs", "src": "Sources : Wikipédia (palmarès, face-à-face), avis de la rédaction (style, notes).",
           "title": "{n} : palmarès, style de jeu, points forts | {s}", "desc": "{n} ({c}), n°{r} mondial : palmarès, titres, résultats en Grand Chelem, style de jeu, points forts et faibles, face-à-face et actu.",
           "G": {"W": "Vainqueur", "F": "Finale", "SF": "Demi-finale", "QF": "Quart de finale", "4R": "8e de finale", "3R": "3e tour", "2R": "2e tour", "1R": "1er tour", "RR": "Phase de groupes"},
           "P": {"Right-handed": "Droitier", "Left-handed": "Gaucher", "two-handed backhand": "revers à deux mains", "one-handed backhand": "revers à une main"},
           "S": {"Australian Open": "Open d'Australie", "French Open": "Roland-Garros", "Wimbledon": "Wimbledon", "US Open": "US Open", "Tour Finals": "Masters de fin d'année", "WTA Finals": "WTA Finals", "Olympic Games": "Jeux olympiques"}},
    "en": {"idx": "The top 20 men and women", "idx_sub": "Titles, playing style, strengths and weaknesses, head-to-heads and news of the best players in the world.",
           "id": "Profile", "born": "Age", "height": "Height", "plays": "Plays", "coach": "Coach", "pro": "Turned pro", "money": "Career prize money",
           "pal": "Titles and records", "titles": "Singles titles", "best": "Highest ranking", "record": "Win-loss", "gs": "At the Grand Slams", "season": "{y} season",
           "won": "Titles", "lost": "Finals lost", "none": "No title yet this season.", "avis": "Our view", "style": "Playing style",
           "plus": "Strengths", "minus": "Weaknesses", "h2h": "Head-to-head", "news": "Latest news", "others": "The rest of the top 20",
           "rank": "World No. {r} · {p} points", "age": "{a}", "all": "← All players", "legend": "See also the legend profile →",
           "R": {"srv": "Serve", "ret": "Return", "fh": "Forehand", "bh": "Backhand", "mv": "Movement", "mt": "Mental"},
           "rate": "TennisFlash editorial ratings, out of 10.", "best_srv": "The best servers", "best_ret": "The best returners",
           "best_note": "Based on our editorial ratings.", "h2h_title": "Head-to-head: the great rivalries in tennis today",
           "h2h_sub": "The record between the best men and women of the moment.", "h2h_all": "All rivalries →",
           "h2h_note": "Record against players who have been in the top 10 (most frequent opponents).", "lead": "leads", "tie": "level", "meet": "{n} matches", "src": "Sources: Wikipedia (titles, head-to-heads), editorial view (style, ratings).",
           "title": "{n}: titles, playing style, strengths | {s}", "desc": "{n} ({c}), world No. {r}: titles, Grand Slam results, playing style, strengths and weaknesses, head-to-heads and news.",
           "G": {"W": "Winner", "F": "Final", "SF": "Semi-final", "QF": "Quarter-final", "4R": "Fourth round", "3R": "Third round", "2R": "Second round", "1R": "First round", "RR": "Round robin"},
           "P": {}, "S": {"Tour Finals": "Year-end Finals"}},
    "es": {"idx": "Los jugadores y jugadoras del top 20", "idx_sub": "Palmarés, estilo de juego, puntos fuertes y débiles, cara a cara y noticias de los mejores del mundo.",
           "id": "Ficha", "born": "Edad", "height": "Altura", "plays": "Juega", "coach": "Entrenador", "pro": "Profesional desde", "money": "Premios en su carrera",
           "pal": "Palmarés", "titles": "Títulos individuales", "best": "Mejor ranking", "record": "Victorias-derrotas", "gs": "En Grand Slam", "season": "Su temporada {y}",
           "won": "Títulos", "lost": "Finales perdidas", "none": "Aún sin título esta temporada.", "avis": "Nuestra opinión", "style": "Su estilo",
           "plus": "Puntos fuertes", "minus": "Puntos débiles", "h2h": "Cara a cara", "news": "Sus noticias", "others": "El resto del top 20",
           "rank": "N.º {r} del mundo · {p} puntos", "age": "{a} años", "all": "← Todos los jugadores", "legend": "Ver también su ficha de leyenda →",
           "R": {"srv": "Saque", "ret": "Resto", "fh": "Derecha", "bh": "Revés", "mv": "Desplazamiento", "mt": "Mental"},
           "rate": "Notas de la redacción de TennisFlash, sobre 10.", "best_srv": "Los mejores sacadores", "best_ret": "Los mejores restadores",
           "best_note": "Según las notas de la redacción.", "h2h_title": "Cara a cara: las grandes rivalidades del tenis actual",
           "h2h_sub": "El balance de los enfrentamientos entre los mejores del momento.", "h2h_all": "Todas las rivalidades →",
           "h2h_note": "Su balance contra jugadores que han estado en el top 10 (los rivales más frecuentes).", "lead": "gana", "tie": "empate", "meet": "{n} partidos", "src": "Fuentes: Wikipedia (palmarés, cara a cara), opinión de la redacción (estilo, notas).",
           "title": "{n}: palmarés, estilo de juego, puntos fuertes | {s}", "desc": "{n} ({c}), n.º {r} del mundo: palmarés, títulos, resultados en Grand Slam, estilo, puntos fuertes y débiles, cara a cara y noticias.",
           "G": {"W": "Campeón", "F": "Final", "SF": "Semifinal", "QF": "Cuartos", "4R": "Octavos", "3R": "Tercera ronda", "2R": "Segunda ronda", "1R": "Primera ronda", "RR": "Fase de grupos"},
           "P": {"Right-handed": "Diestro", "Left-handed": "Zurdo", "two-handed backhand": "revés a dos manos", "one-handed backhand": "revés a una mano"},
           "S": {"Australian Open": "Abierto de Australia", "French Open": "Roland Garros", "Tour Finals": "Finales de fin de año", "Olympic Games": "Juegos Olímpicos"}},
}

PCSS = ("<style>.rt{display:grid;grid-template-columns:110px 1fr 28px;gap:6px 10px;align-items:center;font-size:14px;margin:8px 0}"
        ".rt i{display:block;height:9px;border-radius:9px;background:#e6ebe4}.rt i b{display:block;height:9px;border-radius:9px;background:linear-gradient(90deg,#2e7d4f,#b5d334)}"
        ".pm li{margin:3px 0}.h2h{background:#fff;border-radius:14px;padding:12px 14px;box-shadow:0 1px 2px #0000000d;margin:8px 0}.h2h b{font:800 22px 'Inter Tight',Inter,sans-serif}"
        ".rank1{font-weight:700}</style>")

_PL = {}


def slug(n):
    import unicodedata
    a = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", a.lower()).strip("-")


def _ib(ib, label, sec=""):
    for k, v in ib.items():
        s_, l_ = k.split("|", 1)
        if l_.lower() == label.lower() and (not sec or sec.lower() in s_.lower()):
            v = re.sub(r"\(\s+", "(", re.sub(r"\s+([,)])", r"\1", v))
            return v.replace(" .com", ".com")
    return ""


CN = {"Italy": ("Italie", "Italia"), "Spain": ("Espagne", "España"), "Germany": ("Allemagne", "Alemania"), "United States": ("États-Unis", "Estados Unidos"),
      "France": ("France", "Francia"), "Australia": ("Australie", "Australia"), "Serbia": ("Serbie", "Serbia"), "Czech Republic": ("Tchéquie", "Chequia"),
      "Canada": ("Canada", "Canadá"), "Norway": ("Norvège", "Noruega"), "Argentina": ("Argentine", "Argentina"), "Kazakhstan": ("Kazakhstan", "Kazajistán"),
      "Ukraine": ("Ukraine", "Ucrania"), "Poland": ("Pologne", "Polonia"), "Belgium": ("Belgique", "Bélgica"), "Philippines": ("Philippines", "Filipinas"),
      "Romania": ("Roumanie", "Rumanía"), "Japan": ("Japon", "Japón"), "Switzerland": ("Suisse", "Suiza"), "Russia": ("Russie", "Rusia"),
      "Belarus": ("Biélorussie", "Bielorrusia"), "Great Britain": ("Grande-Bretagne", "Gran Bretaña"), "United Kingdom": ("Royaume-Uni", "Reino Unido"),
      "Greece": ("Grèce", "Grecia"), "Denmark": ("Danemark", "Dinamarca"), "Netherlands": ("Pays-Bas", "Países Bajos"), "Brazil": ("Brésil", "Brasil"),
      "China": ("Chine", "China"), "Tunisia": ("Tunisie", "Túnez"), "Indonesia": ("Indonésie", "Indonesia"), "Bulgaria": ("Bulgarie", "Bulgaria"), "Latvia": ("Lettonie", "Letonia"), "Croatia": ("Croatie", "Croacia"), "Monaco": ("Monaco", "Mónaco"), "Chile": ("Chili", "Chile"), "Portugal": ("Portugal", "Portugal")}
MFULL = "January February March April May June July August September October November December".split()


def _loc(v, lang):
    """traduit pays et mois anglais dans un texte de l'infobox."""
    if lang == "en" or not v:
        return v
    k = 0 if lang == "fr" else 1
    if lang == "it":
        import italian
        names = italian.CN
    else:
        names = {en: tr[k] for en, tr in CN.items()}
    for en, tr in names.items():
        v = re.sub(r"\b" + re.escape(en) + r"\b", tr, v)
    mf = TX[lang]["mf"].split()
    for i, m in enumerate(MFULL):
        v = re.sub(r"\b" + m + r"\b", mf[i].lower(), v)
    v = v.replace("–present", "–" + {"fr": "aujourd'hui", "it": "oggi"}.get(lang, "hoy"))
    return re.sub(r"\bNo\. ?(\d+)", {"fr": r"N°\1", "it": r"N. \1"}.get(lang, r"N.º \1"), v)


def _gs(v, L):
    m = re.match(r"^(W|F|SF|QF|4R|3R|2R|1R|RR)\b\s*(.*)$", v or "")
    if not m:
        return v
    return L["G"].get(m.group(1), m.group(1)) + (" " + m.group(2).replace(" ; ", ", ") if m.group(2) else "")


def _plays(v, L):
    v = re.sub(r"\s*\(.*?\)\s*$", lambda m: m.group(0), v.split(" ; ")[0])
    for a, b in L["P"].items():
        v = v.replace(a, b)
    return v


def _pairs(PL, players):
    """face-à-face entre joueurs du top 20 actuel (même circuit), depuis les pages de statistiques."""
    by = {p["n"]: p for p in players}
    seen, out = set(), []
    for p in players:
        for h in ((PL.get(p.get("w", "") + "_career_statistics") or {}).get("h2h") or (PL.get(p.get("w", "")) or {}).get("h2h") or []):
            q = by.get(h["n"])
            if not q or q["t"] != p["t"] or frozenset((p["n"], q["n"])) in seen:
                continue
            seen.add(frozenset((p["n"], q["n"])))
            out.append({"a": p, "b": q, "x": h["w"], "y": h["l"]})
    return sorted(out, key=lambda r: -(r["x"] + r["y"]))


def _rec_line(r, L):
    x, y = r["x"], r["y"]
    if x == y:
        return f'<b>{x}–{y}</b> · {L["tie"]} · {L["meet"].format(n=x + y)}'
    lead = r["a"]["n"] if x > y else r["b"]["n"]
    return f'<b>{max(x, y)}–{min(x, y)}</b> · {_e(lead)} {L["lead"]} · {L["meet"].format(n=x + y)}'


# phrase-réponse en haut des pages : l'essentiel en une phrase, pour les visiteurs, Google et les assistants IA
LD = {"fr": {"rk": "Au {d}, {a} est n°1 mondial{f} au classement {t} avec {pa} points, devant {b} ({pb}) et {c} ({pc}).", "pl": "{n} est {k} de tennis ({c}), {r}e au classement {t} avec {p} points au {d}.", "pl1": "{n} est {k} de tennis ({c}), n°1 mondial{f} au classement {t} avec {p} points au {d}.",
             "k": ("un joueur", "une joueuse"), "f": "e", "won": "{w} a remporté {n} {y} en battant {f} en finale ({s}).", "ev": "{n} {y} : tournoi {g} sur {u}, à {l} ({d}).", "seed": "Tête de série n°1 : {x}."},
      "en": {"rk": "As of {d}, {a} is the {t} world No. 1 with {pa} points, ahead of {b} ({pb}) and {c} ({pc}).", "pl": "{n} is a tennis player ({c}), ranked No. {r} in the {t} rankings with {p} points as of {d}.", "pl1": "{n} is a tennis player ({c}), the {t} world No. 1 with {p} points as of {d}.",
             "k": ("", ""), "f": "", "won": "{w} won {n} {y}, beating {f} in the final ({s}).", "ev": "{n} {y}: {g} tournament on {u}, in {l} ({d}).", "seed": "Top seed: {x}."},
      "es": {"rk": "A {d}, {a} es número 1 del mundo en el ranking {t} con {pa} puntos, por delante de {b} ({pb}) y {c} ({pc}).", "pl": "{n} es {k} de tenis ({c}), número {r} del ranking {t} con {p} puntos a {d}.", "pl1": "{n} es {k} de tenis ({c}), número 1 del mundo en el ranking {t} con {p} puntos a {d}.",
             "k": ("jugador", "jugadora"), "f": "", "won": "{w} ganó {n} {y} al vencer a {f} en la final ({s}).", "ev": "{n} {y}: torneo {g} sobre {u}, en {l} ({d}).", "seed": "Primer cabeza de serie: {x}."},
      "it": {"rk": "Al {d}, {a} è numero 1 del mondo nella classifica {t} con {pa} punti, davanti a {b} ({pb}) e {c} ({pc}).", "pl": "{n} è {k} ({c}), numero {r} della classifica {t} con {p} punti al {d}.", "pl1": "{n} è {k} ({c}), numero 1 del mondo nella classifica {t} con {p} punti al {d}.",
             "k": ("un tennista", "una tennista"), "f": "", "won": "{w} ha vinto {n} {y} battendo {f} in finale ({s}).", "ev": "{n} {y}: torneo {g} su {u}, a {l} ({d}).", "seed": "Testa di serie n. 1: {x}."}}
LEAD = '<p class="lead" style="background:#fff;border-radius:12px;padding:12px 14px;margin:12px 0;font-size:16px">{}</p>'


def _pts(x, lang):
    return format(x, ",").replace(",", "," if lang == "en" else " ")


def _ldate(d, L, lang):
    x = _rkdate(d, L)
    return re.sub(r"^(\d+) (\w+) (\d+)$", r"\1 de \2 de \3", x) if lang == "es" else x


def lead_rank(rk, t, L, lang):
    a, b, c = rk["list"][:3]
    X = LD.get(lang, LD["en"])
    return X["rk"].format(d=_ldate(rk["date"], L, lang), t=t, f=X["f"] if t == "WTA" else "", a=a["n"], pa=_pts(a["p"], lang), b=b["n"], pb=_pts(b["p"], lang), c=c["n"], pc=_pts(c["p"], lang))


def lead_event(ev, o, n, L, lang):
    X = LD.get(lang, LD["en"])
    out = X["won"].format(w=ev["w"], n=n, y=ev["y"], f=ev["f"], s=ev.get("sc", "")) + " " if ev.get("w") and ev.get("f") else ""
    out += X["ev"].format(n=n, y=ev["y"], g="" if ev["k"] == ev["n"] else _cat(ev["k"], L), u=_surf(ev["s"], L).lower(), l=ev["l"].split(",")[0], d=_dates(ev, L))
    out = re.sub(r"  +", " ", out)
    sd = next((p for p in o.get("seeds", []) if str(p.get("s")) == "1" and not p.get("x")), None)
    return out + (" " + X["seed"].format(x=sd["n"]) if sd and o.get("draw") and not ev.get("w") else "")


def player_pages(E, lang, urls, base_out, news, Q):
    if "pl" not in _PL:
        _PL["pl"] = update_players(E.DATA, Q, E.OFFLINE)
    PL = _PL["pl"]
    L, T = PX.get(lang, PX["en"]), TX.get(lang, TX["en"])
    try:
        ED = json.load(open(os.path.join(E.ROOT, "players.json"), encoding="utf-8"))
    except (OSError, ValueError):
        ED = {}
    try:
        LEG = {p["name"]: p["slug"] for p in json.load(open(os.path.join(E.ROOT, "people.json"), encoding="utf-8")).get("legends", [])}
    except (OSError, ValueError):
        LEG = {}
    site, pre, name = E.CFG["site"], E.lang_prefix(lang), E.CFG["name"]
    today = E.NOW.date()
    players = [dict(p, t=t) for t in ("ATP", "WTA") for p in (Q.get(f"rk_{t}") or {}).get("list", [])]
    if not players:
        return
    inside = {p["n"] for p in players}
    for x in EXTRA:
        ib = (PL.get(x["w"]) or {}).get("ib")
        if ib and x["n"] not in inside:
            cr = _ib(ib, "Current ranking", "singles") or ""
            m = re.search(r"No\.?\s*(\d+)", cr)
            dm = re.search(r"(\d{1,2}) (\w+),? (\d{4})", re.sub(r"([A-Z]\w+) (\d{1,2}), (\d{4})", r"\2 \1 \3", cr))
            if not dm or dm.group(2) not in MFULL or (today - dt.date(int(dm.group(3)), MFULL.index(dm.group(2)) + 1, int(dm.group(1)))).days > 60:
                m = None                           # classement trop ancien : on ne l'affiche pas
            players.append(dict(x, r=int(m.group(1)) if m else 0, p=0, x=1))
    PAGED.update(p["n"] for p in players)
    os.makedirs(os.path.join(base_out, "joueurs"), exist_ok=True)
    pairs = _pairs(PL, players)
    by_name = {p["n"]: p for p in players}
    surname = lambda n: n.split()[-1]
    card = lambda p, pre_: (f'<a class="card" href="{pre_}{slug(p["n"])}.html"><div class="av"><i>{flag(p["c"]) or "🎾"}</i><b>{_e("".join(w[0] for w in p["n"].split()[:2]).upper())}</b></div>'
                            f'<div><i>{p["t"]}{f" · n°{p["r"]}" if p["r"] else ""}</i><b>{_e(p["n"])}</b></div></a>')
    evs = _events(Q, (today.year - 1, today.year))
    season = today.year if any(x.get("w") and x["d"][:4] == str(today.year) for x in evs) else today.year - 1

    def rbars(r):
        return '<div class="rt">' + "".join(f'<span>{L["R"][k]}</span><i><b style="width:{r[k] * 10}%"></b></i><strong>{r[k]}</strong>' for k in ("srv", "ret", "fh", "bh", "mv", "mt") if k in r) + "</div>"

    for p in players:
        ib = (PL.get(p.get("w")) or {}).get("ib") or {}
        ed = ED.get(p["n"]) or {}
        tx = ed.get(lang) or ed.get("en") or {}
        country = _loc(re.sub(r"\s*\(.*?\)", "", _ib(ib, "Country (sports)").split(" ; ")[-1]), lang) or ""
        born = _ib(ib, "Born")
        age = re.search(r"age\s*(\d+)", born)
        place = _loc(born.split(")")[-1].strip(" ;,"), lang) if ")" in born else ""
        height = re.search(r"(\d[.,]\d{2})\s*m", _ib(ib, "Height"))
        rows = [(L["born"], (L["age"].format(a=age.group(1)) if age else "") + (f" · {place}" if place else "")),
                (L["height"], height.group(1).replace(".", ",") + " m" if height and lang != "en" else (height.group(1) + " m" if height else "")),
                (L["plays"], _plays(_ib(ib, "Plays"), L)), (L["coach"], _loc(re.sub(r"(,\s*){2,}", ", ", _ib(ib, "Coach").replace(" ; ", ", ")), lang)),
                (L["pro"], _ib(ib, "Turned pro")), (L["money"], (re.search(r"US\s*\$\s*[\d,]+", _ib(ib, "Prize money")) or re.search(r".*", "")).group(0).replace(" ", ""))]
        idt = "".join(f"<tr><th>{k}</th><td>{_e(v)}</td></tr>" for k, v in rows if v)
        pal_rows = [(L["titles"], _ib(ib, "Career titles", "singles") or _ib(ib, "Career titles")),
                    (L["best"], _ib(ib, "Highest ranking", "singles") or _ib(ib, "Highest ranking")),
                    (L["record"], _ib(ib, "Career record", "singles") or _ib(ib, "Career record"))]
        pal = "".join(f"<tr><th>{k}</th><td>{_e(_loc(v.split(' ; ')[0], lang))}</td></tr>" for k, v in pal_rows if v)
        gs = ""
        for t_ in ("Australian Open", "French Open", "Wimbledon", "US Open", "Tour Finals", "WTA Finals", "Olympic Games"):
            v = _ib(ib, t_, "singles") or ("" if t_ in ("Tour Finals", "WTA Finals", "Olympic Games") else _ib(ib, t_))
            if v:
                gs += f'<tr><th>{_e(L["S"].get(t_, t_))}</th><td{" class=rank1" if v.startswith("W") else ""}>{"🏆 " if v.startswith("W") else ""}{_e(_gs(v, L))}</td></tr>'
        won = [x for x in evs if x.get("w") == p["n"] and x["d"][:4] == str(season)]
        lost = [x for x in evs if x.get("f") == p["n"] and x["d"][:4] == str(season)]
        seas = (f'<h2>{L["season"].format(y=season)}</h2>'
                + (f'<p><b>{L["won"]} ({len(won)})</b> : ' + ", ".join(f'🏆 {_e(_name(x["n"], T))}' for x in won) + "</p>" if won else f'<p class="meta">{L["none"]}</p>')
                + (f'<p><b>{L["lost"]} ({len(lost)})</b> : ' + ", ".join(_e(_name(x["n"], T)) for x in lost) + "</p>" if lost else ""))
        avis = ""
        if tx:
            avis = (f'<h2>{L["avis"]}</h2><article class="art"><h3>{L["style"]}</h3><p>{_e(tx["style"])}</p>{rbars(ed.get("s", {}))}<p class="meta">{L["rate"]}</p>'
                    f'<h3>✅ {L["plus"]}</h3><ul class="pm">' + "".join(f"<li>{_e(x)}</li>" for x in tx["plus"]) + "</ul>"
                    f'<h3>⚠️ {L["minus"]}</h3><ul class="pm">' + "".join(f"<li>{_e(x)}</li>" for x in tx["minus"]) + "</ul></article>")
        hh = sorted(((PL.get(p.get("w", "") + "_career_statistics") or {}).get("h2h") or (PL.get(p.get("w", "")) or {}).get("h2h") or []), key=lambda h: -(h["w"] + h["l"]))
        hh = sorted(hh, key=lambda h: h["n"] not in by_name)[:14]
        h2h = ""
        if hh:
            def opp(h):
                nm = _who(h["n"], h["c"])
                return f'<a href="{slug(h["n"])}.html">{nm}</a>' if h["n"] in by_name else nm
            h2h = (f'<h2>{L["h2h"]}</h2><p class="meta">{L["h2h_note"]}</p><table class="st">'
                   + "".join(f'<tr><td>{opp(h)}</td><td class="n"><b style="color:{"#2e7d32" if h["w"] > h["l"] else "#c62828" if h["w"] < h["l"] else "#5b6472"}">{h["w"]}–{h["l"]}</b></td></tr>' for h in hh)
                   + "</table>")
        sn = surname(p["n"]).lower()
        pn = [n for n in news if re.search(r"\b" + re.escape(sn) + r"\b", n["t"].lower())][:20]
        newsb = f'<h2>{L["news"]}</h2>' + E.news_list(pn, lang, 20) if pn else ""
        others = "".join(card(q, "") for q in players if q["t"] == p["t"] and q is not p and not q.get("x"))
        leg = f'<p><a href="../legends/{LEG[p["n"]]}.html">{L["legend"]}</a></p>' if p["n"] in LEG else ""
        hero_av = f'<div class="av"><i>{flag(p["c"]) or "🎾"}</i><b>{_e("".join(w[0] for w in p["n"].split()[:2]).upper())}</b></div>'
        X_, rk_ = LD.get(lang, LD["en"]), Q.get(f'rk_{p["t"]}') or {}
        lead_ = X_["pl1" if p["r"] == 1 else "pl"].format(n=p["n"], k=X_["k"][p["t"] == "WTA"], f=X_["f"] if p["t"] == "WTA" else "", c=country, r=p["r"], t=p["t"], p=_pts(p["p"], lang), d=_ldate(rk_.get("date"), T, lang)) if p["p"] and country and rk_.get("date") else ""
        body = (CSS + PCSS + f'<section class="hero"><div class="ph">{hero_av}<div><h1>{_e(p["n"])}</h1><p>{flag(p["c"])} {_e(country)} · {_badge(p["t"])} '
                f'{L["rank"].format(r=p["r"], p=format(p["p"], ",").replace(",", " ")) if p["p"] else (L["rank"].split(" · ")[0].format(r=p["r"]) if p["r"] else "")}</p></div></div></section>'
                + (LEAD.format(_e(lead_)) if lead_ else "") + (f'<h2>{L["id"]}</h2><table class="st">{idt}</table>' if idt else "")
                + (f'<h2>{L["pal"]}</h2><table class="st">{pal}</table>' if pal else "")
                + (f'<h3>{L["gs"]}</h3><table class="st">{gs}</table>' if gs else "")
                + seas + avis + h2h + leg + newsb
                + f'<h2>{L["others"]}</h2><div class="grid">{others}</div><p><a href="../joueurs.html">{L["all"]}</a></p><p class="meta">{L["src"]}</p>')
        rel = f'joueurs/{slug(p["n"])}.html'
        title = L["title"].format(n=p["n"], s=name)
        desc = L["desc"].format(n=p["n"], c=country or p["c"], r=p["r"])
        if not p["r"]:
            desc = re.sub(r",[^,:]*(?=\s?:)", "", desc, count=1)
        ld = [{"@type": "ProfilePage", "mainEntity": {"@type": "Person", "name": p["n"], "jobTitle": "Tennis player",
               **({"nationality": {"@type": "Country", "name": country}} if country else {}),
               **({"sameAs": [WIKI.format(p["w"])]} if p.get("w") else {})}}]
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(E.page(lang, rel, title, desc, body, "joueurs.html", ld=ld))
        urls.append(site + pre + rel)

    # index + meilleurs serveurs / relanceurs
    def top(k):
        lst = sorted(((ED[p["n"]]["s"].get(k, 0), p) for p in players if p["n"] in ED), key=lambda x: -x[0])[:6]
        return "".join(f'<tr><td>{_badge(p["t"])} <a href="joueurs/{slug(p["n"])}.html">{_who(p["n"], p["c"])}</a></td><td class="n">{v}/10</td></tr>' for v, p in lst)
    grids = "".join(f'<h2>{_badge(t)} {T["rk"].format(t=t)}</h2><div class="grid">' + "".join(card(p, "joueurs/") for p in players if p["t"] == t and not p.get("x")) + "</div>" for t in ("ATP", "WTA"))
    ex = [p for p in players if p.get("x")]
    if ex:
        grids += f'<h2>{ {"fr": "Aussi très recherchés", "es": "También muy buscados", "it": "Anche questi molto cercati"}.get(lang, "Also widely searched") }</h2><div class="grid">' + "".join(card(p, "joueurs/") for p in ex) + "</div>"
    best = (f'<div class="ggrid"><div class="gcard"><h3>🚀 {L["best_srv"]}</h3><table class="st">{top("srv")}</table></div>'
            f'<div class="gcard"><h3>🎯 {L["best_ret"]}</h3><table class="st">{top("ret")}</table></div></div><p class="meta">{L["best_note"]}</p>')
    riv = ""
    if pairs:
        riv = f'<p><a href="face-a-face.html">{L["h2h_all"]}</a></p>'
    body = CSS + PCSS + f'<section class="hero"><h1>{L["idx"]}</h1><p>{L["idx_sub"]}</p></section>{best}{riv}{grids}'
    with open(os.path.join(base_out, "joueurs.html"), "w", encoding="utf-8") as f:
        f.write(E.page(lang, "joueurs.html", f'{L["idx"]} | {name}', L["idx_sub"], body, "joueurs.html"))
    urls.append(site + pre + "joueurs.html")
    if pairs:
        def link(q):
            return f'<a href="joueurs/{slug(q["n"])}.html">{_who(q["n"], q["c"])}</a>'
        cards = "".join(f'<h2>{_badge(t)}</h2>' + "".join(f'<div class="h2h">{link(r["a"])} – {link(r["b"])}<br>{_rec_line(r, L)}</div>' for r in pairs if r["a"]["t"] == t)[:999999] for t in ("ATP", "WTA"))
        body = CSS + PCSS + f'<section class="hero"><h1>{L["h2h_title"]}</h1><p>{L["h2h_sub"]}</p></section>{cards}<p class="meta">{L["src"]}</p>'
        with open(os.path.join(base_out, "face-a-face.html"), "w", encoding="utf-8") as f:
            f.write(E.page(lang, "face-a-face.html", f'{L["h2h_title"]} | {name}', L["h2h_sub"], body, "joueurs.html"))
        urls.append(site + pre + "face-a-face.html")


if __name__ == "__main__":     # test hors ligne sur data/raw
    for tour in ("ATP", "WTA"):
        rk = parse_rankings(open(f"data/raw/{tour}_rankings.html", encoding="utf-8").read())
        print(tour, rk.get("date"), rk["list"][:3], len(rk["list"]))
        for y in (2026, 2027):
            cal = parse_season(open(f"data/raw/{y}_{tour}_Tour.html", encoding="utf-8").read(), y)
            print(" ", y, len(cal), cal[:2], cal[-2:])


# ---------------------------------------------------------------- pages de tournoi

EX = {
    "fr": {"title": "{n} {y} ({t}) : joueurs, tableau et résultats", "desc": "{n} {y} : joueurs inscrits, têtes de série, tableau du simple et résultats, tour par tour. {d}, {l}.",
           "draw": "Tableau et résultats", "players": "Joueurs inscrits", "players_w": "Joueuses inscrites", "teams": "Équipes et joueurs", "seeds": "Têtes de série",
           "nodraw": "Le tableau n'est pas encore connu. Il s'affichera ici dès sa publication, puis les résultats au fil des matchs.",
           "nolist": "La liste des inscrits n'est pas encore publiée. Elle s'affichera ici automatiquement.",
           "proj": "Têtes de série prévues d'après le classement. La liste complète s'affichera avec le tableau.", "live": "Les scores sont ajoutés après les matchs.",
           "O": {"wc": "Invitations", "pr": "Classement protégé", "q": "Issus des qualifications", "ll": "Repêchés", "alt": "Remplaçants", "nx": "Places jeunes"},
           "out": "Forfaits", "rep": "remplacé par", "hold": "Vainqueur de l'édition {y}", "rank": "Class.", "all": "Tous les joueurs du tableau", "news": "L'actu du tournoi", "tbd": "À déterminer",
           "R": {2: "Finale", 4: "Demies", 8: "Quarts", 16: "8es"}, "Rn": "{i}er tour|{i}e tour", "other": "Le tournoi {t} →", "src": "Source : Wikipédia, relu automatiquement."},
    "en": {"title": "{n} {y} ({t}): players, draw and results", "desc": "{n} {y}: entry list, seeds, singles draw and results round by round. {d}, {l}.",
           "draw": "Draw and results", "players": "Entry list", "players_w": "Entry list", "teams": "Teams and players", "seeds": "Seeds",
           "nodraw": "The draw is not out yet. It will appear here as soon as it is published, followed by the results.",
           "nolist": "The entry list is not out yet. It will appear here automatically.",
           "proj": "Projected seeds based on the rankings. The full list will appear with the draw.", "live": "Scores are added after the matches.",
           "O": {"wc": "Wildcards", "pr": "Protected ranking", "q": "Qualifiers", "ll": "Lucky losers", "alt": "Alternates", "nx": "Next Gen spots"},
           "out": "Withdrawals", "rep": "replaced by", "hold": "{y} champion", "rank": "Rank", "all": "All players in the draw", "news": "Tournament news", "tbd": "To be decided",
           "R": {2: "Final", 4: "Semis", 8: "Quarters", 16: "Last 16"}, "Rn": "Round {i}|Round {i}", "other": "The {t} event →", "src": "Source: Wikipedia, read automatically."},
    "es": {"title": "{n} {y} ({t}): jugadores, cuadro y resultados", "desc": "{n} {y}: jugadores inscritos, cabezas de serie, cuadro individual y resultados ronda a ronda. {d}, {l}.",
           "draw": "Cuadro y resultados", "players": "Jugadores inscritos", "players_w": "Jugadoras inscritas", "teams": "Equipos y jugadores", "seeds": "Cabezas de serie",
           "nodraw": "El cuadro aún no se conoce. Aparecerá aquí en cuanto se publique, y después los resultados.",
           "nolist": "La lista de inscritos aún no está publicada. Aparecerá aquí automáticamente.",
           "proj": "Cabezas de serie previstos según el ranking. La lista completa aparecerá con el cuadro.", "live": "Los resultados se añaden después de los partidos.",
           "O": {"wc": "Invitaciones", "pr": "Ranking protegido", "q": "Clasificados", "ll": "Repescados", "alt": "Suplentes", "nx": "Plazas jóvenes"},
           "out": "Bajas", "rep": "sustituido por", "hold": "Campeón de {y}", "rank": "Rank.", "all": "Todos los jugadores del cuadro", "news": "Noticias del torneo", "tbd": "Por definir",
           "R": {2: "Final", 4: "Semis", 8: "Cuartos", 16: "Octavos"}, "Rn": "{i}.ª ronda|{i}.ª ronda", "other": "El torneo {t} →", "src": "Fuente: Wikipedia, leído automáticamente."},
}
NAT = {"USA": "États-Unis|United States|Estados Unidos", "CZE": "Tchéquie|Czechia|Chequia", "CAN": "Canada|Canada|Canadá", "FRA": "France|France|Francia", "POL": "Pologne|Poland|Polonia",
       "BEL": "Belgique|Belgium|Bélgica", "GRE": "Grèce|Greece|Grecia", "ESP": "Espagne|Spain|España", "ITA": "Italie|Italy|Italia", "AUS": "Australie|Australia|Australia", "CRO": "Croatie|Croatia|Croacia",
       "GER": "Allemagne|Germany|Alemania", "ARG": "Argentine|Argentina|Argentina", "HUN": "Hongrie|Hungary|Hungría", "GBR": "Grande-Bretagne|Great Britain|Gran Bretaña", "SUI": "Suisse|Switzerland|Suiza",
       "KAZ": "Kazakhstan|Kazakhstan|Kazajistán", "DEN": "Danemark|Denmark|Dinamarca", "NOR": "Norvège|Norway|Noruega", "CHN": "Chine|China|China", "JPN": "Japon|Japan|Japón", "BRA": "Brésil|Brazil|Brasil",
       "UKR": "Ukraine|Ukraine|Ucrania", "NED": "Pays-Bas|Netherlands|Países Bajos", "SRB": "Serbie|Serbia|Serbia", "AUT": "Autriche|Austria|Austria"}
ECSS = ("<style>.mt{background:#fff;border-radius:12px;margin:8px 0;padding:4px 12px;box-shadow:0 1px 2px #0000000d}.mt div{display:flex;align-items:center;gap:8px;padding:7px 0;font-size:15px}"
        ".mt div+div{border-top:1px solid #eef0ee}.mt .p{flex:1;min-width:0}.mt .p small{color:#5b6472}.mt .w{font-weight:800}.mt .g{display:flex;gap:10px;font-variant-numeric:tabular-nums}"
        ".mt .g span{min-width:12px;text-align:center}.mt .g sup{font-size:10px;margin-left:1px}.mt .l .g{color:#5b6472}.mt a,.pl a{color:inherit}.mt .tbd{color:#5b6472}"
        ".pl{list-style:none;padding:0;margin:8px 0;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:6px}.pl li{background:#fff;border-radius:10px;padding:7px 10px;font-size:14px}.pl small{color:#5b6472}"
        ".tms{background:#fff;border-radius:14px;box-shadow:0 1px 2px #0000000d;margin:8px 0}.th,.tm>div{display:grid;grid-template-columns:1fr 1fr;gap:12px}.th{padding:8px 14px}"
        ".tm{padding:8px 14px 10px;border-top:1px solid #e3e7e3}.tm h3{margin:0 0 2px;font-size:15px}.tm ul{list-style:none;margin:0;padding:0;font-size:14px;line-height:1.3}.tm li{padding:2px 0;color:#3c4650}.tm li:first-child{font-weight:700;color:#141a1f}.tm a{color:inherit;text-decoration-color:#9bb8a6}.tm small{color:#5b6472;font-weight:400}.tm .fl{display:none}</style>")


def event_pages(E, lang, urls, base_out, news, Q):
    L, X = TX.get(lang, TX["en"]), EX.get(lang, EX["en"])
    today, li = E.NOW.date(), {"fr": 0, "en": 1, "es": 2}.get(lang, 1)
    top = PAGED
    evs = _events(Q, (today.year - 1, today.year, today.year + 1))
    os.makedirs(os.path.join(base_out, "tournois"), exist_ok=True)

    def who(p):
        w = _who(p["n"], p.get("c"))
        return f'<a href="../joueurs/{slug(p["n"])}.html">{w}</a>' if p["n"] in top else w

    def rname(size, first):
        if size in X["R"]:
            return X["R"][size]
        i = 1
        while first > size:
            first //= 2
            i += 1
        a, b = X["Rn"].split("|")
        return (a if i == 1 else b).format(i=i)

    def match(m):
        out = ""
        for p in m:
            if not p["n"]:
                out += f'<div><span class="p tbd">{X["tbd"]}</span></div>'
                continue
            g = "".join("<span>" + _e(x.split(":")[0]) + (f"<sup>{_e(x.split(':')[1])}</sup>" if ":" in x else "") + "</span>" for x in p["g"])
            done = m[0]["w"] or m[1]["w"]
            out += f'<div class="{"w" if p["w"] else "l" if done else ""}"><span class="p">{who(p)}{f" <small>({_e(p["s"])})</small>" if p["s"] else ""}{" ✓" if p["w"] else ""}</span><span class="g">{g}</span></div>'
        return f'<div class="mt">{out}</div>'

    for ev in evs:
        rel = _href(ev)
        if not rel:
            continue
        o = DRAWS[draws.key(ev, slug)]
        n, cup = _name(ev["n"], L), ev["k"] == "United Cup"
        t = "ATP + WTA" if cup else ev["t"]
        live = _d(ev["d"]) <= today <= _d(ev["e"]) and not ev.get("w")
        body = (CSS + ECSS + f'<section class="hero"><h1>{_e(n)} {ev["y"]}</h1><p>{_dates(ev, L)} · {_e(ev["l"].split(",")[0])} · {_e(_surf(ev["s"], L))}{"" if cup else " · " + _e(_cat(ev["k"], L))}</p></section>'
                + (f'<p class="meta"><span class="live">● {L["now"]}</span></p>' if live else "") + LEAD.format(_e(lead_event(ev, o, n, L, lang))))
        try:
            import watch, sys
            body += watch.link(E, sys.modules[__name__], lang, ev)
        except Exception as ex:
            print("   watch (page tournoi) :", repr(ex)[:200])
        try:                                           # « Qui va gagner ? » quand le tableau complet est connu (chances.py)
            import chances
            body += chances.card(E, lang, draws.key(ev, slug), "../")
        except Exception as ex:
            print("   chances (page tournoi) :", repr(ex)[:200])
        if ev.get("w"):
            body += f'<div class="ev"><div class="wn">🏆 <b>{who({"n": ev["w"], "c": ev.get("wc")})}</b> <small>{L["bt"]} {_who(ev["f"], ev.get("fc"))} · {_e(ev.get("sc", ""))}</small></div></div>'
        else:
            prev = next((x for x in evs if x["y"] == ev["y"] - 1 and x["t"] == ev["t"] and x["n"] == ev["n"] and x.get("w")), None)
            if prev:
                body += f'<p>🏆 {X["hold"].format(y=prev["y"])} : <b>{who({"n": prev["w"], "c": prev.get("wc")})}</b></p>'
        # tableau
        dr = o.get("draw") or []
        allp = {}
        if dr:
            first = dr[0][0]
            cur = 0
            for i, (_, ms) in enumerate(dr):
                if any(m[0]["n"] and m[1]["n"] for m in ms):
                    cur = i                            # tour le plus avancé dont une affiche est connue
            body += (f'<h2>{X["draw"]}</h2>' + (f'<p class="meta">{X["live"]}</p>' if live else "")
                     + '<div class="tabs" id="rt">' + "".join(f'<button{" class=on" if i == cur else ""} data-i="{i}">{rname(sz, first)}</button>' for i, (sz, _) in enumerate(dr)) + "</div>"
                     + "".join(f'<div class="rd" data-i="{i}"{"" if i == cur else " hidden"}>{"".join(match(m) for m in ms)}</div>' for i, (_, ms) in enumerate(dr))
                     + "<script>document.querySelectorAll('#rt button').forEach(function(b){b.onclick=function(){document.querySelectorAll('#rt button').forEach(function(x){x.classList.toggle('on',x===b)});"
                       "document.querySelectorAll('.rd').forEach(function(r){r.hidden=r.dataset.i!==b.dataset.i})}})</script>")
            for _, ms in dr:
                for m in ms:
                    for p in m:
                        if p["n"]:
                            allp.setdefault(p["n"], p)
        elif not cup:
            body += f'<h2>{X["draw"]}</h2><p class="meta">{X["nodraw"]}</p>'
        # inscrits
        if o.get("teams"):
            body += f'<h2>{X["teams"]}</h2><div class="tms"><div class="th"><span>{_badge("ATP")}</span><span>{_badge("WTA")}</span></div>'
            for tm in o["teams"]:
                nat = NAT.get(tm["c"], "|".join([tm["c"]] * 3)).split("|")[li]
                if lang == "it":
                    import italian
                    nat = italian.NAT.get(tm["c"], nat)
                col = lambda g: "<ul>" + "".join("<li>" + who(p) + (f' <small>{p["r"]}</small>' if p.get("r") else "") + "</li>" for i, p in enumerate(tm["p"]) if p.get("g", "AW"[i % 2]) == g) + "</ul>"
                body += f'<div class="tm"><h3>{flag(tm["c"])} {_e(nat)}</h3><div>{col("A")}{col("W")}</div></div>'
            body += "</div>"
        else:
            body += f'<h2>{X["players_w"] if ev["t"] == "WTA" else X["players"]}</h2>'
            sd = [p for p in o.get("seeds", []) if not p.get("x")]
            if sd:
                body += (f'<h3>{X["seeds"]}</h3>' + ("" if dr else f'<p class="meta">{X["proj"]}</p>') + f'<table class="st"><tr><th>#</th><th>{L["player_w"] if ev["t"] == "WTA" else L["player"]}</th><th class="n">{X["rank"]}</th></tr>'
                         + "".join(f'<tr><td>{p["s"]}</td><td>{who(p)}</td><td class="n">{p["r"]}</td></tr>' for p in sd) + "</table>")
            for k, lab in X["O"].items():
                ps = (o.get("other") or {}).get(k)
                if ps:
                    body += f'<h3>{lab}</h3><ul class="pl">' + "".join(f"<li>{who(p)}</li>" for p in ps) + "</ul>"
            if o.get("out"):
                body += (f'<h3>{X["out"]}</h3><ul class="pl">' + "".join(f'<li>{who(p)}' + (f' <small>{X["rep"]} {_who(p["rn"], p.get("rc"))}</small>' if p.get("rn") else "") + "</li>" for p in o["out"]) + "</ul>")
            if allp:
                body += f'<h3>{X["all"]} ({len(allp)})</h3><ul class="pl">' + "".join(f"<li>{who(allp[k])}</li>" for k in sorted(allp, key=lambda z: z.split()[-1])) + "</ul>"
            if not (sd or allp or o.get("other")):
                body += f'<p class="meta">{X["nolist"]}</p>'
        # actu : nom du tournoi ou ville
        keys = [w for w in {ev["n"].lower(), n.lower(), ev["l"].split(",")[0].split("/")[0].strip().lower()} if len(w) > 4]
        if cup:
            keys = ["united cup"]
        pn = [x for x in news if any(k in x["t"].lower() for k in keys)][:12] if _d(ev["e"]) >= today - dt.timedelta(days=7) else []
        if pn:
            body += f'<h2>{X["news"]}</h2>' + E.news_list(pn, lang, 12)
        oth = next((x for x in evs if x["y"] == ev["y"] and x["n"] == ev["n"] and x["t"] != ev["t"] and _href(x)), None)
        body += ("<p>" + (f'<a href="{_href(oth).split("/")[1]}">{X["other"].format(t=oth["t"])}</a> · ' if oth else "") + f'<a href="../calendrier.html">{L["cal_link"]}</a></p><p class="meta">{X["src"]}</p>')
        ttl = X["title"].format(n=n, y=ev["y"], t=t)
        ld = [{"@type": "SportsEvent", "name": f'{n} {ev["y"]}', "startDate": ev["d"], "endDate": ev["e"], "sport": "Tennis", "eventStatus": "https://schema.org/EventScheduled",
               "location": {"@type": "Place", "name": ev["l"], "address": ev["l"]}}]
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(E.page(lang, rel, f'{ttl} | {E.CFG["name"]}', X["desc"].format(n=n, y=ev["y"], d=t + ", " + _dates(ev, L), l=ev["l"].split(",")[0]), body, "calendrier.html", ld=ld))
        urls.append(E.CFG["site"] + E.lang_prefix(lang) + rel)


# ---------------------------------------------------------------- « Ça buzz » : joueurs et tournois les plus repris

BZ = {"fr": ("Ça buzz en ce moment", "{n} médias en parlent"), "en": ("Trending now", "{n} outlets covering it"), "es": ("Lo más comentado", "{n} medios lo cuentan")}
BCSS = ("<style>.buzz{margin:16px 0;background:#123d2a;border-radius:16px;padding:14px 16px;color:#fff}.buzz h2{margin:0 0 4px;font-size:19px;color:#d7f64a}.buzz ol{list-style:none;margin:0;padding:0;counter-reset:b}"
        ".buzz li{counter-increment:b;border-top:1px solid #ffffff1f}.buzz li:first-child{border:0}.buzz a{display:grid;grid-template-columns:22px 1fr auto;column-gap:6px;padding:9px 0;color:#fff;text-decoration:none}"
        ".buzz a:before{content:counter(b);font-weight:800;color:#d7f64a}.buzz b{font-size:15.5px}.buzz i{font-style:normal;font-size:12px;color:#d7f64a;align-self:center}"
        ".buzz a span{grid-column:2/4;font-size:14px;line-height:1.35;color:#d5e2da;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}</style>")


def _topics(E, Q, lang):
    """{nom affiché: expression à chercher dans les titres}"""
    names = [p["n"] for t in ("ATP", "WTA") for p in (Q.get(f"rk_{t}") or {}).get("list", [])]
    for o in DRAWS.values():
        names += [p["n"] for p in o.get("seeds", [])] + [p["n"] for ms in (o.get("draw") or []) for m in ms[1] for p in m if p["n"]]
        names += [p["n"] for t in o.get("teams", []) for p in t["p"]]
    try:
        names += [p["name"] for p in json.load(open(os.path.join(E.ROOT, "people.json"), encoding="utf-8")).get("legends", [])]
    except (OSError, ValueError):
        pass
    fam = {}
    for n in dict.fromkeys(names):
        fam.setdefault(E.norm(n).split()[-1], []).append(n)
    out = {}
    for last, ns in fam.items():
        for n in ns:                      # nom de famille seul s'il est unique et assez long, sinon nom complet
            out[n] = E.norm(n if len(ns) > 1 or len(last) < 5 else last)
    L = TX.get(lang, TX["en"])
    today = E.NOW.date()
    for ev in _events(Q, (today.year, today.year + 1)):
        if abs((_d(ev["d"]) - today).days) <= 40 and ev["k"] in ("United Cup", "Grand Slam", "ATP Finals", "WTA Finals", "ATP 1000", "WTA 1000"):
            out[_name(ev["n"], L)] = E.norm(_name(ev["n"], L))
    out["Six Kings Slam"] = "six kings"
    out[{"fr": "Coupe Davis", "es": "Copa Davis", "it": "Coppa Davis"}.get(lang, "Davis Cup")] = {"fr": "coupe davis", "es": "copa davis", "it": "coppa davis"}.get(lang, "davis cup")
    return out


def buzz(E, news, lang, hours=24, need=3, top=4):
    try:
        Q = update(E.DATA, True)
        recent = [(n, " " + re.sub(r"[^a-z0-9]+", " ", E.norm(n["t"])) + " ") for n in news
                  if dt.datetime.fromisoformat(n["d"]) >= E.NOW - dt.timedelta(hours=hours)]
        une = (E.headline(news)[0] or {})
        ut = " " + re.sub(r"[^a-z0-9]+", " ", E.norm(une.get("t", ""))) + " "
        found = []
        for lab, k in _topics(E, Q, lang).items():
            k = " " + re.sub(r"[^a-z0-9]+", " ", k).strip() + " "
            hit = [n for n, x in recent if k in x]
            ns = len({n["s"] for n in hit})
            if ns >= need and k not in ut:                      # le sujet « À la une » est déjà affiché juste en dessous
                fresh = sum(1 for n in hit if dt.datetime.fromisoformat(n["d"]) > E.NOW - dt.timedelta(hours=6))
                found.append((ns * 2 + fresh + len(hit) * .5, ns, lab, hit))
        li, used = "", {une.get("u")}
        shown = 0
        for _, ns, lab, hit in sorted(found, key=lambda x: (-x[0], x[2])):
            left = [n for n in hit if n["u"] not in used]
            if len(left) < 2 or shown >= top:                   # même histoire qu'un sujet déjà affiché
                continue
            n = sorted(left, key=lambda n: (len(n["t"]) > 110, -dt.datetime.fromisoformat(n["d"]).timestamp()))[0]
            used.update(x["u"] for x in hit)
            shown += 1
            ttl = re.sub(r"^(ATP|WTA|ITF)\s*>\s*", "", n["t"])
            li += f'<li><a href="{_e(n["u"])}" target="_blank" rel="noopener"><b>{_e(lab)}</b><i>{BZ.get(lang, BZ["en"])[1].format(n=ns)}</i><span>{_e(ttl)}</span></a></li>'
        more = {"fr": "📡 Le Buzz-o-mètre de la semaine ›", "en": "📡 This week's Buzz-o-meter ›", "es": "📡 El Buzzómetro de la semana ›", "it": "📡 Il Buzz-o-metro della settimana ›"}.get(lang, "")
        more = f'<p style="margin:-8px 0 0;font-weight:700"><a href="buzz.html">{more}</a></p>' if more else ""
        return BCSS + f'<section class="buzz"><h2>🔥 {BZ.get(lang, BZ["en"])[0]}</h2><ol>{li}</ol></section>{more}' if li else ""
    except Exception as ex:
        print("   buzz :", repr(ex)[:200])
        return ""
