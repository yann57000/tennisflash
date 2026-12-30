"""« Où regarder » pour chaque tournoi : tennis-tv/<clé>.html (fr/en/es/it) et la liste des tournois sur tennis-tv.html.

Diffuseurs : vérifiés au 30 décembre 2026 (communiqués des circuits, des tournois et des chaînes, presse spécialisée).
Une case à None s'affiche « à confirmer ». u=True : diffuseur de la saison 2026, sans contrat 2027 annoncé (astérisque sur la page).
À revoir à chaque changement de droits (beIN reprend l'ATP en France en 2028, contrat WTA France à renouveler, etc.).
"""
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

AS_OF = dt.date(2026, 12, 30)
DIR = "tennis-tv"
HUB = "tennis-tv.html"
BEFORE, AHEAD, SOON = 14, 120, 21          # pages pour les tournois finis depuis moins de 14 jours et ceux qui commencent dans les 120 jours

# ---------------------------------------------------------------- zones et pays

REG = ["FR", "DE", "IT", "ES", "UK", "MENA", "SSA", "US", "CA", "LATAM", "AU", "NZ", "IN"]
FIRST = {"fr": ["FR", "SSA", "MENA", "CA"], "en": ["UK", "US", "CA", "AU"], "es": ["ES", "LATAM", "US"], "it": ["IT"]}
FLAG = {"FR": "🇫🇷", "DE": "🇩🇪", "IT": "🇮🇹", "ES": "🇪🇸", "UK": "🇬🇧", "MENA": "🌍", "SSA": "🌍", "US": "🇺🇸", "CA": "🇨🇦", "LATAM": "🌎", "AU": "🇦🇺", "NZ": "🇳🇿", "IN": "🇮🇳"}
RN = {"fr": {"FR": "France", "DE": "Allemagne et Autriche", "IT": "Italie", "ES": "Espagne", "UK": "Royaume-Uni et Irlande", "MENA": "Maghreb et Moyen-Orient", "SSA": "Afrique subsaharienne",
             "US": "États-Unis", "CA": "Canada", "LATAM": "Amérique latine et Caraïbes", "AU": "Australie", "NZ": "Nouvelle-Zélande", "IN": "Inde et pays voisins"},
      "en": {"FR": "France", "DE": "Germany and Austria", "IT": "Italy", "ES": "Spain", "UK": "United Kingdom and Ireland", "MENA": "North Africa and Middle East", "SSA": "Sub-Saharan Africa",
             "US": "United States", "CA": "Canada", "LATAM": "Latin America and Caribbean", "AU": "Australia", "NZ": "New Zealand", "IN": "India and subcontinent"},
      "es": {"FR": "Francia", "DE": "Alemania y Austria", "IT": "Italia", "ES": "España", "UK": "Reino Unido e Irlanda", "MENA": "Magreb y Oriente Medio", "SSA": "África subsahariana",
             "US": "Estados Unidos", "CA": "Canadá", "LATAM": "América Latina y el Caribe", "AU": "Australia", "NZ": "Nueva Zelanda", "IN": "India y países vecinos"},
      "it": {"FR": "Francia", "DE": "Germania e Austria", "IT": "Italia", "ES": "Spagna", "UK": "Regno Unito e Irlanda", "MENA": "Nord Africa e Medio Oriente", "SSA": "Africa subsahariana",
             "US": "Stati Uniti", "CA": "Canada", "LATAM": "America Latina e Caraibi", "AU": "Australia", "NZ": "Nuova Zelanda", "IN": "India e Paesi vicini"}}


def C(b, free="", u=False):
    return {"b": b, "free": free, "u": u}


# ---------------------------------------------------------------- diffuseurs par famille de tournois

