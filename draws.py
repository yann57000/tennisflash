"""Pages de tournoi : inscrits, tableau et résultats (simple), lus dans le wikitexte de Wikipédia en anglais.

Un tournoi a une page dès 5 semaines avant son début ; elle est gardée ensuite (data/draws.json).
Les tableaux sont relus à chaque passage pendant le tournoi.
"""
import datetime as dt
import html
import json
import math
import os
import re
import urllib.parse
import urllib.request

RAW = "https://en.wikipedia.org/w/index.php?title={}&action=raw"
MON = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
MAX_GET = 40
VERSION = 2             # à augmenter quand la lecture change : tout est relu une fois


# ---------------------------------------------------------------- lecture du wikitexte

def _raw(title, ua, hop=0):
    req = urllib.request.Request(RAW.format(urllib.parse.quote(title.replace(" ", "_"), safe="")), headers={"User-Agent": ua})
    w = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    m = re.match(r"\s*#redirect\s*\[\[([^\]|#]+)", w, re.I)
    return _raw(m.group(1).strip(), ua, 1) if m and not hop else w


def strip(w):
    w = re.sub(r"<!--.*?-->", "", w, flags=re.S)
    w = re.sub(r"<ref[^>/]*/>", "", w)
    return re.sub(r"<ref[^>]*>.*?</ref>", "", w, flags=re.S)


def split_top(s, sep="|"):
    """coupe sur sep hors des [[liens]] et {{modèles}}"""
    out, cur, i, d = [], "", 0, 0
    while i < len(s):
        two = s[i:i + 2]
        if two in ("{{", "[["):
            d += 1; cur += two; i += 2; continue
        if two in ("}}", "]]"):
            d -= 1; cur += two; i += 2; continue
        if d <= 0 and s.startswith(sep, i):
            out.append(cur); cur = ""; i += len(sep); continue
        cur += s[i]; i += 1
    return out + [cur]


def template_at(w, i):
    """texte intérieur du modèle qui commence à i"""
    d, j = 0, i
    while j < len(w):
        two = w[j:j + 2]
        if two == "{{":
            d += 1; j += 2
        elif two == "}}":
            d -= 1; j += 2
            if not d:
                return w[i + 2:j - 2], j
        else:
            j += 1
    return "", len(w)


