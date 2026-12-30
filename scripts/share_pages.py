#!/usr/bin/env python3
"""Le pagine delle storie per i motori di ricerca e per chi condivide, la sitemap, il feed RSS.

Uso:
    python3 scripts/share_pages.py site

storia.html si riempie con lo script: un motore di ricerca o un'app di messaggi che non lo esegue vede una pagina vuota
con un titolo generico. Per ogni storia dell'edizione questo script scrive site/s/<id>.html: l'articolo intero in HTML
(titolo, sommario, foto, testo, cosa non si sa, fonti), con i dati strutturati di una notizia (NewsArticle) e i suoi
meta. È l'indirizzo canonico della storia: quello che finisce su Google e quello del pulsante Condividi. Da lì un
link porta alla storia dentro GERICO (storia.html?id=), con mappa, temi e aggiornamenti.
Le pagine delle storie uscite dall'edizione restano com'erano: un link vecchio porta comunque a qualcosa. A ogni giro
si rifà solo «Leggi anche», le storie vicine per argomento (funzione vicine), in italiano e in inglese.
Scrive anche:
- site/data/archivio.json, l'indice di tutte le storie uscite (anche quelle già fuori dall'edizione): titolo, sommario,
  sezione, temi, date. Lo usano la ricerca del sito e le pagine qui sotto. site/data/archivio-en.json ha i titoli e i
  sommari inglesi delle storie tradotte, per la ricerca di chi legge in inglese;
- l'archivio: site/archivio.html (i mesi e i temi) e site/archivio-<anno-mese>.html (le storie del mese, giorno per giorno;
  un file accanto e non una cartella archivio/, che con archivio.html renderebbe ambiguo l'indirizzo /archivio);
- una pagina per tema, site/tema/<nome>.html, con tutte le storie del tema: i temi caldi della redazione e i temi delle
  storie che ne hanno almeno tre. Quelli che contano hanno un'introduzione (redazione/temi/<nome>.md); quelli con poche
  storie o troppo larghi restano fuori da Google (noindex) e dalla sitemap;
- site/sitemap.xml, con tutte le storie, l'archivio, i temi e i campi di Google News per le storie delle ultime 48 ore;
- site/feed.xml e site/en/feed.xml, i feed RSS delle ultime storie, in italiano e in inglese;
- in index.html, tra i segni <!--storie--> e <!--/storie-->, l'elenco dei titoli di oggi per chi non esegue lo script;
- la riga Sitemap di robots.txt;
- site/en/s/<id>.html, la stessa storia in inglese, quando data/tr/en.json (scripts/traduci.py) ha già il titolo, il
  sommario e l'articolo tradotti. Le due pagine si indicano a vicenda (hreflang): Google mostra quella nella lingua di chi
  cerca. La traduzione arriva dopo la pubblicazione (workflow «Traduzione»): la pagina inglese nasce al giro dopo e, se la
  storia cambia, resta com'era finché il testo nuovo non è tradotto;
- site/llms.txt e site/llms-full.txt, per gli assistenti come ChatGPT, Perplexity e Claude: cos'è GERICO, le pagine
  principali, le storie di oggi (llmstxt.org); il secondo con il testo intero delle storie in prima pagina.
L'indirizzo del sito lo prende da og:url di index.html (lo scrive set_site_url.py)."""
import html
import json
import math
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from traduci import cifra_inglese, impronta  # noqa: E402  la stessa impronta delle traduzioni (G.hash nel sito)

SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,150}$")
FALLBACK = "https://gericonews.com"
PAGES = ["", "terminal", "come-funziona", "glossario", "collabora"]
SEZIONI = {"mondo": "Mondo", "italia": "Italia", "economia": "Economia", "mercati": "Mercati", "tecnologia": "Tecnologia"}
SEZIONI_EN = {"mondo": "World", "italia": "Italy", "economia": "Economy", "mercati": "Markets", "tecnologia": "Technology"}
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# Google taglia il titolo dei risultati verso i 60 caratteri e il nome del sito lo mostra già sopra: « · GERICO» solo se ci sta
TITOLO_MAX = 65
DESC_MAX = 155
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
MIN_TEMA = 3  # una pagina per un tema delle storie solo da tre storie in su
TEMI_IN_VISTA = 20  # nell'archivio i temi con più storie; gli altri sotto «Tutti i temi»
# due nomi per lo stesso tema: le storie stanno insieme sotto il secondo, e il primo indirizzo porta lì. Il controllo della
# redazione (scripts/redazione.py) chiede di usare solo il secondo
TEMI_UGUALI = {"Sicurezza informatica": "Cybersicurezza", "Migranti": "Immigrazione", "Nasdaq": "Wall Street", "Borsa": "Borse", "Dazi Usa": "Dazi",
               "Presidenziali 2027": "Presidenziali", "Automotive": "Auto"}
# temi con le stesse storie di un tema caldo: l'etichetta va bene, la pagina è una sola
PAGINE_UNITE = {"Iran": "Iran-Usa"}
# su Google vanno solo i temi con abbastanza storie e che parlano di una cosa sola. Questi raccolgono storie di paesi e vicende
# diverse: servono a chi segue un tema o naviga l'archivio, non a chi cerca una notizia
INDICE_TEMA = 5
# una grafia sola per nome (NOMI E GRAFIE in redazione/stile.md): le storie nuove le controlla redazione.py, le pagine già
# uscite le prendono qui, a ogni pubblicazione
GRAFIE = {"Kyiv": "Kiev", "houthi": "Houthi", "Hodeidah": "Hodeida", "Hudaydah": "Hodeida", "Zelenskyy": "Zelensky", "Zelenskyj": "Zelensky", "Zelenskiy": "Zelensky",
          "Semykin": "Semikin", "Semykine": "Semikin", "Araqchi": "Araghchi", "Vitalij Klitschko": "Vitali Klitschko", "Vitaliy Klitschko": "Vitali Klitschko",
          "Dmitry Peskov": "Dmitrij Peskov", "Dmitri Peskov": "Dmitrij Peskov", "Sergei Lavrov": "Sergej Lavrov", "Sergey Lavrov": "Sergej Lavrov", "Tehran": "Teheran",
          "Lee Jae Myung": "Lee Jae-myung"}
TEMI_LARGHI = {"giustizia", "governo", "partiti", "parlamento", "cronaca", "politica", "sicurezza", "elezioni", "economia", "europa", "asia", "incidenti", "coalizione",
               "media", "proteste", "welfare", "lavoro", "trasporti", "commercio", "scuola", "pensioni", "sanita", "difesa", "ambiente", "inchieste", "terrorismo"}
# le introduzioni dei temi, un file per tema (redazione/temi/<nome>.md): a che punto è la vicenda, con i link alle storie
INTRODUZIONI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "redazione", "temi")
# le correzioni alle storie che non sono più nel database della redazione (nelle altre si corregge la storia, con una voce
# «Correzione:» nella sua history): [{id, giorno, titolo: [vecchio, nuovo], testo: [[vecchio, nuovo]], nota}] e, per la
# pagina inglese, titolo_en, testo_en e nota_en. Senza nota è un errore di battitura
CORREZIONI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "redazione", "correzioni.json")
SOGLIA_VICINE = 5  # quanto devono avere in comune due storie per stare sotto «Leggi anche»: un'etichetta larga non basta
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?([+-]\d{2}:\d{2}|Z)$")
E = html.escape

FEED_IT = '<link rel="alternate" type="application/rss+xml" title="GERICO" href="/feed.xml">'
FEED_EN = '<link rel="alternate" type="application/rss+xml" title="GERICO in English" href="/en/feed.xml">'

# la pagina di una storia, in italiano (/s/<id>) o in inglese (/en/s/<id>): i testi fissi stanno in TESTI
PAGINA = """<!doctype html>
<html lang="{lang}" class="nuova">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title_tag}</title>
<meta name="description" content="{desc}">
<meta name="robots" content="max-image-preview:large">
<link rel="canonical" href="{url}">{alternative}
<meta property="og:type" content="article">
<meta property="og:site_name" content="GERICO">
<meta property="og:locale" content="{locale}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{og_desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image}">{image_wh}
<meta property="og:image:alt" content="{title}">
<meta property="article:published_time" content="{published}">
<meta property="article:modified_time" content="{modified}">
<meta property="article:section" content="{section}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0A1428" media="(prefers-color-scheme: dark)">
<link rel="icon" href="/assets/img/favicon.svg" type="image/svg+xml">
<link rel="manifest" href="/manifest.webmanifest">
{feed}
<link rel="stylesheet" href="/assets/css/gerico.css{v}">
<script type="application/ld+json">{jsonld}</script>
</head>
<body class="pagina-s">
<header class="top no-line"><div class="wrap top-row"><a class="brand" translate="no" href="{home}" aria-label="{brand}">GERICO</a>{menu}</div></header>
<main id="main" class="wrap">
<article class="story-main s-art">
<p class="s-occhiello"><a href="{home}#{sec_id}">{section}</a> · <time datetime="{modified}">{quando}</time></p>
<h1>{title_full}</h1>
<p class="sum">{summary}</p>
{media}
{byline}
{seguito}
<div class="s-testo">
{article}
</div>
{correzioni}{condividi}
{fonti}
{puntate}
{open}
{parere}
{temi}
<p class="s-apri"><a class="conto-b primario" rel="nofollow" href="/storia?id={id}{apri_q}">{apri}</a><span>{apri_s}</span></p>
</article>
{mail}
{vicine}
{altre}
</main>
<footer class="foot"><div class="wrap">
<p class="foot-line">{piede}</p>
</div></footer>
</body>
</html>
"""

# l'archivio e i temi: pagine statiche come quelle delle storie, per chi legge e per i motori di ricerca
LISTA = """<!doctype html>
<html lang="it" class="nuova">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title} · GERICO</title>
<meta name="description" content="{desc}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{base}{path}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="GERICO">
<meta property="og:locale" content="it_IT">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{base}{path}">
<meta property="og:image" content="{base}/assets/img/og-gerico.png">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0A1428" media="(prefers-color-scheme: dark)">
<link rel="icon" href="/assets/img/favicon.svg" type="image/svg+xml">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="alternate" type="application/rss+xml" title="GERICO" href="/feed.xml">
<link rel="stylesheet" href="/assets/css/gerico.css{v}">
<script type="application/ld+json">{jsonld}</script>
</head>
<body class="pagina-s pagina-lista">
<header class="top no-line"><div class="wrap top-row"><a class="brand" translate="no" href="/" aria-label="GERICO, prima pagina">GERICO</a>{menu}</div></header>
<main id="main" class="wrap">
<div class="lista-in">
<nav class="briciole" aria-label="Dove sei">{briciole}</nav>
<h1>{h1}</h1>
{intro}
<form class="arch-cerca" role="search" action="/" method="get"><label class="sr-only" for="arch-q">Cerca nell'archivio</label><input id="arch-q" name="cerca" type="search" maxlength="100" enterkeyhint="search" autocomplete="off" placeholder="Cerca tra tutte le storie…"><button type="submit">Cerca</button></form>
{corpo}
</div>
</main>
<footer class="foot"><div class="wrap">
<p class="foot-line">{piede}</p>
</div></footer>
</body>
</html>
"""


# un indirizzo che non si usa più e porta a un altro
RIMANDO = """<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<title>{nome} · GERICO</title>
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="{base}{dove}">
<meta http-equiv="refresh" content="0; url={dove}">
</head>
<body><p><a href="{dove}">{nome}</a></p></body>
</html>
"""


def site_base(site):
    try:
        page = open(os.path.join(site, "index.html"), encoding="utf-8").read()
        m = re.search(r'<meta property="og:url" content="(https://[^"]+)"', page)
        if m:
            return m.group(1).rstrip("/")
    except OSError:
        pass
    return FALLBACK


def versione(site):
    try:
        m = re.search(r'gerico\.css(\?v=[\w-]+)', open(os.path.join(site, "index.html"), encoding="utf-8").read())
        return m.group(1) if m else ""
    except OSError:
        return ""


def descrizione(text, limit=None):
    """la descrizione per i risultati di Google: se le prime frasi intere ci stanno (almeno 70 caratteri) ci si ferma lì,
    perché una frase tagliata a metà si legge male; altrimenti si taglia come sempre, con i puntini"""
    limit = limit or DESC_MAX
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    fini = [m.end() for m in re.finditer(r"[.!?](?=\s)", text[:limit + 1]) if m.end() >= 70]
    return text[:fini[-1]] if fini else short(text, limit)