TV = {
    "AO": {"FR": C("Eurosport, HBO Max, Canal+"), "DE": C("Eurosport"), "IT": C("Eurosport"), "ES": C("Eurosport"), "UK": C("TNT Sports, HBO Max"),
           "MENA": C("beIN SPORTS"), "SSA": C("SuperSport"), "US": C("ESPN, Tennis Channel"), "CA": C("TSN, RDS"), "LATAM": C("ESPN, Disney+"),
           "AU": C("Nine, 9Now, Stan Sport", "9Now"), "NZ": C("Sky Sport"), "IN": C("Sony Sports, Sony LIV")},
    "RG": {"FR": C("France Télévisions, Prime Video", "France 2, France 3, France 4, france.tv"), "DE": C("Eurosport, HBO Max"), "IT": C("Eurosport, HBO Max"), "ES": C("Eurosport, HBO Max"),
           "UK": C("TNT Sports, HBO Max"), "MENA": C("beIN SPORTS"), "SSA": C("SuperSport", u=True), "US": C("TNT, truTV, HBO Max"), "CA": C("TSN", u=True),
           "LATAM": C("ESPN, Disney+", u=True), "AU": C("Nine, Stan Sport", "9Now", True), "NZ": C("Sky Sport", u=True), "IN": C("Sony Sports, Sony LIV")},
    "WIM": {"FR": C("beIN SPORTS"), "DE": C("Prime Video"), "IT": C("Sky Sport, NOW"), "ES": C("Movistar Plus+", u=True), "UK": C("BBC, TNT Sports (finales)", "BBC One, BBC Two, iPlayer"),
            "MENA": C("beIN SPORTS"), "SSA": C("SuperSport", u=True), "US": C("ESPN, ABC"), "CA": C("TSN, RDS", u=True), "LATAM": C("ESPN, Disney+", u=True),
            "AU": C("Nine, Stan Sport", "9Now"), "NZ": C("ESPN (Disney+)", u=True), "IN": C("Star Sports, JioHotstar", u=True)},
    "USO": {"FR": C("Eurosport, HBO Max", u=True), "DE": C("Sporteurope.TV"), "IT": C("SuperTennis", "SuperTennis"), "ES": C("Movistar Plus+", u=True), "UK": C("Sky Sports, NOW"),
            "MENA": C("beIN SPORTS"), "SSA": C("SuperSport", u=True), "US": C("ESPN, ABC", "ABC"), "CA": C("TSN, RDS", u=True), "LATAM": C("ESPN, Disney+", u=True),
            "AU": C("Nine, Stan Sport", "9Now", True), "NZ": C("ESPN (Disney+)", u=True), "IN": C("Star Sports, JioHotstar")},
    "ATP": {"FR": C("Eurosport, HBO Max"), "DE": C("Sky Sport, WOW"), "IT": C("Sky Sport, NOW"), "ES": C("Movistar Plus+", u=True), "UK": C("Sky Sports, NOW"),
            "MENA": C("beIN SPORTS"), "SSA": C("SuperSport, Canal+ Afrique", u=True), "US": C("Tennis Channel"), "CA": C("TSN, RDS", u=True), "LATAM": C("ESPN, Disney+", u=True),
            "AU": C("beIN SPORTS"), "NZ": C("ESPN (Disney+)", u=True), "IN": C("FanCode")},
    "ATPF": {"FR": C("Eurosport, HBO Max"), "DE": C("Sky Sport, WOW"), "IT": C("Sky Sport, NOW", "Mediaset (8 matchs)"), "ES": C("Movistar Plus+", u=True), "UK": C("Sky Sports, NOW"),
             "MENA": C("beIN SPORTS"), "SSA": None, "US": C("Tennis Channel"), "CA": None, "LATAM": None, "AU": C("beIN SPORTS"), "NZ": C("ESPN (Disney+)", u=True), "IN": C("FanCode")},
    "WTA": {"FR": C("beIN SPORTS", u=True), "DE": C("Sky Sport, WOW"), "IT": C("Sky Sport, NOW, SuperTennis", "SuperTennis"), "ES": C("Tennis Channel", u=True), "UK": C("Sky Sports, NOW"),
            "MENA": C("DAZN", u=True), "SSA": C("SuperSport, New World TV", u=True), "US": C("Tennis Channel"), "CA": C("TSN, RDS", u=True),
            "LATAM": C("FOX, Fox One, Tubi (Brésil : CazéTV)"), "AU": C("beIN SPORTS, Stan Sport", u=True), "NZ": C("Sky Sport"), "IN": C("Tennis Channel", u=True)},
    "WTAF": {"FR": C("beIN SPORTS", u=True), "DE": C("Sky Sport, WOW"), "IT": C("Sky Sport, NOW, SuperTennis", "SuperTennis"), "ES": C("Tennis Channel", u=True), "UK": C("Sky Sports, NOW"),
             "MENA": C("DAZN", u=True), "SSA": C("SuperSport, New World TV", u=True), "US": C("Tennis Channel"), "CA": C("TSN", u=True),
             "LATAM": C("FOX, Fox One, Tubi"), "AU": C("beIN SPORTS, Stan Sport", u=True), "NZ": C("Sky Sport"), "IN": C("Tennis Channel", u=True)},
    "UC": {"FR": C("Eurosport, HBO Max"), "DE": C("Sky Sport, Tennis Channel"), "IT": C("SuperTennis", "SuperTennis"), "ES": C("TVE, RTVE Play, Tennis Channel", "TVE, RTVE Play"),
           "UK": C("Sky Sports, Tennis Channel"), "MENA": C("W Sport"), "SSA": C("SuperSport"), "US": C("Tennis Channel"), "CA": C("TSN, RDS"),
           "LATAM": C("TyC Sports (Brésil : N Sports)"), "AU": C("Nine, 9Now, Stan Sport", "9Now"), "NZ": C("Sky Sport"), "IN": C("Sony Sports, Tennis Channel")},
    "DC": {"FR": C("beIN SPORTS", u=True), "DE": None, "IT": None, "ES": C("Movistar Plus+", u=True), "UK": C("Tennis Channel", u=True), "MENA": C("beIN SPORTS", u=True),
           "SSA": C("SuperSport", u=True), "US": C("Tennis Channel"), "CA": None, "LATAM": None, "AU": C("beIN SPORTS", u=True), "NZ": None, "IN": None},
    "BJK": {"FR": C("beIN SPORTS"), "DE": C("Tennis Channel", u=True), "IT": C("SuperTennis", "SuperTennis", True), "ES": C("Tennis Channel"), "UK": C("BBC, Tennis Channel", "BBC", True),
            "MENA": C("beIN SPORTS"), "SSA": C("SuperSport", u=True), "US": C("Tennis Channel"), "CA": C("CBC", u=True), "LATAM": C("TyC Sports", u=True),
            "AU": C("beIN SPORTS, Nine", "Nine", True), "NZ": None, "IN": None},
}
# heures de début (heure locale du tournoi) : seulement quand elles sont publiées et stables
SESS = {"AO": [("day", 11, 0), ("night", 19, 0)], "RG": [("day", 11, 0), ("night", 20, 15)], "WIM": [("day", 11, 0), ("centre", 13, 30)], "USO": [("day", 11, 0), ("night", 19, 0)]}
STREAM = {"ATP": "tv", "ATPF": "tv", "WTA": "wta", "WTAF": "wta"}

