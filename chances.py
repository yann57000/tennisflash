"""« Qui va gagner ? » (chances de titre), surprises du tournoi et Buzz-o-mètre.

1. Qui va gagner ? Pour un Grand Chelem ou un 1000 dont le tableau complet est publié (data/draws.json, « slots ») :
   l'ordinateur joue le tableau 10 000 fois (résultats déjà connus gardés), avec une chance de gagner chaque match
   proportionnelle aux points du classement. Page tournois/<tournoi>-qui-va-gagner.html (4 langues).
   Sans tableau complet : pas de page, on n'invente jamais de tableau.
2. Surprises : la probabilité de chaque match est enregistrée AVANT qu'il soit joué (data/tennis_probas.json, jamais
   recalculée ensuite). Une victoire à 25 % ou moins est une surprise.
3. Buzz-o-mètre : sujets (joueurs, joueuses, tournois) repris par le plus de médias différents sur 7 jours, page buzz.html par langue.
4. Réseaux (en français, comme social.py) : visuels générés par visuels.py dans data/tennis_cards/ (copiés dans _site/social_special/),
   publications programmées dans data/tennis_auto.json, publiées par social.publish_special().
"""
import datetime as dt
import json
import math
import os
import random
import re
import shutil
from zoneinfo import ZoneInfo

import draws
import tour

N_SIM = 10000
BIG = ("Grand Slam", "ATP 1000", "WTA 1000")
CAP = 0.97                 # même un énorme favori garde 3 % de risque de perdre un match
EXPLOIT_MAX = 25           # surprise : victoire à 25 % de chances ou moins (enregistrées avant le match)
PARIS = ZoneInfo("Europe/Paris")
CARDS = "tennis_cards"     # data/tennis_cards -> _site/social_special
STATE = "tennis_auto.json"
LEDGER = "tennis_probas.json"
BUZZ = "buzz.html"
DAYS = 7
NAT = {"fr": "FRA", "en": "GBR", "es": "ESP", "it": "ITA"}

