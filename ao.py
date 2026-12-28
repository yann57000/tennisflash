"""Page Open d'Australie 2027 (fr/en/es) : dates, horaires des grandes étapes, TV, tenants du titre, forfaits, classements et actu."""
import json
import os
import re

FN = "open-australie-2027.html"
RX = re.compile(r"open d.australie|australian open|abierto de australia|open de australia|melbourne park", re.I)
OUT_ = ["Jannik Sinner", "Matteo Berrettini", "Jack Draper"]          # forfaits confirmés par la presse au 25/12/2026
TX = {
    "fr": {"title": "Open d'Australie 2027 : dates, tirage, TV, forfaits | TennisFlash", "h1": "Open d'Australie 2027",
           "desc": "Open d'Australie 2027 : dates du tournoi et des finales, tirage au sort, qualifications, chaîne TV, tenants du titre, forfaits et actu en direct.",
           "sub": "Du 17 au 31 janvier 2027 à Melbourne Park, sur dur.", "cal": "Dates clés", "what": "Étape", "when": "Date",
           "rows": [("Qualifications", "11 – 16 janvier"), ("Tirage au sort", "jeudi 14 janvier"), ("Début du tableau principal", "dimanche 17 janvier"),
                    ("Finale dames", "samedi 30 janvier"), ("Finale messieurs", "dimanche 31 janvier")],
           "tz": "Melbourne a 10 heures d'avance sur Paris en janvier : une session de nuit à 19 h là-bas se joue à 9 h en France.",
           "tv": "Sur quelle chaîne ?", "tvt": "En France, le tournoi est diffusé sur Eurosport.", "ch": "Tenants du titre", "beat": "victoire en finale contre", "beatf": "victoire en finale contre",
           "out": "Principaux forfaits annoncés", "asof": "Liste au 25 décembre 2026 ; voir l'actu ci-dessous pour les derniers changements.",
           "rk": "Le top 10 mondial", "m": "Messieurs", "w": "Dames", "news": "Dernières actus de l'Open d'Australie", "all": "Classement complet →"},
    "en": {"title": "Australian Open 2027: dates, draw, TV, withdrawals | TennisFlash", "h1": "Australian Open 2027",
           "desc": "Australian Open 2027: tournament and final dates, draw, qualifying, UK TV channel, defending champions, withdrawals and latest news.",
           "sub": "17 to 31 January 2027 at Melbourne Park, on hard courts.", "cal": "Key dates", "what": "Stage", "when": "Date",
           "rows": [("Qualifying", "11 – 16 January"), ("Draw", "Thursday 14 January"), ("Main draw starts", "Sunday 17 January"),
                    ("Women's final", "Saturday 30 January"), ("Men's final", "Sunday 31 January")],
           "tz": "Melbourne is 11 hours ahead of London in January: a 7 pm night session there starts at 8 am in the UK.",
           "tv": "What channel is it on?", "tvt": "In the UK and Ireland, the tournament is on TNT Sports.", "ch": "Defending champions", "beat": "beat", "beatf": "beat",
           "out": "Main withdrawals announced", "asof": "As of 25 December 2026; see the news below for the latest changes.",
           "rk": "World top 10", "m": "Men", "w": "Women", "news": "Latest Australian Open news", "all": "Full rankings →"},
    "es": {"title": "Abierto de Australia 2027: fechas, sorteo, TV y bajas | TennisFlash", "h1": "Abierto de Australia 2027",
           "desc": "Abierto de Australia 2027: fechas del torneo y de las finales, sorteo, clasificación, canal de TV, campeones, bajas y últimas noticias.",
           "sub": "Del 17 al 31 de enero de 2027 en Melbourne Park, en pista dura.", "cal": "Fechas clave", "what": "Fase", "when": "Fecha",
           "rows": [("Clasificación", "11 – 16 de enero"), ("Sorteo", "jueves 14 de enero"), ("Comienza el cuadro principal", "domingo 17 de enero"),
                    ("Final femenina", "sábado 30 de enero"), ("Final masculina", "domingo 31 de enero")],
           "tz": "En enero, Melbourne va 10 horas por delante de Madrid: una sesión nocturna a las 19:00 allí empieza a las 9:00 en España.",
           "tv": "¿En qué canal?", "tvt": "En España, el torneo se emite en Eurosport.", "ch": "Campeones vigentes", "beat": "ganó la final a", "beatf": "ganó la final a",
           "out": "Principales bajas anunciadas", "asof": "Lista a 25 de diciembre de 2026; consulta las noticias para los últimos cambios.",
           "rk": "El top 10 mundial", "m": "Hombres", "w": "Mujeres", "news": "Últimas noticias del Abierto de Australia", "all": "Ranking completo →"}}


def build(E, lang, urls, base_out, news):
    x, e = TX.get(lang), E.e
    if not x:
        return
    T = json.load(open(os.path.join(E.DATA, "tour.json"), encoding="utf-8"))

    def champ(tour, beat):
        ev = next((v for v in T.get(f"cal_{tour}_2026", []) if v["n"] == "Australian Open" and v.get("w")), None)
        return f'<li><b>{e(ev["w"])}</b>, {beat} {e(ev["f"])} ({e(ev["sc"])})</li>' if ev and ev.get("f") else ""
    top = lambda t: "".join(f'<li>{e(p["n"])}</li>' for p in T.get(f"rk_{t}", {}).get("list", [])[:10])
    rows = "".join(f"<tr><td>{e(a)}</td><td><b>{e(b)}</b></td></tr>" for a, b in x["rows"])
    ao = [n for n in news if RX.search(n["t"])][:40]
    body = (f'<section class="hero"><h1>{e(x["h1"])}</h1><p>{e(x["sub"])}</p></section><article class="art"><h2>{x["cal"]}</h2>'
            f'<table><tr><th>{x["what"]}</th><th>{x["when"]}</th></tr>{rows}</table><p>{e(x["tz"])}</p><h2>{x["tv"]}</h2><p>{e(x["tvt"])} <a href="tennis-tv.html">{ {"fr": "Les chaînes et horaires par pays →", "es": "Canales y horarios por país →", "it": "Canali e orari Paese per Paese →"}.get(lang, "Channels and times by country →") }</a></p>'
            f'<h2>{x["ch"]}</h2><ul>{champ("ATP", x["beat"])}{champ("WTA", x["beatf"])}</ul>'
            f'<h2>{x["out"]}</h2><ul>{"".join(f"<li>{n}</li>" for n in OUT_)}</ul><p class="meta">{x["asof"]}</p>'
            f'<h2>{x["rk"]}</h2><h3>{x["m"]}</h3><ol>{top("ATP")}</ol><p><a href="classement-atp.html">{x["all"]}</a></p>'
            f'<h3>{x["w"]}</h3><ol>{top("WTA")}</ol><p><a href="classement-wta.html">{x["all"]}</a></p></article>'
            + (f'<h2>{x["news"]}</h2>{E.news_list(ao, lang)}' if ao else ""))
    ld = [{"@type": "SportsEvent", "name": x["h1"], "sport": "Tennis", "startDate": "2027-01-17", "endDate": "2027-01-31",
           "location": {"@type": "Place", "name": "Melbourne Park", "address": "Melbourne, Australia"}}]
    with open(os.path.join(base_out, FN), "w", encoding="utf-8") as f:
        f.write(E.page(lang, FN, x["title"], x["desc"], body, FN, ld=ld))
    urls.append(E.CFG["site"] + E.lang_prefix(lang) + FN)