TZ = {"'s-Hertogenbosch": "Europe/Amsterdam", "Rosmalen": "Europe/Amsterdam", "Rotterdam": "Europe/Amsterdam", "Abu Dhabi": "Asia/Dubai", "Dubai": "Asia/Dubai", "Doha": "Asia/Qatar",
      "Acapulco": "America/Mexico_City", "Guadalajara": "America/Mexico_City", "Mérida": "America/Merida", "Monterrey": "America/Monterrey", "Los Cabos": "America/Mazatlan",
      "Adelaide": "Australia/Adelaide", "Brisbane": "Australia/Brisbane", "Hobart": "Australia/Hobart", "Melbourne": "Australia/Melbourne", "Perth / Sydney": "Australia/Sydney",
      "Almaty": "Asia/Almaty", "Athens": "Europe/Athens", "Auckland": "Pacific/Auckland", "Bad Homburg": "Europe/Berlin", "Berlin": "Europe/Berlin", "Halle": "Europe/Berlin",
      "Hamburg": "Europe/Berlin", "Munich": "Europe/Berlin", "Stuttgart": "Europe/Berlin", "Barcelona": "Europe/Madrid", "Madrid": "Europe/Madrid", "Santa Ponsa": "Europe/Madrid",
      "Basel": "Europe/Zurich", "Geneva": "Europe/Zurich", "Gstaad": "Europe/Zurich", "Beijing": "Asia/Shanghai", "Chengdu": "Asia/Shanghai", "Guangzhou": "Asia/Shanghai",
      "Hangzhou": "Asia/Shanghai", "Ningbo": "Asia/Shanghai", "Shanghai": "Asia/Shanghai", "Wuhan": "Asia/Shanghai", "Hong Kong": "Asia/Hong_Kong", "Hong Kong SAR": "Asia/Hong_Kong",
      "Bogotá": "America/Bogota", "Brussels": "Europe/Brussels", "Bucharest": "Europe/Bucharest", "Cluj-Napoca": "Europe/Bucharest", "Iași": "Europe/Bucharest",
      "Buenos Aires": "America/Argentina/Buenos_Aires", "Båstad": "Europe/Stockholm", "Stockholm": "Europe/Stockholm", "Chennai": "Asia/Kolkata", "Estoril": "Europe/Lisbon",
      "Eastbourne": "Europe/London", "London": "Europe/London", "Nottingham": "Europe/London", "Wimbledon": "Europe/London", "Kitzbühel": "Europe/Vienna", "Linz": "Europe/Vienna",
      "Vienna": "Europe/Vienna", "Lyon": "Europe/Paris", "Montpellier": "Europe/Paris", "Nanterre": "Europe/Paris", "Paris": "Europe/Paris", "Roquebrune-Cap-Martin": "Europe/Paris",
      "Rouen": "Europe/Paris", "Strasbourg": "Europe/Paris", "Manila": "Asia/Manila", "Marrakech": "Africa/Casablanca", "Marrakesh": "Africa/Casablanca", "Rabat": "Africa/Casablanca",
      "Montreal": "America/Toronto", "Toronto": "America/Toronto", "Ostrava": "Europe/Prague", "Prague": "Europe/Prague", "Osaka": "Asia/Tokyo", "Tokyo": "Asia/Tokyo",
      "Reggio Calabria": "Europe/Rome", "Rome": "Europe/Rome", "Turin": "Europe/Rome", "Rio de Janeiro": "America/Sao_Paulo", "São Paulo": "America/Sao_Paulo",
      "Santiago": "America/Santiago", "Seoul": "Asia/Seoul", "Singapore": "Asia/Singapore", "Umag": "Europe/Zagreb",
      "Austin": "America/Chicago", "Dallas": "America/Chicago", "Houston": "America/Chicago", "Memphis": "America/Chicago", "Los Angeles": "America/Los_Angeles",
      "Indian Wells": "America/Los_Angeles", "Charleston": "America/New_York", "Charlotte": "America/New_York", "Cincinnati": "America/New_York", "Mason": "America/New_York",
      "Delray Beach": "America/New_York", "Miami": "America/New_York", "Miami Gardens": "America/New_York", "New York": "America/New_York", "New York City": "America/New_York",
      "Washington": "America/New_York", "Washington DC": "America/New_York", "Winston-Salem": "America/New_York"}

