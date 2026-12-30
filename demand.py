"""Pages qui répondent aux recherches les plus fréquentes : scores en direct (direct.html) et où regarder (tennis-tv.html).

Direct : le navigateur du visiteur lit le tableau des scores public d'ESPN toutes les 45 s (ATP et WTA).
TV : liste des diffuseurs vérifiée à la main (date AS_OF), à revoir avant chaque Grand Chelem.
"""
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

AS_OF = dt.date(2026, 12, 28)

T = {
    "fr": {"nav": "Direct", "h1": "Tennis en direct : les scores ATP et WTA", "sub": "Les matchs du jour, set par set. Mise à jour automatique toutes les 45 secondes.",
           "title": "Tennis en direct : scores live ATP et WTA aujourd'hui", "desc": "Scores de tennis en direct : matchs ATP et WTA du jour, set par set, résultats et programme à votre heure. Gratuit, sans inscription.",
           "live": "En cours", "next": "À venir", "done": "Résultats", "none": "Pas de match en simple en ce moment. Les prochains tournois :", "load": "Chargement des scores…", "err": "Les scores ne sont pas disponibles pour l'instant. Réessai automatique.",
           "band": ["{n} match en direct", "{n} matchs en direct"], "m": "Messieurs", "w": "Dames", "tz": "Heures affichées dans votre fuseau horaire. Scores : ESPN.", "tv": "Où regarder le tennis : chaînes par pays →",
           "R": {"Final": "Finale", "Semifinal": "Demi-finale", "Semifinals": "Demi-finale", "Quarterfinal": "Quart de finale", "Quarterfinals": "Quart de finale", "Round of 16": "8e de finale", "Group Stage": "Phase de groupes", "Round Robin": "Phase de groupes", "Round": "Tour", "Qualifying": "Qualifs"},
           "ret": "abandon", "wo": "forfait"},
    "en": {"nav": "Live", "h1": "Live tennis scores: ATP and WTA", "sub": "Today's matches, set by set. Updated automatically every 45 seconds.",
           "title": "Live tennis scores today: ATP and WTA", "desc": "Live tennis scores: today's ATP and WTA matches set by set, results and schedule in your local time. Free, no sign-up.",
           "live": "Live now", "next": "Coming up", "done": "Results", "none": "No singles match right now. Upcoming tournaments:", "load": "Loading scores…", "err": "Scores are not available right now. Retrying automatically.",
           "band": ["{n} match live now", "{n} matches live now"], "m": "Men", "w": "Women", "tz": "Times shown in your time zone. Scores: ESPN.", "tv": "Where to watch tennis: TV channels by country →", "R": {}, "ret": "ret.", "wo": "w/o"},
    "es": {"nav": "En vivo", "h1": "Tenis en vivo: resultados ATP y WTA", "sub": "Los partidos de hoy, set a set. Actualización automática cada 45 segundos.",
           "title": "Tenis en vivo hoy: resultados ATP y WTA en directo", "desc": "Resultados de tenis en vivo: partidos ATP y WTA de hoy, set a set, resultados y horarios en tu hora local. Gratis y sin registro.",
           "live": "En juego", "next": "Próximos", "done": "Resultados", "none": "No hay partidos individuales ahora mismo. Próximos torneos:", "load": "Cargando resultados…", "err": "Los resultados no están disponibles ahora. Se reintentará automáticamente.",
           "band": ["{n} partido en vivo", "{n} partidos en vivo"], "m": "Hombres", "w": "Mujeres", "tz": "Horas en tu zona horaria. Resultados: ESPN.", "tv": "Dónde ver tenis: canales por país →",
           "R": {"Final": "Final", "Semifinal": "Semifinal", "Semifinals": "Semifinal", "Quarterfinal": "Cuartos", "Quarterfinals": "Cuartos", "Round of 16": "Octavos", "Group Stage": "Fase de grupos", "Round Robin": "Fase de grupos", "Round": "Ronda", "Qualifying": "Previa"},
           "ret": "ret.", "wo": "w/o"},
}

