"""Robot réseaux sociaux (Facebook + Instagram, API officielle Meta, gratuit).

3 publications par jour, des formats qui font réagir : Le saviez-vous ?, Légende du jour, Qui est le meilleur ?,
Quiz, Résultats, Ton prono, Match de légende, Polémique, Classement, Notre note…
Chaque publication = une affiche 1080×1350 + un Reel, une question pour les commentaires et un lien vers la bonne page du site.

1. Pendant la construction du site : prepare(E, news) dessine la publication du créneau dans _site/social/.
2. Après la mise en ligne : `python social.py` publie, seulement si les secrets FB_PAGE_TOKEN, FB_PAGE_ID (et IG_USER_ID) existent.
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
SC = CFG.get("social", {})
LANG = SC.get("lang", CFG["langs"][0])
SITE = CFG["site"]
PRE = "" if LANG == CFG["langs"][0] else LANG + "/"
STATE = os.path.join(ROOT, "data", "social.json")
FONTS = os.path.join(ROOT, "fonts")
PARIS = ZoneInfo("Europe/Paris")
SLOTS = [("matin", 8.0, 11.5), ("midi", 13.0, 16.0), ("soir", 19.5, 23.0)]   # heures de Paris ; soir après la publication des pronos du lendemain (vers 19h40-20h)


def now_paris():
    return dt.datetime.now(PARIS)
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍\U0001F1E6-\U0001F1FF]+")


def load(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def sections(page):
    """pages/<lang>/x.html -> [(titre h2, premier paragraphe)]"""
    try:
        raw = open(os.path.join(ROOT, "pages", LANG, page), encoding="utf-8").read()
    except OSError:
        return []
    out = []
    for m in re.finditer(r"<h2[^>]*>(.*?)</h2>\s*<p>(.*?)</p>", raw, re.S):
        out.append((txt(m.group(1)), txt(m.group(2))))
    return out


def first_sentences(s, n=2, limit=260):
    parts = re.split(r"(?<=[.!?])\s+", s)
    out = ""
    for p in parts[:n]:
        if len(out) + len(p) > limit and out:
            break
        out = (out + " " + p).strip()
    return out


# ---------------------------------------------------------------- dessin
def _font(w, size, disp=False):
    from PIL import ImageFont
    f = f"InterDisplay-{w}.otf" if disp else f"Inter-{w}.otf"
    if not os.path.exists(os.path.join(FONTS, f)):
        f = "Inter-SemiBold.otf"
    return ImageFont.truetype(os.path.join(FONTS, f), size)


def _wrap(d, text, font, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


C = CFG["colors"]
BG, BG2, ACC = hexrgb(C["bg"]), hexrgb(C["bg2"]), hexrgb(C["accent"])
STRIPE = [hexrgb(x) for x in CFG.get("stripe", [])] or [ACC]
W, H = 1080, 1350


def _frame(kind, sub):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for y in range(H):                      # dégradé
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(BG[i] * (1 - t) + BG2[i] * t) for i in range(3)))
    # motif géométrique discret
    mot = tuple(min(255, int(c * 1.18) + 6) for c in BG2)
    for yy in range(160, H - 140, 90):
        for xx in range(-45 + (yy // 90 % 2) * 45, W, 90):
            d.polygon([(xx, yy), (xx + 22, yy - 22), (xx + 44, yy), (xx + 22, yy + 22)], outline=mot)
    n = len(STRIPE)
    for i, col in enumerate(STRIPE):
        d.rectangle((i * W // n, 0, (i + 1) * W // n, 16), fill=col)
    a, b = CFG.get("logo_txt", [CFG["name"], ""])
    f = _font("ExtraBold", 50)
    d.text((70, 58), a, font=f, fill="white")
    d.text((70 + d.textlength(a, font=f), 58), b, font=f, fill=ACC)
    fs = _font("SemiBold", 30)
    d.text((W - 70 - d.textlength(sub, font=fs), 72), sub, font=fs, fill=(220, 228, 240))
    # pastille du format
    fk = _font("ExtraBold", 34)
    kw = d.textlength(kind, font=fk)
    d.rounded_rectangle((66, 150, 66 + kw + 44, 206), 28, fill=ACC)
    d.text((88, 158), kind, font=fk, fill=BG)
    # bas
    d.rectangle((0, H - 118, W, H), fill=ACC)
    for i, col in enumerate(STRIPE):
        d.rectangle((i * W // n, H - 126, (i + 1) * W // n, H - 118), fill=col)
    host = SITE.split("//")[1].strip("/")
    d.text((70, H - 90), host, font=_font("ExtraBold", 44), fill=BG)
    return im, d


def _fit(d, text, width, maxh, sizes, weight="Black", disp=True, gap=1.12):
    for s in sizes:
        f = _font(weight, s, disp)
        lines = _wrap(d, text, f, width)
        if len(lines) * s * gap <= maxh:
            return f, lines, s
    f = _font(weight, sizes[-1], disp)
    return f, _wrap(d, text, f, width)[: int(maxh // (sizes[-1] * gap))], sizes[-1]


def _question(d, q):
    f, lines, s = _fit(d, q, W - 200, 120, (40, 34, 30), "ExtraBold", False)
    h = len(lines) * s * 1.2 + 44
    y0 = H - 150 - h
    d.rounded_rectangle((60, y0, W - 60, H - 150), 26, fill="white")
    for i, l in enumerate(lines):
        d.text((96, y0 + 22 + i * s * 1.2), l, font=f, fill=BG)
    return y0


def draw_card(kind, sub, head, body, q, path, big=None):
    im, d = _frame(kind, sub)
    top = 250
    if big:                                   # gros chiffre (J-196, n°1…)
        fb = _font("Black", 220, True)
        d.text((66, top - 30), big, font=fb, fill=ACC)
        top += 230
    qy = _question(d, q)
    fh, lh, sh = _fit(d, head, W - 140, 330 if not big else 220, (96, 84, 72, 62, 54))
    for i, l in enumerate(lh):
        d.text((66, top + i * sh * 1.08), l, font=fh, fill="white")
    y = top + len(lh) * sh * 1.08 + 30
    d.rectangle((70, y, 190, y + 10), fill=ACC)
    y += 44
    if body:
        avail = qy - 30 - y
        if isinstance(body, list):
            for size in (50, 46, 42, 38, 34):
                fbd = _font("SemiBold", size)
                need = sum(len(_wrap(d, b, fbd, W - 190)) * size * 1.26 + 22 for b in body)
                if need <= avail:
                    break
            lh_ = size * 1.26
            for b in body:
                ls = _wrap(d, b, fbd, W - 190)
                if y + len(ls) * lh_ > qy - 30:
                    break
                d.ellipse((74, y + size * 0.4, 92, y + size * 0.4 + 18), fill=ACC)
                for j, l in enumerate(ls):
                    d.text((112, y + j * lh_), l, font=fbd, fill="white")
                y += len(ls) * lh_ + 22
        else:
            fbd, lb, sb = _fit(d, body, W - 140, avail, (44, 40, 36, 32), "SemiBold", False, 1.3)
            for i, l in enumerate(lb):
                d.text((70, y + i * sb * 1.3), l, font=fbd, fill=(232, 238, 246))
    im.save(path)


def draw_duel(kind, sub, a, b, q, path):
    im, d = _frame(kind, sub)
    qy = _question(d, q)
    top, mid = 250, W // 2
    for k, (p, x0) in enumerate(((a, 60), (b, mid + 20))):
        d.rounded_rectangle((x0, top, x0 + mid - 80, qy - 40), 28, fill=tuple(min(255, c + 22) for c in BG2))
        d.text((x0 + 26, top + 20), str(k + 1), font=_font("Black", 120, True), fill=ACC)
        fn, ln, sn = _fit(d, p["name"], mid - 140, 190, (64, 56, 48, 42))
        for i, l in enumerate(ln):
            d.text((x0 + 26, top + 170 + i * sn * 1.08), l, font=fn, fill="white")
        y = top + 170 + len(ln) * sn * 1.08 + 16
        d.text((x0 + 26, y), p.get("sub", ""), font=_font("SemiBold", 28), fill=ACC)
        y += 56
        fl = _font("SemiBold", 30)
        for line in p.get("lines", [])[:4]:
            ls = _wrap(d, line, fl, mid - 150)
            if y + len(ls) * 38 > qy - 60:
                break
            for j, l in enumerate(ls):
                d.text((x0 + 26, y + j * 38), l, font=fl, fill=(232, 238, 246))
            y += len(ls) * 38 + 14
    fv = _font("Black", 70, True)
    cy = qy - 130
    d.ellipse((mid - 62, cy - 62, mid + 62, cy + 62), fill=ACC)
    d.text((mid - d.textlength("VS", font=fv) / 2, cy - 42), "VS", font=fv, fill=BG)
    im.save(path)


def draw_table(kind, sub, head, rows, q, path, first=True, maxrh=84):
    """rows : [(gauche, droite)]"""
    im, d = _frame(kind, sub)
    qy = _question(d, q)
    fh, lh, sh = _fit(d, head, W - 140, 200, (84, 72, 62, 54))
    for i, l in enumerate(lh):
        d.text((66, 250 + i * sh * 1.08), l, font=fh, fill="white")
    y = 250 + len(lh) * sh * 1.08 + 40
    n = max(1, len(rows))
    rh = min(maxrh, int((qy - 30 - y) / n))
    fr = _font("ExtraBold", int(rh * 0.46))
    for i, (l, r) in enumerate(rows):
        yy = y + i * rh
        d.rounded_rectangle((60, yy, W - 60, yy + rh - 10), 18, fill="white" if i == 0 and first else tuple(min(255, c + 22) for c in BG2))
        col = BG if i == 0 and first else (255, 255, 255)
        d.text((90, yy + rh * 0.18), l, font=fr, fill=col)
        d.text((W - 90 - d.textlength(r, font=fr), yy + rh * 0.18), r, font=fr, fill=BG if i == 0 and first else ACC)
    im.save(path)


def draw_bars(kind, sub, head, bars, q, path):
    """Notre note : [(libellé, note sur 10)]"""
    im, d = _frame(kind, sub)
    qy = _question(d, q)
    fh, lh, sh = _fit(d, head, W - 140, 200, (90, 78, 66))
    for i, l in enumerate(lh):
        d.text((66, 250 + i * sh * 1.08), l, font=fh, fill="white")
    y = 250 + len(lh) * sh * 1.08 + 50
    step = min(110, (qy - 40 - y) // max(1, len(bars)))
    fl, fn = _font("ExtraBold", 40), _font("Black", 54, True)
    for i, (lab, v) in enumerate(bars):
        yy = y + i * step
        d.text((70, yy), lab, font=fl, fill="white")
        d.rounded_rectangle((420, yy + 10, 900, yy + 42), 16, fill=tuple(min(255, c + 30) for c in BG2))
        d.rounded_rectangle((420, yy + 10, 420 + 48 * v, yy + 42), 16, fill=ACC)
        d.text((930, yy - 4), str(v), font=fn, fill=ACC)
    im.save(path)


def make_reel(png, mp4, secs=12):
    if not shutil.which("ffmpeg"):
        return False
    fr = secs * 30
    vf = (f"[0:v]scale=1080:1350,zoompan=z='min(zoom+0.0005,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1350:fps=30,"
          f"pad=1080:1920:0:285:color=0x{C['bg'].lstrip('#')},format=yuv420p[v]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", vf, "-map", "[v]", "-map", "1:a", "-t", str(secs), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
           "-c:a", "aac", "-b:a", "64k", "-shortest", "-movflags", "+faststart", mp4]
    try:
        subprocess.run(cmd, check=True, timeout=180)
        return os.path.exists(mp4)
    except Exception as ex:
        print("   social : reel impossible", ex)
        return False


# ---------------------------------------------------------------- formats (contenu)
def pick(lst, salt=0):
    if not lst:
        return None
    n = dt.date.today().toordinal() * 7 + salt
    return lst[n % len(lst)]


def people():
    P = load(os.path.join(ROOT, "people.json"), {})
    return P.get("legends", []), P.get("stars", [])


def F_legende(ctx):
    leg, _ = people()
    p = pick(leg, 1)
    if not p:
        return None
    era = p["era"][LANG] if isinstance(p.get("era"), dict) else p.get("era", "")
    grp = p["country"][LANG]
    return {"kind": SC.get("t_legende", "LÉGENDE DU JOUR"), "draw": "card", "head": p["name"],
            "body": [first_sentences(p["why"][LANG], 1, 170)] + p["palmares"][LANG][:3],
            "q": SC.get("q_legende", "Dans ton top 5 de tous les temps ? Réponds OUI ou NON 👇"),
            "cap": f"🏆 {p['name']} — {grp} · {era}\n\n{first_sentences(p['why'][LANG], 3, 420)}",
            "link": f"legends/{p['slug']}.html"}


def F_duel(ctx):
    leg, _ = people()
    by = {}
    for p in leg:
        by.setdefault(p["country"][LANG], []).append(p)
    groups = [g for g in by.values() if len(g) >= 2]
    g = pick(groups, 2)
    if not g:
        return None
    i = (dt.date.today().toordinal() // 3) % len(g)
    a, b = g[i], g[(i + 1 + dt.date.today().toordinal() % (len(g) - 1)) % len(g)]
    if a is b:
        b = g[(i + 1) % len(g)]
    mk = lambda p: {"name": p["name"], "sub": p["era"][LANG] if isinstance(p.get("era"), dict) else p.get("era", ""), "lines": p["palmares"][LANG][:3]}
    q = SC.get("q_duel", "Qui est le plus grand ? Commente 1 ou 2 👇")
    return {"kind": SC.get("t_duel", "QUI EST LE MEILLEUR ?"), "draw": "duel", "a": mk(a), "b": mk(b), "q": q,
            "cap": f"🥊 {a['name']} ou {b['name']} ?\n\n1️⃣ {a['name']}\n2️⃣ {b['name']}\n\nLes deux fiches complètes sont sur le site.",
            "link": f"legends/{a['slug']}.html"}


def F_star(ctx):
    _, st = people()
    p = pick(st, 3)
    if not p:
        return None
    return {"kind": SC.get("t_star", "LA STAR À SUIVRE"), "draw": "card", "head": p["name"],
            "body": [f"{p['country'][LANG]} · {p['role'][LANG]}"] + p.get("keys", {}).get(LANG, [])[:3],
            "q": SC.get("q_star", "Va-t-il marquer la compétition ? Ta note sur 10 👇"),
            "cap": f"⭐ {p['name']} ({p['country'][LANG]})\n\n{first_sentences(p['bio'][LANG], 3, 420)}",
            "link": f"stars/{p['slug']}.html"}


def F_page(page, kind, q, emoji, salt):
    def f(ctx):
        s = pick(sections(page), salt)
        if not s:
            return None
        head = re.sub(r"^\d+\.\s*", "", s[0])
        return {"kind": kind, "draw": "card", "head": head, "body": s[1], "q": q,
                "cap": f"{emoji} {head}\n\n{s[1]}", "link": page}
    return f


def F_savez_teams(ctx):
    T = load(os.path.join(ROOT, "teams.json"), {})
    items = [(k, v) for k, v in T.items() if v.get("nick_why")]
    kv = pick(items, 4)
    if not kv:
        return None
    k, v = kv
    nick = v["nick"][LANG]
    name = next((c.get(LANG, c["en"]) for c in CFG.get("countries", []) if c["k"] == k), k)
    head = SC.get("savez_team", "Pourquoi « {nick} » ?").format(nick=nick, pays=name)
    return {"kind": SC.get("t_savez", "LE SAVIEZ-VOUS ?"), "draw": "card", "head": head, "body": v["nick_why"][LANG],
            "q": SC.get("q_savez", "Tu le savais ? Réponds OUI ou NON en commentaire 👇"),
            "cap": f"💡 {head}\n\n{v['nick_why'][LANG]}", "link": f"pays/{k}.html"}


def F_savez_legend(ctx):
    leg, _ = people()
    p = pick(leg, 5)
    if not p:
        return None
    s = re.split(r"(?<=[.!?])\s+", p["why"][LANG])
    fact = s[1] if len(s) > 1 else s[0]
    return {"kind": SC.get("t_savez", "LE SAVIEZ-VOUS ?"), "draw": "card", "head": p["name"], "body": fact,
            "q": SC.get("q_savez", "Tu le savais ? Réponds OUI ou NON en commentaire 👇"),
            "cap": f"💡 {p['name']}\n\n{fact}", "link": f"legends/{p['slug']}.html"}


def F_quiz(ctx):
    T = load(os.path.join(ROOT, "teams.json"), {})
    cn = {c["k"]: c.get(LANG, c["en"]) for c in CFG.get("countries", [])}
    won = [(k, v["titles"]) for k, v in T.items() if v.get("titles") and k in cn]
    if len(won) < 3:
        return None
    n = dt.date.today().toordinal()
    kind = n % 2
    import random
    rnd = random.Random(n)
    if kind == 0:                                   # combien de titres ?
        k, t = won[n % len(won)]
        good = len(t)
        opts = sorted({good, good + 1, max(1, good - 1) if good > 1 else good + 2})
        head = SC.get("quiz_n", "Combien de CAN a gagné : {pays} ?").format(pays=cn[k])
    else:                                           # première victoire
        k, t = won[n % len(won)]
        good = min(t)
        opts = sorted({good, good + rnd.choice([2, 4, 6]), good - rnd.choice([2, 4, 6])})
        head = SC.get("quiz_y", "En quelle année {pays} a gagné sa première CAN ?").format(pays=cn[k])
    letters = "ABC"
    body = [f"{letters[i]}. {o}" for i, o in enumerate(opts)]
    return {"kind": "QUIZ", "draw": "table", "head": head, "rows": [(b, "") for b in body], "first": False, "maxrh": 150,
            "q": SC.get("q_quiz", "Réponds A, B ou C en commentaire 👇"),
            "cap": f"🧠 QUIZ — {head}\n\n" + "\n".join(body) + "\n\n" + SC.get("quiz_ans", "La réponse est sur la fiche du pays 👇"),
            "link": f"pays/{k}.html"}


def F_countdown(ctx):
    cd = CFG.get("countdown")
    if not cd:
        return None
    t = dt.datetime.fromisoformat(cd["date"] if isinstance(cd, dict) else cd)
    days = (t - dt.datetime.now(t.tzinfo)).days
    if days < 0:
        return None
    return {"kind": SC.get("t_cd", "COMPTE À REBOURS"), "draw": "card", "big": f"J-{days}", "head": SC.get("cd_head", "La CAN 2027 approche"),
            "body": SC.get("cd_body", ""), "q": SC.get("q_cd", "Qui va gagner la CAN 2027 ? Ton favori en commentaire 👇"),
            "cap": f"⏳ J-{days} " + SC.get("cd_cap", ""), "link": "guide.html"}


def F_une(ctx):
    n, k = ctx.get("une") or (None, 0)
    if not n:
        return None
    return {"kind": SC.get("t_une", "ON EN PARLE"), "draw": "card", "head": n["t"], "body": SC.get("une_body", "{k} médias en parlent").format(k=k),
            "q": SC.get("q_une", "Ton avis ? Réponds en commentaire 👇"), "cap": f"🔥 {n['t']}", "link": ""}


# --- CanFoot : éliminatoires
def _quals():
    try:
        import quals
        return quals, load(os.path.join(ROOT, "data", "quals.json"), {})
    except Exception:
        return None, {}


def F_resultats(ctx):
    qm, Q = _quals()
    if not qm:
        return None
    now = dt.datetime.now(dt.timezone.utc)
    ms = [m for g in Q.get("groups", {}).values() for m in g.get("matches", []) if m.get("hs") is not None
          and now - dt.timedelta(days=2) <= dt.datetime.fromisoformat(m["date"]) <= now]
    if not ms:
        return None
    nm = lambda x: qm.TEAMS.get(x, (x,))[0] if LANG == "fr" else x
    rows = [(f"{nm(m['home'])} – {nm(m['away'])}", f"{m['hs']}-{m['as']}") for m in sorted(ms, key=lambda m: m["date"])][-8:]
    return {"kind": "RÉSULTATS", "draw": "table", "head": SC.get("res_head", "Éliminatoires CAN 2027"), "rows": rows,
            "q": SC.get("q_res", "Quel résultat t'a le plus surpris ? 👇"),
            "cap": "📊 " + SC.get("res_head", "Éliminatoires CAN 2027") + "\n\n" + "\n".join(f"• {a} {b}" for a, b in rows), "link": "eliminatoires.html"}


def F_prono(ctx):
    qm, Q = _quals()
    if not qm:
        return None
    now = dt.datetime.now(dt.timezone.utc)
    ms = [m for g in Q.get("groups", {}).values() for m in g.get("matches", []) if m.get("hs") is None
          and now <= dt.datetime.fromisoformat(m["date"]) <= now + dt.timedelta(days=3)]
    if not ms:
        return None
    nm = lambda x: qm.TEAMS.get(x, (x,))[0] if LANG == "fr" else x
    ms = sorted(ms, key=lambda m: m["date"])[:8]
    rows = [(f"{nm(m['home'])} – {nm(m['away'])}", dt.datetime.fromisoformat(m["date"]).strftime("%d/%m")) for m in ms]
    return {"kind": "TON PRONO", "draw": "table", "head": SC.get("prono_head", "Les prochains matchs"), "rows": rows,
            "q": SC.get("q_prono", "Ton prono ? Écris 1, N ou 2 pour chaque match 👇"),
            "cap": "🔮 " + "\n".join(f"• {a} ({b})" for a, b in rows), "link": "eliminatoires.html"}


# --- TennisFlash : circuit
def _tour():
    return load(os.path.join(ROOT, "data", "tour.json"), {})


def F_classement(t):
    def f(ctx):
        rk = (_tour().get(f"rk_{t}") or {}).get("list", [])[:8]
        if not rk:
            return None
        rows = [(f"{p['r']}. {p['n']}", f"{p['p']:,}".replace(",", " ")) for p in rk]
        return {"kind": f"CLASSEMENT {t}", "draw": "table", "head": SC.get("rk_head", "Le top 8 mondial"), "rows": rows,
                "q": SC.get("q_rk", "Qui sera n°1 en fin de saison ? 👇"),
                "cap": f"📊 Classement {t}\n\n" + "\n".join(f"{a} — {b} pts" for a, b in rows), "link": f"classement-{t.lower()}.html"}
    return f


def F_vainqueur(ctx):
    Q = _tour()
    today = dt.date.today()
    evs = [dict(e, t=t) for k, v in Q.items() if k.startswith("cal_") for t in [k.split("_")[1]] for e in v if e.get("w")]
    evs = [e for e in evs if today - dt.timedelta(days=2) <= dt.date.fromisoformat(e["e"]) <= today + dt.timedelta(days=1)]
    if not evs:
        return None
    e = sorted(evs, key=lambda e: e["e"])[-1]
    head = f"{e['w']} remporte {e['n']}"
    return {"kind": f"VAINQUEUR {e['t']}", "draw": "card", "head": head,
            "body": [f"Finale : {e.get('sc', '')}", f"contre {e.get('f', '')}", f"{e['k']} · {e['l'].split(',')[0]}"],
            "q": SC.get("q_win", "Tu l'avais vu venir ? Note sa semaine sur 10 👇"), "cap": f"🏆 {head}\n\nFinale : {e.get('sc', '')} contre {e.get('f', '')}.",
            "link": "resultats.html"}


def F_semaine(ctx):
    Q = _tour()
    today = dt.date.today()
    evs = [dict(e, t=t) for k, v in Q.items() if k.startswith("cal_") for t in [k.split("_")[1]] for e in v]
    cur = [e for e in evs if dt.date.fromisoformat(e["d"]) <= today <= dt.date.fromisoformat(e["e"]) and not e.get("w")]
    if not cur:
        return None
    rows = [(f"{e['t']} · {e['n']}", e["k"].replace("Grand Slam", "Grand Chelem")) for e in cur[:7]]
    return {"kind": "CETTE SEMAINE", "draw": "table", "head": SC.get("week_head", "Les tournois en cours"), "rows": rows,
            "q": SC.get("q_week", "Qui va gagner ? Ton pronostic en commentaire 👇"),
            "cap": "🎾 Cette semaine sur le circuit\n\n" + "\n".join(f"• {a} ({b})" for a, b in rows), "link": "calendrier.html"}


def F_note(ctx):
    ED = load(os.path.join(ROOT, "players.json"), {})
    names = [k for k in ED if not k.startswith("_")]
    n = pick(names, 6)
    if not n:
        return None
    lab = {"srv": "Service", "ret": "Retour", "fh": "Coup droit", "bh": "Revers", "mv": "Déplacement", "mt": "Mental"}
    bars = [(lab[k], v) for k, v in ED[n]["s"].items() if k in lab]
    import unicodedata
    sl = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower()).strip("-")
    return {"kind": "NOTRE NOTE", "draw": "bars", "head": n, "bars": bars,
            "q": SC.get("q_note", "D'accord avec nos notes ? Laquelle tu changerais ? 👇"),
            "cap": f"📝 {n}\n\n{ED[n].get(LANG, ED[n].get('en', {})).get('style', '')}\n\n" + "\n".join(f"{a} : {b}/10" for a, b in bars),
            "link": f"joueurs/{sl}.html"}


def F_pronos(ctx):
    """Les affiches du lendemain (data/pronos.json), publiées le soir même."""
    P = load(os.path.join(ROOT, "data", "pronos.json"), {})
    tomorrow = (now_paris() + dt.timedelta(days=1)).date().isoformat()
    d = next((x for x in P.get("days", []) if x.get("day") == tomorrow and x.get("matches")), None)
    if not d:
        return None
    last = lambda n: n.split()[-1]
    rows = [(f"{last(m['a'])} – {last(m['b'])}", last(m.get("pick", ""))) for m in d["matches"][:6]]
    return {"kind": "NOS PRONOS", "draw": "table", "head": SC.get("pronos_head", "Les {n} affiches de demain").replace("{n}", str(len(rows))), "rows": rows,
            "q": SC.get("q_pronos", "Tu valides nos pronos ? Donne les tiens en commentaire 👇"),
            "cap": "🔮 " + d["title"] + "\n\n" + "\n".join(f"• {m['a']} – {m['b']} : notre prono {m.get('pick', '')}" for m in d["matches"][:6]),
            "link": f"pronostics/{d['slug']}.html"}


def F_special(ctx):
    """Post ponctuel (data/special_post.json) : publié une seule fois, le jour indiqué (heure de Paris), au premier créneau disponible."""
    sp = load(os.path.join(ROOT, "data", "special_post.json"), {})
    today = now_paris().date().isoformat()
    if not sp.get("post") or sp.get("day") != today or load(STATE, {}).get("special") == sp.get("id"):
        return None
    return dict(sp["post"])


FORMATS = {"special": F_special, "pronos": F_pronos, "legende": F_legende, "duel": F_duel, "star": F_star, "savez_teams": F_savez_teams, "savez_legend": F_savez_legend,
           "quiz": F_quiz, "countdown": F_countdown, "une": F_une, "resultats": F_resultats, "prono": F_prono,
           "vainqueur": F_vainqueur, "semaine": F_semaine, "note": F_note,
           "rk_atp": F_classement("ATP"), "rk_wta": F_classement("WTA")}
for key, (page, kind, q, emo) in SC.get("pages", {}).items():
    FORMATS[key] = F_page(page, kind, q, emo, len(key))


# ---------------------------------------------------------------- préparer
def current_slot(now):
    h = now.hour + now.minute / 60
    return next((s for s in SLOTS if s[1] <= h < s[2]), None)


def plan(slot, now):
    """liste ordonnée de formats à essayer pour ce créneau : prioritaires (actu), puis rotation."""
    P = SC.get("plan", {}).get(slot, {})
    order = list(P.get("first", []))
    wd = P.get("weekday", {}).get(str(now.weekday()))
    if wd:
        order.insert(0, wd)
    order.insert(0, "special")
    rot = P.get("rotate", [])
    if rot:
        i = now.date().toordinal() % len(rot)
        order += rot[i:] + rot[:i]
    return order


def prepare(E=None, news=None, force=False):
    if not SC:
        return None
    now = now_paris()
    sl = current_slot(now)
    if force or os.environ.get("SOCIAL_FORCE"):
        sl = sl or SLOTS[1]
    if not sl:
        return None
    day = now.date().isoformat()
    if load(STATE, {}).get(sl[0]) == day and not force:
        return None
    ctx = {}
    if E and news:
        try:
            ctx["une"] = E.headline(news)
        except Exception:
            pass
    post = None
    for key in plan(sl[0], now):
        f = FORMATS.get(key)
        try:
            post = f(ctx) if f else None
        except Exception as ex:
            print("   social : format", key, ex)
            post = None
        if post:
            post["fmt"] = key
            break
    if not post:
        return None
    out = os.path.join(ROOT, "_site", "social")
    os.makedirs(out, exist_ok=True)
    jours = SC.get("jours", ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"])
    mois = SC.get("mois", ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."])
    sub = f"{jours[now.weekday()]} {now.day} {mois[now.month - 1]}"
    img = f"{day}-{sl[0]}.png"
    path = os.path.join(out, img)
    try:
        q = EMOJI.sub("", post["q"]).strip()
        kind = EMOJI.sub("", post["kind"]).strip()
        if post["draw"] == "duel":
            draw_duel(kind, sub, post["a"], post["b"], q, path)
        elif post["draw"] == "table":
            draw_table(kind, sub, post["head"], post["rows"], q, path, post.get("first", True), post.get("maxrh", 84))
        elif post["draw"] == "bars":
            draw_bars(kind, sub, post["head"], post["bars"], q, path)
        else:
            body = post.get("body")
            body = [EMOJI.sub("", b).strip() for b in body] if isinstance(body, list) else EMOJI.sub("", body or "").strip()
            draw_card(kind, sub, EMOJI.sub("", post["head"]).strip(), body, q, path, post.get("big"))
    except Exception as ex:
        print("   social : image impossible", ex)
        return None
    url = SITE + PRE + post["link"] if post.get("link") is not None else SITE
    tags = SC.get("tags", "")
    fb = f"{post['cap']}\n\n{post['q']}\n\n👉 {url}"
    ig = f"{post['cap']}\n\n{post['q']}\n\n👉 {SC.get('ig_link', 'Lien en bio')}\n\n{tags}"
    p = {"slot": sl[0], "day": day, "fmt": post["fmt"], "image": f"social/{img}", "fb": fb, "ig": ig}
    if post["fmt"] == "special":
        p["special"] = load(os.path.join(ROOT, "data", "special_post.json"), {}).get("id")
    if make_reel(path, path[:-4] + ".mp4"):
        p["video"] = p["image"][:-4] + ".mp4"
    json.dump(p, open(os.path.join(out, "pending.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("   social :", sl[0], post["fmt"])
    return p


# ---------------------------------------------------------------- publier
def api(path, **params):
    req = urllib.request.Request("https://graph.facebook.com/" + path, data=urllib.parse.urlencode(params).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def api_get(path, **params):
    with urllib.request.urlopen("https://graph.facebook.com/" + path + "?" + urllib.parse.urlencode(params), timeout=60) as r:
        return json.load(r)


def publish():
    tok, page, ig = (os.environ.get(k, "").strip() for k in ("FB_PAGE_TOKEN", "FB_PAGE_ID", "IG_USER_ID"))
    if not tok or not page:
        print("social : secrets absents, rien à publier")
        return False
    try:
        with urllib.request.urlopen(SITE + "social/pending.json?t=" + str(int(time.time())), timeout=30) as r:
            p = json.load(r)
    except Exception:
        print("social : rien en attente")
        return False
    st = load(STATE, {})
    if st.get(p["slot"]) == p["day"] or p["day"] != now_paris().date().isoformat():
        print("social : déjà publié ou périmé")
        return False
    img, ok = SITE + p["image"], False
    try:
        r = api(f"{page}/photos", url=img, caption=p["fb"], access_token=tok)
        print("facebook :", r.get("post_id") or r.get("id"))
        ok = True
    except Exception as ex:
        print("::warning::facebook :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
    if ig:
        try:
            c = None
            if p.get("video"):
                try:
                    c = api(f"{ig}/media", media_type="REELS", video_url=SITE + p["video"], caption=p["ig"], share_to_feed="true", access_token=tok)["id"]
                    for _ in range(40):
                        s_ = api_get(c, fields="status_code", access_token=tok).get("status_code")
                        if s_ == "FINISHED":
                            break
                        if s_ == "ERROR":
                            raise RuntimeError("reel refusé")
                        time.sleep(5)
                    else:
                        raise RuntimeError("reel trop long à traiter")
                except Exception as ex:
                    print("::warning::reel :", ex, "→ image à la place")
                    c = None
            if not c:
                c = api(f"{ig}/media", image_url=img, caption=p["ig"], access_token=tok)["id"]
                for _ in range(10):
                    if api_get(c, fields="status_code", access_token=tok).get("status_code") == "FINISHED":
                        break
                    time.sleep(3)
            r = api(f"{ig}/media_publish", creation_id=c, access_token=tok)
            print("instagram :", r.get("id"))
            ok = True
        except Exception as ex:
            print("::warning::instagram :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
    if ok:
        st[p["slot"]] = p["day"]
        if p.get("special"):
            st["special"] = p["special"]
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(st, open(STATE, "w", encoding="utf-8"), indent=0)
    return ok


# ---------------------------------------------------------------- publications automatiques programmées (chances.py)
def _live(url):
    try:
        with urllib.request.urlopen(url + "?t=" + str(int(time.time())), timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


class Incertain(Exception):
    """L'envoi final a échoué côté réponse : Instagram a peut-être publié quand même. Ne JAMAIS réessayer."""