def short(text, limit=200):
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def senza_puntini(text):
    """un sommario tagliato a metà frase (nell'indice dei giri passati) si ferma all'ultima frase intera, se ce n'è una"""
    fini = [m.end() for m in re.finditer(r"[.!?](?=\s)", text) if m.end() >= 70] if text.endswith("…") else []
    return text[:fini[-1]] if fini else text


def quando(iso, lingua="it"):
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if lingua == "en":
            return f"{t.day} {MONTHS[t.month - 1]} {t.year}, {t.hour}:{t.minute:02d}"
        return f"{t.day} {MESI[t.month - 1]} {t.year}, ore {t.hour}:{t.minute:02d}"
    except ValueError:
        return ""


def titolo_pagina(titolo):
    """il <title> di una storia: il titolo della notizia, con « · GERICO» solo se ci sta"""
    t = short(titolo, 120)
    return t + " · GERICO" if len(t) + len(" · GERICO") <= TITOLO_MAX else t


def url_ok(u):
    u = str(u or "")
    return u if u.startswith("https://") or u.startswith("http://") else ""


# ---------------------------------------------------------------- glossario

def carica_glossario(site):
    try:
        gl = json.load(open(os.path.join(site, "data", "glossario.json"), encoding="utf-8"))
        return gl if isinstance(gl.get("voci"), list) else None
    except (OSError, ValueError, AttributeError):
        return None


def forme_glossario(gl):
    """per ogni voce: l'id, l'espressione che trova le sue forme negli articoli in italiano, le frasi da lasciare stare"""
    out = []
    for v in (gl or {}).get("voci") or []:
        x = v.get("it") if isinstance(v, dict) else None
        # negli articoli solo le parole davvero tecniche (tec), in grassetto con la loro nota
        if not x or not x.get("t") or not v.get("tec") or not SLUG.match(str(v.get("id") or "")):
            continue
        forme = x.get("m") if isinstance(x.get("m"), list) else [x["t"]] + list(x.get("alt") or [])
        forme = sorted({f for f in forme if isinstance(f, str) and f}, key=len, reverse=True)
        if forme:
            rx = re.compile(r"(?<![\w])(" + "|".join(re.escape(f) for f in forme) + r")(?![\w])", 0 if v.get("cs") else re.IGNORECASE)
            out.append((v["id"], rx, [str(n).lower() for n in x.get("no") or []], " ".join(str(x.get("d") or "").split())))
    return out


def collega_glossario(paragrafi, forme, quanti=6):
    """i paragrafi in HTML, con la prima volta di ogni parola del glossario che porta alla sua voce (al massimo «quanti»)"""
    trovati = []
    definizioni = {f[0]: f[3] for f in forme}
    for gid, rx, no, _d in forme:
        fatto = False
        for pi, t in enumerate(paragrafi):
            for m in rx.finditer(t):
                giro = t[max(0, m.start() - 25):m.end() + 25].lower()
                if not any(n in giro for n in no):
                    trovati.append((pi, m.start(), m.end(), gid))
                    fatto = True
                    break
            if fatto:
                break
    trovati.sort()
    scelti = []
    for x in trovati:
        if len(scelti) >= quanti:
            break
        if not any(y[0] == x[0] and x[1] < y[2] and y[1] < x[2] for y in scelti):
            scelti.append(x)
    out = []
    for pi, t in enumerate(paragrafi):
        pezzi, da = [], 0
        for _, a, b, gid in sorted(y for y in scelti if y[0] == pi):
            pezzi.append(E(t[da:a]) + f'<a class="gl-a" href="/glossario#{gid}" data-d="{E(definizioni.get(gid, ""))}">{E(t[a:b])}</a>')
            da = b
        out.append("".join(pezzi) + E(t[da:]))
    return out