LCSS = ("<style>.lt{margin:18px 0 6px;font-size:17px}.lm{background:#fff;border-radius:12px;margin:8px 0;padding:6px 12px;box-shadow:0 1px 2px #0000000d}.lm .h span:last-child{white-space:nowrap;text-align:right}.lm .h{display:flex;justify-content:space-between;gap:12px;font-size:12px;color:#5b6472;padding:2px 0}"
        ".lm .r{display:flex;gap:8px;padding:4px 0;font-size:15px}.lm .r span:first-child{flex:1;min-width:0}.lm .r i{font-style:normal;min-width:14px;text-align:center;font-variant-numeric:tabular-nums}.lm .r sup{font-size:10px}.lm .win{font-weight:800}"
        ".lm.on{border-left:4px solid #c62828}.lv{color:#c62828;font-weight:800}.ls{font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#5b6472;margin:14px 0 4px}</style>")

# lecture commune à la page et au bandeau de l'accueil
FETCH = ("var U='https://site.api.espn.com/apis/site/v2/sports/tennis/';function get(cb){Promise.all(['atp','wta'].map(function(t){return fetch(U+t+'/scoreboard').then(function(r){return r.ok?r.json():null}).catch(function(){return null})}))"
         ".then(function(a){if(!a[0]&&!a[1]){cb(null);return}var seen={},o=[];a.forEach(function(j){((j&&j.events)||[]).forEach(function(ev){(ev.groupings||[]).forEach(function(g){var s=(g.grouping&&g.grouping.slug)||'';if(!/singles/.test(s))return;"
         "(g.competitions||[]).forEach(function(c){if(seen[c.id]||!c.competitors||c.competitors.length<2)return;seen[c.id]=1;o.push({t:ev.shortName||ev.name||'',w:/women/.test(s),d:new Date(c.date),v:c.timeValid,s:(c.status&&c.status.type&&c.status.type.state)||'pre',"
         "n:(c.status&&c.status.type&&c.status.type.name)||'',r:(c.round&&c.round.displayName)||'',p:c.competitors.slice().sort(function(x,y){return x.order-y.order})})})})})});cb(o)})}")


def _dump(o):
    return json.dumps(o, ensure_ascii=False).replace("</", "<\\/")


def band(E, lang):
    """bandeau de l'accueil : visible seulement quand des matchs sont en cours"""
    x = T.get(lang, T["en"])
    return ("<style>.lband{display:flex;align-items:center;gap:8px;background:#c62828;color:#fff;border-radius:12px;padding:10px 14px;margin:12px 0;font-weight:800;text-decoration:none}.lband[hidden]{display:none}</style>"
            '<a class="lband" id="lband" href="direct.html" hidden></a>'
            f"<script>(function(){{var B={_dump(x['band'])};{FETCH}function go(){{get(function(o){{if(!o)return;var n=o.filter(function(m){{return m.s==='in'}}).length,b=document.getElementById('lband');"
            "b.hidden=!n;b.textContent='● '+B[n>1?1:0].replace('{n}',n)+' →'})}go();setInterval(function(){if(!document.hidden)go()},90000)})()</script>")