CT = {
    "fr": {"g": {"ATP": "messieurs", "WTA": "dames"},
           "title": "{ev} {y} ({g}) : qui va gagner ? Les chances de chaque {pl}",
           "desc": "{ev} {y} ({g}) : on a joué le tableau 10 000 fois par ordinateur, {fav} gagne {s}. Chances de titre, de finale, de demie et de quart de chaque {pl}, mises à jour après chaque match.",
           "pl": {"ATP": "joueur", "WTA": "joueuse"}, "pls": {"ATP": "joueurs", "WTA": "joueuses"},
           "h1": "Qui va gagner ?", "kick": "🔮 Le tableau joué 10 000 fois par ordinateur · {st}",
           "st0": "avant le premier match", "st1": "après {k} matchs joués sur {t}",
           "wins": "{n} gagne {s}", "m50": {"ATP": "Grand favori, mais battu {s}.", "WTA": "Grande favorite, mais battue {s}."},
           "m25": {"ATP": "Favori, oui. Intouchable, non : battu {s}.", "WTA": "Favorite, oui. Intouchable, non : battue {s}."},
           "m0": "Tableau très ouvert : personne ne dépasse {p} de chances de titre.",
           "fav": {"ATP": "🏆 Favori", "WTA": "🏆 Favorite"}, "nat": {"ATP": "Meilleur Français", "WTA": "Meilleure Française"}, "qf": "en quarts", "sfl": "en demies",
           "out": "🥈 Outsider", "uns": "🎲 Vainqueur non tête de série", "list": "Les chances de chaque {pl}",
           "B": ("Titre", "Finale", "Demie", "Quart"), "more": "Voir les {k} autres", "gone": "{k} {pls} déjà éliminé{e}s ne figurent plus dans la liste.",
           "seed": "tête de série n°{s}", "tags": {"Q": "qualifié", "WC": "invité", "LL": "repêché", "PR": "classement protégé", "Alt": "remplaçant"},
           "surp": "Les surprises du tournoi", "surp_i": "Les victoires que notre modèle voyait le moins venir. La probabilité a été enregistrée avant le match, jamais recalculée après.",
           "surp_x": "{w} n'avait que {p} de chances de battre {l} ({r})… et l'a fait.", "surp_none": "Pas encore de grosse surprise (victoire à 25 % de chances ou moins) dans ce tableau.",
           "meth": "<b>Comment on calcule ?</b><p>Chaque {pl} reçoit un niveau tiré du classement {t} : ses points quand on les connaît (top 20, têtes de série), sinon une estimation d'après son rang. "
                   "Les {pls} non têtes de série dont on n'a pas le classement reçoivent tous le même niveau, celui d'un {pl} classé vers la {u}e place (vers la {q}e place pour les qualifiés, invités et repêchés). "
                   "Dans un match, la chance de gagner est proportionnelle aux points : avec deux fois plus de points que son adversaire, on gagne 2 fois sur 3. On plafonne à 97&nbsp;% : même un énorme favori peut tomber. "
                   "L'ordinateur joue ensuite tout le tableau 10 000 fois, en gardant les résultats déjà connus, et on compte combien de fois chacun va au bout.</p>"
                   "<p>Exemple : {p} pour {fav}, ça veut dire vainqueur {s}.</p>"
                   "<p>Limites : le modèle ne connaît ni la surface, ni la forme du moment, ni les blessures, ni les matchs en 3 ou 5 sets. Ce sont des probabilités, pas des certitudes. Mis à jour après chaque match.</p>",
           "back": "Tableau et résultats du tournoi →", "card": "🔮 {ev} ({g}) : on a joué le tableau 10 000 fois", "card_b": "{n} gagne {s}", "card_i": "Les chances de chaque {pl} ›",
           "R": {2: "finale", 4: "demi-finale", 8: "quart de finale", 16: "8e de finale"}, "Rn": "{i}er tour|{i}e tour",
           # Buzz-o-mètre
           "bz_title": "Buzz-o-mètre : les sujets dont parle le tennis cette semaine | TennisFlash", "bz_h1": "De quoi parle le tennis ?", "bz_sub": "Buzz-o-mètre · 7 derniers jours",
           "bz_desc": "Le classement des joueurs, joueuses et tournois repris par le plus de médias cette semaine. En tête : {top}.",
           "bz_lead": "De quoi a parlé le tennis {per} ? On a compté combien de médias différents, parmi les {n} que suit TennisFlash en français, ont parlé de chaque joueur, joueuse ou tournoi. Plus la barre est longue, plus le sujet a fait parler.",
           "bz_n": "{n} médias", "bz_none": "Pas assez de sujets repris par au moins 3 médias cette semaine.",
           "bz_foot": "Mis à jour toutes les 20 minutes, sur 7 jours glissants. Les faits divers, décès, affaires judiciaires et de dopage sont exclus du comptage. Chaque lundi, le classement de la semaine part sur nos réseaux.",
           "bz_link": "📡 Le Buzz-o-mètre de la semaine ›", "per": ("du {a} au {b} {m}", "du {a} {ma} au {b} {m}")},
    "en": {"g": {"ATP": "men", "WTA": "women"},
           "title": "{ev} {y} ({g}): who will win? Every {pl}'s chances",
           "desc": "{ev} {y} ({g}): we played the draw 10,000 times by computer and {fav} wins {s}. Each {pl}'s chances of winning the title, reaching the final, semis and quarters, updated after every match.",
           "pl": {"ATP": "player", "WTA": "player"}, "pls": {"ATP": "players", "WTA": "players"},
           "h1": "Who will win?", "kick": "🔮 The draw played 10,000 times by computer · {st}",
           "st0": "before the first match", "st1": "after {k} of {t} matches",
           "wins": "{n} wins {s}", "m50": {"ATP": "Big favourite, but beaten {s}.", "WTA": "Big favourite, but beaten {s}."},
           "m25": {"ATP": "Favourite, yes. Untouchable, no: beaten {s}.", "WTA": "Favourite, yes. Untouchable, no: beaten {s}."},
           "m0": "A wide-open draw: nobody has more than a {p} chance of the title.",
           "fav": {"ATP": "🏆 Favourite", "WTA": "🏆 Favourite"}, "nat": {"ATP": "Best Brit", "WTA": "Best Brit"}, "qf": "to reach the quarters", "sfl": "to reach the semis",
           "out": "🥈 Outsider", "uns": "🎲 An unseeded winner", "list": "Every {pl}'s chances",
           "B": ("Title", "Final", "Semi", "Quarter"), "more": "See the other {k}", "gone": "{k} {pls} already knocked out are no longer listed.",
           "seed": "no. {s} seed", "tags": {"Q": "qualifier", "WC": "wildcard", "LL": "lucky loser", "PR": "protected ranking", "Alt": "alternate"},
           "surp": "Upsets of the tournament", "surp_i": "The wins our model saw coming the least. The probability was recorded before the match and never recalculated afterwards.",
           "surp_x": "{w} had only a {p} chance of beating {l} ({r})… and did it.", "surp_none": "No big upset yet (a win with a 25% chance or less) in this draw.",
           "meth": "<b>How do we calculate it?</b><p>Each {pl} gets a level based on the {t} rankings: their points when we know them (top 20, seeds), otherwise an estimate from their rank. "
                   "Unseeded {pls} whose ranking we don't have all get the same level, that of a {pl} ranked around {u}th (around {q}th for qualifiers, wildcards and lucky losers). "
                   "In a match, the chance of winning is proportional to points: with twice as many points as the opponent, you win 2 times out of 3. We cap it at 97%: even a huge favourite can fall. "
                   "The computer then plays the whole draw 10,000 times, keeping the results already known, and we count how often each {pl} goes all the way.</p>"
                   "<p>Example: {p} for {fav} means winning the title {s}.</p>"
                   "<p>Limits: the model knows nothing about the surface, current form, injuries or best-of-3 versus best-of-5. These are probabilities, not certainties. Updated after every match.</p>",
           "back": "Tournament draw and results →", "card": "🔮 {ev} ({g}): we played the draw 10,000 times", "card_b": "{n} wins {s}", "card_i": "Every {pl}'s chances ›",
           "R": {2: "final", 4: "semi-final", 8: "quarter-final", 16: "last 16"}, "Rn": "round {i}|round {i}",
           "bz_title": "Buzz-o-meter: what tennis is talking about this week | TennisFlash", "bz_h1": "What is tennis talking about?", "bz_sub": "Buzz-o-meter · last 7 days",
           "bz_desc": "The players and tournaments covered by the most outlets this week. Top of the list: {top}.",
           "bz_lead": "What did tennis talk about {per}? We counted how many different outlets, out of the {n} TennisFlash follows in English, covered each player or tournament. The longer the bar, the bigger the buzz.",
           "bz_n": "{n} outlets", "bz_none": "Not enough stories covered by at least 3 outlets this week.",
           "bz_foot": "Updated every 20 minutes, over a rolling 7 days. Crime stories, deaths, court cases and doping cases are left out of the count.",
           "bz_link": "📡 This week's Buzz-o-meter ›", "per": ("from {a} to {b} {m}", "from {a} {ma} to {b} {m}")},
    "es": {"g": {"ATP": "masculino", "WTA": "femenino"},
           "title": "{ev} {y} ({g}): ¿quién ganará? Las opciones de cada {pl}",
           "desc": "{ev} {y} ({g}): hemos jugado el cuadro 10.000 veces por ordenador y {fav} gana {s}. Opciones de título, final, semifinal y cuartos de cada {pl}, actualizadas tras cada partido.",
           "pl": {"ATP": "jugador", "WTA": "jugadora"}, "pls": {"ATP": "jugadores", "WTA": "jugadoras"},
           "h1": "¿Quién ganará?", "kick": "🔮 El cuadro jugado 10.000 veces por ordenador · {st}",
           "st0": "antes del primer partido", "st1": "tras {k} de {t} partidos",
           "wins": "{n} gana {s}", "m50": {"ATP": "Gran favorito, pero pierde {s}.", "WTA": "Gran favorita, pero pierde {s}."},
           "m25": {"ATP": "Favorito, sí. Intocable, no: pierde {s}.", "WTA": "Favorita, sí. Intocable, no: pierde {s}."},
           "m0": "Cuadro muy abierto: nadie supera el {p} de opciones de título.",
           "fav": {"ATP": "🏆 Favorito", "WTA": "🏆 Favorita"}, "nat": {"ATP": "Mejor español", "WTA": "Mejor española"}, "qf": "en cuartos", "sfl": "en semis",
           "out": "🥈 Aspirante", "uns": "🎲 Campeón sin ser cabeza de serie", "list": "Las opciones de cada {pl}",
           "B": ("Título", "Final", "Semis", "Cuartos"), "more": "Ver los otros {k}", "gone": "{k} {pls} ya eliminad{e}s no aparecen en la lista.",
           "seed": "cabeza de serie n.º {s}", "tags": {"Q": "clasificado", "WC": "invitado", "LL": "repescado", "PR": "ranking protegido", "Alt": "suplente"},
           "surp": "Las sorpresas del torneo", "surp_i": "Las victorias que nuestro modelo menos esperaba. La probabilidad se guardó antes del partido y nunca se recalculó después.",
           "surp_x": "{w} solo tenía un {p} de opciones de ganar a {l} ({r})… y lo logró.", "surp_none": "Todavía no hay una gran sorpresa (victoria con un 25 % de opciones o menos) en este cuadro.",
           "meth": "<b>¿Cómo lo calculamos?</b><p>Cada {pl} recibe un nivel según el ranking {t}: sus puntos cuando los conocemos (top 20, cabezas de serie) y, si no, una estimación según su puesto. "
                   "Los {pls} que no son cabezas de serie y cuyo ranking no tenemos reciben todos el mismo nivel, el de un {pl} situado hacia el puesto {u} (hacia el {q} para clasificados, invitados y repescados). "
                   "En un partido, la probabilidad de ganar es proporcional a los puntos: con el doble de puntos que el rival, se gana 2 de cada 3 veces. Lo limitamos al 97&nbsp;%: hasta el gran favorito puede caer. "
                   "Después, el ordenador juega todo el cuadro 10.000 veces, manteniendo los resultados ya conocidos, y contamos cuántas veces gana cada uno.</p>"
                   "<p>Ejemplo: {p} para {fav} significa que gana el torneo {s}.</p>"
                   "<p>Límites: el modelo no tiene en cuenta la superficie, el estado de forma, las lesiones ni si se juega al mejor de 3 o de 5 sets. Son probabilidades, no certezas. Se actualiza tras cada partido.</p>",
           "back": "Cuadro y resultados del torneo →", "card": "🔮 {ev} ({g}): hemos jugado el cuadro 10.000 veces", "card_b": "{n} gana {s}", "card_i": "Las opciones de cada {pl} ›",
           "R": {2: "final", 4: "semifinal", 8: "cuartos de final", 16: "octavos de final"}, "Rn": "{i}.ª ronda|{i}.ª ronda",
           "bz_title": "Buzzómetro: los temas del tenis esta semana | TennisFlash", "bz_h1": "¿De qué habla el tenis?", "bz_sub": "Buzzómetro · últimos 7 días",
           "bz_desc": "Los jugadores, jugadoras y torneos de los que más medios han hablado esta semana. En cabeza: {top}.",
           "bz_lead": "¿De qué ha hablado el tenis {per}? Hemos contado cuántos medios distintos, de los {n} que sigue TennisFlash en español, han hablado de cada jugador, jugadora o torneo. Cuanto más larga la barra, más se ha hablado del tema.",
           "bz_n": "{n} medios", "bz_none": "No hay suficientes temas tratados por al menos 3 medios esta semana.",
           "bz_foot": "Actualizado cada 20 minutos, sobre los últimos 7 días. Los sucesos, fallecimientos, casos judiciales y de dopaje quedan fuera del recuento.",
           "bz_link": "📡 El Buzzómetro de la semana ›", "per": ("del {a} al {b} de {m}", "del {a} de {ma} al {b} de {m}")},
    "it": {"g": {"ATP": "maschile", "WTA": "femminile"},
           "title": "{ev} {y} ({g}): chi vincerà? Le probabilità di ogni {pl}",
           "desc": "{ev} {y} ({g}): abbiamo giocato il tabellone 10.000 volte al computer e {fav} vince {s}. Probabilità di titolo, finale, semifinale e quarti di ogni {pl}, aggiornate dopo ogni partita.",
           "pl": {"ATP": "giocatore", "WTA": "giocatrice"}, "pls": {"ATP": "giocatori", "WTA": "giocatrici"},
           "h1": "Chi vincerà?", "kick": "🔮 Il tabellone giocato 10.000 volte al computer · {st}",
           "st0": "prima della prima partita", "st1": "dopo {k} partite su {t}",
           "wins": "{n} vince {s}", "m50": {"ATP": "Grande favorito, ma battuto {s}.", "WTA": "Grande favorita, ma battuta {s}."},
           "m25": {"ATP": "Favorito sì, imbattibile no: battuto {s}.", "WTA": "Favorita sì, imbattibile no: battuta {s}."},
           "m0": "Tabellone apertissimo: nessuno supera il {p} di probabilità di titolo.",
           "fav": {"ATP": "🏆 Favorito", "WTA": "🏆 Favorita"}, "nat": {"ATP": "Miglior italiano", "WTA": "Miglior italiana"}, "qf": "ai quarti", "sfl": "in semifinale",
           "out": "🥈 Outsider", "uns": "🎲 Vincitore non testa di serie", "list": "Le probabilità di ogni {pl}",
           "B": ("Titolo", "Finale", "Semi", "Quarti"), "more": "Vedi gli altri {k}", "gone": "{k} {pls} già eliminat{e} non compaiono più nella lista.",
           "seed": "testa di serie n. {s}", "tags": {"Q": "qualificato", "WC": "wild card", "LL": "lucky loser", "PR": "classifica protetta", "Alt": "alternate"},
           "surp": "Le sorprese del torneo", "surp_i": "Le vittorie che il nostro modello si aspettava di meno. La probabilità è stata registrata prima della partita, mai ricalcolata dopo.",
           "surp_x": "{w} aveva solo il {p} di possibilità di battere {l} ({r})… e ce l'ha fatta.", "surp_none": "Ancora nessuna grande sorpresa (vittoria con il 25% di possibilità o meno) in questo tabellone.",
           "meth": "<b>Come lo calcoliamo?</b><p>Ogni {pl} riceve un livello basato sulla classifica {t}: i suoi punti quando li conosciamo (top 20, teste di serie), altrimenti una stima in base alla posizione. "
                   "I {pls} non teste di serie di cui non abbiamo la classifica ricevono tutti lo stesso livello, quello di un {pl} intorno al {u}° posto (intorno al {q}° per qualificati, wild card e lucky loser). "
                   "In una partita, la probabilità di vincere è proporzionale ai punti: con il doppio dei punti dell'avversario si vince 2 volte su 3. Il tetto è al 97%: anche un grande favorito può cadere. "
                   "Poi il computer gioca tutto il tabellone 10.000 volte, tenendo i risultati già noti, e contiamo quante volte ognuno arriva in fondo.</p>"
                   "<p>Esempio: {p} per {fav} vuol dire vincere il torneo {s}.</p>"
                   "<p>Limiti: il modello non conosce la superficie, la forma del momento, gli infortuni né il formato al meglio dei 3 o dei 5 set. Sono probabilità, non certezze. Aggiornato dopo ogni partita.</p>",
           "back": "Tabellone e risultati del torneo →", "card": "🔮 {ev} ({g}): abbiamo giocato il tabellone 10.000 volte", "card_b": "{n} vince {s}", "card_i": "Le probabilità di ogni {pl} ›",
           "R": {2: "finale", 4: "semifinale", 8: "quarti di finale", 16: "ottavi di finale"}, "Rn": "{i}° turno|{i}° turno",
           "bz_title": "Buzz-o-metro: di cosa parla il tennis questa settimana | TennisFlash", "bz_h1": "Di cosa parla il tennis?", "bz_sub": "Buzz-o-metro · ultimi 7 giorni",
           "bz_desc": "I giocatori, le giocatrici e i tornei ripresi dal maggior numero di testate questa settimana. In testa: {top}.",
           "bz_lead": "Di cosa ha parlato il tennis {per}? Abbiamo contato quante testate diverse, tra le {n} che TennisFlash segue in italiano, hanno parlato di ogni giocatore, giocatrice o torneo. Più lunga è la barra, più se n'è parlato.",
           "bz_n": "{n} testate", "bz_none": "Non ci sono abbastanza argomenti ripresi da almeno 3 testate questa settimana.",
           "bz_foot": "Aggiornato ogni 20 minuti, sugli ultimi 7 giorni. Cronaca nera, decessi, vicende giudiziarie e casi di doping sono esclusi dal conteggio.",
           "bz_link": "📡 Il Buzz-o-metro della settimana ›", "per": ("dal {a} al {b} {m}", "dal {a} {ma} al {b} {m}")},
}