def pagina_glossario(site, base, gl):
    """la pagina del glossario: le voci in italiano e in inglese (si vede la lingua scelta), a gruppi, in ordine alfabetico"""
    path = os.path.join(site, "glossario.html")
    try:
        pag = open(path, encoding="utf-8").read()
    except OSError:
        return
    if not gl or "<!--glossario-->" not in pag:
        return
    gruppi = gl.get("gruppi") or {}
    voci = [v for v in gl.get("voci") or [] if isinstance(v, dict) and SLUG.match(str(v.get("id") or "")) and (v.get("it") or {}).get("t") and (v.get("en") or {}).get("t")]
    chiave = lambda v: unicodedata.normalize("NFD", v["it"]["t"]).encode("ascii", "ignore").decode().lower()
    parti = ['<div class="prose gl">',
             '<h1><span data-only="it">Glossario</span><span data-only="en">Glossary</span></h1>',
             '<p class="sum" data-only="it">Le parole dell\'economia, dei mercati e della politica che tornano più spesso nelle notizie, spiegate in poche righe. '
             'Negli articoli le più tecniche sono in grassetto: passandoci sopra si legge la spiegazione, cliccandoci si arriva qui.</p>',
             '<p class="sum" data-only="en">The words of economics, markets and politics that keep coming back in the news, explained in a few lines. '
             'In the articles the most technical ones are in bold: hover over one to read the explanation, click it to come here.</p>']
    nav = []
    for k, (n_it, n_en) in gruppi.items():
        if any(v.get("g") == k for v in voci):
            nav.append(f'<a href="#gruppo-{E(k)}"><span data-only="it">{E(n_it)}</span><span data-only="en">{E(n_en)}</span></a>')
    if nav:
        parti.append('<nav class="gl-ind" aria-label="Gruppi">' + "".join(nav) + "</nav>")
    ld = {"@context": "https://schema.org", "@type": "DefinedTermSet", "name": "Il glossario di GERICO", "url": base + "/glossario", "inLanguage": "it", "hasDefinedTerm": []}
    for k, (n_it, n_en) in gruppi.items():
        lista = sorted((v for v in voci if v.get("g") == k), key=chiave)
        if not lista:
            continue
        # in inglese le voci si rimettono in ordine alfabetico con il loro nome inglese (order di CSS)
        ordine_en = {v["id"]: i for i, v in enumerate(sorted(lista, key=lambda v: v["en"]["t"].lower()))}
        parti.append(f'<section class="gl-g" aria-labelledby="gruppo-{E(k)}"><h2 id="gruppo-{E(k)}"><span data-only="it">{E(n_it)}</span><span data-only="en">{E(n_en)}</span></h2><dl class="gl-l">')
        for v in lista:
            it, en = v["it"], v["en"]
            parti.append(f'<div class="gl-v" id="{E(v["id"])}" style="--en:{ordine_en[v["id"]]}"><dt><span data-only="it">{E(it["t"])}</span><span data-only="en" lang="en">{E(en["t"])}</span></dt>'
                         f'<dd><span data-only="it">{E(it["d"])}</span><span data-only="en" lang="en">{E(en["d"])}</span></dd></div>')
            ld["hasDefinedTerm"].append({"@type": "DefinedTerm", "name": it["t"], "description": it["d"], "url": f'{base}/glossario#{v["id"]}'})
        parti.append("</dl></section>")
    parti.append('<p class="gl-piede" data-only="it">Manca una parola? Scrivila nella segnalazione sotto una storia.</p>'
                 '<p class="gl-piede" data-only="en">Missing a word? Write it in the report form under any story.</p>')
    parti.append("</div>")
    parti.append('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    blocco = "<!--glossario-->\n" + "\n".join(parti) + "\n<!--/glossario-->"
    nuova = re.sub(r"<!--glossario-->.*?<!--/glossario-->", lambda _: blocco, pag, flags=re.S)
    scrivi_se_cambia(path, nuova)


def puntate(sid, indice):
    """(le puntate precedenti della vicenda, dalla più recente; la puntata che viene dopo, o None) dall'indice dell'archivio."""
    prima, visti, cur = [], {sid}, (indice.get(sid) or {}).get("prev")
    while cur and cur not in visti and cur in indice and len(prima) < 8:
        visti.add(cur)
        prima.append(indice[cur])
        cur = indice[cur].get("prev")
    dopo = sorted([x for x in indice.values() if x.get("prev") == sid], key=lambda x: x.get("d") or "", reverse=True)
    return prima, (dopo[0] if dopo else None)


def vicine(storie):
    """trova(id, salta, quali, n): le storie dell'indice che parlano della stessa cosa, dalla più vicina. Conta quello che due
    storie hanno in comune (etichette, temi caldi, nomi propri nel titolo), e più è raro nell'archivio più pesa: «Garlasco»
    vale molto, «Stati Uniti» quasi niente. Pesano di più quelle uscite negli stessi giorni: così le liste delle pagine
    vecchie restano quasi ferme e a ogni giro se ne riscrivono poche. quali: solo queste (in inglese, le storie tradotte)"""
    per_id = {x["id"]: x for x in storie}
    segni, giorno, dove = {}, {}, {}
    for sid, x in per_id.items():
        segni[sid] = ({("tema", slug(nome_tema(k))) for k in (x.get("tags") or []) + (x.get("th") or [])} |
                      {("nome", k.lower()) for k in re.findall(r"\b[A-ZÀ-Ý][\wÀ-ÿ]{2,}", str(x.get("t") or ""))})
        try:
            giorno[sid] = datetime.strptime(giorno_di(x.get("d")), "%Y-%m-%d").toordinal()
        except ValueError:
            giorno[sid] = 0
        for k in segni[sid]:
            dove.setdefault(k, []).append(sid)

    def trova(sid, salta=(), quali=None, n=5):
        punti = {}
        for k in segni.get(sid, ()):
            quante = len(dove[k])
            peso = 0.5 if quante > len(per_id) * 0.15 else math.log(len(per_id) / quante) * (0.8 if k[0] == "nome" else 1)
            for altra in dove[k]:
                punti[altra] = punti.get(altra, 0) + peso
        lista = [(-p / (1 + abs(giorno[sid] - giorno[i]) / 21), -giorno[i], i) for i, p in punti.items()
                 if p >= SOGLIA_VICINE and i != sid and i not in salta and (quali is None or i in quali)]
        return [per_id[i] for _p, _g, i in sorted(lista)[:n]]
    return trova


def elenco_datato(titolo, righe, lingua, classe=""):
    """un riquadro con una lista di storie e la loro data: righe = [(storia dell'indice, (indirizzo, titolo))]"""
    return (f'<section class="blk{classe}"><h2 class="blk-h">{titolo}</h2><ol class="s-puntate">' +
            "".join(f'<li><a href="{E(r[0])}"><time datetime="{E(x.get("d") or "")}">{E(giorno_lungo(giorno_di(x.get("d")), lingua) if x.get("d") else "")}</time>'
                    f'<span>{titolo_intero(r[1])}</span></a></li>' for x, r in righe) + "</ol></section>") if righe else ""


def con_vicine(t, righe, lingua):
    """una pagina scritta in un giro passato: «Leggi anche», rifatto a ogni giro. «Le altre notizie di oggi»
    erano quelle dell'ultimo giorno in cui la pagina è stata scritta: se ne vanno, o prendono la loro data"""
    t = re.sub(r'<section class="blk vicine">.*?</section>\n?', "", t, flags=re.S)
    altre = re.search(r'<section class="blk altre"><h2 class="blk-h">(.*?)</h2>.*?</section>\n?', t, re.S)
    if altre and len(righe) >= 3:
        t = t.replace(altre.group(0), "", 1)
    elif altre:
        g = max(re.findall(r'/s/(\d{4}-\d{2}-\d{2})', altre.group(0)), default="")
        if g:
            nome = ("Other news from " if lingua == "en" else "Le altre notizie ") + del_giorno(int(g[8:]), int(g[5:7]), lingua)
            t = t.replace(altre.group(0), altre.group(0).replace(f'<h2 class="blk-h">{altre.group(1)}</h2>', f'<h2 class="blk-h">{nome}</h2>', 1), 1)
    nuovo = elenco_datato(TESTI[lingua]["vicine"], righe, lingua, " vicine")
    if nuovo:
        punto = '<section class="blk altre">' if '<section class="blk altre">' in t else "</main>"
        t = t.replace(punto, nuovo + "\n" + punto, 1)
    return t


def del_giorno(n, m, lingua="it"):
    """«del 22 dicembre», «dell'8 dicembre», «22 December»: n è il giorno, m il mese (da 1)"""
    return f"{n} {MONTHS[m - 1]}" if lingua == "en" else f"{'dell' + chr(39) if n in (8, 11) else 'del '}{n} {MESI[m - 1]}"


def nota_correzione(giorno, testo, lingua):
    """la correzione, sotto il testo dell'articolo: il giorno e cosa è cambiato"""
    testo = re.sub(r"^\s*(correzione|correction)\s*:\s*", "", str(testo or ""), flags=re.I).strip()
    if not testo or not giorno_di(giorno):
        return ""
    quando_ = f"{del_giorno(int(giorno[8:10]), int(giorno[5:7]), lingua)} {giorno[:4]}"
    inizio = f"Correction, {quando_}." if lingua == "en" else f"Correzione {quando_}."
    return f'<p class="s-corr"><b>{E(inizio)}</b> {E(testo[0].upper() + testo[1:])}</p>'


def correzioni():
    """il file delle correzioni; un file che non c'è o che non si legge non ferma la pubblicazione"""
    try:
        return [c for c in json.load(open(CORREZIONI, encoding="utf-8")) if isinstance(c, dict) and SAFE_ID.match(str(c.get("id") or ""))]
    except (OSError, ValueError):
        return []


def cambia(t, vecchio, nuovo, gia=()):
    """vecchio → nuovo, ma non dove nuovo c'è già (gia: gli altri modi in cui è scritto): le correzioni si rifanno a ogni
    pubblicazione, e una che aggiunge parole («Rossi» → «Mario Rossi») le aggiungerebbe ogni volta"""
    fatti = sorted({x for x in (nuovo, *gia) if vecchio in x}, key=len, reverse=True)
    if not fatti:
        return t.replace(vecchio, nuovo)
    return re.sub("(" + "|".join(map(re.escape, fatti)) + ")|" + re.escape(vecchio), lambda m: m.group(1) or nuovo, t)


def correggi(t, sid, lingua, elenco):
    """una pagina già scritta, con le correzioni della sua storia. I titoli si correggono anche dove un'altra pagina li cita"""
    k = "_en" if lingua == "en" else ""
    for c in elenco:
        coppie = ([c["titolo" + k]] if c.get("titolo" + k) else []) + (list(c.get("testo" + k) or []) if c["id"] == sid else [])
        for vecchio, nuovo in coppie:
            # nel testo, nei titoli, negli attributi (con le virgolette protette) e nei dati per i motori di ricerca
            forme = (lambda x: E(x), titolo_intero, lambda x: E(x, quote=False), lambda x: json.dumps(x, ensure_ascii=False)[1:-1].replace("</", "<\\/"))
            for forma in forme:
                t = cambia(t, forma(vecchio), forma(nuovo), [f(nuovo) for f in forme])
        nota = nota_correzione(str(c.get("giorno") or ""), c.get("nota" + k), lingua) if c["id"] == sid else ""
        if nota and nota not in t:
            t = re.sub(r'(<div class="s-testo">.*?</div>\n?)', lambda m: m.group(1) + nota + "\n", t, count=1, flags=re.S)
    return t


def grafie(t):
    """un testo o una pagina in italiano con una grafia sola per nome. Gli indirizzi e i nomi delle testate (Kyiv Independent,
    Tehran Times) restano com'erano"""
    return re.sub(r"(?<![\w/%=.\-])(" + "|".join(sorted(GRAFIE, key=len, reverse=True)) + r")(?![\w/%=\-])(?! (?:Independent|Post|School|Times)\b)", lambda m: GRAFIE[m.group(1)], t)


def leggi_indice(site, corretto=True):
    """l'indice dell'archivio (data/archivio.json), con i titoli e i sommari corretti (corretto=False: com'è nel file)"""
    try:
        indice = json.load(open(os.path.join(site, "data", "archivio.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {"temi": {}, "storie": []}
    if corretto:
        per_id = {c["id"]: c for c in correzioni()}
        for x in [x for x in indice.get("storie") or [] if isinstance(x, dict)]:
            c = per_id.get(x.get("id")) or {}
            for k in ("t", "s"):
                for vecchio, nuovo in ([c["titolo"]] if c.get("titolo") else []) + list(c.get("testo") or []):
                    x[k] = cambia(str(x.get(k) or ""), vecchio, nuovo)
                x[k] = senza_puntini(grafie(str(x.get(k) or "")))
    return indice


def modulo_mail(lingua, da):
    """la mail della domenica, con un modulo che funziona senza script: il Worker (mailIscrivi) risponde con una pagina.
    da: il tipo di pagina, per sapere da dove arrivano gli iscritti. «sito» è il campo che riempiono solo i robot"""
    L = TESTI[lingua]
    return (f'<section class="mail-dom mail-s" aria-labelledby="mail-h"><div class="mail-dom-in"><div><h2 id="mail-h">{L["mail_t"]}</h2><p>{L["mail_s"]}</p></div>'
            f'<form method="post" action="/api/mail/iscrivi"><input type="hidden" name="l" value="{lingua}"><input type="hidden" name="da" value="{da}">'
            f'<label class="sr-only" for="mail-e">{L["mail_e"]}</label><input id="mail-e" name="email" type="email" required maxlength="160" autocomplete="email" '
            f'inputmode="email" spellcheck="false" placeholder="{L["mail_e"]}"><input class="mail-s-no" name="sito" type="text" tabindex="-1" autocomplete="off" aria-hidden="true">'
            f'<button type="submit">{L["mail_b"]}</button></form></div></section>')


def condividi(titolo, url, lingua):
    """«Condividi», sotto il testo: link normali che aprono l'app o il sito scelto. Prima del tocco non si carica niente da fuori.
    Con ?da=c il Worker sa che chi apre la pagina ha ricevuto il link da un lettore"""
    t, u = quote(grafie(titolo) if lingua == "it" else titolo, safe=""), quote(url + "?da=c", safe="")
    link = (("WhatsApp", f"https://wa.me/?text={t}%20{u}"), ("Facebook", f"https://www.facebook.com/sharer/sharer.php?u={u}"),
            ("Telegram", f"https://t.me/share/url?url={u}&text={t}"))
    return (f'<p class="s-temi s-cond"><span>{TESTI[lingua]["condividi"]}</span>' +
            "".join(f'<a href="{E(h)}" target="_blank" rel="noopener nofollow">{n}</a>' for n, h in link) + "</p>")


def con_condividi(t, lingua):
    """la riga «Condividi» in una pagina scritta in un giro passato, sotto il testo e le correzioni"""
    t = re.sub(r'<p class="s-temi s-cond">.*?</p>\n?', "", t, flags=re.S)
    url, titolo = re.search(r'<link rel="canonical" href="([^"]+)">', t), re.search(r'<meta property="og:title" content="([^"]*)">', t)
    if not url or not titolo:
        return t
    riga = condividi(html.unescape(titolo.group(1)), html.unescape(url.group(1)), lingua)
    return re.sub(r'<div class="s-testo">.*?</div>\n?(?:<p class="s-corr">.*?</p>\n?)*', lambda m: m.group(0) + riga + "\n", t, count=1, flags=re.S)


def con_mail(t, lingua):
    """il modulo in una pagina scritta in un giro passato, subito dopo l'articolo"""
    t = re.sub(r'\n<section class="mail-dom.*?</section>', "", t, flags=re.S)
    return t.replace("</article>\n", "</article>\n" + modulo_mail(lingua, "storia") + "\n", 1)


def nome_mese(m):
    """«2026-12» → «Dicembre 2026»"""
    return f"{MESI[int(m[5:7]) - 1].capitalize()} {m[:4]}"


def titolo_intero(t):
    """il titolo in HTML, come G.hl in common.js: le parole corte con il trattino («Mar-a-Lago», «F-16») e il giorno con il suo
    mese («19 marzo») non si spezzano a fine riga"""
    t = re.sub(r"[A-Za-zÀ-ÿ0-9]+(?:-[A-Za-zÀ-ÿ0-9]+)+", lambda m: f'<span class="nb">{m.group(0)}</span>' if len(m.group(0)) <= 10 else m.group(0), E(t))
    return re.sub(r"(\d{1,2}) (?=(?:" + "|".join(MESI + MONTHS) + r")\b)", r"\1&nbsp;", t)


def briciola(s, temi, base):
    """il passaggio tra la prima pagina e la storia, nel percorso che Google mostra sopra il risultato («GERICO › Ucraina»):
    la pagina del primo tema della storia, altrimenti l'archivio del suo mese"""
    for k in [t for t in (s.get("themes") or []) if isinstance(t, str)] + [slug(nome_tema(t)) for t in (s.get("tags") or []) if isinstance(t, str)]:
        if k in temi:
            return temi[k][0], f"{base}/tema/{k}"
    pub = s.get("firstSeen") if ISO.match(str(s.get("firstSeen") or "")) else ""
    g = giorno_di(pub or (s.get("updated") if ISO.match(str(s.get("updated") or "")) else ""))
    return (nome_mese(g[:7]), f"{base}/archivio-{g[:7]}") if g else None


def alternative(base, sid):
    """le due lingue della stessa storia, nelle due pagine (hreflang): l'italiano è anche la pagina per tutti gli altri"""
    return "".join(f'\n<link rel="alternate" hreflang="{h}" href="{base}{d}{sid}">' for h, d in (("it", "/s/"), ("en", "/en/s/"), ("x-default", "/s/")))


def pagina(s, base, v, altre, temi=None, gloss=None, og=None, indice=None, lingua="it", traduzione=False, puntata=None, leggi_anche=()):
    """la pagina di una storia nella lingua «lingua»: s e altre sono già in quella lingua (in inglese: in_inglese).
    traduzione: c'è anche la pagina nell'altra lingua. puntata(x): (indirizzo, titolo) di una storia dell'indice nella
    lingua della pagina, o None se in quella lingua non c'è. leggi_anche: le storie vicine, come le vuole elenco_datato"""
    L = TESTI[lingua]
    sid = s["id"]
    url = f"{base}{L['dir']}{sid}"
    titolo = " ".join(str(s["title"]).split())
    sezione = L["sezioni"].get(s.get("section"), L["notizie"])
    pub = s.get("firstSeen") if ISO.match(str(s.get("firstSeen") or "")) else ""
    mod = s.get("updated") if ISO.match(str(s.get("updated") or "")) else pub
    ph = s.get("photo") if isinstance(s.get("photo"), dict) else None
    fig = s.get("figure") if isinstance(s.get("figure"), dict) else None
    foto = ph and re.match(r"^img/foto/[\w.-]+\.jpg(\?v=\w+)?$", str(ph.get("src") or ""))
    # senza foto, l'anteprima disegnata da GERICO (scripts/anteprime.py): titolo e mappa o numero
    immagine = f"{base}/{ph['src']}" if foto else f"{base}/{og}" if og else f"{base}/assets/img/og-gerico.png"
    larga, alta = (int(ph.get("w") or 1280), int(ph.get("h") or 720)) if foto else (1200, 630)
    if foto:
        cred = L["foto"] + ": " + str(ph.get("author") or "") + (", " + ph["license"] if ph.get("license") else "") + ", " + L["commons"]
        pag = url_ok(ph.get("page"))
        media = (f'<figure class="media foto st-media"><img class="in" src="/{E(ph["src"])}" alt="{E(str(ph.get("alt") or ""))}" width="{larga}" height="{alta}" fetchpriority="high">'
                 f'<figcaption class="m-cred">' + (f'<a href="{E(pag)}" rel="noopener">{E(cred)}</a>' if pag else E(cred)) + "</figcaption></figure>")
    elif fig and isinstance(fig.get("value"), str) and isinstance(fig.get("label"), str):
        lungo, inglese = " lungo" if len(fig["value"]) > 8 else "", ' lang="en"' if lingua == "en" else ""
        media = f'<figure class="media cifra st-media"><div class="cf-in"><b class="cf-v{lungo}"{inglese}>{E(fig["value"])}</b><span class="cf-l">{E(fig["label"])}</span></div></figure>'
    else:
        media = ""
    testo = str(s.get("article") or "").strip() or str(s.get("summary") or "")
    paragrafi = [" ".join(p.split()) for p in re.split(r"\n\s*\n", testo) if p.strip()]
    articolo = "\n".join(f"<p>{p}</p>" for p in (collega_glossario(paragrafi, gloss) if gloss and lingua == "it" and s.get("article") else [E(p) for p in paragrafi]))
    # le correzioni si leggono sotto il testo: il resto della cronologia sta nella pagina dentro GERICO
    corr = "".join(nota_correzione(str(h.get("at") or ""), h.get("text"), lingua) + "\n" for h in (s.get("history") or [])
                   if isinstance(h, dict) and re.match(r"\s*corre(zione|ction)\s*:", str(h.get("text") or ""), re.I))
    aperte = [x for x in (s.get("open") or []) if isinstance(x, str) and x.strip()]
    open_html = (f'<section class="blk"><h2 class="blk-h">{L["aperte"]}</h2><ul class="s-lista">' + "".join(f"<li>{E(x)}</li>" for x in aperte) + "</ul></section>") if aperte else ""
    # il parere di GERICO, dichiarato come tale: quello che è certo e quello che le fonti non dicono (come nell'app)
    parere = [" ".join(p.split()) for p in re.split(r"\n\s*\n", str(s.get("view") or "")) if p.strip()]
    parere_html = (f'<section class="view-panel"><h2>{L["parere"]}</h2>' + "".join(f"<p>{E(p)}</p>" for p in parere) + "</section>") if parere else ""
    fonti = [x for x in (s.get("sources") or []) if isinstance(x, dict) and x.get("name")]
    righe = []
    for x in fonti:
        u = url_ok(x.get("url"))
        nome = f'<a href="{E(u)}" rel="noopener">{E(str(x["name"]))}</a>' if u else E(str(x["name"]))
        righe.append(f"<li><b>{nome}</b>" + (f"<span>{E(str(x['angle']))}</span>" if x.get("angle") else "") + "</li>")
    # le testate non stanno nel testo: sono il piè di pagina dell'articolo, come in un quotidiano
    fonti_html = (f'<section class="blk s-piede-fonti"><h2 class="blk-h">{L["fonti"]}</h2><ul class="s-fonti">' + "".join(righe) + "</ul></section>") if fonti else ""
    # la vicenda a puntate: un articolo per giorno, legati da prev
    voce_p = puntata or (lambda x: (f"/s/{x['id']}", x.get("t") or ""))
    prima, dopo = puntate(sid, indice or {})
    prima = [(x, voce_p(x)) for x in prima]
    prima = [(x, r) for x, r in prima if r]
    dopo_r = voce_p(dopo) if dopo else None
    seguito_html = (f'<p class="s-seguito">{L["seguito"]} <a href="{E(dopo_r[0])}">{E(dopo_r[1])}</a>'
                    + (f' <span>({E(quando(dopo.get("d"), lingua) or "")})</span>' if dopo.get("d") else "") + "</p>") if dopo_r else ""
    puntate_html = elenco_datato(L["puntate"], prima, lingua)
    altre_html = (f'<section class="blk altre"><h2 class="blk-h">{L["altre"]}</h2><ol class="altre-l">' +
                  "".join(f'<li><a href="{L["dir"]}{E(a["id"])}"><span class="altre-c"><span class="altre-k">{E(L["sezioni"].get(a.get("section"), L["notizie"]))}</span>'
                          f'<span class="altre-t">{titolo_intero(" ".join(str(a["title"]).split()))}</span></span></a></li>' for a in altre) + "</ol></section>") if altre else ""
    ld = {"@type": "NewsArticle", "headline": titolo[:110], "description": short(s.get("summary"), 300),
          "image": [immagine], "articleSection": sezione, "inLanguage": lingua, "isAccessibleForFree": True,
          "mainEntityOfPage": {"@type": "WebPage", "@id": url},
          # chi scrive e come: la pagina del metodo (le fonti, l'intelligenza artificiale, i limiti)
          "author": {"@type": "Organization", "name": "GERICO", "url": base + "/come-funziona"},
          "publisher": {"@type": "Organization", "name": "GERICO", "url": base + "/", "logo": {"@type": "ImageObject", "url": base + "/assets/img/apple-touch-icon.png"}}}
    if pub:
        ld["datePublished"] = pub
    if mod:
        ld["dateModified"] = mod
    if fonti:
        ld["citation"] = [url_ok(x.get("url")) for x in fonti if url_ok(x.get("url"))][:12]
    if prima:
        ld["isBasedOn"] = base + prima[0][1][0]
    if traduzione:
        if lingua == "it":
            ld["workTranslation"] = {"@type": "NewsArticle", "@id": f"{base}/en/s/{sid}", "inLanguage": "en"}
        else:
            ld["translationOfWork"] = {"@type": "NewsArticle", "@id": f"{base}/s/{sid}", "inLanguage": "it"}
    passo = briciola(s, temi or {}, base) if lingua == "it" else None
    passi = [("GERICO", base + "/")] + ([passo] if passo else []) + [(titolo, url)]
    bc = {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(passi)]}
    jsonld = {"@context": "https://schema.org", "@graph": [ld, bc]}
    return PAGINA.format(feed=FEED_EN if lingua == "en" else FEED_IT, lang=lingua, locale=L["locale"], title_tag=E(titolo_pagina(titolo)), title=E(short(titolo, 120)), title_full=titolo_intero(titolo),
                         desc=E(descrizione(s.get("summary"))), og_desc=E(short(s.get("summary"))), summary=E(" ".join(str(s.get("summary") or "").split())),
                         url=url, alternative=alternative(base, sid) if traduzione else "", id=sid, image=E(immagine),
                         image_wh=f'\n<meta property="og:image:width" content="{larga}">\n<meta property="og:image:height" content="{alta}">',
                         published=E(pub or ""), modified=E(mod or ""), section=E(sezione), sec_id=E(str(s.get("section") or "")), home=L["home"], brand=L["brand"], menu=menu_statico(lingua),
                         quando=E(quando(mod, lingua) or ""), v=v, media=media, article=articolo, correzioni=corr, condividi=condividi(titolo, url, lingua), open=open_html, parere=parere_html, fonti=fonti_html, altre=altre_html,
                         vicine=elenco_datato(L["vicine"], leggi_anche, lingua, " vicine"), mail=modulo_mail(lingua, "storia"),
                         temi=temi_storia(s, temi or {}) if lingua == "it" else "", byline=firma(lingua, sid, traduzione), seguito=seguito_html, puntate=puntate_html,
                         apri=L["apri"], apri_s=L["apri_s"], apri_q=L["apri_q"], piede=L["piede"],
                         jsonld=json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/"))


def in_inglese(s, tr):
    """la storia in inglese, dalle traduzioni di scripts/traduci.py (data/tr/en.json, {impronta del testo italiano: testo
    inglese}); None se manca il titolo, il sommario o l'articolo. Le parti senza traduzione restano fuori dalla pagina"""
    def t(x):
        x = str(x or "")
        return tr.get(impronta(x)) if x.strip() else None
    titolo, sommario = t(s.get("title")), t(s.get("summary"))
    ha_articolo = bool(str(s.get("article") or "").strip())
    articolo = t(s.get("article")) if ha_articolo else ""
    if not titolo or not sommario or articolo is None:
        return None
    en = dict(s, title=titolo, summary=sommario, article=articolo, view=t(s.get("view")) or "")
    aperte = [t(x) for x in (s.get("open") or []) if isinstance(x, str) and x.strip()]
    en["open"] = aperte if all(aperte) else []
    en["sources"] = [dict(x, angle=t(x.get("angle")) or "") for x in (s.get("sources") or []) if isinstance(x, dict)]
    en["history"] = [dict(h, text=t(h.get("text"))) for h in (s.get("history") or []) if isinstance(h, dict) and t(h.get("text"))]
    if isinstance(s.get("figure"), dict):
        lab = t(s["figure"].get("label"))
        en["figure"] = dict(s["figure"], label=lab, value=cifra_inglese(s["figure"].get("value"))) if lab else None
    if isinstance(s.get("photo"), dict):
        en["photo"] = dict(s["photo"], alt=t(s["photo"].get("alt")) or "")
    return en


def slug(testo):
    """«Intelligenza artificiale» → «intelligenza-artificiale»: il nome di un tema nell'indirizzo della sua pagina"""
    t = unicodedata.normalize("NFKD", str(testo)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60]


def nome_tema(t):
    """il tema a cui va un'etichetta: «Migranti» → «Immigrazione»"""
    return (TEMI_UGUALI | PAGINE_UNITE).get(t, t)


def giorno_di(iso):
    """la data (a Roma, com'è scritta nella storia) di un'ora ISO: «2026-11-17»"""
    return str(iso or "")[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", str(iso or "")) else ""


def giorno_lungo(g, lingua="it"):
    try:
        d = datetime.strptime(g, "%Y-%m-%d")
        if lingua == "en":
            return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"
        return f"{GIORNI[d.weekday()]} {d.day} {MESI[d.month - 1]} {d.year}"
    except ValueError:
        return g


def voce(s):
    """una storia nell'indice dell'archivio: quello che serve alla ricerca, all'archivio e alle pagine dei temi"""
    pub = s.get("firstSeen") if ISO.match(str(s.get("firstSeen") or "")) else ""
    mod = s.get("updated") if ISO.match(str(s.get("updated") or "")) else pub
    v = {"id": s["id"], "t": " ".join(str(s["title"]).split()), "s": descrizione(s.get("summary"), 220), "sec": str(s.get("section") or ""),
         "d": pub or mod, "u": mod or pub}
    tags = [" ".join(t.split()) for t in (s.get("tags") or []) if isinstance(t, str) and t.strip()][:8]
    if tags:
        v["tags"] = tags
    th = [t for t in (s.get("themes") or []) if isinstance(t, str) and SLUG.match(t)][:4]
    if th:
        v["th"] = th
    if s.get("scope") == "paese" and re.match(r"^[A-Z]{2}$", str(s.get("country") or "")):
        v["p"] = s["country"]
    if SAFE_ID.match(str(s.get("prev") or "")):
        v["prev"] = s["prev"]
    return v


def temi_pagine(indice):
    """i temi che hanno una pagina: {slug: (nome, [storie])}. I temi caldi della redazione (per id) e i temi delle
    storie con almeno MIN_TEMA storie; un tema delle storie con lo stesso nome di un tema caldo si unisce a lui"""
    storie = indice.get("storie") or []
    out = {}
    for tid, nome in (indice.get("temi") or {}).items():
        lista = [x for x in storie if tid in (x.get("th") or [])]
        if lista and SLUG.match(tid):
            out[tid] = (nome, lista)
    # un tema delle storie con lo stesso nome di un tema caldo («Israele» e il tema caldo «Israele») è lo stesso tema
    per_nome = {slug(n): k for k, (n, _l) in out.items()}
    conta = {}
    for x in storie:
        for t in map(nome_tema, x.get("tags") or []):
            k = per_nome.get(slug(t), slug(t))
            if x not in conta.setdefault(k, (t, []))[1]:
                conta[k][1].append(x)
    for sl, (nome, lista) in conta.items():
        if not SLUG.match(sl) or len(lista) < MIN_TEMA:
            continue
        if sl in out:
            ids = {x["id"] for x in out[sl][1]}
            out[sl] = (out[sl][0], out[sl][1] + [x for x in lista if x["id"] not in ids])
        else:
            out[sl] = (nome, lista)
    return {k: (n, sorted(l, key=lambda x: x.get("d") or "", reverse=True)) for k, (n, l) in out.items()}


def segui(valore, nome):
    """«Segui» sulle pagine senza script: porta alla prima pagina, che segue il tema e propone l'account (una volta sola).
    Un tema caldo si segue con il suo id, un tema delle storie con il suo nome, come nella prima pagina"""
    return f'<a class="segui-s" rel="nofollow" href="/?segui={quote(valore, safe="")}">Segui «{E(nome)}»</a>'


def temi_storia(s, temi):
    """sotto una storia: i link alle pagine dei suoi temi"""
    voci = []
    for k in [t for t in (s.get("themes") or []) if isinstance(t, str)] + [slug(nome_tema(t)) for t in (s.get("tags") or []) if isinstance(t, str)]:
        if k in temi and k not in [x[0] for x in voci]:
            voci.append((k, temi[k][0]))
    if not voci:
        return ""
    k, n = voci[0]
    caldo = k in [t for t in (s.get("themes") or []) if isinstance(t, str)]
    return ('<nav class="s-temi" aria-label="Temi della storia"><span>Tutte le storie su</span>' +
            "".join(f'<a href="/tema/{E(k)}">{E(n)}</a>' for k, n in voci[:6]) + segui(k if caldo else n, n) + "</nav>")


def aggiorna_archivio(site, buone, themes):
    """l'indice di tutte le storie: quelle dell'edizione si aggiornano, quelle uscite restano come erano"""
    path = os.path.join(site, "data", "archivio.json")
    prima, nel_file = leggi_indice(site), leggi_indice(site, corretto=False)
    per_id = {x["id"]: x for x in (prima.get("storie") or []) if isinstance(x, dict) and SAFE_ID.match(str(x.get("id") or ""))}
    for s in buone:
        per_id[s["id"]] = voce(s)
    temi = dict(prima.get("temi") or {})
    for t in themes or []:
        if isinstance(t, dict) and SLUG.match(str(t.get("id") or "")) and t.get("label"):
            temi[t["id"]] = " ".join(str(t["label"]).split())
    # solo le storie che hanno la loro pagina: un link dell'archivio non porta mai a una pagina che non c'è
    storie = sorted([x for x in per_id.values() if os.path.exists(os.path.join(site, "s", x["id"] + ".html"))],
                    key=lambda x: (x.get("d") or "", x["id"]), reverse=True)
    indice = {"temi": dict(sorted(temi.items())), "storie": storie}
    corpo = json.dumps(indice, ensure_ascii=False, separators=(",", ":"))
    if json.dumps({"temi": nel_file.get("temi") or {}, "storie": nel_file.get("storie") or []}, ensure_ascii=False, separators=(",", ":")) != corpo:
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(dict(indice, aggiornato=datetime.now(timezone.utc).isoformat(timespec="seconds")), ensure_ascii=False, separators=(",", ":")) + "\n")
    return indice


def scrivi_settimana(site, storie, in_en):
    """data/settimana.json: le storie degli ultimi giorni, con titolo e sommario anche in inglese. Da qui il Worker prende
    quelle della mail della domenica, senza leggere tutto l'archivio, che cresce"""
    giorni = [g for g in (giorno_di(x.get("d")) for x in storie) if g]
    dal = (datetime.strptime(max(giorni), "%Y-%m-%d") - timedelta(days=8)).strftime("%Y-%m-%d") if giorni else ""
    lista = [{k: x[k] for k in ("id", "t", "s", "sec", "d", "p") if k in x} | ({"en": in_en[x["id"]]} if x["id"] in in_en else {})
             for x in sorted(storie, key=lambda x: (x.get("d") or "", x["id"]), reverse=True) if giorno_di(x.get("d")) >= dal]
    scrivi_se_cambia(os.path.join(site, "data", "settimana.json"), json.dumps({"storie": lista}, ensure_ascii=False, separators=(",", ":")) + "\n")


def scrivi_avviso(site, prime, in_en):
    """data/avviso.json: il testo dell'avviso del mattino (worker/avvisi.js decide quando parte, sw.js lo mostra). Le storie
    dell'ultimo giorno, nell'ordine della prima pagina: la prima è il titolo, le due dopo il testo"""
    giorno = max((giorno_di(s.get("updated")) for s in prime), default="")
    tre = [s for s in prime if giorno_di(s.get("updated")) == giorno][:3]
    if not giorno:
        return
    it = [" ".join(s["title"].split()) for s in tre]
    en = [in_en[s["id"]]["t"] if s["id"] in in_en else t for s, t in zip(tre, it)]
    scrivi_se_cambia(os.path.join(site, "data", "avviso.json"), json.dumps(
        {"giorno": giorno} | {k: {"t": x[0], "b": " · ".join(x[1:])} for k, x in (("it", it), ("en", en))}, ensure_ascii=False, separators=(",", ":")) + "\n")


def riga_lista(x, con_giorno=True):
    sez = SEZIONI.get(x.get("sec"), "Notizie")
    g = giorno_di(x.get("d"))
    meta = (E(giorno_lungo(g)) + " · " if con_giorno and g else "") + E(sez)
    return (f'<li><a href="/s/{E(x["id"])}"><span class="arch-k">{meta}</span><span class="arch-t">{titolo_intero(x["t"])}</span>' +
            (f'<span class="arch-s">{E(x["s"])}</span>' if x.get("s") else "") + "</a></li>")


def introduzione(k, ids, temi):
    """l'introduzione di un tema, in HTML: i paragrafi del suo file con i link alle storie, [testo](id), e agli altri temi,
    [testo](tema:nome). Un link a una pagina che non c'è diventa testo. "" se il tema non ha un file"""
    try:
        testa, _, testo = open(os.path.join(INTRODUZIONI, k + ".md"), encoding="utf-8").read().partition("\n\n")
    except OSError:
        return ""
    m = re.match(r"aggiornato:\s*(\d{4}-\d{2}-\d{2})\s*$", testa.strip())
    paragrafi = [" ".join(p.split()) for p in testo.split("\n\n") if p.strip()]
    if not m or not paragrafi:
        return ""

    def link(x):
        dove, scritta = html.unescape(x.group(2)), x.group(1)
        if dove.startswith("tema:") and dove[5:] in temi:
            return f'<a href="/tema/{dove[5:]}">{scritta}</a>'
        return f'<a href="/s/{dove}">{scritta}</a>' if dove in ids else scritta
    corpo = "".join("<p>" + re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, E(p, quote=False)) + "</p>" for p in paragrafi)
    g = m.group(1)
    return (f'<div class="tema-intro">{corpo}<p class="tema-agg">A che punto siamo al <time datetime="{g}">{int(g[8:])} {MESI[int(g[5:7]) - 1]} {g[:4]}</time></p></div>')


def pagina_lista(base, v, path, title, desc, h1, intro, corpo, briciole, elenco, ld_in_piu=None, indice=True, altra=""):
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "description": desc, "url": base + path, "inLanguage": "it",
          **(ld_in_piu or {}),
          "isPartOf": {"@type": "WebSite", "name": "GERICO", "url": base + "/"},
          "mainEntity": {"@type": "ItemList", "numberOfItems": len(elenco),
                         "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{base}/s/{x['id']}"} for i, x in enumerate(elenco[:100])]}}
    bric = "".join(f'<a href="{E(u)}">{E(n)}</a>' if u else f'<span aria-current="page">{E(n)}</span>' for n, u in briciole)
    # l'introduzione è già HTML; la frase delle altre pagine no
    return LISTA.format(menu=menu_statico("it"), title=E(title), desc=E(desc), base=base, path=path, v=v, h1=E(h1), corpo=corpo, briciole=bric,
                        intro=intro if intro.startswith("<div") else f'<p class="sum">{E(intro)}{altra}</p>', robots="max-image-preview:large" if indice else "noindex, follow",
                        piede=TESTI["it"]["piede"], jsonld=json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"))


def pagine_archivio(site, base, v, indice):
    """l'archivio (mesi e temi), un mese per pagina e una pagina per tema; restituisce gli indirizzi per la sitemap, ognuno
    con la data della storia più recente che contiene: [(indirizzo, data)]"""
    storie = indice.get("storie") or []
    temi = temi_pagine(indice)
    caldi, ids = set(indice.get("temi") or {}), {x["id"] for x in storie}
    mesi = {}
    for x in storie:
        g = giorno_di(x.get("d"))
        if g:
            mesi.setdefault(g[:7], []).append(x)
    indirizzi = []
    os.makedirs(os.path.join(site, "tema"), exist_ok=True)
    ultima = lambda lista: max((str(x.get("u") or x.get("d") or "") for x in lista), default="")
    for m, lista in mesi.items():
        giorni = {}
        for x in lista:
            giorni.setdefault(giorno_di(x["d"]), []).append(x)
        corpo = "".join(f'<section class="arch-g"><h2 class="blk-h">{E(giorno_lungo(g).capitalize())}</h2><ul class="arch-l">' +
                        "".join(riga_lista(x, False) for x in giorni[g]) + "</ul></section>" for g in sorted(giorni, reverse=True)) + modulo_mail("it", "archivio")
        n = len(lista)
        testo = pagina_lista(base, v, f"/archivio-{m}", f"Archivio di {nome_mese(m).lower()}", f"Le {n} storie di GERICO di {nome_mese(m).lower()}, giorno per giorno.",
                             nome_mese(m), f"Le {n} storie del mese, giorno per giorno, dalla più recente.", corpo,
                             [("Prima pagina", "/"), ("Archivio", "/archivio"), (nome_mese(m), "")], lista)
        scrivi_se_cambia(os.path.join(site, "archivio-" + m + ".html"), testo)
        indirizzi.append((f"/archivio-{m}", ultima(lista)))
    for k, (nome, lista) in temi.items():
        # chi cerca un tema scrive «… ultime notizie»: in testa l'ultima storia con la data, poi le altre
        prima, n, agg = lista[0], len(lista), ultima(lista)
        g, ora = giorno_di(agg), agg[11:16].lstrip("0") if re.match(r"\d{2}:\d{2}", agg[11:16]) else ""
        corpo = (f'<p class="tema-segui">{segui(k if k in caldi else nome, nome)}</p>' +
                 f'<section class="tema-ultima" aria-label="L\'ultima storia"><p class="tema-agg">L\'ultima storia, aggiornata '
                 f'<time datetime="{E(agg)}">{E(giorno_lungo(g) + (" alle " + ora if ora else "") if g else agg)}</time></p><ul class="arch-l">{riga_lista(prima, False)}</ul></section>' +
                 # la mail della domenica dopo le prime storie: in fondo a una lista di cento non la vedrebbe nessuno
                 (f'<h2 class="blk-h">Le storie prima</h2><ul class="arch-l">' + "".join(riga_lista(x) for x in lista[1:7]) + "</ul>" if n > 1 else "") + modulo_mail("it", "tema") +
                 (f'<ul class="arch-l">' + "".join(riga_lista(x) for x in lista[7:]) + "</ul>" if n > 7 else ""))
        desc = short(f"Le ultime notizie su {nome}: {prima['t']}. " + (f"{n} storie di GERICO, dalla più recente." if n > 1 else ""), 160)
        intro = introduzione(k, ids, temi)
        indice_si = bool(intro) or (k in caldi and n >= MIN_TEMA) or (n >= INDICE_TEMA and k not in TEMI_LARGHI)
        testo = pagina_lista(base, v, f"/tema/{k}", f"{nome}: ultime notizie", desc,
                             nome, intro or (f"Le {n} storie" if n > 1 else "La storia") + " di GERICO su questo tema, dalla più recente. Ognuna è scritta confrontando quello che dicono le testate.",
                             corpo, [("Prima pagina", "/"), ("Archivio", "/archivio"), (nome, "")], lista,
                             {"dateModified": agg, "about": {"@type": "Thing", "name": nome}}, indice_si)
        scrivi_se_cambia(os.path.join(site, "tema", k + ".html"), testo)
        if indice_si:
            indirizzi.append((f"/tema/{k}", ultima(lista)))
    # l'indirizzo di un nome doppio porta alla pagina giusta, anche senza script; per Google vale come un trasloco
    for vecchio, nuovo in (TEMI_UGUALI | PAGINE_UNITE).items():
        a, b = slug(vecchio), slug(nuovo)
        if b in temi and a not in temi:
            scrivi_se_cambia(os.path.join(site, "tema", a + ".html"), RIMANDO.format(base=base, dove=f"/tema/{b}", nome=E(temi[b][0])))
    # l'archivio: i mesi, i temi e gli ultimi sette giorni
    ultimi = {}
    for x in storie:
        g = giorno_di(x.get("d"))
        if g and (g in ultimi or len(ultimi) < 7):
            ultimi.setdefault(g, []).append(x)
    temi_ord = sorted(temi.items(), key=lambda kv: (-len(kv[1][1]), kv[1][0].lower()))
    chip = lambda k, n, l: f'<li><a href="/tema/{E(k)}">{E(n)}<span>{len(l)}</span></a></li>'
    corpo = ('<section class="arch-g"><h2 class="blk-h">I mesi</h2><ul class="arch-mesi">' +
             "".join(f'<li><a href="/archivio-{m}"><b>{E(nome_mese(m))}</b><span>{len(mesi[m])} storie</span></a></li>' for m in sorted(mesi, reverse=True)) + "</ul></section>" +
             ('<section class="arch-g"><h2 class="blk-h">I temi</h2><ul class="arch-temi">' +
              "".join(chip(k, n, l) for k, (n, l) in temi_ord[:TEMI_IN_VISTA]) + "</ul>" +
              # gli altri si aprono con un tocco, senza script: sul telefono l'archivio non è più una parete di etichette
              (f'<details class="arch-altri"><summary>Tutti i temi ({len(temi_ord)})</summary><ul class="arch-temi">' +
               "".join(chip(k, n, l) for k, (n, l) in temi_ord[TEMI_IN_VISTA:]) + "</ul></details>" if len(temi_ord) > TEMI_IN_VISTA else "") +
              "</section>" if temi else "") +
             "".join(f'<section class="arch-g"><h2 class="blk-h">{E(giorno_lungo(g).capitalize())}</h2><ul class="arch-l">' +
                     "".join(riga_lista(x, False) for x in ultimi[g]) + "</ul></section>" for g in sorted(ultimi, reverse=True)) + modulo_mail("it", "archivio"))
    testo = pagina_lista(base, v, "/archivio", "Archivio", f"Tutte le {len(storie)} storie di GERICO, mese per mese e tema per tema.", "Archivio",
                         f"Tutte le {len(storie)} storie uscite su GERICO, anche quelle che non sono più in prima pagina: per mese, per tema e, qui sotto, gli ultimi giorni.",
                         corpo, [("Prima pagina", "/"), ("Archivio", "")], storie, altra=' <a href="/en/archivio" hreflang="en" lang="en">Read them in English</a>')
    scrivi_se_cambia(os.path.join(site, "archivio.html"), testo)
    return [("/archivio", ultima(storie))] + indirizzi, temi


BYLINE = '<p class="byline">A cura di <span class="by">R.P.</span></p>'
BYLINE_EN = '<p class="byline">Edited by <span class="by">R.P.</span></p>'
PIEDE_IA = "<span>Articoli scritti con l'intelligenza artificiale</span>"
PIEDE = "<span>Articoli scritti con l'intelligenza artificiale, voce sintetica</span>"
# il menu delle pagine statiche (storie, archivio, temi, pensiero, 404): senza script, con <details>, così si apre anche
# dove il JavaScript non c'è; le stesse pagine del menu del sito, con in cima la prima pagina e il Terminal
VOCI_MENU = {
    "it": [("/", "Prima pagina"), ("/terminal", "Terminal"), ("/archivio", "Archivio"), ("/pensiero", "Il pensiero del giorno"), ("/glossario", "Glossario"),
           ("/come-funziona", "Come funziona"), ("/collabora", "Collabora"), ("/privacy", "Privacy")],
    "en": [("/?lang=en", "Front page"), ("/terminal?lang=en", "Terminal"), ("/en/archivio", "Archive"), ("/glossario?lang=en", "Glossary"),
           ("/come-funziona?lang=en", "How it works"), ("/collabora?lang=en", "Collaborate"), ("/privacy?lang=en", "Privacy")],
}


def menu_statico(lingua="it"):
    voci = VOCI_MENU["en" if lingua == "en" else "it"]
    nome = "Menu"
    pagine = "Pages" if lingua == "en" else "Pagine"
    return ('<details class="menu-s"><summary class="menu-s-btn"><svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="2.4" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg><span>' + nome + '</span></summary>'
            '<nav class="menu-s-in" aria-label="' + pagine + '">' + "".join('<a href="' + h + '">' + E(x) + "</a>" for h, x in voci) + "</nav></details>")


TESTI = {
    "it": {"dir": "/s/", "locale": "it_IT", "home": "/", "brand": "GERICO, prima pagina", "sezioni": SEZIONI, "notizie": "Notizie",
           "aperte": "Cosa non si sa ancora", "parere": "Il parere di GERICO", "fonti": "Fonti", "puntate": "Le puntate precedenti",
           "altre": "Le altre notizie di oggi", "vicine": "Leggi anche", "condividi": "Condividi", "mail_t": "La mail della domenica", "mail_e": "La tua email", "mail_b": "Iscriviti",
           "mail_s": "Ogni domenica mattina le storie più lette della settimana. Niente pubblicità, ti cancelli con un clic.",
           "seguito": "La vicenda è andata avanti:", "foto": "Foto", "commons": "da Wikimedia Commons",
           "apri": "Apri la storia in GERICO", "apri_s": "con i temi da seguire e gli aggiornamenti", "apri_q": "",
           "piede": '<a href="/">Prima pagina</a><a href="/archivio">Archivio</a><a href="/glossario">Glossario</a><a href="/come-funziona">Come funziona</a>'
                    '<a href="/privacy">Privacy</a><span>Nessun consiglio di investimento</span>' + PIEDE},
    "en": {"dir": "/en/s/", "locale": "en_GB", "home": "/?lang=en", "brand": "GERICO, front page", "sezioni": SEZIONI_EN, "notizie": "News",
           "aperte": "What is not known yet", "parere": "GERICO's view", "fonti": "Sources", "puntate": "Previous instalments",
           "altre": "Other news today", "vicine": "Related stories", "condividi": "Share", "mail_t": "The Sunday email", "mail_e": "Your email", "mail_b": "Subscribe",
           "mail_s": "Every Sunday morning, the most read stories of the week. No ads, unsubscribe in one click.",
           "seguito": "This story has moved on:", "foto": "Photo", "commons": "from Wikimedia Commons",
           "apri": "Read it in GERICO", "apri_s": "with the topics to follow and the updates", "apri_q": "&amp;lang=en",
           "piede": '<a href="/?lang=en">Front page</a><a href="/en/archivio">Archive</a><a href="/glossario?lang=en">Glossary</a><a href="/come-funziona?lang=en">How it works</a>'
                    '<a href="/privacy?lang=en">Privacy</a><span>Not investment advice</span><span>Articles written with artificial intelligence, synthetic voice</span>'},
}
# nelle pagine scritte prima del 9 dicembre: i link che passano da un rimando di Cloudflare (/privacy.html → /privacy) e il
# nome GERICO che il traduttore del browser cambiava in «Jericho»
LINK_VECCHI = (('href="/come-funziona.html"', 'href="/come-funziona"'), ('href="/privacy.html"', 'href="/privacy"'), ('href="/storia.html?id=', 'href="/storia?id='),
               # copie della storia e della prima pagina: i motori di ricerca non le devono seguire
               ('primario" href="/storia?id=', 'primario" rel="nofollow" href="/storia?id='), ('segui-s" href=', 'segui-s" rel="nofollow" href='),
               ('<a class="brand" href=', '<a class="brand" translate="no" href='),
               ("<span>con la mappa, i temi", "<span>con i temi"), ("<span>with the map, the topics", "<span>with the topics"))


def con_menu(t):
    """il menu nell'intestazione delle pagine scritte prima che ci fosse (dal 10 dicembre 2026)"""
    if 'class="menu-s"' in t:
        return t
    en = '<html lang="en"' in t
    return re.sub(r'(<div class="wrap top-row"><a class="brand"[^>]*>GERICO</a>)(</div></header>)', lambda m: m.group(1) + menu_statico("en" if en else "it") + m.group(2), t, count=1)


def storie_inglesi(site):
    """le storie che hanno la pagina in inglese, con il titolo, la descrizione e la data scritti nella pagina, dalla più recente"""
    cartella = os.path.join(site, "en", "s")
    elenco = []
    for f in os.listdir(cartella) if os.path.isdir(cartella) else []:
        if not f.endswith(".html"):
            continue
        t = open(os.path.join(cartella, f), encoding="utf-8").read()
        tit = re.search(r'<meta property="og:title" content="([^"]*)">', t)
        if not tit:
            continue
        quando_ = re.search(r'<meta property="article:published_time" content="([^"]*)">', t)
        desc = re.search(r'<meta name="description" content="([^"]*)">', t)
        elenco.append({"id": f[:-5], "t": html.unescape(tit.group(1)), "s": html.unescape(desc.group(1)) if desc else "",
                       "d": quando_.group(1) if quando_ else f[:10]})
    return sorted(elenco, key=lambda x: (x["d"], x["id"]), reverse=True)


def pagina_archivio_en(site, base, v):
    """/en/archivio: tutte le storie in inglese, dalla più recente. Chi arriva da Google su una storia in inglese trova le
    altre senza passare dall'italiano"""
    elenco = storie_inglesi(site)
    righe = "".join(f'<li><a href="/en/s/{E(x["id"])}"><span class="arch-k">{E(giorno_lungo(giorno_di(x["d"]), "en"))}</span>'
                    f'<span class="arch-t">{titolo_intero(x["t"])}</span>' + (f'<span class="arch-s">{E(x["s"])}</span>' if x["s"] else "") + "</a></li>"
                    for x in elenco)
    titolo, desc = "All GERICO stories in English", "Every GERICO story in English, newest first: Italian and international news, with the facts, each side's view and the sources."
    t = pagina_lista(base, v, "/en/archivio", titolo, desc, "Archive", f"{len(elenco)} stories in English, newest first.",
                     f'<section class="arch-g"><ol class="arch-l">{righe}</ol></section>' + modulo_mail("en", "archivio"), [("GERICO", "/?lang=en"), ("Archive", None)], elenco,
                     altra=' <a href="/archivio" hreflang="it" lang="it">Leggile in italiano</a>')
    # la pagina delle liste è in italiano: lingua, menu, ricerca (solo in italiano) e piede in inglese
    t = re.sub(r'<form class="arch-cerca".*?</form>\n', "", t, flags=re.S)
    t = t.replace('<html lang="it"', '<html lang="en"', 1).replace('content="it_IT"', 'content="en_GB"', 1).replace('"inLanguage": "it"', '"inLanguage": "en"', 1)
    t = t.replace(FEED_IT, FEED_EN).replace(menu_statico("it"), menu_statico("en"), 1).replace(TESTI["it"]["piede"], TESTI["en"]["piede"], 1)
    t = t.replace('aria-label="Dove sei"', 'aria-label="Where you are"', 1).replace('aria-label="GERICO, prima pagina"', 'aria-label="GERICO, front page"', 1)
    t = re.sub(r'"itemListElement": \[.*?\]\}', lambda m: m.group(0).replace(f"{base}/s/", f"{base}/en/s/"), t, count=1, flags=re.S)
    scrivi_se_cambia(os.path.join(site, "en", "archivio.html"), t)
    return "/en/archivio", (elenco[0]["d"] if elenco else "")


def ripara_descrizione(t):
    """la descrizione di una pagina scritta prima: rifatta dal testo più lungo dell'anteprima, che spesso arriva alla fine
    della prima frase"""
    m = re.search(r'<meta name="description" content="([^"]*)">', t)
    og = re.search(r'<meta property="og:description" content="([^"]*)">', t)
    if m and (len(html.unescape(m.group(1))) > DESC_MAX or m.group(1).endswith("…")):
        # la descrizione rifatta dal testo più lungo dell'anteprima, che arriva alla fine della frase
        nuova = descrizione(html.unescape((og or m).group(1)))
        if nuova.endswith("…") and not og:
            nuova = descrizione(html.unescape(m.group(1)))
        t = t.replace(m.group(0), f'<meta name="description" content="{E(nuova)}">', 1)
    return t


def aggiorna_vecchia(t, x, temi, base):
    """una pagina di storia scritta con le regole di prima: il titolo senza « · GERICO» se non ci sta, la descrizione in 155
    caratteri, il percorso (GERICO › tema o mese) nei dati strutturati. x è la storia nell'indice dell'archivio"""
    m = re.search(r"<title>(.*?) · GERICO</title>", t)
    if m and len(html.unescape(m.group(1))) + len(" · GERICO") > TITOLO_MAX:
        t = t.replace(m.group(0), f"<title>{m.group(1)}</title>", 1)
    t = ripara_descrizione(t)
    # «Segui» sotto i temi della storia, che le pagine di prima non avevano
    nav = re.search(r'(<nav class="s-temi"[^>]*>.*?)</nav>', t, re.S)
    if nav and x and 'class="segui-s"' not in nav.group(1):
        primo = re.search(r'<a href="/tema/([a-z0-9-]+)">', nav.group(1))
        if primo and primo.group(1) in (temi or {}):
            k = primo.group(1)
            nome = temi[k][0]
            t = t.replace(nav.group(0), nav.group(1) + segui(k if k in (x.get("th") or []) else nome, nome) + "</nav>", 1)
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', t, re.S)
    if not (m and x and '"BreadcrumbList"' not in m.group(1)):
        return t
    try:
        ld = json.loads(m.group(1))
    except ValueError:
        return t
    if not isinstance(ld, dict) or ld.get("@type") != "NewsArticle":
        return t
    ld.pop("@context", None)
    if isinstance(ld.get("author"), dict):
        ld["author"]["url"] = base + "/come-funziona"
    url = (ld.get("mainEntityOfPage") or {}).get("@id") or f"{base}/s/{x['id']}"
    passo = briciola({"themes": x.get("th") or [], "tags": x.get("tags") or [], "firstSeen": x.get("d"), "updated": x.get("u")}, temi or {}, base)
    passi = [("GERICO", base + "/")] + ([passo] if passo else []) + [(x.get("t") or ld.get("headline") or "", url)]
    bc = {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(passi)]}
    nuovo = json.dumps({"@context": "https://schema.org", "@graph": [ld, bc]}, ensure_ascii=False).replace("</", "<\\/")
    return t.replace(m.group(0), f'<script type="application/ld+json">{nuovo}</script>', 1)