def _ig_send(ig, tok, c):
    try:
        return api(f"{ig}/media_publish", creation_id=c, access_token=tok).get("id")
    except Exception as ex:
        raise Incertain(getattr(ex, "read", lambda: b"")().decode()[:300] or str(ex)) from ex


def _ig_publish(ig, tok, **params):
    c = api(f"{ig}/media", access_token=tok, **params)["id"]
    for _ in range(20):
        if api_get(c, fields="status_code", access_token=tok).get("status_code") == "FINISHED":
            break
        time.sleep(3)
    return _ig_send(ig, tok, c)


def _err(ex):
    return getattr(ex, "read", lambda: b"")().decode()[:300] or ex


def publish_special():
    """Carrousels, stories et reels programmés dans data/tennis_auto.json (Buzz-o-mètre du lundi, « Qui va gagner ? »).
    Chaque entrée part une seule fois (trace dans data/social.json, clé « auto »), après « not_before », avant « expires »,
    jamais la nuit (8 h – 22 h à Paris), et seulement quand la page et les images sont en ligne."""
    tok, page, ig = (os.environ.get(k, "").strip() for k in ("FB_PAGE_TOKEN", "FB_PAGE_ID", "IG_USER_ID"))
    if not tok or not page:
        return
    posts = load(os.path.join(ROOT, "data", "tennis_auto.json"), {}).get("posts", [])
    if not posts:
        return
    hp = now_paris().hour + now_paris().minute / 60
    if not 8 <= hp < 22:
        return
    st = load(STATE, {})
    done = st.setdefault("auto", {})
    now = dt.datetime.now(dt.timezone.utc)

    def save():
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(st, open(STATE, "w", encoding="utf-8"), indent=0, ensure_ascii=False)
    for p in posts:
        if p.get("done"):
            continue
        try:
            if now < dt.datetime.fromisoformat(p["not_before"]) or (p.get("expires") and now > dt.datetime.fromisoformat(p["expires"])):
                continue
        except Exception:
            continue
        d = done.setdefault(p["id"], {})
        if ("reel" in d) if p.get("reel") else ("ig" in d or not ig) and "fb" in d:
            continue
        if p.get("wait_url") and not _live(p["wait_url"]):
            print("auto : page pas encore en ligne", p["id"])
            continue
        if p.get("carousel"):
            imgs = [SITE + c["image"] for c in p["carousel"]]
            if not all(_live(u) for u in imgs):
                print("auto : carrousel pas encore en ligne", p["id"])
                continue
            if "fb" not in d:
                try:
                    r = api(f"{page}/photos", url=imgs[0], caption=p.get("fb") or p["ig"], access_token=tok)
                    d["fb"] = r.get("post_id") or r.get("id")
                    print("auto facebook :", d["fb"])
                except Exception as ex:
                    print("::warning::auto facebook :", _err(ex))
            if ig and "ig" not in d:
                try:
                    kids = [api(f"{ig}/media", image_url=u, is_carousel_item="true", access_token=tok)["id"] for u in imgs]
                    d["ig"] = _ig_publish(ig, tok, media_type="CAROUSEL", children=",".join(kids), caption=p["ig"])
                    print("auto carrousel :", d["ig"])
                except Incertain as ex:
                    d["ig"] = "incertain"
                    print("::warning::auto carrousel, envoi incertain, pas de nouvel essai :", ex)
                except Exception as ex:
                    print("::warning::auto carrousel :", _err(ex))
            for key, mid in (("comment", d.get("ig") if d.get("ig") != "incertain" else None), ("fb_comment", d.get("fb"))):
                if p.get("first_comment") and mid and key not in d:
                    try:
                        d[key] = api(f"{mid}/comments", message=p["first_comment"], access_token=tok).get("id")
                    except Exception as ex:
                        d[key] = "echec"
                        print("::warning::auto commentaire :", key, _err(ex))
            sto = SITE + p["story"] if p.get("story") else ""
            if ig and sto and "story" not in d and _live(sto):
                try:
                    d["story"] = _ig_publish(ig, tok, image_url=sto, media_type="STORIES")
                    print("auto story :", d["story"])
                except Incertain as ex:
                    d["story"] = "incertain"
                    print("::warning::auto story, envoi incertain :", ex)
                except Exception as ex:
                    print("::warning::auto story :", _err(ex))
            save()
            continue
        if p.get("reel") and ig and "reel" not in d:
            vid = SITE + p["reel"]
            if not _live(vid):
                print("auto : vidéo pas encore en ligne", p["id"])
                continue
            try:
                c = api(f"{ig}/media", media_type="REELS", video_url=vid, caption=p["ig"], share_to_feed="true", access_token=tok)["id"]
                for _ in range(60):
                    s_ = api_get(c, fields="status_code", access_token=tok).get("status_code")
                    if s_ == "FINISHED":
                        break
                    if s_ == "ERROR":
                        raise RuntimeError("reel refusé par Instagram")
                    time.sleep(5)
                d["reel"] = _ig_send(ig, tok, c)
                print("auto reel :", d["reel"])
            except Incertain as ex:
                d["reel"] = "incertain"
                print("::warning::auto reel, envoi incertain, pas de nouvel essai :", ex)
            except Exception as ex:
                print("::warning::auto reel :", _err(ex))
            save()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--demo":      # dessine tous les formats dans _site/social/demo/
        os.makedirs(os.path.join(ROOT, "_site", "social", "demo"), exist_ok=True)
        for key, f in FORMATS.items():
            try:
                post = f({})
            except Exception as ex:
                print(key, "ERREUR", ex)
                continue
            if not post:
                print(key, "—")
                continue
            path = os.path.join(ROOT, "_site", "social", "demo", key + ".png")
            q, kind = EMOJI.sub("", post["q"]).strip(), EMOJI.sub("", post["kind"]).strip()
            if post["draw"] == "duel":
                draw_duel(kind, "Vendredi 4 déc.", post["a"], post["b"], q, path)
            elif post["draw"] == "table":
                draw_table(kind, "Vendredi 4 déc.", post["head"], post["rows"], q, path, post.get("first", True), post.get("maxrh", 84))
            elif post["draw"] == "bars":
                draw_bars(kind, "Vendredi 4 déc.", post["head"], post["bars"], q, path)
            else:
                b = post.get("body")
                b = [EMOJI.sub("", x).strip() for x in b] if isinstance(b, list) else EMOJI.sub("", b or "").strip()
                draw_card(kind, "Vendredi 4 déc.", EMOJI.sub("", post["head"]).strip(), b, q, path, post.get("big"))
            print(key, "ok", post["link"])
    else:
        publish()
        try:
            publish_special()
        except Exception as ex:
            print("::warning::auto :", ex)
    sys.exit(0)