# ---------------------------------------------------------------- textes

W = {
    "fr": {"t": "Où regarder {n} {y} : chaînes TV par pays et horaires", "h1": "Où regarder {n} {y}", "sub": "{d} · {l}. Les chaînes pays par pays et l'heure chez vous.",
           "desc": "{n} {y} à la télé : sur quelle chaîne regarder le tournoi en France, en Afrique, en Europe et dans le monde, et à quelle heure chez vous.",
           "you": "À votre heure", "noon": "Quand il est {h} à {c}", "ityou": "chez vous", "diff": "Décalage avec chez vous", "same": "même heure",
           "day": "Session de jour", "night": "Session de nuit", "centre": "Court central", "where": "Les chaînes par pays", "c": "Pays", "ch": "Diffuseur", "free": "gratuit",
           "tbc": "à confirmer", "u": "* Diffuseur de la saison 2026 : la reconduction pour {y} n'est pas encore annoncée.",
           "hours": "Les horaires dans le monde", "conv": "Quelle heure chez vous ?", "city": "Ville", "loc": "Heure à {c}", "hnote": "* La veille.",
           "tv": "Tennis TV, le service de streaming de l'ATP, diffuse tous les matchs du tableau principal dans la plupart des pays.",
           "wta": "WTA TV, le service de streaming de la WTA, prend le relais dans les pays sans diffuseur exclusif.",
           "note": "Liste au {d}. Les droits TV peuvent changer : vérifiez auprès du tournoi ou de votre opérateur. Les horaires des matchs dépendent du programme du jour.",
           "none": "Les diffuseurs de ce tournoi n'ont pas encore été confirmés.", "page": "Le tournoi : tableau, inscrits et actu →", "live": "Suivre les scores en direct →",
           "all": "Où regarder les autres tournois →", "hub": "Où regarder les tournois en cours et à venir", "now": "En cours", "soon": "À venir", "tvl": "📺 Où regarder le tournoi →"},
    "en": {"t": "Where to watch {n} {y}: TV channels by country and times", "h1": "Where to watch {n} {y}", "sub": "{d} · {l}. TV channels country by country and the time where you live.",
           "desc": "{n} {y} on TV: which channel shows the tournament in the UK, the US, Europe, Africa and Asia, and what time it starts where you live.",
           "you": "In your time zone", "noon": "When it is {h} in {c}", "ityou": "where you are", "diff": "Time difference with you", "same": "same time",
           "day": "Day session", "night": "Night session", "centre": "Centre Court", "where": "TV channels by country", "c": "Country", "ch": "Broadcaster", "free": "free",
           "tbc": "to be confirmed", "u": "* 2026 broadcaster: renewal for {y} not announced yet.",
           "hours": "Start times around the world", "conv": "What time is it where you are?", "city": "City", "loc": "Time in {c}", "hnote": "* The day before.",
           "tv": "Tennis TV, the ATP's streaming service, shows every main-draw match in most countries.",
           "wta": "WTA TV, the WTA's streaming service, covers countries with no exclusive broadcaster.",
           "note": "List as of {d}. TV rights can change: check with the tournament or your provider. Match times depend on the daily order of play.",
           "none": "Broadcasters for this tournament have not been confirmed yet.", "page": "The tournament: draw, entry list and news →", "live": "Follow the live scores →",
           "all": "Where to watch other tournaments →", "hub": "Where to watch current and upcoming tournaments", "now": "Now on", "soon": "Coming up", "tvl": "📺 Where to watch →"},
    "es": {"t": "Dónde ver {n} {y}: canales de TV por país y horarios", "h1": "Dónde ver {n} {y}", "sub": "{d} · {l}. Los canales país por país y la hora en tu zona.",
           "desc": "{n} {y} en TV: en qué canal ver el torneo en España, América Latina, Estados Unidos y el resto del mundo, y a qué hora en tu zona.",
           "you": "En tu hora local", "noon": "Cuando son las {h} en {c}", "ityou": "en tu zona", "diff": "Diferencia horaria contigo", "same": "misma hora",
           "day": "Sesión diurna", "night": "Sesión nocturna", "centre": "Pista central", "where": "Canales por país", "c": "País", "ch": "Canal", "free": "gratis",
           "tbc": "por confirmar", "u": "* Canal de la temporada 2026: la renovación para {y} aún no se ha anunciado.",
           "hours": "Los horarios en el mundo", "conv": "¿Qué hora es en tu zona?", "city": "Ciudad", "loc": "Hora en {c}", "hnote": "* El día anterior.",
           "tv": "Tennis TV, el servicio de streaming de la ATP, emite todos los partidos del cuadro principal en la mayoría de países.",
           "wta": "WTA TV, el servicio de streaming de la WTA, cubre los países sin canal exclusivo.",
           "note": "Lista a {d}. Los derechos pueden cambiar: compruébalo con el torneo o tu operador. Los horarios dependen del orden de juego de cada día.",
           "none": "Los canales de este torneo aún no están confirmados.", "page": "El torneo: cuadro, inscritos y noticias →", "live": "Sigue los resultados en vivo →",
           "all": "Dónde ver los otros torneos →", "hub": "Dónde ver los torneos en curso y próximos", "now": "En juego", "soon": "Próximos", "tvl": "📺 Dónde verlo →"},
    "it": {"t": "Dove vedere {n} {y}: canali TV per Paese e orari", "h1": "Dove vedere {n} {y}", "sub": "{d} · {l}. I canali Paese per Paese e l'orario a casa tua.",
           "desc": "{n} {y} in TV: su quale canale vedere il torneo in Italia, in Europa e nel mondo, e a che ora a casa tua.",
           "you": "Alla tua ora", "noon": "Quando sono le {h} a {c}", "ityou": "da te", "diff": "Differenza di fuso con te", "same": "stessa ora",
           "day": "Sessione diurna", "night": "Sessione serale", "centre": "Campo centrale", "where": "I canali per Paese", "c": "Paese", "ch": "Emittente", "free": "in chiaro",
           "tbc": "da confermare", "u": "* Emittente della stagione 2026: il rinnovo per il {y} non è ancora annunciato.",
           "hours": "Gli orari nel mondo", "conv": "Che ora è da te?", "city": "Città", "loc": "Ora a {c}", "hnote": "* Il giorno prima.",
           "tv": "Tennis TV, il servizio streaming dell'ATP, trasmette tutti i match del tabellone principale nella maggior parte dei Paesi.",
           "wta": "WTA TV, il servizio streaming della WTA, copre i Paesi senza emittente esclusiva.",
           "note": "Lista al {d}. I diritti TV possono cambiare: verifica con il torneo o con il tuo operatore. Gli orari dipendono dal programma del giorno.",
           "none": "Le emittenti di questo torneo non sono ancora confermate.", "page": "Il torneo: tabellone, iscritti e notizie →", "live": "Segui i risultati in diretta →",
           "all": "Dove vedere gli altri tornei →", "hub": "Dove vedere i tornei in corso e in arrivo", "now": "In corso", "soon": "In arrivo", "tvl": "📺 Dove vederlo →"},
}
# noms des Brésil/matchs dans les cases : traduits au vol
LOCAL = {"en": [("Brésil", "Brazil"), ("finales", "finals"), ("matchs", "matches")], "es": [("Brésil", "Brasil"), ("finales", "finales"), ("matchs", "partidos")],
         "it": [("Brésil", "Brasile"), ("finales", "finali"), ("matchs", "match")]}