def ripara_foto(site, in_edizione, v="", en_fatte=None, indice=None, temi=None, leggi_anche=None):
    """le pagine delle storie uscite dall'edizione restano, ma la loro foto può essere stata tolta (foto.py tiene solo
    quelle delle storie in corso): via il riquadro della foto e, come immagine dell'anteprima, quella di GERICO.
    Prendono anche la versione del foglio di stile di adesso e il manifest del sito installabile"""
    base = site_base(site)
    n = 0
    da_correggere = correzioni()
    pagine = [os.path.join(site, "s", f) for f in os.listdir(os.path.join(site, "s"))]
    if os.path.isdir(os.path.join(site, "en", "s")):
        pagine += [os.path.join(site, "en", "s", f) for f in os.listdir(os.path.join(site, "en", "s"))]
    for path in pagine:
        f = os.path.basename(path)
        # le pagine appena scritte sono già a posto (in inglese: quelle rifatte in questo giro)
        lingua = "en" if os.path.basename(os.path.dirname(os.path.dirname(path))) == "en" else "it"
        fatte = in_edizione if lingua == "it" else (en_fatte or set())
        if not f.endswith(".html") or f[:-5] in fatte:
            continue
        t = t2 = open(path, encoding="utf-8").read()
        m = re.search(r'src="/(img/foto/[\w.-]+\.jpg)', t)
        if m and not os.path.exists(os.path.join(site, m.group(1))):
            t2 = re.sub(r'<figure class="media foto st-media">.*?</figure>', "", t2, flags=re.S)
            t2 = re.sub(r'(https?://[^"\s]+)?/img/foto/[\w.-]+\.jpg(\?v=\w+)?', base + "/assets/img/og-gerico.png", t2)
        m = re.search(r'/(img/og/[\w.-]+\.jpg)', t2)
        if m and not os.path.exists(os.path.join(site, m.group(1))):
            t2 = re.sub(r'(https?://[^"\s]+)?/img/og/[\w.-]+\.jpg(\?v=\w+)?', base + "/assets/img/og-gerico.png", t2)
        if v:
            t2 = re.sub(r'(/assets/css/gerico\.css)\?v=[\w-]+', lambda x: x.group(1) + v, t2)
        # la firma resta «A cura di R.P.»: che il testo è scritto con l'intelligenza artificiale lo dice il piede (anche nelle
        # pagine vecchie)
        altra = os.path.exists(os.path.join(site, "en" if lingua == "it" else "", "s", f))
        t2 = re.sub(r'<p class="byline">.*?</p>', lambda m: firma(lingua, f[:-5], altra), t2, count=1, flags=re.S)
        if PIEDE not in t2:
            t2 = t2.replace(PIEDE_IA, PIEDE)
        for vecchio, nuovo in LINK_VECCHI:
            t2 = t2.replace(vecchio, nuovo)
        if lingua == "it":
            t2 = aggiorna_vecchia(t2, (indice or {}).get(f[:-5]), temi, base)
        else:
            t2 = t2.replace(FEED_IT, FEED_EN)
            t2 = ripara_descrizione(t2)  # le storie in inglese: metà di quello che Google mostra di GERICO
            t2 = t2.replace('<a href="/archivio">Archive (in Italian)</a>', '<a href="/en/archivio">Archive</a>')
            if not re.search(r'<p class="foot-line">.*?href="/en/archivio"', t2, re.S):
                t2 = t2.replace('<p class="foot-line"><a href="/?lang=en">Front page</a>', '<p class="foot-line"><a href="/?lang=en">Front page</a><a href="/en/archivio">Archive</a>', 1)
        t2 = correggi(t2, f[:-5], lingua, da_correggere)
        # lang="en" dice che il numero in grande è già scritto all'inglese
        t2 = grafie(t2) if lingua == "it" else re.sub(r'<b class="(cf-v[^"]*)">([^<]*)</b>', lambda m: f'<b class="{m.group(1)}" lang="en">{E(cifra_inglese(html.unescape(m.group(2))))}</b>', virgolette_inglesi(t2))
        t2 = con_condividi(t2, lingua)
        t2 = con_mail(t2, lingua)
        if leggi_anche:
            t2 = con_vicine(t2, leggi_anche(f[:-5], lingua), lingua)
        t2 = con_menu(t2)
        if 'rel="manifest"' not in t2 and "noindex" not in t2:
            t2 = t2.replace('<link rel="icon" href="/assets/img/favicon.svg" type="image/svg+xml">\n',
                            '<link rel="icon" href="/assets/img/favicon.svg" type="image/svg+xml">\n<link rel="manifest" href="/manifest.webmanifest">\n', 1)
        if t2 != t:
            n += scrivi_se_cambia(path, t2)
    return n


