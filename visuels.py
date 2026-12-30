"""Visuels réseaux des formats automatiques (chances.py), en français comme le reste des publications :
- carrousel 1080x1350 + story 1080x1920 (fond flouté), au gabarit de social.py (couleurs site.json, polices fonts/) ;
- reel 1080x1920 « qui accroche » : écran choc factuel dans les 2 premières secondes, coupes de 1 à 2 s, barres qui se remplissent,
  question débat, rappel discret du lien en bio, dernière image = première. Marges droite et bas laissées libres (boutons et légende d'Instagram).
Tout est tiré des chiffres calculés : aucune photo, aucun fait inventé."""
import os
import shutil
import subprocess
import tempfile

import chances
from social import _font, _frame, BG, BG2, ACC, W, H

DK = BG
PALE = (205, 226, 213)
RED = (232, 85, 61)
GREEN = (31, 107, 63)
GREY = (232, 236, 230)
RW, RH = 1080, 1920
SAFE_R = 150          # reel : marge droite (boutons j'aime / commentaire / partage)
SAFE_B = 380          # reel : marge basse (légende, pseudo, musique)


def _lines(d, text, font, width):
    words = text.replace("10 000", "10\u00a0000").replace(" %", "\u00a0%").replace(" ?", "\u00a0?").replace(" !", "\u00a0!").replace(" :", "\u00a0:").split(" ")
    out, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            out.append(cur)
            cur = w
    out.append(cur)
    return out


def para(d, text, font, y, fill="white", width=W - 140, x=70, lh=1.25):
    for ln in _lines(d, text, font, width):
        d.text((x, y), ln, font=font, fill=fill)
        y += int(font.size * lh)
    return y


def _fitfont(d, text, weight, size, width, mini=40, disp=True):
    while size > mini and d.textlength(text, font=_font(weight, size, disp)) > width:
        size -= 4
    return _font(weight, size, disp)


def _short(d, nm, font, width):
    while d.textlength(nm, font=font) > width and len(nm) > 4:
        nm = nm[:-2].rstrip() + "…"
    return nm


def bar_rows(d, rows, col, y, fmt):
    """[(nom, valeur sur 100)] : une carte blanche par ligne, valeur à droite, barre dessous"""
    fn, fv = _font("ExtraBold", 38), _font("Black", 42, disp=True)
    mx = 100
    for i, row in enumerate(rows):
        name, v = row[0], row[1]
        top = i == 0
        d.rounded_rectangle((70, y, W - 70, y + 118), 22, fill=ACC if top else "white")
        t = row[2] if len(row) > 2 else fmt(v)
        d.text((W - 100 - d.textlength(t, font=fv), y + 12), t, font=fv, fill=DK if top else col)
        d.text((100, y + 18), _short(d, name, fn, W - 360 - d.textlength(t, font=fv) + 160), font=fn, fill=DK)
        d.rounded_rectangle((100, y + 78, W - 100, y + 96), 9, fill=(196, 222, 64) if top else GREY)
        if v > 0:
            d.rounded_rectangle((100, y + 78, 100 + max(18, (W - 200) * min(v, mx) / mx), y + 96), 9, fill=DK if top else col)
        y += 134
    return y