MON = {"fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"],
       "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
       "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
       "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]}
CSS = ("<style>.wl a{display:flex;align-items:center;gap:10px;background:#fff;border-radius:12px;padding:10px 14px;margin:8px 0;text-decoration:none;color:#151a22;box-shadow:0 1px 2px #0000000d}"
       ".wl a span{flex:1;min-width:0}.wl small{display:block;color:#5b6472;font-size:12px}.wl b{font-weight:800}.wl i{font-style:normal;color:#1f6b3f;font-weight:700;white-space:nowrap}"
       ".wl h3{margin:14px 0 4px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#5b6472}.tvb{display:inline-block;margin:10px 0;background:#123d2a;color:#d7f64a;font-weight:800;padding:10px 14px;border-radius:12px;text-decoration:none}</style>")


def family(ev):
    k, n = ev["k"], ev["n"]
    if k == "Grand Slam":
        return {"Australian Open": "AO", "French Open": "RG", "Roland Garros": "RG", "Wimbledon": "WIM", "US Open": "USO"}.get(n)
    return {"ATP 1000": "ATP", "ATP 500": "ATP", "ATP 250": "ATP", "ATP Finals": "ATPF", "WTA 1000": "WTA", "WTA 500": "WTA", "WTA 250": "WTA",
            "WTA Finals": "WTAF", "United Cup": "UC", "Davis Cup": "DC", "Billie Jean King Cup": "BJK"}.get(k)