def firma(lingua, sid, altra):
    """chi cura la storia e, se la pagina c'è anche nell'altra lingua, il link per passarci: serve a chi legge e a Google, che
    dall'italiano trova l'inglese"""
    link = (f'<a href="/en/s/{sid}" hreflang="en" lang="en">Read in English</a>' if lingua == "it" else f'<a href="/s/{sid}" hreflang="it" lang="it">Leggi in italiano</a>')
    testo = BYLINE if lingua == "it" else BYLINE_EN
    return testo.replace("</p>", f'<span class="sep" aria-hidden="true">·</span>{link}</p>') if altra else testo


def virgolette_inglesi(t):
    return t.replace("«", "“").replace("»", "”")


def traduzioni(site):
    """le traduzioni inglesi dei testi della redazione: {impronta del testo italiano: testo inglese}, con le virgolette inglesi"""
    try:
        tr = json.load(open(os.path.join(site, "data", "tr", "en.json"), encoding="utf-8"))
        return {k: virgolette_inglesi(v) if isinstance(v, str) else v for k, v in tr.items()} if isinstance(tr, dict) else {}
    except (OSError, ValueError):
        return {}


LLMS_IT = ("Notizie del giorno in italiano, con la versione inglese. Per ogni fatto GERICO legge testate italiane e internazionali "
           "e scrive un articolo: i fatti verificati, le posizioni delle parti, quello che non si sa ancora e, in fondo, le fonti. "
           "Gli articoli sono scritti con l'intelligenza artificiale a partire dalle fonti citate e sono curati da R.P. "
           "Nessun consiglio di investimento.")
