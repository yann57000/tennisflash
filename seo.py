"""Référencement : dernière passe sur le site généré (titres, descriptions, dates réelles de mise à jour, page 404).
Fichier commun à XibaarFoot, TennisFlash et CanFoot."""
import hashlib
import html
import json
import os
import re

e = lambda s: html.escape(str(s), quote=True)
T404 = {"fr": ("Page introuvable", "Cette page n'existe pas ou a changé d'adresse.", "Retour à l'accueil"), "en": ("Page not found", "This page does not exist or has moved.", "Back to the home page")}


def short_title(t, brand, n=65):
    """Google coupe vers 60-65 caractères : on retire d'abord la marque, puis les derniers mots de l'énumération."""
    if len(t) > n and t.endswith(f" | {brand}"):
        t = t[: -len(f" | {brand}")]
    while len(t) > n and "," in t.split(" : ")[-1].split(": ")[-1]:
        t = t.rsplit(",", 1)[0].rstrip()
    return t


def short_desc(d, n=160):
    if len(d) <= n + 5:
        return d
    c = d[:n]
    p = max(c.rfind(". "), c.rfind("! "), c.rfind("? "))
    return c[: p + 1] if p > 90 else c.rsplit(" ", 1)[0].rstrip(" ,;:–-") + "…"


def fingerprint(h):
    """Empreinte du contenu visible, sans les mentions qui changent à chaque passage du robot."""
    m = re.search(r"<main.*?</main>", h, re.S)
    t = m.group(0) if m else h
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", t, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"(?i)(mis(e)? à jour|updated|actualizado|aggiornato|imesasishwa)[^.·|]{0,60}", " ", t)
    t = re.sub(r"\bAu \d{1,2} \w+ 20\d\d,", " ", t)
    return hashlib.md5(re.sub(r"\s+", " ", t).encode()).hexdigest()[:12]


def finish(out, site, brand, data, now, lang="fr"):
    st_p = os.path.join(data, "seo.json")
    try:
        old = json.load(open(st_p, encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    new, n = {}, 0
    for root, _, fs in os.walk(out):
        for f in fs:
            if not f.endswith(".html"):
                continue
            p = os.path.join(root, f)
            h = h0 = open(p, encoding="utf-8").read()
            if "noindex" in h:
                continue
            m = re.search(r"<title>(.*?)</title>", h, re.S)
            if m:
                t = short_title(html.unescape(m.group(1)).strip(), brand)
                h = h.replace(m.group(0), f"<title>{e(t)}</title>", 1)
            m = re.search(r'name="description" content="([^"]*)"', h)
            if m:
                h = h.replace(m.group(0), f'name="description" content="{e(short_desc(html.unescape(m.group(1))))}"', 1)
            if h != h0:
                open(p, "w", encoding="utf-8").write(h)
                n += 1
            rel = os.path.relpath(p, out).replace(os.sep, "/")
            url = site + (rel[:-10] if rel.endswith("index.html") else rel)
            k = fingerprint(h)
            o = old.get(url)
            new[url] = o if o and o[0] == k else [k, now.date().isoformat()]
    # sitemap : la date ne change que si la page a vraiment changé (sinon Google finit par l'ignorer)
    sm = os.path.join(out, "sitemap.xml")
    s = open(sm, encoding="utf-8").read()

    def fix(m):
        u = re.search(r"<loc>(.*?)</loc>", m.group(0)).group(1)
        b = re.sub(r"<lastmod>.*?</lastmod>", "", m.group(0))
        return b.replace("</loc>", f"</loc><lastmod>{new[u][1]}</lastmod>", 1) if u in new else b
    open(sm, "w", encoding="utf-8").write(re.sub(r"<url>.*?</url>", fix, s, flags=re.S))
    json.dump(new, open(st_p, "w", encoding="utf-8"), separators=(",", ":"))
    a, b, c = T404[lang]
    a2, b2, c2 = T404["en"]
    open(os.path.join(out, "404.html"), "w", encoding="utf-8").write(
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>{a} | {brand}</title>'
        '<style>body{margin:0;min-height:100vh;display:grid;place-content:center;text-align:center;background:#123d2a;color:#fff;font:17px/1.5 system-ui,sans-serif;padding:20px}a{display:inline-block;margin-top:14px;background:#fff;color:#123d2a;font-weight:700;padding:12px 18px;border-radius:12px;text-decoration:none}</style></head>'
        f'<body><h1>{a}</h1><p>{b}<br><small>{b2}</small></p><p><a href="{site}">{c} · {c2}</a></p></body></html>')
    print(f"   seo : {len(new)} pages, {n} titres ou descriptions ajustés, {sum(v[1] == now.date().isoformat() for v in new.values())} modifiées aujourd'hui")