def city(ev):
    return ev["l"].split(",")[0].strip()


def zone(ev):
    z = TZ.get(city(ev))
    return ZoneInfo(z) if z else None


def cells(ev, fam):
    tv = dict(TV.get(fam) or {})
    if fam == "WTA":                         # tournois WTA aux États-Unis et en Allemagne : vendus par chaque tournoi, non couverts ici
        country = ev["l"].split(",")[-1].strip()
        if country == "United States":
            tv["US"] = None
        if country == "Germany":
            tv["DE"] = None
    return tv


def key(ev, tour):
    import draws
    return draws.key(ev, tour.slug)


def selected(evs, today):
    d = dt.date.fromisoformat
    return [ev for ev in evs if d(ev["e"]) >= today - dt.timedelta(days=BEFORE) and d(ev["d"]) <= today + dt.timedelta(days=AHEAD) and family(ev) and zone(ev) and not (ev["k"] == "Grand Slam" and ev["t"] == "WTA")]


def _date(d, lang):
    return f"{d.day}{'er' if lang == 'fr' and d.day == 1 else ''} {MON[lang][d.month - 1]} {d.year}" if lang != "en" else f"{d.day} {MON['en'][d.month - 1]} {d.year}"


def _dump(o):
    return json.dumps(o, ensure_ascii=False).replace("</", "<\\/")