def _story(src, dst):
    from PIL import Image, ImageFilter
    im = Image.open(src)
    bw = 1920 * W // H
    b = im.resize((bw, 1920)).crop(((bw - 1080) // 2, 0, (bw - 1080) // 2 + 1080, 1920)).filter(ImageFilter.GaussianBlur(40))
    b.paste(im, (0, (1920 - H) // 2))
    b.save(dst, quality=90)


def _clean(out, slug):
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.startswith(slug + "-"):
            os.remove(os.path.join(out, f))


# ---------------------------------------------------------------- reel

def _canvas(bg=DK):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (RW, RH), bg)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, RW, 16), fill=ACC)
    f = _font("ExtraBold", 46)
    x = RW / 2 - d.textlength("TennisFlash", font=f) / 2
    d.text((x, 70), "Tennis", font=f, fill="white")
    d.text((x + d.textlength("Tennis", font=f), 70), "Flash", font=f, fill=ACC)
    return im, d


def _fit(d, text, weight, size, width, max_lines, disp=True):
    while size > 40:
        f = _font(weight, size, disp=disp)
        ls = _lines(d, text, f, width)
        if len(ls) <= max_lines and all(d.textlength(l, font=f) <= width for l in ls):
            return f, ls
        size -= 6
    f = _font(weight, size, disp=disp)
    return f, _lines(d, text, f, width)


def _center(d, lines, font, y, fill, lh=1.12, cx=RW / 2):
    for l in lines:
        d.text((cx - d.textlength(l, font=font) / 2, y), l, font=font, fill=fill)
        y += int(font.size * lh)
    return y


def rcard(top, big, bottom="", big_col=ACC, bg=DK):
    """écran texte : petite ligne, énorme phrase, explication — centré dans la zone libre (hors marges Instagram)"""
    im, d = _canvas(bg)
    wid = RW - 140 - SAFE_R // 2
    cx = 70 + wid / 2
    fb, lb = _fit(d, big, "Black", 150, wid, 4)
    ft = _font("ExtraBold", 48)
    lt = _lines(d, top, ft, wid) if top else []
    fs = _font("SemiBold", 48)
    ls = _lines(d, bottom, fs, wid) if bottom else []
    tot = len(lt) * 60 + (40 if lt else 0) + len(lb) * int(fb.size * 1.12) + (50 if ls else 0) + len(ls) * 60
    y = 180 + (RH - SAFE_B - 180 - tot) // 2
    y = _center(d, lt, ft, y, PALE, 1.24, cx) + (40 if lt else 0)
    y = _center(d, lb, fb, y, big_col, 1.12, cx) + (50 if ls else 0)
    _center(d, ls, fs, y, "white", 1.24, cx)
    return im


def rbars(title, sub, rows, col, frac=1.0, unit=" %", vmax=100):
    im, d = _canvas()
    R_ = RW - SAFE_R
    wid = R_ - 70
    ft, lt = _fit(d, title, "Black", 100, wid, 2)
    y = _center(d, lt, ft, 220, "white", 1.12, 70 + wid / 2)
    fs = _font("SemiBold", 40)
    y = _center(d, _lines(d, sub, fs, wid), fs, y + 14, PALE, 1.24, 70 + wid / 2) + 40
    fn, fv = _font("ExtraBold", 46), _font("Black", 52, disp=True)
    step = 190
    y = max(y, 420)
    for i, (name, v) in enumerate(rows):
        top = i == 0
        d.rounded_rectangle((60, y, R_, y + step - 24), 28, fill=ACC if top else "white")
        shown = v * frac
        t = (f"{round(shown)}{unit}" if shown >= 1 or v == 0 else f"<1{unit}") if unit else str(round(shown))
        d.text((R_ - 36 - d.textlength(t, font=fv), y + 20), t, font=fv, fill=DK if top else col)
        d.text((96, y + 22), _short(d, name, fn, R_ - 200 - d.textlength(t, font=fv)), font=fn, fill=DK)
        bw = R_ - 136
        d.rounded_rectangle((96, y + step - 76, 96 + bw, y + step - 52), 12, fill=(196, 222, 64) if top else GREY)
        if shown > 0:
            d.rounded_rectangle((96, y + step - 76, 96 + max(24, bw * min(shown, vmax) / vmax), y + step - 52), 12, fill=DK if top else col)
        y += step
    return im


def rcta(question, link="Tous les chiffres : lien en bio"):
    im, d = _canvas(BG2)
    wid = RW - 140 - SAFE_R // 2
    cx = 70 + wid / 2
    fq, lq = _fit(d, question, "Black", 116, wid, 5)
    y = _center(d, lq, fq, 470, "white", 1.12, cx) + 60
    _center(d, ["Réponds en commentaire"], _font("ExtraBold", 54), y, ACC, 1.2, cx)
    _center(d, [link], _font("SemiBold", 38), RH - SAFE_B - 60, PALE, 1.2, cx)
    return im


def animate(make, n=5, step=0.12, hold=1.8):
    return [(make(frac=(k + 1) / n), step) for k in range(n - 1)] + [(make(frac=1.0), hold)]


def render_reel(frames, mp4):
    """[(image, durée en s)] -> MP4 H.264 (libx264 -preset veryfast), piste audio muette exigée par certains lecteurs"""
    if not shutil.which("ffmpeg"):
        return False
    tmp = tempfile.mkdtemp(prefix="reel-")
    try:
        lst = []
        for i, (im, du) in enumerate(frames):
            p = os.path.join(tmp, f"{i:03d}.png")
            im.save(p)
            lst.append(f"file '{p}'\nduration {du:.3f}")
        lst.append(f"file '{os.path.join(tmp, f'{len(frames) - 1:03d}.png')}'")
        with open(os.path.join(tmp, "list.txt"), "w") as f:
            f.write("\n".join(lst))
        total = sum(du for _, du in frames)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(tmp, "list.txt"),
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a", "-t", f"{total:.2f}",
                        "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", mp4], check=True, timeout=300)
        return os.path.exists(mp4)
    except Exception as ex:
        print("   reel impossible :", ex)
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- « Qui va gagner ? »