def live_page(E, tour, lang, urls, base_out, evs):
    x = T.get(lang, T["en"])
    today = E.NOW.date()
    L = tour.TX.get(lang, tour.TX["en"])
    d = dt.date.fromisoformat
    cur = [v for v in evs if d(v["d"]) <= today <= d(v["e"])]
    nxt = [v for v in evs if d(v["d"]) > today]
    nxt = [v for v in nxt if d(v["d"]) <= d(nxt[0]["d"]) + dt.timedelta(days=5)]
    cfg = {k: x[k] for k in ("live", "next", "done", "err", "R", "m", "w", "ret", "wo")}
    js = ("<script>(function(){var X=" + _dump(cfg) + ",I=" + _dump({k: v for k, v in tour.IOC.items() if k not in ("RUS", "BLR")}) + ",G=" + json.dumps(lang) + ";" + FETCH +
          "function h(s){return String(s==null?'':s).replace(/[&<>\"']/g,function(c){return'&#'+c.charCodeAt(0)+';'})}"
          "function fl(a){var m=((a&&a.flag&&a.flag.href)||'').match(/\\/([a-z]{3})\\.png/i),c=m&&I[m[1].toUpperCase()];return c?String.fromCodePoint(127397+c.charCodeAt(0),127397+c.charCodeAt(1))+' ':''}"
          "function rd(r){if(X.R[r])return X.R[r];var k=r.match(/^Round (\\d)$/);if(k&&G==='fr')return k[1]+(k[1]==='1'?'er':'e')+' tour';if(k&&G==='es')return k[1]+'.ª ronda';return r.replace(/Qualifying/,X.R.Qualifying||'Qualifying').replace(/\\bRound\\b/,X.R.Round||'Round')}"
          "function row(p){var a=p.athlete||p.roster||p.team||{};return'<div class=\"r'+(p.winner?' win':'')+'\"><span>'+fl(p.athlete)+h(a.displayName||'')+'</span>'+(p.linescores||[]).map(function(s){return'<i>'+Math.round(s.value)+(s.tiebreak!=null?'<sup>'+h(s.tiebreak)+'</sup>':'')+'</i>'}).join('')+'</div>'}"
          "function tm(m){if(m.s==='in')return'<span class=\"lv\">● '+h(X.live)+'</span>';var day=m.d.toLocaleDateString(G,{weekday:'short',day:'numeric',month:'short'});if(m.s==='post')return h(day)+(/RETIRED/.test(m.n)?' · '+h(X.ret):/WALKOVER/.test(m.n)?' · '+h(X.wo):'');"
          "return h(day)+(m.v===false?'':' · '+m.d.toLocaleTimeString(G,{hour:'2-digit',minute:'2-digit'}))}"
          "function card(m){return'<div class=\"lm'+(m.s==='in'?' on':'')+'\"><div class=\"h\"><span>'+h(m.t)+' · '+h(m.w?X.w:X.m)+(m.r?' · '+h(rd(m.r)):'')+'</span><span>'+tm(m)+'</span></div>'+m.p.map(row).join('')+'</div>'}"
          "function go(){get(function(o){var b=document.getElementById('lv');if(!o){if(!b.dataset.ok)b.innerHTML='<p class=\"meta\">'+h(X.err)+'</p>';return}b.dataset.ok=1;var now=Date.now(),H=36e5;"
          "var a=o.filter(function(m){return m.s==='in'}),n=o.filter(function(m){return m.s==='pre'&&m.d-now<36*H&&m.d-now>-6*H&&m.p.some(function(p){var q=(p.athlete&&p.athlete.displayName)||'';return q&&q!=='TBD'})}).sort(function(x,y){return x.d-y.d}),"
          "r=o.filter(function(m){return m.s==='post'&&now-m.d<48*H}).sort(function(x,y){return y.d-x.d}).slice(0,80);"
          "var s='';[[X.live,a],[X.next,n],[X.done,r]].forEach(function(g){if(g[1].length)s+='<h2>'+h(g[0])+' ('+g[1].length+')</h2>'+g[1].map(card).join('')});b.innerHTML=s;document.getElementById('nolive').hidden=!!s})}"
          "go();setInterval(function(){if(!document.hidden)go()},45000);document.addEventListener('visibilitychange',function(){if(!document.hidden)go()})})()</script>")
    body = (tour.CSS + LCSS + f'<section class="hero"><h1>{E.e(x["h1"])}</h1><p>{E.e(x["sub"])}</p></section><div id="lv" aria-live="polite"><p class="meta">{x["load"]}</p></div>'
            + f'<div id="nolive"><p>{x["none"]}</p>{tour._evlist(cur + nxt, L, today)}</div>'
            + f'<p class="meta">{x["tz"]}</p><p><a href="tennis-tv.html">{x["tv"]}</a> · <a href="calendrier.html">{L["cal_link"]}</a></p>' + js)
    with open(os.path.join(base_out, "direct.html"), "w", encoding="utf-8") as f:
        f.write(E.page(lang, "direct.html", f'{x["title"]} | {E.CFG["name"]}', x["desc"], body, "direct.html"))
    urls.append(E.CFG["site"] + E.lang_prefix(lang) + "direct.html")