# Buzz-o-mètre : titres écartés du comptage (faits divers, décès, justice, dopage et sanctions), toutes langues
DRAME = re.compile(
    r"d[ée]c[eè]s|d[ée]c[ée]d|\bmort[se]?\b|\bmeurt|deuil|obs[eè]ques|accident|drame|trag[eé]d|tragic|agress|aggress|violen|\bviol\b|"
    r"prison|arrest|interpell|garde [àa] vue|tribunal|proc[eè]s\b|justice|condamn|inculp|plainte|enqu[eê]te|harc[eè]le|"
    r"dopa|dop[ée]\b|doping|contr[ôo]le positif|test(?:ed)? positive|positiv[oa]?\b|suspendu|suspension|suspended|suspendid|sospes[oa]\b|sanction|sanzion|squalific|banned|\bban\b|clostebol|"
    r"\bdeath|\bdies\b|\bdied\b|\bdead\b|passed away|funeral|abuse|jail|police|\bcourt case|\btrial\b|lawsuit|\bsued\b|charged|convicted|investigat|harass|"
    r"\bmuer|falleci|\bluto\b|agresi[oó]n|c[áa]rcel|detenid|juicio|\bdemanda\b|condena|investigaci|acoso|"
    r"\bmort[oa]\b|\bmuore|lutto|scompars|incidente|carcere|processo|denuncia|indagin|molestie\b", re.I)