def _gender(ev):
    w = ev["t"] == "WTA"
    return {"e": "e" if w else "", "fav": "FAVORITE" if w else "FAVORI", "Fav": "Favorite" if w else "Favori",
            "pl": "joueuse" if w else "joueur", "pls": "joueuses" if w else "joueurs", "il": "elle" if w else "il"}


def _sur(v):
    return chances.sur100(v, "fr")


def _p(v):
    return chances.pct(v, "fr")


def _french(alive):
    return sorted([r for r in alive if r["c"] == "FRA"], key=lambda r: (-r["qf"], -r["title"]))


def projections(pj, ev, evn, g, mo, out, slug, exploit=None, reel=True):
    """carrousel <slug>-01..07.jpg, <slug>-story.jpg, <slug>-reel.mp4"""
    G = _gender(ev)
    alive = [r for r in pj["rows"] if r["alive"]]
    fav, two, three = alive[0], alive[1], alive[2]
    no = 100 - fav["title"]
    sub = f"{evn} {ev['y']} · {g}"
    _clean(out, slug)
    files = []

    def save(im):
        p = os.path.join(out, f"{slug}-{len(files) + 1:02d}.jpg")
        im.convert("RGB").save(p, quality=90)
        files.append(p)

    # 1. couverture
    im, d = _frame("QUI VA GAGNER ?", sub)
    intro = ("On a fait jouer le tableau 10 000 fois par ordinateur." if mo == "tableau"
             else f"Plus que 8 {G['pls']}. On a rejoué la fin du tournoi 10 000 fois.")
    para(d, intro, _font("ExtraBold", 62), 270, fill=ACC)
    d.rounded_rectangle((70, 600, W - 70, 1000), 34, fill=DK)
    d.text((110, 640), G["fav"], font=_font("ExtraBold", 32), fill=ACC)
    d.text((110, 690), fav["n"], font=_fitfont(d, fav["n"], "Black", 96, W - 220, 56), fill="white")
    para(d, f"gagne {_sur(fav['title'])}. Et les autres ?", _font("ExtraBold", 44), 830, fill=PALE, width=W - 220, x=110)
    d.text((70, 1080), "Glisse pour tout voir  →", font=_font("ExtraBold", 44), fill=ACC)
    save(im)

    if exploit:                                # la plus grosse surprise, d'après la chance enregistrée avant le match
        txt, x = exploit
        im, d = _frame("LA SURPRISE", sub)
        d.text((70, 260), "Personne n'y croyait…", font=_font("Black", 76, disp=True), fill=ACC)
        y = para(d, txt, _font("ExtraBold", 52), 390)
        d.rounded_rectangle((70, y + 40, W - 70, y + 330), 34, fill=DK)
        d.text((110, y + 60), _p(x["p"]), font=_font("Black", 180, disp=True), fill=ACC)
        para(d, "de chances avant le match", _font("ExtraBold", 40), y + 260, fill=PALE, x=110, width=W - 220)
        d.text((70, 1150), "Chance calculée par TennisFlash avant le match.", font=_font("SemiBold", 32), fill=PALE)
        save(im)

    # 2. course au titre
    im, d = _frame("QUI VA GAGNER ?", sub)
    d.text((70, 250), "Sur 100 tableaux joués : combien de titres ?", font=_font("SemiBold", 38), fill=PALE)
    bar_rows(d, [(r["n"], r["title"]) for r in alive[:6]], GREEN, 320, _p)
    save(im)

    # 3. les Français (public français) ou la suite du tableau
    fr = _french(alive)
    if mo == "tableau" and len(fr) >= 2:
        im, d = _frame("ET LES FRANÇAIS ?", sub)
        d.text((70, 250), "Sur 100 tableaux : combien de quarts de finale ?", font=_font("SemiBold", 38), fill=PALE)
        bar_rows(d, [(r["n"], r["qf"]) for r in fr[:6]], GREEN, 320, _p)
        save(im)
    else:
        key, lab = ("sf", "demi-finales") if mo == "tableau" else ("final", "finales")
        im, d = _frame("JUSQU'EN DEMIES ?" if key == "sf" else "QUI EN FINALE ?", sub)
        d.text((70, 250), f"Sur 100 tableaux : combien de {lab} ?", font=_font("SemiBold", 38), fill=PALE)
        bar_rows(d, [(r["n"], r[key]) for r in sorted(alive, key=lambda r: -r[key])[:6]], GREEN, 320, _p)
        save(im)

    # 4. lecture des chiffres
    im, d = _frame("CE QUE DISENT LES CHIFFRES", sub)
    fb = _font("ExtraBold", 46)
    y = para(d, f"{fav['n']} part devant, mais {G['il']} échoue {_sur(no)}.", fb, 280)
    y = para(d, f"Derrière : {two['n']} ({_p(two['title'])}) et {three['n']} ({_p(three['title'])}).", fb, y + 40, fill=ACC)
    uns = sum(r["title"] for r in alive if not r["seeded"])
    if mo == "tableau":
        para(d, f"Un vainqueur qui n'est pas tête de série ? {_sur(uns).capitalize()}.", fb, y + 40)
    else:
        f1 = sorted(alive, key=lambda r: -r["final"])[0]
        para(d, f"{f1['n']} est en finale {_sur(f1['final'])}.", fb, y + 40)
    save(im)

    # 5. débat
    im, d = _frame("À TOI DE JUGER", sub)
    d.text((70, 300), "Dis-nous en", font=_font("Black", 100, disp=True), fill="white")
    d.text((70, 410), "commentaire", font=_font("Black", 100, disp=True), fill=ACC)
    para(d, f"Qui soulève le trophée ? {fav['n']}, {two['n']}, {three['n']}… ou une surprise que notre modèle n'a pas vue venir ?", _font("ExtraBold", 48), 600)
    save(im)

    # 6. lien
    im, d = _frame("TOUS LES CHIFFRES", sub)
    para(d, f"Titre, finale, demie : les chances de chaque {G['pl']}, mises à jour après chaque match.", _font("ExtraBold", 54), 300)
    d.rounded_rectangle((70, 760, W - 70, 920), 40, fill=ACC)
    t = "Tous les chiffres : lien en bio"
    f = _font("Black", 54, disp=True)
    d.text((W / 2 - d.textlength(t, font=f) / 2, 808), t, font=f, fill=DK)
    para(d, "Probabilités calculées à partir du classement : pas des certitudes.", _font("SemiBold", 34), 1000, fill=PALE)
    save(im)

    story = os.path.join(out, f"{slug}-story.jpg")
    _story(files[0], story)
    res = files + [story]
    if reel:
        mp4 = os.path.join(out, f"{slug}-reel.mp4")
        if render_reel(proj_frames(pj, ev, evn, mo, exploit), mp4):
            res.append(mp4)
    return res