def page(E, tour, lang, ev, urls, base_out, cities):
    import demand
    x, e = W.get(lang, W["en"]), E.e
    L = tour.TX.get(lang, tour.TX["en"])
    fam, z = family(ev), zone(ev)
    n, y, c = tour._name(ev["n"], L), ev["y"], city(ev).split("/")[0].strip()
    start = dt.date.fromisoformat(ev["d"])
    ref = dt.datetime(start.year, start.month, start.day, 12, 0, tzinfo=z)
    sess = [(x[k], dt.datetime(start.year, start.month, start.day, h, m, tzinfo=z)) for k, h, m in SESS.get(fam, [])] or [(x["noon"].format(h="12:00" if lang != "fr" else "12 h", c=c), ref)]

    def hm(t, tz):
        l = t.astimezone(ZoneInfo(tz))
        s = (f"{l.hour} h" + (f" {l.minute:02d}" if l.minute else "")) if lang == "fr" else f"{l:%H:%M}"
        return s + ("*" if l.date() < t.date() else "")
    iso = lambda t: t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    you = "".join(f'<tr><td>{e(lab)}</td><td class="n"><b data-t="{iso(t)}"></b></td></tr>' for lab, t in sess)
    you += f'<tr><td>{x["diff"]}</td><td class="n"><b id="tzd" data-o="{int(ref.utcoffset().total_seconds() // 60)}"></b></td></tr>'
    tv = cells(ev, fam)
    order = FIRST.get(lang, []) + [r for r in REG if r not in FIRST.get(lang, [])]
    if lang == "fr" or lang not in LOCAL:
        loc = lambda s: s
    else:
        def loc(s):
            for a, b in LOCAL[lang]:
                s = s.replace(a, b)
            return s
    anyu = False
    rows = ""
    for r in order:
        v = tv.get(r)
        if v and v["u"]:
            anyu = True
        val = (f'<b>{e(loc(v["b"]))}</b>{"*" if v["u"] else ""}' + (f' <small>({e(loc(v["free"]))} : {x["free"]})</small>' if v["free"] else "")) if v else f'<span class="meta">{x["tbc"]}</span>'
        rows += f'<tr><td>{FLAG[r]} {e(RN.get(lang, RN["en"])[r])}</td><td>{val}</td></tr>'
    known = any(tv.values())
    chans = (f'<h2>{x["where"]}</h2><table class="st"><tr><th>{x["c"]}</th><th>{x["ch"]}</th></tr>{rows}</table>'
             + (f'<p class="meta">{e(x["u"].format(y=y))}</p>' if anyu else "")
             + (f'<p>{e(x[STREAM[fam]])}</p>' if fam in STREAM else "")) if known else f'<h2>{x["where"]}</h2><p>{x["none"]}</p>'
    head = "".join(f"<th>{e(lab)}</th>" for lab, _ in sess)
    ci = "".join(f"<tr><td>{e(nm)}</td>" + "".join(f"<td>{hm(t, tz)}</td>" for _, t in sess) + "</tr>" for nm, tz in cities)
    title2 = x["hours"] if fam in SESS else x["conv"]
    js = ("<script>(function(){var G=" + json.dumps(lang) + ",S=" + _dump(x["same"]) + ";document.querySelectorAll('[data-t]').forEach(function(e){var d=new Date(e.dataset.t);e.textContent=d.toLocaleDateString(G,{weekday:'short'})+' '+d.toLocaleTimeString(G,{hour:'2-digit',minute:'2-digit'})});"
          "var b=document.getElementById('tzd'),r=document.querySelector('[data-t]'),m=(+b.dataset.o)+new Date(r.dataset.t).getTimezoneOffset();"
          "b.textContent=m?((m>0?'+':'−')+Math.floor(Math.abs(m)/60)+' h'+(Math.abs(m)%60?' '+('0'+Math.abs(m)%60).slice(-2):'')):S;document.getElementById('you').hidden=false})()</script>")
    rel = f"{DIR}/{key(ev, tour)}.html"
    tpage = tour._href(ev)
    d1, d2 = dt.date.fromisoformat(ev["d"]), dt.date.fromisoformat(ev["e"])
    dates = tour._dates(ev, L)
    body = (tour.CSS + f'<section class="hero"><h1>{e(x["h1"].format(n=n, y=y))}</h1><p>{e(x["sub"].format(d=dates, l=city(ev)))}</p></section>'
            f'<div id="you" hidden><h2>{x["you"]}</h2><table class="st">{you}</table></div>' + chans
            + f'<p class="meta">{e(x["note"].format(d=_date(AS_OF, lang)))}</p>'
            + f'<h2>{title2}</h2><table class="st"><tr><th>{x["city"]}</th>{head}</tr>{ci}</table>{f"<p class=meta>{x["hnote"]}</p>" if "*" in ci else ""}'
            + "<p>" + (f'<a href="../{tpage}">{x["page"]}</a><br>' if tpage else "") + f'<a href="../direct.html">{x["live"]}</a><br><a href="../{HUB}">{x["all"]}</a></p>' + js)
    ld = [{"@type": "SportsEvent", "name": f"{n} {y}", "startDate": ev["d"], "endDate": ev["e"], "sport": "Tennis", "location": {"@type": "Place", "name": ev["l"], "address": ev["l"]}}]
    with open(os.path.join(base_out, rel), "w", encoding="utf-8") as f:
        f.write(E.page(lang, rel, f'{x["t"].format(n=n, y=y)} | {E.CFG["name"]}', x["desc"].format(n=n, y=y), body, HUB, ld=ld))
    urls.append(E.CFG["site"] + E.lang_prefix(lang) + rel)
    return rel