# ---------------------------------------------------------------- où regarder

V = {
    "fr": {"title": "Où regarder l'Open d'Australie 2027 : chaînes TV par pays et horaires", "h1": "Où regarder l'Open d'Australie 2027",
           "sub": "Les chaînes pays par pays et les horaires chez vous, du 17 au 31 janvier.",
           "desc": "Open d'Australie 2027 à la télé : Eurosport, ESPN, beIN SPORTS, SuperSport… Les chaînes par pays (Europe, Afrique, Amériques, Asie) et les horaires convertis dans votre fuseau.",
           "you": "À votre heure", "day": "Session de jour", "night": "Session de nuit", "where": "Les chaînes par pays", "c": "Pays", "ch": "Diffuseur", "free": "gratuit", "city": "Ville",
           "hours": "Les horaires dans le monde", "hnote": "* La veille au soir.", "fin": "Les finales", "fw": "Finale dames : samedi 30 janvier", "fm": "Finale messieurs : dimanche 31 janvier",
           "ft": "à 19 h 30 à Melbourne, soit 9 h 30 à Paris et 8 h 30 à Dakar et Abidjan.", "note": "Liste au 28 décembre 2026. Les droits TV peuvent changer : vérifiez sur ausopen.com ou auprès de votre opérateur.",
           "more": "Dates, tirage et forfaits de l'Open d'Australie →", "live": "Suivre les scores en direct →", "yest": "la veille"},
    "en": {"title": "Where to watch the Australian Open 2027: TV channels by country and times", "h1": "Where to watch the Australian Open 2027",
           "sub": "TV channels country by country and start times where you live, 17–31 January.",
           "desc": "Australian Open 2027 on TV: ESPN, TNT Sports, Eurosport, beIN SPORTS, SuperSport… Channels by country and session times converted to your time zone.",
           "you": "In your time zone", "day": "Day session", "night": "Night session", "where": "TV channels by country", "c": "Country", "ch": "Broadcaster", "free": "free", "city": "City",
           "hours": "Start times around the world", "hnote": "* The evening before.", "fin": "The finals", "fw": "Women's final: Saturday 30 January", "fm": "Men's final: Sunday 31 January",
           "ft": "at 7:30pm in Melbourne: 8:30am in London and Lagos -1h, 3:30am in New York.", "note": "List as of 28 December 2026. TV rights can change: check ausopen.com or your provider.",
           "more": "Australian Open dates, draw and withdrawals →", "live": "Follow the live scores →", "yest": "the day before"},
    "es": {"title": "Dónde ver el Abierto de Australia 2027: canales de TV por país y horarios", "h1": "Dónde ver el Abierto de Australia 2027",
           "sub": "Los canales país por país y los horarios en tu zona, del 17 al 31 de enero.",
           "desc": "Abierto de Australia 2027 en TV: Eurosport, ESPN, Disney+, TNT Sports… Canales por país (España, América Latina, Estados Unidos) y horarios en tu hora local.",
           "you": "En tu hora local", "day": "Sesión diurna", "night": "Sesión nocturna", "where": "Canales por país", "c": "País", "ch": "Canal", "free": "gratis", "city": "Ciudad",
           "hours": "Los horarios en el mundo", "hnote": "* La noche anterior.", "fin": "Las finales", "fw": "Final femenina: sábado 30 de enero", "fm": "Final masculina: domingo 31 de enero",
           "ft": "a las 19:30 en Melbourne: 9:30 en Madrid, 5:30 en Buenos Aires y 2:30 en Ciudad de México.", "note": "Lista a 28 de diciembre de 2026. Los derechos pueden cambiar: compruébalo en ausopen.com o con tu operador.",
           "more": "Fechas, sorteo y bajas del Abierto de Australia →", "live": "Sigue los resultados en vivo →", "yest": "el día anterior"},
}
V["en"]["ft"] = "at 7:30pm in Melbourne: 8:30am in London, 9:30am in Lagos and 3:30am in New York."