LLMS_EN = ("GERICO is an Italian news site with English versions of its stories. For every story it reads Italian and international "
           "outlets and writes one article: the verified facts, each side's position, what is still unknown and, at the end, the sources.")


def llms(site, base, ed, prime, inglesi, temi, n_storie):
    """llms.txt (llmstxt.org): cos'è GERICO, le pagine principali, le storie di oggi in italiano e in inglese, i temi;
    llms-full.txt: il testo intero delle storie in prima pagina, con quello che non si sa, il parere e le fonti"""
    md = lambda x: " ".join(str(x or "").replace("[", "(").replace("]", ")").split())
    pagine = [("Prima pagina", "/", "le notizie di oggi e i mercati"), ("Come funziona", "/come-funziona", "il metodo, le fonti, i limiti"),
              ("Archivio", "/archivio", f"tutte le {n_storie} storie, per mese e per tema"),
              ("Glossario", "/glossario", "le parole dell'economia, dei mercati e della politica spiegate in poche righe")]
    if os.path.exists(os.path.join(site, "pensiero.html")):
        pagine.append(("Il pensiero del giorno", "/pensiero", "l'opinione di GERICO, dichiarata come tale"))
    pagine += [("Terminal", "/terminal", "i mercati: indici, titoli, valute, materie prime e agenda"), ("Feed RSS", "/feed.xml", "le ultime 30 storie"),
              ("RSS feed in English", "/en/feed.xml", "the latest stories in English"),
               ("Le storie di oggi per intero", "/llms-full.txt", "il testo completo delle storie in prima pagina")]
    righe = ["# GERICO", "", "> " + LLMS_IT, "", LLMS_EN, "", "## Il sito", ""]
    righe += [f"- [{n}]({base}{p}): {c}" for n, p, c in pagine]
    righe += ["", "## Le storie di oggi", ""]
    righe += [f"- [{md(s['title'])}]({base}/s/{s['id']}): {md(descrizione(s.get('summary'), 220))}" for s in prime]
    en = [inglesi[s["id"]] for s in prime if s["id"] in inglesi]
    if en:
        righe += ["", "## Today's stories in English", ""]
        righe += [f"- [{md(s['title'])}]({base}/en/s/{s['id']}): {md(descrizione(s.get('summary'), 220))}" for s in en]
    if temi:
        righe += ["", "## Temi", ""]
        righe += [f"- [{md(n)}]({base}/tema/{k}): {len(l)} storie" for k, (n, l) in sorted(temi.items(), key=lambda kv: (-len(kv[1][1]), kv[1][0].lower()))[:25]]
    quando_ed = quando(ed.get("generatedAt")) if ISO.match(str(ed.get("generatedAt") or "")) else ""
    full = ["# GERICO: le storie di oggi", "",
            "> Il testo intero delle storie in prima pagina. Ogni storia ha la sua pagina, con l'indirizzo sotto il titolo. Gli articoli sono "
            "scritti con l'intelligenza artificiale a partire dalle fonti citate. Nessun consiglio di investimento." +
            (f" Ultimo aggiornamento: {quando_ed}." if quando_ed else "")]
    for s in prime:
        mod = s.get("updated") if ISO.match(str(s.get("updated") or "")) else ""
        full += ["", f"## {md(s['title'])}", "", " · ".join(x for x in (f"{base}/s/{s['id']}", SEZIONI.get(s.get("section"), "Notizie"), quando(mod) if mod else "") if x),
                 "", " ".join(str(s.get("summary") or "").split())]
        full += ["", "\n\n".join(" ".join(p.split()) for p in re.split(r"\n\s*\n", str(s.get("article") or "")) if p.strip())] if str(s.get("article") or "").strip() else []
        aperte = [x for x in (s.get("open") or []) if isinstance(x, str) and x.strip()]
        if aperte:
            full += ["", "### Cosa non si sa ancora", ""] + [f"- {md(x)}" for x in aperte]
        if str(s.get("view") or "").strip():
            full += ["", "### Il parere di GERICO", "", " ".join(str(s["view"]).split())]
        fonti = [x for x in (s.get("sources") or []) if isinstance(x, dict) and x.get("name")]
        if fonti:
            full += ["", "### Fonti", ""] + [f"- {md(x['name'])}" + (f" ({url_ok(x.get('url'))})" if url_ok(x.get("url")) else "") + (f": {md(x['angle'])}" if x.get("angle") else "") for x in fonti]
    return "\n".join(righe) + "\n", "\n".join(full) + "\n"