def pages(E, tour, lang, urls, base_out, evs):
    """Écrit les pages « Où regarder » et renvoie le bloc de liste pour tennis-tv.html."""
    import demand
    E.SECTIONS[DIR] = HUB
    os.makedirs(os.path.join(base_out, DIR), exist_ok=True)
    today = E.NOW.date()
    x, L = W.get(lang, W["en"]), tour.TX.get(lang, tour.TX["en"])
    cities = demand.CITY.get(lang, demand.CITY["en"])
    sel = selected(evs, today)
    now, soon = [], []
    for ev in sel:
        rel = page(E, tour, lang, ev, urls, base_out, cities)
        d1 = dt.date.fromisoformat(ev["d"])
        if dt.date.fromisoformat(ev["e"]) < today:
            continue
        item = (f'<a href="{rel}"><span><b>{E.e(tour._name(ev["n"], L))}</b><small>{"" if ev["k"] in ("Grand Slam", "United Cup") else tour._badge(ev["t"])} '
                f'{E.e(tour._dates(ev, L))} · {E.e(city(ev))}</small></span><i>📺</i></a>')
        if d1 <= today:
            now.append(item)
        elif d1 <= today + dt.timedelta(days=SOON):
            soon.append(item)
    block = ""
    if now or soon:
        block = (CSS + f'<h2>{x["hub"]}</h2><div class="wl">' + (f'<h3>{x["now"]}</h3>' + "".join(now) if now else "")
                 + (f'<h3>{x["soon"]}</h3>' + "".join(soon[:16]) if soon else "") + "</div>")
    return block


def link(E, tour, lang, ev):
    """lien vers la page « Où regarder » depuis la page du tournoi (chemin relatif depuis tournois/)"""
    if ev in selected([ev], E.NOW.date()):
        return f'<p><a class="tvb" href="../{DIR}/{key(ev, tour)}.html">{W.get(lang, W["en"])["tvl"]}</a></p>{CSS}'
    return ""