def proj_frames(pj, ev, evn, mo, exploit=None):
    G = _gender(ev)
    alive = [r for r in pj["rows"] if r["alive"]]
    fav, two = alive[0], alive[1]
    no = 100 - fav["title"]
    if fav["title"] >= 50:
        hook1 = rcard(f"{evn} {ev['y']}", f"{fav['n']} gagne {round(fav['title'])} fois sur 100", "")
        hook2 = rcard("On a joué le tableau 10 000 fois par ordinateur", f"Et les {round(no)} autres fois ?", "", big_col="white")
    else:
        hook1 = rcard(f"{evn} {ev['y']}", f"{fav['n']} échoue {round(no)} fois sur 100", "")
        hook2 = rcard("On a joué le tableau 10 000 fois par ordinateur", f"{G['Fav']}… et battu{G['e']} {_sur(no)}", "Alors, qui ?", big_col="white")
    fr = [(hook1, 1.0), (hook2, 1.6)]
    fr += animate(lambda frac: rbars("QUI VA GAGNER ?", "Sur 100 tableaux joués : combien de titres", [(r["n"], r["title"]) for r in alive[:5]], GREEN, frac))
    if exploit:
        txt, x = exploit
        fr += [(rcard("La surprise du tournoi", _p(x["p"]), f"de chances pour {x['w']} avant le match…", bg=BG2), 1.2),
               (rcard("…et pourtant :", f"{x['w']} a battu {x['l']}", "", big_col=ACC), 2.0)]
    key, t, s = (("sf", "JUSQU'EN DEMIES ?", "Sur 100 tableaux : combien de demi-finales") if mo == "tableau"
                 else ("final", "QUI EN FINALE ?", "Sur 100 tableaux : combien de finales"))
    fr += animate(lambda frac: rbars(t, s, [(r["n"], r[key]) for r in sorted(alive, key=lambda r: -r[key])[:5]], RED, frac))
    fr += [(rcta(f"{fav['n']}, {two['n']}… ou une surprise ?"), 2.2), (hook1, 0.6)]
    return fr