GENERIC = {"open", "atp", "wta", "itf", "tennis", "tenis", "grand slam", "masters", "finals", "slam", "challenger"}


def load(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def sur100(v, lang="fr"):
    r = round(v)
    if v > 0 and r == 0:
        return {"fr": "moins d'1 fois sur 100", "en": "less than once in 100", "es": "menos de 1 vez de cada 100", "it": "meno di 1 volta su 100"}[lang]
    return {"fr": "{} fois sur 100", "en": "{} times in 100", "es": "{} veces de cada 100", "it": "{} volte su 100"}[lang].format(r)


def pct(v, lang="fr"):
    sp = "\u00a0" if lang in ("fr", "es") else ""
    if v >= 99.95:
        return f"100{sp}%"
    if v <= 0:
        return f"0{sp}%"
    if v < 1:
        return f"<{sp}1{sp}%"
    return f"{round(v)}{sp}%"


def _norm(s):
    import unicodedata
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


# ---------------------------------------------------------------- modèle : niveau de chaque joueur, chance de gagner un match

def _fit(rk):
    """points ≈ A × rang^b, ajusté sur le classement connu (top 20) : sert à estimer les points d'un joueur dont on n'a que le rang."""
    pts = [(p["r"], p["p"]) for p in rk if p.get("p") and p.get("r")]
    if len(pts) < 5:
        return None
    xs, ys = [math.log(r) for r, _ in pts], [math.log(p) for _, p in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    a = my - b * mx
    return lambda r: math.exp(a + b * math.log(max(1, r)))


class Model:
    def __init__(self, o, Q, t):
        rk = (Q.get(f"rk_{t}") or {}).get("list", [])
        self.f = _fit(rk)
        self.top = {_norm(p["n"]): p for p in rk}
        self.seeds = {_norm(s["n"]): s for s in o.get("seeds", []) if not s.get("x")}
        rs = [int(s["r"]) for s in self.seeds.values() if str(s.get("r", "")).isdigit()] + [s["s"] for s in self.seeds.values()]
        last = max(rs) if rs else 32
        self.u, self.q = 2 * last, 4 * last         # rang supposé : non tête de série / qualifié, invité, repêché
        self.cache = {}

    def ok(self):
        return self.f is not None

    def level(self, name, tag=""):
        k = _norm(name)
        if k in self.cache:
            return self.cache[k]
        s = self.seeds.get(k)
        if s and s.get("p"):
            v = s["p"]
        elif k in self.top:
            v = self.top[k]["p"]
        elif s and str(s.get("r", "")).isdigit():
            v = self.f(int(s["r"]))
        elif s:
            v = self.f(s["s"])
        elif str(tag).isdigit():
            v = self.f(int(tag))
        elif not name or name.startswith("?") or tag in ("Q", "WC", "LL", "Alt", "SE"):
            v = self.f(self.q)
        else:
            v = self.f(self.u)
        self.cache[k] = v
        return v

    def p(self, a, b, ta="", tb=""):
        """chance que a batte b"""
        x, y = self.level(a, ta), self.level(b, tb)
        return min(CAP, max(1 - CAP, x / (x + y)))


def _results(o):
    """{frozenset(a, b): vainqueur} et éliminés, d'après les résultats connus"""
    dec, out = {}, set()
    for _, ms in o.get("draw") or []:
        for m in ms:
            a, b = m
            if a["n"] and b["n"] and (a["w"] or b["w"]):
                w, l = (a, b) if a["w"] else (b, a)
                dec[frozenset((a["n"], b["n"]))] = w["n"]
                out.add(l["n"])
    return dec, out


def simulate(o, Q, t, n=N_SIM):
    """Le tableau joué n fois. None si le tableau complet n'est pas connu."""
    slots = o.get("slots") or []
    N = len(slots)
    if N < 16 or N & (N - 1):
        return None
    M = Model(o, Q, t)
    if not M.ok():
        return None
    ent, tags, info = [], {}, {}
    for i, s in enumerate(slots):
        if s.get("b"):
            ent.append(None)
            continue
        nm = s.get("n") or ""
        if not nm or re.fullmatch(r"(?i)qualifier|lucky loser|tbd|tba|q|ll", nm):
            nm = f"?{i}"
        ent.append(nm)
        tags[nm] = s.get("s", "")
        info[nm] = s
    real = [x for x in ent if x and not x.startswith("?")]
    if len(real) < 0.9 * len([x for x in ent if x]):
        return None
    dec, out = _results(o)
    rounds = int(math.log2(N))
    reach = {x: [0] * (rounds + 1) for x in ent if x}
    rnd = random.Random(json.dumps([ent, sorted(sorted(k) + [v] for k, v in dec.items())], ensure_ascii=False))
    P = {}
    for _ in range(n):
        cur = ent
        k = 0
        while len(cur) > 1:
            nxt = []
            for i in range(0, len(cur), 2):
                a, b = cur[i], cur[i + 1]
                if a is None:
                    w = b
                elif b is None:
                    w = a
                else:
                    w = dec.get(frozenset((a, b)))
                    if not w:
                        pk = (a, b)
                        if pk not in P:
                            P[pk] = M.p(a, b, tags.get(a, ""), tags.get(b, ""))
                        w = a if rnd.random() < P[pk] else b
                nxt.append(w)
            cur = nxt
            k += 1
            for x in cur:
                if x:
                    reach[x][k] += 1
    pc = lambda v: 100.0 * v / n
    rows = []
    for x in real:
        r = reach[x]
        rows.append({"n": x, "c": info[x].get("c", ""), "s": tags.get(x, ""), "title": pc(r[rounds]), "final": pc(r[rounds - 1]),
                     "sf": pc(r[rounds - 2]), "qf": pc(r[rounds - 3]) if rounds >= 3 else 100.0, "alive": x not in out,
                     "seeded": str(tags.get(x, "")).isdigit()})
    rows.sort(key=lambda r: (-r["title"], -r["final"], -r["sf"], -r["qf"], r["n"]))
    total = len([x for x in ent if x]) - 1
    return {"rows": rows, "n": n, "size": N, "played": len(dec), "total": total, "u": M.u, "q": M.q, "model": M}


# ---------------------------------------------------------------- tournois concernés, cache des calculs

_CACHE = {}


def _ev_list(E):
    Q = tour.update(E.DATA, True)
    tour.load_draws(E, Q)
    today = E.NOW.date()
    out = []
    for ev in tour._events(Q, (today.year - 1, today.year, today.year + 1)):
        if ev["k"] not in BIG:
            continue
        k = draws.key(ev, tour.slug)
        o = tour.DRAWS.get(k)
        if not o or not o.get("slots"):
            continue
        a, b = tour._d(ev["d"]), tour._d(ev["e"])
        if a - dt.timedelta(days=10) <= today <= b + dt.timedelta(days=3):
            out.append((k, ev, o, Q))
    return out


def projections(E):
    """[(clé, tournoi, données du tableau, résultat de la simulation)] pour les grands tournois en cours ou imminents"""
    if "list" not in _CACHE:
        res = []
        for k, ev, o, Q in _ev_list(E):
            try:
                pj = simulate(o, Q, ev["t"])
            except Exception as ex:
                print("   chances", k, repr(ex)[:200])
                pj = None
            if pj:
                res.append((k, ev, o, pj))
        _CACHE["list"] = res
        try:
            record(E, res)
        except Exception as ex:
            print("   chances (avant-match) :", repr(ex)[:200])
    return _CACHE["list"]


def proj_rel(k):
    return f"tournois/{k}-qui-va-gagner.html"


# ---------------------------------------------------------------- probabilités d'avant-match (pour les surprises)

def record(E, res):
    """Enregistre la chance de chaque affiche dès qu'elle est connue et pas encore jouée (jamais modifiée ensuite),
    puis note le vainqueur quand le résultat tombe."""
    path = os.path.join(E.DATA, LEDGER)
    L = load(path, {})
    now = E.NOW.isoformat()
    ch = False
    for k, ev, o, pj in res:
        M = pj["model"]
        tags = {s.get("n"): s.get("s", "") for s in o.get("slots") or [] if s.get("n")}
        for size, ms in o.get("draw") or []:
            for m in ms:
                a, b = m
                if not (a["n"] and b["n"]):
                    continue
                x, y = sorted((a["n"], b["n"]))
                key = f"{k}|{size}|{x}|{y}"
                if not (a["w"] or b["w"]):
                    if key not in L:
                        L[key] = {"t": k, "r": size, "a": x, "b": y, "p": round(100 * M.p(x, y, tags.get(x, ""), tags.get(y, "")), 1), "ts": now}
                        ch = True
                elif key in L and "w" not in L[key]:
                    L[key]["w"] = a["n"] if a["w"] else b["n"]
                    L[key]["tw"] = now
                    ch = True
    old = (E.NOW - dt.timedelta(days=90)).isoformat()
    for key in [x for x, v in L.items() if v.get("ts", "") < old]:
        del L[key]
        ch = True
    if ch:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(L, f, ensure_ascii=False, indent=0)


def exploits(E, k):
    """Victoires à 25 % ou moins selon la chance enregistrée avant le match : [{w, l, p, r}], la plus improbable d'abord."""
    out = []
    for v in load(os.path.join(E.DATA, LEDGER), {}).values():
        if v.get("t") != k or not v.get("w"):
            continue
        pw = v["p"] if v["w"] == v["a"] else 100 - v["p"]
        if pw <= EXPLOIT_MAX:
            out.append({"w": v["w"], "l": v["b"] if v["w"] == v["a"] else v["a"], "p": pw, "r": v["r"]})
    return sorted(out, key=lambda x: x["p"])


def rname(size, first, lang):
    X = CT.get(lang, CT["en"])
    if size in X["R"]:
        return X["R"][size]
    i = 1
    while first > size:
        first //= 2
        i += 1
    a, b = X["Rn"].split("|")
    return (a if i == 1 else b).format(i=i)


def exploit_txt(x, size, lang="fr"):
    X = CT.get(lang, CT["en"])
    return X["surp_x"].format(w=x["w"], l=x["l"], p=pct(x["p"], lang), r=rname(x["r"], size, lang))


# ---------------------------------------------------------------- pages

PCSS = """<style>.pjh{background:#123d2a;color:#fff;border-radius:18px;padding:18px 16px;margin-top:14px;position:relative;overflow:hidden}.pjh::before{content:"";position:absolute;left:0;right:0;top:0;height:5px;background:#d7f64a}
.pjh small{display:block;font:800 11px/1.3 Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:#d7f64a;margin-top:4px}.pjh b{display:block;font:800 26px/1.15 'Inter Tight',Inter,sans-serif;margin:6px 0}.pjh b span{color:#d7f64a}.pjh p{margin:0;color:#d5e2da;font-size:14px}
.pjk{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:10px}.pjk div{background:#fff;border-radius:14px;padding:10px;box-shadow:0 1px 2px #0000000d;min-width:0}.pjk small{display:block;font:800 10px/1.2 Inter,sans-serif;letter-spacing:.04em;text-transform:uppercase;color:#5b6472}.pjk b{display:block;font:800 22px/1.1 'Inter Tight',Inter,sans-serif;color:#1f6b3f;margin:4px 0 2px}.pjk span{display:block;font-size:12.5px;font-weight:700;line-height:1.25;overflow-wrap:anywhere}
.pjl{list-style:none;margin:10px 0 0;padding:0}.pjl li{background:#fff;border-radius:14px;padding:11px 12px;margin-top:8px;box-shadow:0 1px 2px #0000000d}
.pjr{display:flex;align-items:center;gap:10px}.pjr i{flex:none;width:24px;font:800 15px Inter,sans-serif;font-style:normal;color:#5b6472;text-align:center}.pjr span{flex:1;min-width:0;font-weight:700}.pjr span a{color:#151a22}.pjr small{display:block;font-weight:500;font-size:12px;color:#5b6472}
.pjr em{flex:none;font-style:normal;font:800 18px 'Inter Tight',Inter,sans-serif;color:#151a22}
.pjb{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:4px 8px;margin:9px 0 0 34px;font-size:11.5px;color:#4b5a52}.pjb s{text-decoration:none;font-weight:700}.pjb u{display:block;height:8px;border-radius:4px;background:#eef0ec;overflow:hidden;text-decoration:none}.pjb u i{display:block;height:100%;border-radius:4px;background:#1f6b3f}.pjb u i.y{background:#9bbf2a}.pjb u i.z{background:#c9d6cf}.pjb b{font-variant-numeric:tabular-nums;min-width:42px;text-align:right;color:#151a22}
.pjl details summary{cursor:pointer;font-weight:700;color:#1f6b3f;margin-top:10px;list-style:none}.pjx{list-style:none;margin:0;padding:0}.pjx li{background:#fff;border-radius:12px;padding:10px 12px;margin-top:6px;box-shadow:0 1px 2px #0000000d;border-left:4px solid #d7f64a;font-size:14.5px}.pjx li b{color:#1f6b3f}
.pjm{background:#fff;border-radius:14px;padding:12px 14px;margin-top:16px;font-size:13.5px;color:#4b5a52}.pjm b{color:#151a22}.pjm p{margin:6px 0 0}
.pjt{display:block;background:#123d2a;color:#fff;border-radius:16px;padding:14px 16px;margin:14px 0 0;text-decoration:none}.pjt small{display:block;font:800 10.5px/1.3 Inter,sans-serif;letter-spacing:.05em;text-transform:uppercase;color:#d7f64a}.pjt b{display:block;font:800 19px/1.25 'Inter Tight',Inter,sans-serif;margin:4px 0 2px}.pjt em{font-style:normal;font-size:13px;color:#d5e2da}
.bz{list-style:none;margin:0;padding:0}.bz>li{background:#fff;border-radius:14px;padding:12px 14px;margin-top:10px;box-shadow:0 1px 2px #0000000d}
.bz .t{display:flex;align-items:baseline;gap:10px}.bz .t i{font:800 15px Inter,sans-serif;font-style:normal;color:#5b6472;min-width:22px}.bz .t b{flex:1;font:800 18px/1.2 'Inter Tight',Inter,sans-serif}.bz .t em{font-style:normal;font-weight:800;color:#1f6b3f;white-space:nowrap}
.bz u{display:block;height:8px;border-radius:4px;background:#eef0ec;margin:8px 0 6px 32px;text-decoration:none}.bz u s{display:block;height:100%;border-radius:4px;background:#1f6b3f}.bz>li:first-child u s{background:#9bbf2a}
.bz ul{list-style:none;margin:6px 0 0 32px;padding:0}.bz ul li{padding:3px 0;font-size:13.5px}.bz ul a{color:#151a22}.bz ul small{color:#5b6472;font-weight:700}.bzi{font-size:14.5px}.bzm{font-size:13px;color:#5b6472;margin-top:16px}</style>"""


def _e(s):
    import html
    return html.escape(str(s or ""), quote=True)


def _ctx(ev, lang):
    L = tour.TX.get(lang, tour.TX["en"])
    X = CT.get(lang, CT["en"])
    return L, X, tour._name(ev["n"], L), X["g"][ev["t"]], X["pl"][ev["t"]], X["pls"][ev["t"]]


def _stage(pj, X):
    return X["st0"] if not pj["played"] else X["st1"].format(k=pj["played"], t=pj["total"])


def _nat_best(alive, lang):
    code = NAT.get(lang)
    ps = [r for r in alive if r["c"] == code]
    return max(ps, key=lambda r: (r["qf"], r["title"])) if ps else None


def proj_desc(ev, pj, lang):
    L, X, evn, g, pl, pls = _ctx(ev, lang)
    fav = pj["rows"][0]
    return X["desc"].format(ev=evn, y=ev["y"], g=g, fav=fav["n"], s=sur100(fav["title"], lang), pl=pl)


def proj_body(E, k, ev, o, pj, lang):
    L, X, evn, g, pl, pls = _ctx(ev, lang)
    t = ev["t"]
    alive = [r for r in pj["rows"] if r["alive"]]
    fav = alive[0]
    no = 100 - fav["title"]
    if fav["title"] >= 50:
        mood = X["m50"][t].format(s=sur100(no, lang))
    elif fav["title"] >= 25:
        mood = X["m25"][t].format(s=sur100(no, lang))
    else:
        mood = X["m0"].format(p=pct(fav["title"], lang))
    hero = (f'<div class="pjh"><small>{_e(evn)} {ev["y"]} · {_e(g)}</small><small>{_e(X["kick"].format(st=_stage(pj, X)))}</small>'
            f'<b>{X["wins"].format(n="<span>" + _e(fav["n"]) + "</span>", s=_e(sur100(fav["title"], lang)))}</b><p>{_e(mood)}</p></div>')
    nb = _nat_best(alive, lang)
    two = alive[1] if len(alive) > 1 else None
    mk = "qf" if pj["size"] >= 16 and not _known(o, 8) else "sf" if not _known(o, 4) else None
    c2 = (f'<div><small>{tour.flag(nb["c"])} {_e(X["nat"][t])}</small><b>{pct(nb[mk], lang)}</b><span>{_e(nb["n"])} · {_e(X["qf" if mk == "qf" else "sfl"])}</span></div>' if nb and mk
          else (f'<div><small>{_e(X["out"])}</small><b>{pct(two["title"], lang)}</b><span>{_e(two["n"])}</span></div>' if two else ""))
    uns = sum(r["title"] for r in alive if not r["seeded"])
    keys = (f'<div class="pjk"><div><small>{_e(X["fav"][t])}</small><b>{pct(fav["title"], lang)}</b><span>{_e(fav["n"])}</span></div>{c2}'
            f'<div><small>{_e(X["uns"])}</small><b>{pct(uns, lang)}</b><span>{_e(sur100(uns, lang))}</span></div></div>')
    # surprises
    sp = ""
    if pj["played"]:
        ex = exploits(E, k)[:6]
        sp = (f'<h2>{_e(X["surp"])}</h2><p class="meta">{_e(X["surp_i"])}</p>'
              + (('<ul class="pjx">' + "".join(f'<li>{_e(exploit_txt(x, pj["size"], lang))}</li>' for x in ex) + "</ul>") if ex else f'<p>{_e(X["surp_none"])}</p>'))
    # liste
    B = X["B"]

    def who(r):
        nm = _e(r["n"])
        if r["n"] in tour.PAGED:
            nm = f'<a href="../joueurs/{tour.slug(r["n"])}.html">{nm}</a>'
        s = r["s"]
        sub = X["seed"].format(s=s) if str(s).isdigit() else X["tags"].get(s, "")
        return f'{tour.flag(r["c"])} {nm}' + (f"<small>{_e(sub)}</small>" if sub else "")

    def li(i, r):
        bar = lambda lab, v, c="": f'<s>{lab}</s><u><i class="{c}" style="width:{min(v, 100):.1f}%"></i></u><b>{pct(v, lang)}</b>'
        bars = bar(B[0], r["title"]) + bar(B[1], r["final"], "y")
        if pj["size"] >= 8 and not _known(o, 4):
            bars += bar(B[2], r["sf"], "z")
        if pj["size"] >= 16 and not _known(o, 8):
            bars += bar(B[3], r["qf"], "z")
        return f'<li><div class="pjr"><i>{i + 1}</i><span>{who(r)}</span><em>{pct(r["title"], lang)}</em></div><div class="pjb">{bars}</div></li>'
    first, rest = alive[:16], alive[16:]
    lst = (f'<h2>{_e(X["list"].format(pl=pl))}</h2><ul class="pjl">' + "".join(li(i, r) for i, r in enumerate(first))
           + (f'<li style="background:none;box-shadow:none;padding:0"><details><summary>{_e(X["more"].format(k=len(rest)))} ›</summary><ul class="pjl">'
              + "".join(li(i + 16, r) for i, r in enumerate(rest)) + "</ul></details></li>" if rest else "") + "</ul>")
    gone = len(pj["rows"]) - len(alive)
    if gone:
        eg = {"fr": ("", "e"), "es": ("o", "a"), "it": ("i", "e")}.get(lang, ("", ""))[t == "WTA"]
        lst += f'<p class="meta">{_e(X["gone"].format(k=gone, pls=pls, e=eg))}</p>'
    meth = '<div class="pjm">' + X["meth"].format(pl=pl, pls=pls, t=t, u=pj["u"], q=pj["q"], p=pct(fav["title"], lang), fav=_e(fav["n"]), s=sur100(fav["title"], lang)) + "</div>"
    back = f'<p><a href="{k}.html">{_e(X["back"])}</a> · <a href="../{BUZZ}">{_e(X["bz_link"])}</a></p>'
    return PCSS + f'<section class="hero"><h1>{_e(X["h1"])}</h1><p>{_e(evn)} {ev["y"]} · {_e(g)} · {tour._dates(ev, L)}</p></section>' + hero + keys + sp + lst + meth + back


def _known(o, size):
    """tous les joueurs du tour à « size » joueurs sont-ils connus ? (la barre correspondante vaudrait alors 100 %)"""
    for sz, ms in o.get("draw") or []:
        if sz == size:
            return len(ms) == size // 2 and all(m[0]["n"] and m[1]["n"] for m in ms)
    return False


def card(E, lang, k, up=""):
    """encadré qui renvoie vers la page « Qui va gagner ? » d'un tournoi (page du tournoi, accueil)"""
    for kk, ev, o, pj in projections(E):
        if kk != k:
            continue
        L, X, evn, g, pl, pls = _ctx(ev, lang)
        fav = next(r for r in pj["rows"] if r["alive"])
        return (PCSS + f'<a class="pjt" href="{up}{proj_rel(k)}"><small>{_e(X["card"].format(ev=evn, g=g))}</small>'
                f'<b>{_e(X["card_b"].format(n=fav["n"], s=sur100(fav["title"], lang)))}</b><em>{_e(X["card_i"].format(pl=pl))}</em></a>')
    return ""


def home(E, lang):
    out = ""
    for k, ev, o, pj in projections(E):
        if any(r["alive"] for r in pj["rows"]) and pj["played"] < pj["total"]:
            out += card(E, lang, k)
    return out


# ---------------------------------------------------------------- Buzz-o-mètre

def topics(E, news, lang, now=None, top=10):
    now = now or E.NOW
    Q = tour.update(E.DATA, True)
    since = now - dt.timedelta(days=DAYS)
    items = []
    for n in news:
        try:
            d = dt.datetime.fromisoformat(n["d"])
        except Exception:
            continue
        if since <= d <= now + dt.timedelta(hours=1) and not DRAME.search(n["t"]):
            items.append((n, " " + re.sub(r"[^a-z0-9]+", " ", E.norm(n["t"])) + " "))
    res = []
    for lab, key in tour._topics(E, Q, lang).items():
        if _norm(lab) in GENERIC or len(lab) < 4:
            continue
        key = " " + re.sub(r"[^a-z0-9]+", " ", key).strip() + " "
        if key.strip() in GENERIC:
            continue
        hit = [n for n, x in items if key in x]
        src = {n["s"] for n in hit if n.get("s")}
        if len(src) < 3:
            continue
        hit.sort(key=lambda n: n["d"], reverse=True)
        shown, seen = [], set()
        for n in hit:
            if n["s"] not in seen:
                seen.add(n["s"])
                shown.append(n)
            if len(shown) == 3:
                break
        res.append({"label": lab, "sources": len(src), "count": len(hit), "items": shown, "urls": {n["u"] for n in hit}})
    res.sort(key=lambda x: (-x["sources"], -x["count"], x["label"]))
    out = []
    for r in res:                     # même histoire déjà comptée (articles presque tous en commun avec un sujet du dessus)
        if any(len(r["urls"] & o["urls"]) >= 0.8 * len(r["urls"]) for o in out):
            continue
        out.append(r)
        if len(out) >= top:
            break
    return out


def period(now, lang):
    X = CT.get(lang, CT["en"])
    T = E_T(lang)
    a = (now - dt.timedelta(days=DAYS - 1)).astimezone(PARIS)
    b = now.astimezone(PARIS)
    m = T["months"]
    if a.month == b.month:
        return X["per"][0].format(a=a.day, b=b.day, m=m[b.month - 1])
    return X["per"][1].format(a=a.day, ma=m[a.month - 1], b=b.day, m=m[b.month - 1])


_ENGINE = {}


def E_T(lang):
    E = _ENGINE.get("E")
    return E.T.get(lang, E.T["en"]) if E else {"months": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()}


def buzz_body(E, news, lang):
    X = CT.get(lang, CT["en"])
    tp = topics(E, news, lang)
    nsrc = len({n["s"] for n in news if n.get("s") and dt.datetime.fromisoformat(n["d"]) >= E.NOW - dt.timedelta(days=DAYS)})
    mx = max((t["sources"] for t in tp), default=1)
    li = ""
    for i, t in enumerate(tp):
        hl = "".join(f'<li><small>{_e(it["s"])} :</small> <a href="{_e(it["u"])}" target="_blank" rel="noopener">{_e(it["t"])}</a></li>' for it in t["items"])
        li += (f'<li><div class="t"><i>{i + 1}</i><b>{_e(t["label"])}</b><em>{_e(X["bz_n"].format(n=t["sources"]))}</em></div>'
               f'<u><s style="width:{round(100 * t["sources"] / mx)}%"></s></u><ul>{hl}</ul></li>')
    body = (PCSS + f'<section class="hero"><h1>{_e(X["bz_h1"])}</h1><p>{_e(X["bz_sub"])}</p></section>'
            + f'<p class="bzi">{_e(X["bz_lead"].format(per=period(E.NOW, lang), n=nsrc))}</p>'
            + (f'<ol class="bz">{li}</ol>' if li else f'<p>{_e(X["bz_none"])}</p>') + f'<p class="bzm">{_e(X["bz_foot"])}</p>')
    for k, ev, o, pj in projections(E):
        body += card(E, lang, k)
    return body, tp


def pages(E, lang, urls, base_out, news):
    _ENGINE["E"] = E
    X = CT.get(lang)
    if not X:
        return
    body, tp = buzz_body(E, news, lang)
    with open(os.path.join(base_out, BUZZ), "w", encoding="utf-8") as f:
        f.write(E.page(lang, BUZZ, X["bz_title"], X["bz_desc"].format(top=tp[0]["label"] if tp else "—"), body, BUZZ,
                       ld=[{"@type": "ItemList", "name": X["bz_h1"], "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": t["label"]} for i, t in enumerate(tp)]}]))
    urls.append(E.CFG["site"] + E.lang_prefix(lang) + BUZZ)
    os.makedirs(os.path.join(base_out, "tournois"), exist_ok=True)
    for k, ev, o, pj in projections(E):
        if not any(r["alive"] for r in pj["rows"]):
            continue
        L, X2, evn, g, pl, pls = _ctx(ev, lang)
        rel = proj_rel(k)
        ttl = X2["title"].format(ev=evn, y=ev["y"], g=g, pl=pl)
        with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
            f.write(E.page(lang, rel, f'{ttl} | {E.CFG["name"]}', proj_desc(ev, pj, lang), proj_body(E, k, ev, o, pj, lang), "calendrier.html"))
        urls.append(E.CFG["site"] + E.lang_prefix(lang) + rel)