# (drapeau, fr, en, es, diffuseurs, partie gratuite)
TV = [("🇫🇷", "France", "France", "Francia", "Eurosport (HBO Max, Canal+)", ""),
      ("🇪🇺", "Allemagne, Italie et la plupart des pays d'Europe", "Germany, Italy and most of Europe", "Alemania, Italia y casi toda Europa", "Eurosport", ""),
      ("🇪🇸", "Espagne", "Spain", "España", "Eurosport", ""),
      ("🇬🇧", "Royaume-Uni et Irlande", "United Kingdom and Ireland", "Reino Unido e Irlanda", "TNT Sports, HBO Max", ""),
      ("🌍", "Maroc, Algérie, Tunisie, Égypte et Moyen-Orient", "Morocco, Algeria, Tunisia, Egypt and the Middle East", "Marruecos, Argelia, Túnez, Egipto y Oriente Medio", "beIN SPORTS", ""),
      ("🌍", "Afrique subsaharienne", "Sub-Saharan Africa", "África subsahariana", "SuperSport", ""),
      ("🇺🇸", "États-Unis", "United States", "Estados Unidos", "ESPN, Tennis Channel", ""),
      ("🇨🇦", "Canada", "Canada", "Canadá", "TSN, RDS", ""),
      ("🌎", "Amérique latine et Caraïbes", "Latin America and the Caribbean", "América Latina y el Caribe", "ESPN, Disney+", ""),
      ("🇦🇺", "Australie", "Australia", "Australia", "Nine / 9Now, Stan Sport", "9Now"),
      ("🇳🇿", "Nouvelle-Zélande", "New Zealand", "Nueva Zelanda", "Sky Sport", ""),
      ("🇮🇳", "Inde et pays voisins", "India and the subcontinent", "India y países vecinos", "Sony Sports, Sony LIV", "")]
CITY = {"fr": [("Paris, Bruxelles, Genève", "Europe/Paris"), ("Dakar, Abidjan, Bamako", "Africa/Dakar"), ("Alger, Tunis, Casablanca, Douala", "Africa/Algiers"), ("Londres", "Europe/London"), ("Montréal", "America/Toronto"),
               ("Fort-de-France, Pointe-à-Pitre", "America/Martinique"), ("La Réunion", "Indian/Reunion"), ("Antananarivo", "Indian/Antananarivo"), ("Nouméa", "Pacific/Noumea")],
        "en": [("London, Dublin", "Europe/London"), ("Rome, Berlin, Paris", "Europe/Rome"), ("New York, Toronto", "America/New_York"), ("Los Angeles", "America/Los_Angeles"), ("Lagos", "Africa/Lagos"), ("Johannesburg", "Africa/Johannesburg"),
               ("New Delhi", "Asia/Kolkata"), ("Manila, Singapore", "Asia/Manila"), ("Tokyo", "Asia/Tokyo"), ("Sydney, Melbourne", "Australia/Melbourne"), ("Auckland", "Pacific/Auckland")],
        "es": [("Madrid", "Europe/Madrid"), ("Buenos Aires", "America/Argentina/Buenos_Aires"), ("Santiago", "America/Santiago"), ("Bogotá, Lima", "America/Bogota"), ("Ciudad de México", "America/Mexico_City"), ("Caracas", "America/Caracas"),
               ("Miami, Nueva York", "America/New_York"), ("Los Ángeles", "America/Los_Angeles")]}