def _tag(n):
    return "#" + "".join(ch for ch in n.title() if ch.isalnum())


def proj_captions(pj, ev, evn, g, mo, url, exploit=None):
    """légendes Instagram / Facebook et premier commentaire, uniquement à partir des chiffres"""
    G = _gender(ev)
    alive = [r for r in pj["rows"] if r["alive"]]
    fav, two, three = alive[0], alive[1], alive[2]
    no = 100 - fav["title"]
    if fav["title"] >= 50:
        l1 = f"🏆 {fav['n']} gagne {_sur(fav['title'])} : le grand favori, mais pas encore le trophée"
    elif fav["title"] >= 25:
        l1 = f"🏆 {fav['n']} gagne {_sur(fav['title'])}… donc échoue {_sur(no)}"
    else:
        l1 = f"🏆 Personne ne se détache : {fav['n']} en tête avec seulement {_p(fav['title'])} de chances"
    head = (f"🔮 {evn.upper()} ({g.upper()}) : QUI VA GAGNER ? ON A FAIT JOUER LE TABLEAU 10 000 FOIS PAR ORDINATEUR 🎾" if mo == "tableau"
            else f"🔮 {evn.upper()} ({g.upper()}) : PLUS QUE 8 {G['pls'].upper()}. ON A REJOUÉ LA FIN DU TOURNOI 10 000 FOIS 🎾")
    fr = _french(alive)
    body = (f"{head}\n\n🧮 Chaque match joué selon les points du classement, 10 000 fois. On a compté qui va au bout.\n\n{l1}\n"
            f"⚡ {two['n']} ({_p(two['title'])}) et {three['n']} ({_p(three['title'])}) en embuscade\n"
            + (f"🇫🇷 Meilleure chance française : {fr[0]['n']}, en quarts {_sur(fr[0]['qf'])}\n" if fr and mo == "tableau" else "")
            + (f"💥 La surprise : {exploit[0]}\n" if exploit else "")
            + f"\n{fav['n']} au bout, ou une surprise que notre modèle n'a pas vue venir ? Dis-nous en commentaire 👇\n\n"
            "Des probabilités calculées à partir du classement, pas des certitudes.\n\n")
    tags = "\n\n" + " ".join(["#tennis", "#" + "".join(ch for ch in evn.title() if ch.isalnum()), "#" + ev["t"]] + [_tag(r["n"]) for r in (fav, two, three)] + ["#TennisFlash"])
    ig = body + "Les chances de chaque " + G["pl"] + " sur tennisflash.live (lien en bio) 👆" + tags
    fb = body + "👉 Les chances de chaque " + G["pl"] + " : " + url + tags
    com = f"Pour nous, la vraie question : qui peut arrêter {fav['n']} ? {two['n']} est notre premier candidat ({_p(two['title'])}). Et toi ? 👇"
    return ig, fb, com


# ---------------------------------------------------------------- Buzz-o-mètre