# ---------------------------------------------------------------- réseaux : visuels et programmation (en français)

def _paris(t):
    return t.astimezone(PARIS)


def schedule(posts, want, gap_h=3, per_day=2):
    """Premier créneau ≥ want : en journée (9 h 30 – 21 h à Paris), à 3 h au moins d'une autre publication automatique,
    2 au plus par jour. Jamais la nuit."""
    ts = []
    for p in posts:
        try:
            ts.append(dt.datetime.fromisoformat(p["not_before"]))
        except Exception:
            pass
    t = _paris(want).replace(second=0, microsecond=0)
    for _ in range(400):
        h = t.hour + t.minute / 60
        if h < 9.5:
            t = t.replace(hour=9, minute=30)
            continue
        if h > 21:
            t = (t + dt.timedelta(days=1)).replace(hour=9, minute=30)
            continue
        if sum(1 for x in ts if _paris(x).date() == t.date()) >= per_day:
            t = (t + dt.timedelta(days=1)).replace(hour=9, minute=30)
            continue
        if any(abs((x - t).total_seconds()) < gap_h * 3600 for x in ts):
            t += dt.timedelta(minutes=30)
            continue
        return t
    return t


def _moment(o, pj):
    """moment clé du tournoi : tableau publié (avant / tout début), ou quarts de finale connus et pas encore joués"""
    for size, ms in o.get("draw") or []:
        if size == 8 and len(ms) == 4 and all(m[0]["n"] and m[1]["n"] for m in ms) and not any(m[0]["w"] or m[1]["w"] for m in ms):
            return "quarts"
    if pj["played"] <= max(2, pj["total"] // 10):
        return "tableau"
    return None


def auto(E, news, force=False):
    """Programme les publications automatiques (jamais au premier passage) :
    - Buzz-o-mètre : chaque lundi, carrousel + story à midi (Paris), reel en fin d'après-midi ;
    - Qui va gagner ? : grand tournoi au tableau publié, puis quarts de finale connus (une fois chacun)."""
    path = os.path.join(E.DATA, STATE)
    first = not os.path.exists(path)
    st = load(path, {"posts": [], "done": []})
    if first and not force:
        st["init"] = E.NOW.isoformat()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
        print("   chances : état des publications créé, rien de programmé au premier passage")
        return
    has_ff = bool(shutil.which("ffmpeg"))
    cards = os.path.join(E.DATA, CARDS)
    now_p = _paris(E.NOW)
    st["posts"] = [p for p in st["posts"] if p.get("not_before", "") >= (E.NOW - dt.timedelta(days=10)).isoformat()]
    changed = False
    import visuels
    os.makedirs(cards, exist_ok=True)
    for f in os.listdir(cards):              # visuels de plus de 15 jours
        if (E.NOW.timestamp() - os.path.getmtime(os.path.join(cards, f))) > 15 * 86400:
            os.remove(os.path.join(cards, f))
    # Buzz-o-mètre du lundi
    wk = now_p.date().isoformat()
    if now_p.weekday() == 0 and now_p.hour >= 10 and wk not in st.setdefault("buzz_done", []) and (has_ff or now_p.hour >= 12 or force):
        tp = topics(E, news, "fr")
        if len(tp) >= 5:
            slug = f"buzz-{wk}"
            files = visuels.buzz(tp, period(E.NOW, "fr"), cards, slug, reel=has_ff)
            ig, fb, com = visuels.buzz_captions(tp, period(E.NOW, "fr"), E.CFG["site"] + BUZZ)
            noon = now_p.replace(hour=12, minute=0, second=0, microsecond=0)
            t1 = schedule(st["posts"], max(noon, now_p + dt.timedelta(minutes=20)))
            exp = (now_p.replace(hour=23, minute=0) + dt.timedelta(days=1)).isoformat()
            st["posts"].append({"id": f"{slug}-carrousel", "not_before": t1.isoformat(), "expires": exp, "wait_url": E.CFG["site"] + BUZZ,
                                "carousel": [{"image": "social_special/" + os.path.basename(f)} for f in files if re.search(r"-\d\d\.jpg$", f)],
                                "story": f"social_special/{slug}-story.jpg", "ig": ig, "fb": fb, "first_comment": com})
            if any(f.endswith(".mp4") for f in files):
                t2 = schedule(st["posts"], max(now_p.replace(hour=18, minute=0), t1 + dt.timedelta(hours=3)))
                st["posts"].append({"id": f"{slug}-reel", "not_before": t2.isoformat(), "expires": exp, "wait_url": E.CFG["site"] + BUZZ,
                                    "reel": f"social_special/{slug}-reel.mp4", "ig": ig})
            print(f"   buzz-o-mètre : visuels prêts ({len(files)} fichiers), réseaux à partir de {t1:%d/%m %H:%M}")
        st["buzz_done"] = (st["buzz_done"] + [wk])[-10:]
        changed = True
    # Qui va gagner ?
    if has_ff or force:
        for k, ev, o, pj in projections(E):
            mo = _moment(o, pj)
            if not mo or f"{k}|{mo}" in st["done"]:
                continue
            alive = [r for r in pj["rows"] if r["alive"]]
            if len(alive) < 4:
                continue
            L, X, evn, g, pl, pls = _ctx(ev, "fr")
            slug = f"chances-{k}-{mo}"
            ex = (exploits(E, k) or [None])[0]
            ext = (exploit_txt(ex, pj["size"], "fr"), ex) if ex else None
            files = visuels.projections(pj, ev, evn, g, mo, cards, slug, exploit=ext, reel=has_ff)
            url = E.CFG["site"] + proj_rel(k)
            ig, fb, com = visuels.proj_captions(pj, ev, evn, g, mo, url, exploit=ext)
            t1 = schedule(st["posts"], now_p + dt.timedelta(minutes=20))
            exp = ((tour._d(ev["d"]) + dt.timedelta(days=1)).isoformat() + "T22:00:00+00:00") if mo == "tableau" else (E.NOW + dt.timedelta(hours=40)).isoformat()
            st["posts"].append({"id": f"{slug}-carrousel", "not_before": t1.isoformat(), "expires": exp, "wait_url": url,
                                "carousel": [{"image": "social_special/" + os.path.basename(f)} for f in files if re.search(r"-\d\d\.jpg$", f)],
                                "story": f"social_special/{slug}-story.jpg", "ig": ig, "fb": fb, "first_comment": com})
            if any(f.endswith(".mp4") for f in files):
                t2 = schedule(st["posts"], t1 + dt.timedelta(hours=3))
                st["posts"].append({"id": f"{slug}-reel", "not_before": t2.isoformat(), "expires": exp, "wait_url": url,
                                    "reel": f"social_special/{slug}-reel.mp4", "ig": ig})
            st["done"] = (st["done"] + [f"{k}|{mo}"])[-60:]
            changed = True
            print(f"   chances : {k} ({mo}) visuels prêts ({len(files)} fichiers), réseaux à partir de {t1:%d/%m %H:%M}")
    if changed:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)


def copy_cards(E):
    """visuels gardés dans data/tennis_cards (commités par le robot) -> _site/social_special à chaque build"""
    src = os.path.join(E.DATA, CARDS)
    if os.path.isdir(src):
        dst = os.path.join(E.OUT, "social_special")
        os.makedirs(dst, exist_ok=True)
        for f in os.listdir(src):
            shutil.copy(os.path.join(src, f), os.path.join(dst, f))