DAY = dt.datetime(2027, 1, 20, 11, 0, tzinfo=ZoneInfo("Australia/Melbourne"))
NIGHT = dt.datetime(2027, 1, 20, 19, 0, tzinfo=ZoneInfo("Australia/Melbourne"))


def tv_page(E, tour, lang, urls, base_out, extra=""):
    x, i = V.get(lang, V["en"]), {"fr": 1, "en": 2, "es": 3}.get(lang, 2)

    def hm(t, z):
        l = t.astimezone(ZoneInfo(z))
        s = f"{l.hour} h" + (f" {l.minute:02d}" if l.minute else "") if lang == "fr" else f"{l:%H:%M}"
        return s + ("*" if l.date() < t.date() else "")
    rows, names = TV, [r[i] for r in TV]
    if lang == "it":
        import italian
        rows = [("🇮🇹",) + TV[1][1:], TV[0]] + TV[2:]
        names = italian.TV_NAMES
    ch = "".join(f'<tr><td>{r[0]} {E.e(nm)}</td><td><b>{E.e(r[4])}</b>{f" <small>({r[5]} : {x["free"]})</small>" if r[5] else ""}</td></tr>' for r, nm in zip(rows, names))
    ci = "".join(f"<tr><td>{E.e(n)}</td><td>{hm(DAY, z)}</td><td>{hm(NIGHT, z)}</td></tr>" for n, z in CITY.get(lang, CITY["en"]))
    js = ("<script>(function(){var G=" + json.dumps(lang) + ",Y=" + _dump(x["yest"]) + ";document.querySelectorAll('[data-t]').forEach(function(e){var d=new Date(e.dataset.t);e.textContent=d.toLocaleTimeString(G,{hour:'2-digit',minute:'2-digit'})+(d.getDate()<20?' ('+Y+')':'')});"
          "document.getElementById('you').hidden=false})()</script>")
    iso = lambda t: t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = (tour.CSS + f'<section class="hero"><h1>{E.e(x["h1"])}</h1><p>{E.e(x["sub"])}</p></section>' +
            extra + f'<div id="you" hidden><h2>{x["you"]}</h2><table class="st"><tr><td>{x["day"]}</td><td class="n"><b data-t="{iso(DAY)}"></b></td></tr><tr><td>{x["night"]}</td><td class="n"><b data-t="{iso(NIGHT)}"></b></td></tr></table></div>'
            f'<h2>{x["where"]}</h2><table class="st"><tr><th>{x["c"]}</th><th>{x["ch"]}</th></tr>{ch}</table><p class="meta">{E.e(x["note"])}</p>'
            f'<h2>{x["hours"]}</h2><table class="st"><tr><th>{x["city"]}</th><th>{x["day"]}</th><th>{x["night"]}</th></tr>{ci}</table>{f"<p class=meta>{x["hnote"]}</p>" if "*" in ci else ""}'
            f'<h2>{x["fin"]}</h2><p><b>{E.e(x["fw"])}</b><br><b>{E.e(x["fm"])}</b><br>{E.e(x["ft"])}</p>'
            f'<p><a href="direct.html">{x["live"]}</a><br><a href="open-australie-2027.html">{x["more"]}</a></p>' + js)
    with open(os.path.join(base_out, "tennis-tv.html"), "w", encoding="utf-8") as f:
        f.write(E.page(lang, "tennis-tv.html", f'{x["title"]} | {E.CFG["name"]}', x["desc"], body, "tennis-tv.html"))
    urls.append(E.CFG["site"] + E.lang_prefix(lang) + "tennis-tv.html")