def buzz(tp, per, out, slug, reel=True):
    _clean(out, slug)
    files = []
    sub = "Semaine " + per
    mx = max(t["sources"] for t in tp)

    def save(im):
        p = os.path.join(out, f"{slug}-{len(files) + 1:02d}.jpg")
        im.convert("RGB").save(p, quality=90)
        files.append(p)

    im, d = _frame("BUZZ-O-MÈTRE", sub)
    para(d, "De quoi a parlé le tennis cette semaine ?", _font("ExtraBold", 62), 270, fill=ACC)
    d.rounded_rectangle((70, 600, W - 70, 1000), 34, fill=DK)
    d.text((110, 640), "N°1 DE LA SEMAINE", font=_font("ExtraBold", 32), fill=ACC)
    d.text((110, 690), tp[0]["label"], font=_fitfont(d, tp[0]["label"], "Black", 96, W - 220, 52), fill="white")
    para(d, f"repris par {tp[0]['sources']} médias différents. Et derrière ?", _font("ExtraBold", 44), 830, fill=PALE, width=W - 220, x=110)
    d.text((70, 1080), "Glisse pour le top  →", font=_font("ExtraBold", 44), fill=ACC)
    save(im)

    for part, title in ((tp[:5], "LE TOP 5"), (tp[5:10], "DE 6 À 10")):
        if len(part) < 3:
            continue
        im, d = _frame(title, sub)
        d.text((70, 250), "Nombre de médias qui en ont parlé", font=_font("SemiBold", 38), fill=PALE)
        bar_rows(d, [(t["label"], 100 * t["sources"] / mx, f"{t['sources']} médias") for t in part], GREEN, 320, str)
        save(im)

    im, d = _frame("À TOI DE JUGER", sub)
    d.text((70, 300), "Dis-nous en", font=_font("Black", 100, disp=True), fill="white")
    d.text((70, 410), "commentaire", font=_font("Black", 100, disp=True), fill=ACC)
    para(d, f"Le sujet qui t'a le plus marqué cette semaine ? {tp[0]['label']}, {tp[1]['label']}… ou un autre que les médias ont oublié ?",
         _font("ExtraBold", 48), 600)
    save(im)

    im, d = _frame("LE CLASSEMENT", sub)
    para(d, "Les 10 sujets de la semaine, avec les articles de chaque média, mis à jour en continu.", _font("ExtraBold", 54), 300)
    d.rounded_rectangle((70, 760, W - 70, 920), 40, fill=ACC)
    t = "Tout le classement : lien en bio"
    f = _font("Black", 52, disp=True)
    d.text((W / 2 - d.textlength(t, font=f) / 2, 810), t, font=f, fill=DK)
    save(im)

    story = os.path.join(out, f"{slug}-story.jpg")
    _story(files[0], story)
    res = files + [story]
    if reel:
        mp4 = os.path.join(out, f"{slug}-reel.mp4")
        if render_reel(buzz_frames(tp, per), mp4):
            res.append(mp4)
    return res


def buzz_frames(tp, per):
    t0 = tp[0]
    hook = rcard("", f"{t0['sources']} médias. Un seul sujet.", "")
    fr = [(hook, 1.0), (rcard(f"Le tennis {per}", t0["label"], "a fait parler plus que tout le reste", big_col=ACC), 1.6)]
    fr += animate(lambda frac: rbars("LE TOP 5 DE LA SEMAINE", "Nombre de médias qui en ont parlé", [(t["label"], t["sources"]) for t in tp[:5]],
                                     GREEN, frac, unit="", vmax=max(t["sources"] for t in tp)), hold=2.4)
    fr += [(rcta("Le sujet qui t'a le plus marqué ?", "Tout le classement : lien en bio"), 2.2), (hook, 0.6)]
    return fr


def buzz_captions(tp, per, url):
    med = ["🥇", "🥈", "🥉"]
    lines = "\n".join(f"{med[i]} {t['label']} ({t['sources']} médias)" for i, t in enumerate(tp[:3]))
    body = (f"📡 LE BUZZ-O-MÈTRE DE LA SEMAINE ({per.upper()}) 🎾\n\n"
            "On a compté combien de médias différents ont parlé de chaque joueur, joueuse et tournoi cette semaine. Le podium :\n\n"
            f"{lines}\n\n"
            f"Le sujet qui t'a le plus marqué ? {tp[0]['label']}, {tp[1]['label']}… ou un autre que les médias ont oublié ? Dis-nous en commentaire 👇\n\n")
    tags = "\n\n#tennis #ATP #WTA " + " ".join(_tag(t["label"]) for t in tp[:3]) + " #TennisFlash"
    return (body + "Tout le classement sur tennisflash.live (lien en bio) 👆" + tags,
            body + "👉 Tout le classement : " + url + tags,
            f"Cette semaine, {tp[0]['label']} a mis tout le monde d'accord : {tp[0]['sources']} médias en ont parlé 🔥 Et toi, quel sujet manque dans ce top ? 👇")