def scrivi_se_cambia(path, testo):
    if os.path.exists(path) and open(path, encoding="utf-8").read() == testo:
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(testo)
    return True


def main(site):
    edition_path = os.path.join(site, "data", "edition.json")
    try:
        with open(edition_path, encoding="utf-8") as f:
            ed = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit(f"ERRORE: {edition_path} non si legge ({e})")
    base, v = site_base(site), versione(site)
    out = os.path.join(site, "s")
    os.makedirs(out, exist_ok=True)
    live = [s for s in (ed.get("stories") or []) if isinstance(s, dict)]
    stories = [s for s in live + (ed.get("archive") or []) if isinstance(s, dict)]
    buone = [s for s in stories if SAFE_ID.match(str(s.get("id") or "")) and s.get("title")]
    skipped = [str(s.get("id") or "(senza id)") for s in stories if s not in buone]
    prime = sorted([s for s in live if s in buone and s.get("scope") != "paese"], key=lambda s: s.get("rank") or 99)
    # i temi con una pagina, dall'indice con le storie di adesso: le pagine delle storie hanno i link ai loro temi
    indice = leggi_indice(site)
    per_id = {x["id"]: x for x in (indice.get("storie") or []) if isinstance(x, dict) and x.get("id")}
    per_id.update({s["id"]: voce(s) for s in buone})
    temi_ora = dict(indice.get("temi") or {})
    temi_ora.update({t["id"]: t["label"] for t in (ed.get("themes") or []) if isinstance(t, dict) and t.get("id") and t.get("label")})
    temi_prima = temi_pagine({"temi": temi_ora, "storie": list(per_id.values())})
    gl = carica_glossario(site)
    gloss = forme_glossario(gl)
    pagina_glossario(site, base, gl)
    # le anteprime per chi condivide (scripts/anteprime.py): si tengono quelle delle storie degli ultimi 30 giorni
    limite = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    recenti = {i for i, x in per_id.items() if str(x.get("d") or "") >= limite[:10]} | {s["id"] for s in buone}
    try:
        import anteprime
        og = anteprime.anteprime(site, buone, recenti)
    except Exception as e:  # noqa: BLE001  senza anteprime le pagine usano l'immagine di GERICO
        print(f"anteprime: {type(e).__name__}: {e}")
        og = {}
    # l'inglese: le storie con il titolo, il sommario e l'articolo già tradotti (scripts/traduci.py, dopo ogni giro)
    tr = traduzioni(site)
    out_en = os.path.join(site, "en", "s")
    os.makedirs(out_en, exist_ok=True)
    inglesi = {s["id"]: en for s in buone for en in [in_inglese(s, tr)] if en}
    # una pagina inglese scritta prima resta, anche quando il testo nuovo della storia non è ancora tradotto: il suo titolo
    # si legge dalla pagina
    in_en = {x["id"]: {"t": x["t"], "s": x["s"]} for x in storie_inglesi(site)} | {sid: {"t": " ".join(en["title"].split()), "s": descrizione(en["summary"], 220)} for sid, en in inglesi.items()}
    titoli_en = {sid: x["t"] for sid, x in in_en.items()}
    con_en = set(titoli_en)
    scrivi_settimana(site, list(per_id.values()), in_en)
    scrivi_avviso(site, prime, in_en)
    # i titoli e i sommari inglesi di tutte le storie tradotte: la ricerca di chi legge in inglese (G.load in common.js)
    scrivi_se_cambia(os.path.join(site, "data", "archivio-en.json"), json.dumps(dict(sorted(in_en.items())), ensure_ascii=False, separators=(",", ":")) + "\n")

    def puntata_en(x):
        return (f"/en/s/{x['id']}", titoli_en[x["id"]]) if x["id"] in con_en else None

    trova = vicine(list(per_id.values()))

    def leggi_anche(sid, lingua):
        """«Leggi anche» per la pagina di sid, senza le puntate della vicenda, che la pagina elenca già"""
        prima, dopo = puntate(sid, per_id)
        salta = {x["id"] for x in prima} | ({dopo["id"]} if dopo else set())
        return [(x, puntata_en(x) if lingua == "en" else (f"/s/{x['id']}", x.get("t") or "")) for x in trova(sid, salta, con_en if lingua == "en" else None)]

    def altre_di(sid, gruppo, elenco):
        """le altre notizie di oggi: tre se in «Leggi anche» ce ne sono già tre, altrimenti sei"""
        gia = {sid} | {x["id"] for x, _r in gruppo}
        return [a for a in elenco if a["id"] not in gia][:3 if len(gruppo) >= 3 else 6]

    written = 0
    for s in buone:
        gruppo = leggi_anche(s["id"], "it")
        written += scrivi_se_cambia(os.path.join(out, s["id"] + ".html"), pagina(s, base, v, altre_di(s["id"], gruppo, prime), temi_prima, gloss=gloss, og=og.get(s["id"]), indice=per_id,
                                                                               traduzione=s["id"] in con_en, leggi_anche=gruppo))
    prime_en = [inglesi[a["id"]] for a in prime if a["id"] in inglesi]
    for sid, en in inglesi.items():
        gruppo = leggi_anche(sid, "en")
        written += scrivi_se_cambia(os.path.join(out_en, sid + ".html"), pagina(en, base, v, altre_di(sid, gruppo, prime_en), indice=per_id, lingua="en", traduzione=True,
                                                                               puntata=puntata_en, leggi_anche=gruppo))
    ripara_foto(site, {s["id"] for s in buone}, v, en_fatte=set(inglesi), indice=per_id, temi=temi_prima, leggi_anche=leggi_anche)
    indice = aggiorna_archivio(site, buone, ed.get("themes"))
    extra, temi_ora = pagine_archivio(site, base, v, indice)
    extra = list(extra) + [pagina_archivio_en(site, base, v)]
    per_id = {x["id"]: x for x in indice.get("storie") or []}

    # ---------- sitemap, con i campi di Google News per le storie delle ultime 48 ore ----------
    when = ed.get("generatedAt") or ""
    adesso = datetime.now(timezone.utc)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">']
    for p in PAGES:
        mod = when if p == "" and ISO.match(when) else ""
        lines.append(f"<url><loc>{E(base + '/' + p)}</loc>" + (f"<lastmod>{mod}</lastmod>" if mod else "") + "</url>")
    n_urls = len(PAGES)
    for p, mod in extra:
        lines.append(f"<url><loc>{E(base + p)}</loc>" + (f"<lastmod>{mod}</lastmod>" if ISO.match(mod) else "") + "</url>")
        n_urls += 1
    # il pensiero del giorno: l'elenco e una pagina per giorno (scripts/pensiero.py)
    if os.path.exists(os.path.join(site, "pensiero.html")):
        lines.append(f"<url><loc>{E(base + '/pensiero')}</loc></url>")
        n_urls += 1
    for f in sorted(os.listdir(os.path.join(site, "pensiero"))) if os.path.isdir(os.path.join(site, "pensiero")) else []:
        if re.match(r"^\d{4}-\d{2}-\d{2}\.html$", f):
            lines.append(f"<url><loc>{E(base + '/pensiero/' + f[:-5])}</loc><lastmod>{f[:-5]}</lastmod></url>")
            n_urls += 1
    # le storie uscite dall'edizione restano nella sitemap: la loro pagina c'è ancora (le date dall'indice)
    in_edizione = {s["id"] for s in buone}
    for x in indice.get("storie") or []:
        if x["id"] in in_edizione:
            continue
        mod = str(x.get("u") or "")
        lines.append(f"<url><loc>{E(base + '/s/' + x['id'])}</loc>" + (f"<lastmod>{mod}</lastmod>" if ISO.match(mod) else "") + "</url>")
        n_urls += 1
    def riga_storia(s, path, lingua, titolo):
        mod = str(s.get("updated") or "")
        riga = f"<url><loc>{E(base + path)}</loc>" + (f"<lastmod>{mod}</lastmod>" if ISO.match(mod) else "")
        pub = str(s.get("firstSeen") or "")
        try:
            fresca = ISO.match(pub) and adesso - datetime.fromisoformat(pub.replace("Z", "+00:00")) < timedelta(hours=48)
        except ValueError:
            fresca = False
        if fresca and titolo:
            riga += (f"<news:news><news:publication><news:name>GERICO</news:name><news:language>{lingua}</news:language></news:publication>"
                     f"<news:publication_date>{pub}</news:publication_date><news:title>{E(' '.join(str(titolo).split()))}</news:title></news:news>")
        return riga + "</url>"
    for s in buone:
        lines.append(riga_storia(s, "/s/" + s["id"], "it", s["title"]))
        n_urls += 1
    # le pagine inglesi: quelle delle storie di adesso con i campi di Google News, le altre con la data dell'indice
    per_buone = {s["id"]: s for s in buone}
    for f in sorted(os.listdir(out_en)):
        sid = f[:-5]
        if not f.endswith(".html") or not SAFE_ID.match(sid):
            continue
        if sid in per_buone:
            lines.append(riga_storia(per_buone[sid], "/en/s/" + sid, "en", (inglesi.get(sid) or {}).get("title")))
        else:
            mod = str((per_id.get(sid) or {}).get("u") or "")
            lines.append(f"<url><loc>{E(base + '/en/s/' + sid)}</loc>" + (f"<lastmod>{mod}</lastmod>" if ISO.match(mod) else "") + "</url>")
        n_urls += 1
    lines.append("</urlset>")
    scrivi_se_cambia(os.path.join(site, "sitemap.xml"), "\n".join(lines) + "\n")

    # ---------- feed RSS: le ultime 30 storie, dalla più recente, in italiano e in inglese ----------
    def tempo(s):
        try:
            return datetime.fromisoformat(str(s.get("updated") or s.get("firstSeen") or "").replace("Z", "+00:00"))
        except ValueError:
            return datetime(2000, 1, 1, tzinfo=timezone.utc)
    voci = sorted([s for s in buone if s.get("scope") != "paese"], key=tempo, reverse=True)[:30]
    for lingua, file, elenco, titolo, sotto in (("it", "feed.xml", voci, "GERICO", "Le notizie del giorno, scritte su tutte le fonti"),
                                                ("en", "en/feed.xml", [inglesi[s["id"]] for s in voci if s["id"] in inglesi], "GERICO in English", "The day's news, written from all the sources")):
        L = TESTI[lingua]
        feed = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
                f"<title>{titolo}</title>", f"<link>{E(base + L['home'])}</link>", f'<atom:link href="{E(base)}/{file}" rel="self" type="application/rss+xml"/>',
                f"<description>{E(sotto)}</description>", f"<language>{lingua}</language>"]
        for s in elenco:
            link = E(base + L["dir"] + s["id"])
            feed.append(f"<item><title>{E(' '.join(str(s['title']).split()))}</title><link>{link}</link><guid isPermaLink=\"true\">{link}</guid>"
                        f"<pubDate>{format_datetime(tempo(s))}</pubDate><category>{E(L['sezioni'].get(s.get('section'), L['notizie']))}</category>"
                        f"<description>{E(' '.join(str(s.get('summary') or '').split()))}</description></item>")
        feed.append("</channel></rss>")
        scrivi_se_cambia(os.path.join(site, file), "\n".join(feed) + "\n")

    # ---------- per gli assistenti (ChatGPT, Perplexity, Claude): llms.txt e il testo intero delle storie di oggi ----------
    # agli assistenti gli stessi temi che stanno nella sitemap: non quelli generici o con poche storie
    da_mostrare = {k: x for k, x in temi_ora.items() if f"/tema/{k}" in {p for p, _mod in extra}}
    llms_txt, llms_full = llms(site, base, ed, prime, inglesi, da_mostrare, len(indice.get("storie") or []))
    scrivi_se_cambia(os.path.join(site, "llms.txt"), llms_txt)
    scrivi_se_cambia(os.path.join(site, "llms-full.txt"), llms_full)

    # ---------- in prima pagina, per chi non esegue lo script: i titoli di oggi con il link alla loro pagina ----------
    idx = os.path.join(site, "index.html")
    try:
        page = open(idx, encoding="utf-8").read()
        m = re.search(r"<!--storie-->.*?<!--/storie-->", page, flags=re.S)
        if m:
            elenco = "".join(f'<li><a href="/s/{E(s["id"])}">{E(" ".join(str(s["title"]).split()))}</a></li>' for s in prime)
            nuovo = '<!--storie--><noscript><div class="wrap prose"><h2>Le notizie di oggi</h2><ul>' + elenco + "</ul></div></noscript><!--/storie-->"
            scrivi_se_cambia(idx, page[:m.start()] + nuovo + page[m.end():])
    except OSError:
        pass

    robots_path = os.path.join(site, "robots.txt")
    robots = open(robots_path, encoding="utf-8").read() if os.path.exists(robots_path) else "User-agent: *\nAllow: /\n"
    want = f"Sitemap: {base}/sitemap.xml"
    new = re.sub(r"(?m)^Sitemap:.*\n?", "", robots).rstrip("\n") + "\n\n" + want + "\n"
    if new != robots:
        with open(robots_path, "w", encoding="utf-8") as f:
            f.write(new)

    print(f"Pagine di condivisione: {len(buone)} storie, {written} pagine scritte o cambiate; sitemap con {n_urls} indirizzi.")
    if skipped:
        print("  saltate (id non valido o senza titolo): " + ", ".join(skipped))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