def person(c):
    """(nom, code pays) d'une cellule ou d'une puce"""
    c = re.sub(r"\{\{\s*[Ss]ort ?name\s*\|([^|{}]+)\|([^|{}]+)[^{}]*\}\}", r"[[\1 \2]]", c)
    c = re.sub(r"\{\{\s*(?:ill|interlanguage link|ill-wd)\s*\|([^|{}=]+)[^{}]*\}\}", r"[[\1]]", c, flags=re.I)      # joueur sans page en anglais
    m = re.search(r"\{\{\s*[Ff]lag[^{}|]*\|\s*([A-Z]{3})\b", c) or re.search(r"\{\{\s*([A-Z]{3})\s*(?:\|[^{}]*)?\}\}", c)
    code = m.group(1) if m else ""
    m = next((x for x in re.finditer(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]", c) if not re.match(r"\s*(File|Image|Category):", x.group(1), re.I)), None)
    if m:
        n = m.group(1).split("#")[0].replace("_", " ")
        n = re.sub(r"\s*\([^)]*\)", "", n).strip()
    else:
        n = re.sub(r"\{\{\s*(?:nowrap|nobr)\s*\|([^{}]*)\}\}", r"\1", c)
        n = re.sub(r"\{\{[^{}]*\}\}|<[^>]+>|'{2,}", "", n)
        n = html.unescape(n).replace("\xa0", " ").strip(" *#:")
    return html.unescape(n), code


def score(c):
    """« '''7<sup>7</sup>''' » -> « 7:7 »"""
    c = re.sub(r"\{\{\s*(?:nowrap|sup)\s*\|([^{}]*)\}\}", r"\1", c)
    c = re.sub(r"<sup>\s*'*(\w+)'*\s*</sup>", r":\1", c)
    return re.sub(r"<[^>]+>|'{2,}|&nbsp;|\s|\{\{[^{}]*\}\}", "", c)[:8]


def one_bracket(body, size):
    P = {}
    for x in split_top(body)[1:]:
        k, _, v = x.partition("=")
        P[k.strip()] = v.strip()
    get = lambda r, f, n, suf="": next((P[k] for k in (f"RD{r}-{f}{n:02d}{suf}", f"RD{r}-{f}{n}{suf}") if P.get(k)), "")
    rounds = []
    for r in range(1, int(math.log2(size)) + 1):
        ms = []
        for i in range(1, size // 2 ** (r - 1) + 1, 2):
            side = []
            for n in (i, i + 1):
                t = get(r, "team", n)
                nm, code = person(t)
                bye = nm.lower() == "bye"
                if nm.lower() in ("bye", "tbd", "tba"):
                    nm = ""
                sets = [score(get(r, "score", n, f"-{s}")) for s in range(1, 6)] if nm else []
                while sets and not sets[-1]:
                    sets.pop()
                side.append({"n": nm, "c": code, "s": re.sub(r"<[^>]+>|'{2,}|&nbsp;|\{\{[^{}]*\}\}", "", get(r, "seed", n)).strip()[:6], "g": sets, "w": int("'''" in t), **({"b": 1} if bye else {})})
            ms.append(side)
        rounds.append(ms)
    return rounds


def parse_draw(w):
    """-> [[nombre de joueurs du tour, [match, …]], …] du premier tour à la finale"""
    return parse_draw_full(w)[0]


def parse_draw_full(w):
    """-> (tours comme parse_draw, places du 1er tour dans l'ordre du tableau)
    places : [{"n", "c", "s"} ou {"b": 1} (exempt) ou {"n": ""} (pas encore connu)], une par place, exempts compris :
    c'est ce qui permet de rejouer tout le tableau (chances de titre)."""
    w = strip(w)
    found = [(m.start(), int(m.group(1))) for m in re.finditer(r"\{\{\s*(\d+)[ -]?TeamBracket", w)]
    if not found:
        return [], []
    q = re.search(r"\n==+\s*Qualif[^\n]*==", w[found[0][0]:])
    if q:
        found = [f for f in found if f[0] < found[0][0] + q.start()]
    br = [(s, one_bracket(template_at(w, i)[0], s)) for i, s in found if s in (2, 4, 8, 16, 32, 64, 128)]
    if not br:
        return [], []
    out = {}
    F, fin = br[0]
    rest = [b for b in br[1:] if b[0] == br[1][0]] if len(br) > 1 else []
    if rest:
        total = rest[0][0] * len(rest)
        for r in range(len(rest[0][1])):
            size = total // 2 ** r
            if size > F:
                out[size] = [m for _, b in rest for m in b[r]]
    for r, ms in enumerate(fin):
        out[F // 2 ** r] = ms
    res = []
    order = sorted(out, reverse=True)
    slots = []
    if order and len(out[order[0]]) * 2 == order[0]:
        nxt2 = out.get(order[1]) if len(order) > 1 else None
        for i, m in enumerate(out[order[0]]):
            q = nxt2[i // 2][i % 2] if nxt2 and len(nxt2) * 2 == len(out[order[0]]) else None
            if not (m[0]["n"] or m[1]["n"]) and q and q["n"] and not any(q["n"] == x["n"] for x in m):
                # modèle « -Byes » : l'exempt n'apparaît qu'au 2e tour
                slots += [{"n": q["n"], "c": q["c"], "s": q["s"]}, {"b": 1}]
                continue
            for p in m:
                slots.append({"b": 1} if p.get("b") else {"n": p["n"], "c": p["c"], "s": p["s"]})
    for k, size in enumerate(order):
        nxt = {p["n"] for m in out.get(order[k + 1], []) for p in m if p["n"]} if k + 1 < len(order) else set()
        ms = []
        for m in out[size]:
            if not (m[0]["n"] or m[1]["n"]):
                continue                                    # exempté ou pas encore connu
            if m[0]["n"] and m[1]["n"] and not (m[0]["w"] or m[1]["w"]):
                for p in m:
                    p["w"] = int(p["n"] in nxt)
            if m[0]["w"] and m[1]["w"]:
                m[0]["w"] = m[1]["w"] = 0
            ms.append(m)
        if ms:
            res.append([size, ms])
    return res, slots


def section(w, tour):
    """partie de la page du tournoi qui concerne le simple du circuit demandé"""
    parts = re.split(r"\n(?===[^=])", "\n" + w)
    sing = [p for p in parts if re.match(r"==[^=\n]*singles", p, re.I)]
    pat = r"==[^=\n]*(ATP|\bMen)" if tour == "ATP" else r"==[^=\n]*(WTA|Women)"
    own = [p for p in sing if re.match(pat, p, re.I)]
    if own:
        return own[0]
    other = r"==[^=\n]*(WTA|Women)" if tour == "ATP" else r"==[^=\n]*(ATP|\bMen)"
    sing = [p for p in sing if not re.match(other, p, re.I)]
    return sing[0] if sing else ""


def table_rows(t):
    rows = []
    for r in re.split(r"\n\|-[^\n]*", t):
        cells = []
        for ln in re.split(r"\n(?=[|!])", "\n" + r):
            ln = ln.strip()
            if not ln or ln[0] not in "|!" or ln[:2] in ("|}", "|+"):
                continue
            for c in split_top(ln[1:].replace("!!", "||") if ln[0] == "!" else ln[1:], "||"):
                cells.append(split_top(c)[-1].strip())
        if cells:
            rows.append(cells)
    return rows


OTHER = [("wc", r"wild ?cards?"), ("pr", r"protected|special ranking"), ("q", r"qualifying|qualifiers?"), ("ll", r"lucky losers?"), ("alt", r"alternates?"), ("nx", r"next ?gen|accelerator|junior")]


def parse_entries(w, tour):
    w = section(strip(w), tour)
    out = {"seeds": [], "other": {}, "out": []}
    if not w:
        return out
    for i in [m.start() for m in re.finditer(r"\{\|", w)]:
        t = w[i:w.find("\n|}", i)]
        rows = table_rows(t)
        if not rows:
            continue
        head = [re.sub(r"\W", "", re.sub(r"<[^>]+>.*", "", c)).lower() for c in rows[0]]
        pi = next((k for k, h in enumerate(head) if h.startswith("player")), None)
        si = next((k for k, h in enumerate(head) if h.startswith("seed")), None)
        ri = next((k for k, h in enumerate(head) if h.startswith("rank")), None)
        ptk = next((k for k, h in enumerate(head) if h.startswith("points")), None)     # Grands Chelems : « Points before »
        if pi is None or si is None:
            continue
        for r in rows[1:]:
            if len(r) <= max(pi, si):
                continue
            n, c = person(r[pi])
            c = c or person(r[0])[1]
            num = lambda k: (re.findall(r"\d+", re.sub(r"\{\{\s*\w+\s*\|", "", r[k])) or [""])[0] if k is not None and k < len(r) else ""
            if n and num(si):
                sd = {"s": int(num(si)), "n": n, "c": c, "r": num(ri), "x": int(bool(re.search(r"<s>|<del>|\{\{s\|", r[pi])))}
                pts = re.sub(r"[,.\s]", "", re.sub(r"<[^>]+>|\{\{[^{}]*\}\}|'{2,}", "", r[ptk])) if ptk is not None and ptk < len(r) else ""
                if pts.isdigit() and 10 <= int(pts) <= 30000:
                    sd["p"] = int(pts)
                out["seeds"].append(sd)
        break
    cur, drop = None, False
    for ln in w.split("\n"):
        low = re.sub(r"'{2,}", "", ln).lower()
        if ln.startswith("="):
            drop = bool(re.search(r"withdraw", low))
            cur = None
        elif ln.startswith("*") and not ln.startswith("**"):
            n, c = person(ln)
            if not n:
                continue
            if drop:
                m = re.split(r"replaced by", ln, maxsplit=1)
                n, c = person(m[0])
                rep = person(m[1]) if len(m) > 1 else ("", "")
                out["out"].append({"n": n, "c": c, "rn": rep[0], "rc": rep[1]})
            elif cur:
                out["other"].setdefault(cur, []).append({"n": n, "c": c})
        elif re.search(r"received|entered|entry", low) and not ln.startswith(("{", "|")):
            cur = next((k for k, p in OTHER if re.search(p, low)), None)
        elif re.search(r"withdr", low) and ":" in low:
            drop = True
    return out


def parse_teams(w):
    """United Cup : équipes qualifiées et leurs joueurs"""
    best = []
    w = strip(w)
    for i in [m.start() for m in re.finditer(r"\{\|", w)]:
        out = []
        for r in table_rows(w[i:w.find("\n|}", i)]):
            code = next((person(c)[1] for c in r if person(c)[1]), "") or next((c for c in r if re.fullmatch(r"[A-Z]{3}", c)), "")
            i0 = next((k for k, c in enumerate(r) if k > 1 and " " in person(c)[0] and re.search(r"\[\[|[Ss]ort ?name", c)
                       and not re.search(r"\bCup\b|\bteam\b|\d{4}|Arena|File:", c.split("]]")[0])), None)
            pl = []
            # colonnes : n°1 ATP, class., n°1 WTA, class., n°2 ATP, n°2 WTA, double ATP, double WTA
            for off, g, ro in ((0, "A", 1), (2, "W", 3), (4, "A", 0), (5, "W", 0), (6, "A", 0), (7, "W", 0)) if i0 is not None else ():
                n = person(r[i0 + off])[0] if i0 + off < len(r) else ""
                if len(n) < 4 or not re.search(r"[^\W\d]", n):
                    continue
                rk = re.search(r"\d{1,4}", re.sub(r"\{\{[^{}|]*\|", "", r[i0 + ro])) if ro and i0 + ro < len(r) else None
                pl.append({"n": n, "r": rk.group(0) if rk else "", "g": g})
            if code and len(pl) >= 3:
                out.append({"c": code, "p": pl})
        if len(out) > len(best):
            best = out
    return best


def parse_dates(w, year):
    m = re.search(r"\n\s*\|\s*date\s*=\s*([^\n]+)", strip(w))
    if not m:
        return None
    t = re.sub(r"&nbsp;|\{\{[^{}]*\}\}", " ", m.group(1))
    a = re.search(r"(\d{1,2})\s*([A-Z][a-z]+)?\s*(?:\d{4})?\s*[–—-]\s*(\d{1,2})\s+([A-Z][a-z]+)", t)
    if not a or a.group(4) not in MON or (a.group(2) and a.group(2) not in MON):
        return None
    m2 = MON[a.group(4)]
    m1 = MON.get(a.group(2) or "", m2)
    try:
        return dt.date(year - (m1 > m2), m1, int(a.group(1))), dt.date(year, m2, int(a.group(3)))
    except ValueError:
        return None


# ---------------------------------------------------------------- mise à jour

def key(ev, slug):
    return f'{ev["y"]}-{slug(ev["n"])}-{ev["t"].lower()}'


def update(data_dir, evs, today, offline, slug, ua):
    path = os.path.join(data_dir, "draws.json")
    try:
        cur = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    if offline:
        return cur
    now = dt.datetime.now(dt.timezone.utc)
    D = dt.date.fromisoformat
    todo = []
    for ev in evs:
        a, b = D(ev["d"]), D(ev["e"])
        k = key(ev, slug)
        o = cur.get(k) or {}
        if not ev.get("pg") or a > today + dt.timedelta(days=35) or b < today - dt.timedelta(days=60):
            continue
        near = a - dt.timedelta(days=4) <= today <= b + dt.timedelta(days=2)
        wait = 0.2 if near else 6 if a > today else 24 * 30
        if ev["k"] == "United Cup" and (not o.get("teams") or any("g" not in p for t in o["teams"] for p in t["p"])):
            wait = 0
        if o.get("v") == VERSION and o.get("ts") and now - dt.datetime.fromisoformat(o["ts"]) < dt.timedelta(hours=wait):
            continue
        todo.append((not near, a < today, a, k, ev))
    cache, n = {}, 0

    def get(title):
        nonlocal n
        if title not in cache:
            n += 1
            try:
                cache[title] = _raw(title, ua)
            except Exception as ex:
                cache[title] = ""
                if "404" not in str(ex):
                    print("   tournoi", title, ex)
        return cache[title]

    for _, _, a, k, ev in sorted(todo, key=lambda x: x[:4]):
        if n >= MAX_GET:
            break
        o = dict(cur.get(k) or {})
        try:
            main = get(ev["pg"])
            if main:
                if ev["k"] == "United Cup":
                    o["teams"] = parse_teams(main) or o.get("teams", [])
                    if not o["teams"]:
                        i = main.find("Shelton")
                        print("   équipes non lues :", repr(main[max(0, i - 900):i + 900]))
                en = parse_entries(main, ev["t"])
                if en["seeds"] or en["other"]:
                    o.update(en)
                dd = parse_dates(main, ev["y"])
                if dd and abs((dd[0] - a).days) <= 7 and 0 <= (dd[1] - dd[0]).days <= 21:
                    o["d"], o["e"] = dd[0].isoformat(), dd[1].isoformat()
            names = [ev["ds"]] if ev.get("ds") else [ev["pg"] + (" – Men's singles" if ev["t"] == "ATP" else " – Women's singles"), ev["pg"] + " – Singles"]
            if ev["k"] != "United Cup":
                for t in names:
                    dr, sl = parse_draw_full(get(t))
                    if dr:
                        o["draw"] = dr
                        if sl:
                            o["slots"] = sl
                        break
            print(f'   tournoi {k} : {len(o.get("seeds", []))} têtes de série, {len(o.get("teams", []))} équipes, tours {[(s, len(m)) for s, m in o.get("draw", [])]}')
        except Exception as ex:
            print("   tournoi", k, repr(ex)[:200])
        o["ts"], o["v"] = now.isoformat(), VERSION
        cur[k] = o
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cur, f, ensure_ascii=False, separators=(",", ":"))
    return cur
