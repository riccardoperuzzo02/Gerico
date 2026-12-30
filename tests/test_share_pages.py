"""Le pagine per i motori di ricerca (scripts/share_pages.py): titoli, descrizioni, lingua inglese, sitemap, llms.txt.

Uso: python3 -m pytest -q tests/test_share_pages.py -p no:cacheprovider
Ogni prova costruisce un sito finto in una cartella temporanea con un'edizione di tre storie e le loro traduzioni."""
import json
import os
import re
import sys
import types
from pathlib import Path
from html import unescape

import pytest

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "scripts"))

# le anteprime (Pillow, caratteri) non servono qui: senza, le pagine usano l'immagine di GERICO
sys.modules["anteprime"] = types.SimpleNamespace(anteprime=lambda site, storie, tenere: {})

import share_pages  # noqa: E402
from traduci import impronta  # noqa: E402

BASE = "https://gerico.test"

TITOLO_LUNGO = "Ucraina: il Cremlino non prevede altri negoziati con Kyiv prima di Capodanno"
TITOLO_CORTO = "Borse europee in calo dopo i dati sull'inflazione"
SOMMARIO_A = ("Il portavoce di Putin dice che non ci sono incontri concordati con Kyiv entro la fine dell'anno. "
              "A Londra Zelensky sostiene che la Russia si trova in difficoltà sul campo e chiede più aiuti agli alleati europei.")
ARTICOLO_A = "Il Cremlino non prevede un altro round di negoziati.\n\nLo ha detto il portavoce lunedì 7 dicembre."
PARERE_A = "È certo che Mosca non ha fissato date per nuovi incontri."
APERTE_A = ["Si terrà un nuovo round prima della fine dell'anno?"]

EN = {
    TITOLO_LUNGO: "Ukraine: Kremlin foresees no further talks with Kyiv before New Year",
    SOMMARIO_A: "Putin's spokesman says no meetings with Kyiv are planned before the end of the year.",
    ARTICOLO_A: "The Kremlin does not foresee another round of talks.\n\nThe spokesman said so on Monday 7 December.",
    PARERE_A: "It is certain that Moscow has set no dates for new meetings.",
    APERTE_A[0]: "Will a new round be held before the end of the year?",
    "La dichiarazione sui negoziati.": "The statement on the talks.",
    TITOLO_CORTO: "European stocks fall after inflation data",
    "Le Borse chiudono in calo.": "Stock markets close lower.",
    "Le Borse chiudono in calo.\n\nPesa l'inflazione.": "Stock markets close lower.\n\nInflation weighs.",
}


def storia(sid, titolo, sommario, articolo, **kw):
    s = {"id": sid, "title": titolo, "summary": sommario, "article": articolo, "section": "mondo", "rank": 1,
         "firstSeen": "2026-12-07T13:21:16+01:00", "updated": "2026-12-07T13:21:16+01:00", "sources": [], "facts": []}
    s.update(kw)
    return s


@pytest.fixture
def sito(tmp_path):
    site = tmp_path / "site"
    (site / "data" / "tr").mkdir(parents=True)
    (site / "s").mkdir()
    (site / "index.html").write_text(
        '<!doctype html><html lang="it"><head><meta property="og:url" content="' + BASE + '/">'
        '<link rel="stylesheet" href="assets/css/gerico.css?v=20261209-1"></head><body><!--storie--><!--/storie--></body></html>',
        encoding="utf-8")
    (site / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    a = storia("2026-12-07-ua-cremlino", TITOLO_LUNGO, SOMMARIO_A, ARTICOLO_A, view=PARERE_A, open=APERTE_A, themes=["ucraina"],
               tags=["Ucraina"], sources=[{"name": "ANSA", "url": "https://www.ansa.it/x", "angle": "La dichiarazione sui negoziati."}])
    b = storia("2026-12-07-borse-inflazione", TITOLO_CORTO, "Le Borse chiudono in calo.", "Le Borse chiudono in calo.\n\nPesa l'inflazione.",
               section="mercati", rank=2)
    # la terza storia non ha ancora la traduzione: niente pagina inglese
    c = storia("2026-12-07-it-senza-traduzione", "Una storia appena uscita e non ancora tradotta in inglese",
               "Il sommario non tradotto.", "L'articolo non tradotto.", section="italia", rank=3)
    ed = {"generatedAt": "2026-12-07T13:30:00+01:00", "themes": [{"id": "ucraina", "label": "Ucraina"}], "stories": [a, b, c], "archive": []}
    (site / "data" / "edition.json").write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    (site / "data" / "tr" / "en.json").write_text(json.dumps({impronta(k): v for k, v in EN.items()}, ensure_ascii=False), encoding="utf-8")
    return site


def leggi(path):
    return open(path, encoding="utf-8").read()


def jsonld(html, tipo):
    for blocco in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        j = json.loads(blocco)
        for x in j.get("@graph", [j]):
            if x.get("@type") == tipo:
                return x
    return None


def test_titolo_lungo_senza_marchio_e_corto_con_marchio(sito):
    share_pages.main(str(sito))
    lungo = leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    corto = leggi(sito / "s" / "2026-12-07-borse-inflazione.html")
    assert f"<title>{TITOLO_LUNGO}</title>" in lungo
    assert f"<title>{TITOLO_CORTO} · GERICO</title>".replace("'", "&#x27;") in corto


def test_descrizione_al_massimo_155_caratteri(sito):
    share_pages.main(str(sito))
    html = leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    desc = unescape(re.search(r'<meta name="description" content="([^"]*)"', html).group(1))
    assert len(desc) <= 155 and (desc.endswith("…") or desc.endswith(".")), desc  # dal 21 dicembre si ferma a fine frase quando può
    og = unescape(re.search(r'<meta property="og:description" content="([^"]*)"', html).group(1))
    assert len(og) > 155


def test_link_senza_rimandi(sito):
    share_pages.main(str(sito))
    html = leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    assert 'href="/come-funziona"' in html and 'href="/privacy"' in html
    assert 'href="/storia?id=2026-12-07-ua-cremlino"' in html
    assert not re.findall(r'href="[^"]*\.html', html)


def test_il_parere_di_gerico_nella_pagina(sito):
    share_pages.main(str(sito))
    html = leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    assert "Il parere di GERICO" in html and PARERE_A in html


def test_briciole_con_il_tema_o_con_il_mese(sito):
    share_pages.main(str(sito))
    a = jsonld(leggi(sito / "s" / "2026-12-07-ua-cremlino.html"), "BreadcrumbList")
    assert [x["name"] for x in a["itemListElement"]] == ["GERICO", "Ucraina", TITOLO_LUNGO]
    assert a["itemListElement"][1]["item"] == BASE + "/tema/ucraina"
    b = jsonld(leggi(sito / "s" / "2026-12-07-borse-inflazione.html"), "BreadcrumbList")
    assert [x["name"] for x in b["itemListElement"]][:2] == ["GERICO", "Dicembre 2026"]
    assert b["itemListElement"][1]["item"] == BASE + "/archivio-2026-12"


def test_pagina_inglese_con_hreflang(sito):
    share_pages.main(str(sito))
    en = leggi(sito / "en" / "s" / "2026-12-07-ua-cremlino.html")
    assert '<html lang="en"' in en
    assert EN[TITOLO_LUNGO] in en and EN[SOMMARIO_A] in en and "The spokesman said so on Monday 7 December." in en
    assert f'<link rel="canonical" href="{BASE}/en/s/2026-12-07-ua-cremlino">' in en
    for lingua, path in (("it", "/s/"), ("en", "/en/s/"), ("x-default", "/s/")):
        assert f'<link rel="alternate" hreflang="{lingua}" href="{BASE}{path}2026-12-07-ua-cremlino">' in en
    assert "What is not known yet" in en and EN[APERTE_A[0]] in en
    assert "GERICO's view" in en and EN[PARERE_A] in en
    assert "The statement on the talks." in en
    assert "Articles written with artificial intelligence, synthetic voice" in en
    assert "Edited by" in en and 'href="/storia?id=2026-12-07-ua-cremlino&amp;lang=en"' in en
    art = jsonld(en, "NewsArticle")
    assert art["inLanguage"] == "en" and art["headline"] == EN[TITOLO_LUNGO]
    assert art["translationOfWork"]["@id"] == BASE + "/s/2026-12-07-ua-cremlino"
    # niente italiano rimasto nella pagina inglese
    assert "Cosa non si sa ancora" not in en and "Nessun consiglio" not in en


def test_pagina_italiana_rimanda_all_inglese(sito):
    share_pages.main(str(sito))
    it = leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    assert f'<link rel="alternate" hreflang="en" href="{BASE}/en/s/2026-12-07-ua-cremlino">' in it
    assert f'<link rel="alternate" hreflang="it" href="{BASE}/s/2026-12-07-ua-cremlino">' in it
    assert jsonld(it, "NewsArticle")["workTranslation"]["@id"] == BASE + "/en/s/2026-12-07-ua-cremlino"


def test_chi_legge_passa_all_altra_lingua_con_un_link(sito):
    # una pagina di un giro passato, con la sua versione inglese, e una senza
    for d, sid in (("s", "2026-12-01-vecchia"), ("en/s", "2026-12-01-vecchia"), ("s", "2026-12-01-sola")):
        (sito / d).mkdir(parents=True, exist_ok=True)
        firma = "Edited by" if d == "en/s" else "A cura di"
        (sito / d / f"{sid}.html").write_text(f'<!doctype html><html><head><title>T</title></head><body><main>\n<article><p class="byline">{firma} <span class="by">R.P.</span></p></article>\n</main></body></html>', encoding="utf-8")
    al_inglese = '<a href="/en/s/{0}" hreflang="en" lang="en">Read in English</a></p>'
    al_italiano = '<a href="/s/{0}" hreflang="it" lang="it">Leggi in italiano</a></p>'
    for _giro in range(2):
        share_pages.main(str(sito))
        for sid in ("2026-12-07-ua-cremlino", "2026-12-01-vecchia"):
            assert leggi(sito / "s" / f"{sid}.html").count(al_inglese.format(sid)) == 1, sid
            assert leggi(sito / "en" / "s" / f"{sid}.html").count(al_italiano.format(sid)) == 1, sid
        for sid in ("2026-12-07-it-senza-traduzione", "2026-12-01-sola"):
            assert "Read in English" not in leggi(sito / "s" / f"{sid}.html"), sid


def test_i_due_archivi_si_collegano(sito):
    share_pages.main(str(sito))
    assert '<a href="/en/archivio" hreflang="en" lang="en">Read them in English</a>' in leggi(sito / "archivio.html")
    assert '<a href="/archivio" hreflang="it" lang="it">Leggile in italiano</a>' in leggi(sito / "en" / "archivio.html")


def test_senza_traduzione_niente_pagina_inglese(sito):
    share_pages.main(str(sito))
    assert not (sito / "en" / "s" / "2026-12-07-it-senza-traduzione.html").exists()
    it = leggi(sito / "s" / "2026-12-07-it-senza-traduzione.html")
    assert "hreflang" not in it


def test_pagina_inglese_resta_se_la_traduzione_nuova_manca(sito):
    share_pages.main(str(sito))
    path = sito / "en" / "s" / "2026-12-07-ua-cremlino.html"
    prima = leggi(path)
    # la storia cambia: il testo nuovo non è ancora tradotto
    ed = json.loads(leggi(sito / "data" / "edition.json"))
    ed["stories"][0]["article"] = "Un articolo nuovo, non ancora tradotto."
    (sito / "data" / "edition.json").write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    share_pages.main(str(sito))
    # il testo resta quello di prima; sotto l'articolo cambiano solo le liste (non sono più le notizie «di oggi»)
    assert leggi(path).split("</article>")[0] == prima.split("</article>")[0]
    assert "Other news from 7 December" in leggi(path)
    assert 'hreflang="en"' in leggi(sito / "s" / "2026-12-07-ua-cremlino.html")


def test_altre_notizie_in_inglese_solo_verso_pagine_inglesi(sito):
    share_pages.main(str(sito))
    en = leggi(sito / "en" / "s" / "2026-12-07-ua-cremlino.html")
    assert 'href="/en/s/2026-12-07-borse-inflazione"' in en and EN[TITOLO_CORTO] in en
    assert "2026-12-07-it-senza-traduzione" not in en


def test_sitemap_con_inglese_e_date(sito):
    share_pages.main(str(sito))
    sm = leggi(sito / "sitemap.xml")
    assert f"<loc>{BASE}/en/s/2026-12-07-ua-cremlino</loc>" in sm
    assert "2026-12-07-it-senza-traduzione" not in sm.split("/en/s/", 1)[-1].split("</loc>")[0]
    for p in ("/archivio", "/archivio-2026-12"):
        assert re.search(rf"<loc>{re.escape(BASE + p)}</loc><lastmod>2026-12-07T13:21:16\+01:00</lastmod>", sm), p


def test_sitemap_notizie_fresche_anche_in_inglese(sito):
    from datetime import datetime, timedelta, timezone
    ora = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
    ed = json.loads(leggi(sito / "data" / "edition.json"))
    for s in ed["stories"]:
        s["firstSeen"] = s["updated"] = ora
    (sito / "data" / "edition.json").write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    share_pages.main(str(sito))
    sm = leggi(sito / "sitemap.xml")
    riga = re.search(rf"<url><loc>{re.escape(BASE)}/en/s/2026-12-07-ua-cremlino</loc>.*?</url>", sm).group(0)
    assert "<news:language>en</news:language>" in riga and f"<news:title>{EN[TITOLO_LUNGO]}</news:title>" in riga


def test_llms_txt(sito):
    share_pages.main(str(sito))
    llms = leggi(sito / "llms.txt")
    assert llms.startswith("# GERICO\n\n> ")
    assert f"[{TITOLO_LUNGO}]({BASE}/s/2026-12-07-ua-cremlino)" in llms
    assert f"({BASE}/en/s/2026-12-07-ua-cremlino)" in llms
    assert f"({BASE}/come-funziona)" in llms and f"({BASE}/llms-full.txt)" in llms
    full = leggi(sito / "llms-full.txt")
    assert "Lo ha detto il portavoce lunedì 7 dicembre." in full and PARERE_A in full


def test_la_pagina_statica_non_promette_una_mappa(sito):
    # metà delle storie ha una foto o un numero in grande: nella pagina interattiva la mappa non c'è
    (sito / "en" / "s").mkdir(parents=True)
    vecchie = {sito / "s" / "2026-11-01-vecchia.html": ("it", "con la mappa, i temi da seguire e gli aggiornamenti"),
               sito / "en" / "s" / "2026-11-01-vecchia.html": ("en", "with the map, the topics to follow and the updates")}
    for f, (lingua, frase) in vecchie.items():
        f.write_text(f'<html lang="{lingua}"><head></head><body><p class="s-apri"><a href="/storia?id=2026-11-01-vecchia">Apri</a><span>{frase}</span></p></body></html>', encoding="utf-8")
    share_pages.main(str(sito))
    for f in [*vecchie, sito / "s" / "2026-12-07-ua-cremlino.html", sito / "en" / "s" / "2026-12-07-ua-cremlino.html"]:
        frase = re.search(r'<p class="s-apri">.*?<span>(.*?)</span>', leggi(f), re.S).group(1)
        assert frase in ("con i temi da seguire e gli aggiornamenti", "with the topics to follow and the updates"), f


def test_pagine_vecchie_prendono_i_link_nuovi(sito):
    vecchia = sito / "s" / "2026-11-01-vecchia.html"
    vecchia.write_text('<html><head><link rel="stylesheet" href="/assets/css/gerico.css?v=1"></head><body>'
                       '<p class="s-apri"><a class="conto-b primario" href="/storia.html?id=2026-11-01-vecchia">Apri</a></p>'
                       '<p class="foot-line"><a href="/come-funziona.html">Come funziona</a><a href="/privacy.html">Privacy</a></p>'
                       '<a class="brand" href="/" aria-label="GERICO, prima pagina">GERICO</a></body></html>',
                       encoding="utf-8")
    share_pages.main(str(sito))
    html = leggi(vecchia)
    assert '<a class="brand" translate="no" href="/"' in html
    assert 'href="/storia?id=2026-11-01-vecchia"' in html
    assert 'href="/come-funziona"' in html and 'href="/privacy"' in html


def test_i_motori_di_ricerca_non_seguono_le_copie_delle_storie(sito):
    """/storia?id= (noindex) e /?segui= (la prima pagina) sono due indirizzi in più per ogni storia: a Google fanno perdere
    tempo, e a dicembre 2026 lasciava 174 pagine in coda senza leggerle"""
    vecchia = sito / "s" / "2026-11-01-vecchia.html"
    vecchia.write_text('<html><head></head><body><p class="s-apri"><a class="conto-b primario" href="/storia.html?id=2026-11-01-vecchia">Apri</a></p>'
                       '<a class="segui-s" href="/?segui=ucraina">Segui</a></body></html>', encoding="utf-8")
    for _ in range(2):
        share_pages.main(str(sito))
    visti = 0
    for f in sito.rglob("*.html"):
        for a in re.findall(r'<a [^>]*href="/(?:storia\?id=|\?segui=)[^>]*>', leggi(f)):
            visti += 1
            assert a.count('rel="nofollow"') == 1, (f.name, a)
    assert visti >= 5


def test_pensiero_titolo_descrizione_e_link(tmp_path):
    import pensiero
    db, site = tmp_path / "db", tmp_path / "site"
    (db / "pensiero").mkdir(parents=True)
    (site / "data").mkdir(parents=True)
    (site / "index.html").write_text(f'<meta property="og:url" content="{BASE}/"><link href="assets/css/gerico.css?v=1">', encoding="utf-8")
    lungo = "Il milione di auto lo promette solo chi non le costruisce, e lo sa bene"
    (db / "pensiero" / "2026-12-08.json").write_text(json.dumps({
        "date": "2026-12-08", "asOf": "2026-12-08T08:42:35+01:00", "title": lungo, "tema": "Stellantis",
        "summary": "Il secondo turno di Mirafiori era fatto di interinali, quindi la promessa di un milione di auto pesa su chi non ha "
                   "deciso niente e su chi ogni mattina entra in fabbrica senza sapere fino a quando.",
        "text": "Un testo.\n\nUn altro paragrafo.", "sources": [{"name": "Uno", "url": "https://uno.example/indulto/amp/"}, {"name": "Due", "url": "https://due.example/caso_1.amp.html"}]},
        ensure_ascii=False), encoding="utf-8")
    pensiero.main(str(db), str(site))
    html = leggi(site / "pensiero" / "2026-12-08.html")
    assert f"<title>{lungo}</title>" in html
    desc = unescape(re.search(r'<meta name="description" content="([^"]*)"', html).group(1))
    assert len(desc) <= 155
    assert 'href="/come-funziona"' in html and 'href="/privacy"' in html and ".html" not in "".join(re.findall(r'href="/[^"]*"', html))
    assert "<title>Il pensiero del giorno · GERICO</title>" in leggi(site / "pensiero.html")
    # chi legge le opinioni può chiedere la mail della domenica da lì, e le fonti si aprono nella versione normale
    for t in (html, leggi(site / "pensiero.html")):
        assert t.count('action="/api/mail/iscrivi"') == 1 and 'name="da" value="pensiero"' in t and t.index("</article>") < t.index("/api/mail/iscrivi")
    assert 'href="https://uno.example/indulto/"' in html and 'href="https://due.example/caso_1.html"' in html


def test_cambio_di_indirizzo_rifa_tutte_le_pagine(tmp_path):
    import subprocess
    site = tmp_path / "site"
    (site / "s").mkdir(parents=True)
    (site / "en" / "s").mkdir(parents=True)
    (site / "index.html").write_text(f'<head><meta property="og:url" content="{BASE}/">\n<link rel="canonical" href="{BASE}/">\n'
                                     f'<meta property="og:image" content="{BASE}/assets/img/og-gerico.png">'
                                     f'<script type="application/ld+json">{{"url":"{BASE}/"}}</script></head>', encoding="utf-8")
    (site / "s" / "x.html").write_text(f'<link rel="canonical" href="{BASE}/s/x">', encoding="utf-8")
    (site / "en" / "s" / "x.html").write_text(f'<link rel="alternate" hreflang="it" href="{BASE}/s/x">', encoding="utf-8")
    (site / "sitemap.xml").write_text(f"<loc>{BASE}/s/x</loc>", encoding="utf-8")
    (site / "llms.txt").write_text(f"- [x]({BASE}/s/x)", encoding="utf-8")
    nuovo = "https://gerico.example"
    # la cartella del sito come secondo argomento: senza, lo script lavorerebbe sul sito vero
    subprocess.run([sys.executable, os.path.join(QUI, "..", "scripts", "set_site_url.py"), nuovo, str(site)], check=True, capture_output=True)
    for f in ("index.html", "s/x.html", "en/s/x.html", "sitemap.xml", "llms.txt"):
        testo = leggi(site / f)
        assert BASE not in testo and nuovo in testo, f


def test_pagine_vecchie_prendono_titolo_descrizione_e_percorso(sito):
    sid = "2026-11-20-ua-kiev-ponti-attacco"
    titolo = "Ucraina: attacco russo ai ponti di Kiev nella notte, la città resta senza metropolitana per ore"
    desc = ("Nella notte i droni russi hanno colpito due ponti sul Dnipro e la rete elettrica della capitale. Le autorità dicono che "
            "la metropolitana resterà chiusa fino a sera e che non ci sono vittime tra i civili, ma i danni…")
    ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": titolo, "inLanguage": "it",
          "mainEntityOfPage": {"@type": "WebPage", "@id": f"{BASE}/s/{sid}"}, "author": {"@type": "Organization", "name": "GERICO", "url": BASE + "/"}}
    (sito / "s" / f"{sid}.html").write_text(
        f'<html><head><title>{titolo} · GERICO</title>\n<meta name="description" content="{desc}">\n'
        f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script></head><body></body></html>', encoding="utf-8")
    (sito / "data" / "archivio.json").write_text(json.dumps({"temi": {"ucraina": "Ucraina"}, "storie": [
        {"id": sid, "t": titolo, "s": desc, "sec": "mondo", "d": "2026-11-20T08:00:00+01:00", "u": "2026-11-20T08:00:00+01:00", "th": ["ucraina"]}]},
        ensure_ascii=False), encoding="utf-8")
    share_pages.main(str(sito))
    html = leggi(sito / "s" / f"{sid}.html")
    assert f"<title>{titolo}</title>" in html
    assert len(unescape(re.search(r'<meta name="description" content="([^"]*)"', html).group(1))) <= 155
    bc = jsonld(html, "BreadcrumbList")
    assert [x["name"] for x in bc["itemListElement"]] == ["GERICO", "Ucraina", titolo]
    assert jsonld(html, "NewsArticle")["author"]["url"] == BASE + "/come-funziona"
    # rifare il giro non cambia più niente
    share_pages.main(str(sito))
    assert leggi(sito / "s" / f"{sid}.html") == html


def test_la_storia_dentro_gerico_non_si_indicizza():
    # /storia?id= si riempie con lo script: per i motori di ricerca la pagina della storia è /s/<id>,
    # altrimenti ogni storia avrebbe una copia (o una pagina vuota «Una storia») tra i risultati
    head = (Path(__file__).resolve().parent.parent / "site" / "storia.html").read_text(encoding="utf-8").split("</head>")[0]
    assert '<meta name="robots" content="noindex, follow">' in head


def test_pagina_del_tema_dice_le_ultime_notizie(sito):
    # chi cerca un tema scrive «ucraina ultime notizie»: il titolo lo dice, la descrizione parte dall'ultima storia,
    # in testa c'è l'ultima storia con la data e i dati strutturati hanno la data di modifica
    share_pages.main(str(sito))
    html = leggi(sito / "tema" / "ucraina.html")
    assert "<title>Ucraina: ultime notizie · GERICO</title>" in html
    desc = unescape(re.search(r'<meta name="description" content="([^"]*)"', html).group(1))
    assert desc.startswith("Le ultime notizie su Ucraina") and TITOLO_LUNGO[:40] in desc and len(desc) <= 160
    ultima = html.split('class="tema-ultima"')[1].split("</section>")[0]
    assert "L'ultima storia, aggiornata " in ultima and '<time datetime="2026-12-07T13:21:16+01:00">lunedì 7 dicembre 2026 alle 13:21</time>' in ultima
    assert ultima.count("dicembre 2026") == 1, "la data si legge una volta sola"
    ld = jsonld(html, "CollectionPage")
    assert ld["dateModified"] == "2026-12-07T13:21:16+01:00" and ld["about"]["name"] == "Ucraina"


def test_archivio_mostra_i_temi_principali_e_gli_altri_con_un_tocco(sito):
    # con un centinaio di temi l'archivio sul telefono era una decina di schermate di etichette prima delle storie:
    # in vista i 20 temi con più storie, gli altri dentro «Tutti i temi», che si apre senza script (e i link restano)
    f = sito / "data" / "edition.json"
    ed = json.loads(f.read_text(encoding="utf-8"))
    for k in range(25):
        for j in range(3):
            ed["stories"].append(storia(f"2026-12-0{j + 1}-tema-{k:02d}-{j}", f"Storia {j} del tema finto numero {k:02d}, abbastanza lunga",
                                        "Un sommario.", "Un articolo.", tags=[f"Tema finto {k:02d}"], rank=4 + k * 3 + j))
    f.write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    share_pages.main(str(sito))
    html = leggi(sito / "archivio.html")
    parti = html.split('<details class="arch-altri">')
    assert len(parti) == 2, "manca il riquadro «Tutti i temi»"
    in_vista, altri = parti[0].split('<ul class="arch-temi">')[1], parti[1].split("</details>")[0]
    assert in_vista.count('href="/tema/') == 20
    n_altri = altri.count('href="/tema/')
    assert n_altri > 0 and f"Tutti i temi ({20 + n_altri})" in altri


def test_storie_e_temi_hanno_segui_che_porta_alla_prima_pagina(sito):
    # chi arriva da Google atterra su una pagina senza script: «Segui» porta alla prima pagina con il tema già seguito,
    # e lì (una volta sola) la proposta di creare l'account. Un tema caldo si segue con il suo id, un tema delle storie
    # con il suo nome, come fa la prima pagina
    share_pages.main(str(sito))
    storia_ = leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    assert '<a class="segui-s" rel="nofollow" href="/?segui=ucraina">Segui «Ucraina»</a>' in storia_
    tema = leggi(sito / "tema" / "ucraina.html")
    assert '<a class="segui-s" rel="nofollow" href="/?segui=ucraina">Segui «Ucraina»</a>' in tema


def test_le_pagine_vecchie_delle_storie_ricevono_segui():
    vecchia = ('<html><head><script type="application/ld+json">{"@context":"https://schema.org","@graph":[]}</script></head><body>'
               '<nav class="s-temi" aria-label="Temi della storia"><span>Tutte le storie su</span><a href="/tema/iran">Iran</a></nav></body></html>')
    x = {"id": "2026-11-02-iran-x", "t": "Una storia", "th": [], "tags": ["Iran"], "d": "2026-11-02T07:00:00+01:00"}
    nuova = share_pages.aggiorna_vecchia(vecchia, x, {"iran": ("Iran", [x])}, BASE)
    assert '<a class="segui-s" rel="nofollow" href="/?segui=Iran">Segui «Iran»</a></nav>' in nuova
    # una seconda volta non ne aggiunge un altro
    assert share_pages.aggiorna_vecchia(nuova, x, {"iran": ("Iran", [x])}, BASE).count('class="segui-s"') == 1


def test_la_descrizione_per_google_finisce_con_una_frase_intera():
    # nei risultati di Google una descrizione tagliata a metà frase («…ha detto che…») si legge male:
    # se la prima frase (o le prime) ci stanno e non sono troppo corte, ci si ferma lì
    s = ("Franco Freda, essayist and publisher of the neo-fascist far right, has died at 85. "
         "A 2005 Court of Cassation ruling considers him among the organisers of the bombing, but he can no longer be tried.")
    assert share_pages.descrizione(s) == "Franco Freda, essayist and publisher of the neo-fascist far right, has died at 85."
    # una prima frase troppo lunga: si taglia come prima, con i puntini
    lunga = "La procura di Roma indaga Adriano Galliani, candidato alla presidenza della Figc, per fatture su operazioni inesistenti legate al passaggio di Caprari al Monza nel 2021."
    assert share_pages.descrizione(lunga) == share_pages.short(lunga, share_pages.DESC_MAX)
    # una frase troppo corta da sola non basta: meglio tagliare la seconda
    corta = "Il Senato approva. " + "Il testo passa con 98 voti a favore e 54 contrari dopo una seduta lunga e piena di interruzioni da parte delle opposizioni in aula, che hanno chiesto più volte la parola."
    assert share_pages.descrizione(corta).endswith("…")
    assert share_pages.descrizione("Breve e completa.") == "Breve e completa."


def test_i_sommari_nelle_liste_e_nella_mail_finiscono_con_una_frase_intera(sito):
    prima = "La Camera dei rappresentanti ha approvato con una larga maggioranza il pacchetto di leggi sull'export dei chip per l'intelligenza artificiale."
    ed = json.loads(leggi(sito / "data" / "edition.json"))
    ed["stories"][2]["summary"] = prima + " Le norme arrivano dopo mesi di discussione e dopo uno scandalo che ha coinvolto diverse aziende, e il testo passa ora al presidente."
    (sito / "data" / "edition.json").write_text(json.dumps(ed), encoding="utf-8")
    # due storie già in archivio, con il sommario tagliato a metà frase da un giro passato
    corto = "Una frase sola, troppo lunga per starci tutta…"
    vecchie = [{"id": "2026-12-05-uno", "t": "Uno", "s": prima + " Le norme arrivano dopo mesi di…", "sec": "mondo", "d": "2026-12-05T07:00:00+01:00"},
               {"id": "2026-12-05-due", "t": "Due", "s": corto, "sec": "mondo", "d": "2026-12-05T07:00:00+01:00"}]
    (sito / "data" / "archivio.json").write_text(json.dumps({"temi": {}, "storie": vecchie}), encoding="utf-8")
    for x in vecchie:
        (sito / "s" / (x["id"] + ".html")).write_text("<!doctype html><html><head><title>T</title></head><body><main>\n<article>Testo</article>\n</main></body></html>", encoding="utf-8")
    share_pages.main(str(sito))
    for f in ("archivio.json", "settimana.json"):
        s = {x["id"]: x["s"] for x in json.loads(leggi(sito / "data" / f))["storie"]}
        assert s["2026-12-07-it-senza-traduzione"] == prima and s["2026-12-05-uno"] == prima and s["2026-12-05-due"] == corto, f


def test_le_pagine_vecchie_prendono_la_descrizione_a_frase_intera():
    vecchia = ('<title>Franco Freda has died</title>\n<meta name="description" content="Franco Freda, essayist and publisher of the neo-fascist '
               'far right, has died at 85. A 2005 Court of Cassation ruling considers him among the organisers of…">\n'
               '<meta property="og:description" content="Franco Freda, essayist and publisher of the neo-fascist far right, has died at 85. '
               'A 2005 Court of Cassation ruling considers him among the organisers of the bombing.">')
    nuova = share_pages.aggiorna_vecchia(vecchia, None, {}, "https://gericonews.com")
    assert '<meta name="description" content="Franco Freda, essayist and publisher of the neo-fascist far right, has died at 85.">' in nuova


def test_c_e_un_archivio_in_inglese_e_le_storie_inglesi_lo_collegano(sito):
    # metà di quello che Google mostra di GERICO sono storie in inglese: chi arriva da lì non aveva un posto in inglese
    # dove trovare le altre. /en/archivio le elenca tutte, dalla più recente
    share_pages.main(str(sito))
    a = leggi(sito / "en" / "archivio.html")
    assert '<html lang="en"' in a and 'content="en_GB"' in a
    assert f'<link rel="canonical" href="{BASE}/en/archivio">' in a
    assert 'href="/en/s/2026-12-07-ua-cremlino"' in a and 'href="/en/s/2026-12-07-borse-inflazione"' in a
    assert "Cerca" not in a and "Prima pagina" not in a
    assert jsonld(a, "CollectionPage")["inLanguage"] == "en"
    lista = jsonld(a, "CollectionPage")["mainEntity"]
    assert lista["numberOfItems"] >= 2 and all(x["url"].startswith(BASE + "/en/s/") for x in lista["itemListElement"])
    en = leggi(sito / "en" / "s" / "2026-12-07-ua-cremlino.html")
    assert 'href="/en/archivio"' in en
    assert f"<loc>{BASE}/en/archivio</loc>" in leggi(sito / "sitemap.xml")
    # una pagina inglese scritta prima prende il link nel piede
    vecchia = sito / "en" / "s" / "2026-11-01-vecchia.html"
    vecchia.write_text(en.replace('href="/en/archivio">Archive</a>', ""), encoding="utf-8")
    share_pages.main(str(sito))
    assert 'href="/en/archivio"' in leggi(vecchia)


# ---------- storie collegate per tema (22 dicembre) ----------

def _archivio_finto():
    """due vicende vere e ottanta storie che non c'entrano, un terzo con la stessa etichetta larga"""
    altre = [{"id": f"2026-12-{i % 20 + 1:02d}-riempitivo-{i}", "t": f"Notizia numero {i} senza legami", "sec": "mondo",
              "d": f"2026-12-{i % 20 + 1:02d}T08:00:00+01:00", "tags": [f"Argomento {i}", "Giustizia" if i % 3 == 0 else "Governo"]} for i in range(80)]
    garlasco = [{"id": f"2026-12-{g}-it-garlasco-{n}", "t": t, "sec": "italia", "d": f"2026-12-{g}T09:00:00+01:00", "tags": ["Garlasco", "Giustizia"]}
                for g, n, t in (("05", "uno", "Garlasco: indagato un ufficiale del Ris di Parma"), ("09", "due", "Garlasco: l'Arma rimuove l'ufficiale del Ris"),
                                ("16", "tre", "Garlasco: indagato il perito del Dna"), ("18", "quattro", "Garlasco: la procura sente il perito"))]
    return altre + garlasco


def test_le_storie_vicine_sono_quelle_della_stessa_vicenda():
    trova = share_pages.vicine(_archivio_finto())
    ids = [x["id"] for x in trova("2026-12-16-it-garlasco-tre")]
    # prima quella uscita negli stessi giorni; chi ha in comune solo l'etichetta larga «Giustizia» resta fuori
    assert ids == ["2026-12-18-it-garlasco-quattro", "2026-12-09-it-garlasco-due", "2026-12-05-it-garlasco-uno"]
    # le puntate già elencate nella pagina non si ripetono, e in inglese contano solo le storie tradotte
    assert [x["id"] for x in trova("2026-12-16-it-garlasco-tre", {"2026-12-18-it-garlasco-quattro"})][0] == "2026-12-09-it-garlasco-due"
    assert [x["id"] for x in trova("2026-12-16-it-garlasco-tre", (), {"2026-12-05-it-garlasco-uno"})] == ["2026-12-05-it-garlasco-uno"]
    assert trova("2026-12-01-riempitivo-0") == [] and trova("non-esiste") == []


def _con_archivio(sito, vecchie=()):
    """mette nell'edizione le storie finte (una pagina per ciascuna); «vecchie» restano solo nell'archivio"""
    f = sito / "data" / "edition.json"
    ed = json.loads(f.read_text(encoding="utf-8"))
    voci = _archivio_finto()
    for i, x in enumerate(voci):
        if x["id"] not in vecchie:
            ed["stories"].append(storia(x["id"], x["t"], "Un sommario.", "Un articolo.", tags=x["tags"], section=x["sec"], rank=10 + i,
                                        firstSeen=x["d"], updated=x["d"]))
    f.write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    (sito / "data" / "archivio.json").write_text(json.dumps({"temi": {}, "storie": [x for x in voci if x["id"] in vecchie]}, ensure_ascii=False), encoding="utf-8")


def test_in_fondo_a_una_storia_ci_sono_quelle_vicine(sito):
    _con_archivio(sito)
    share_pages.main(str(sito))
    html = leggi(sito / "s" / "2026-12-16-it-garlasco-tre.html")
    blocco = html.split('<section class="blk vicine">')[1].split("</section>")[0]
    assert "Leggi anche" in blocco and blocco.count("<li>") == 3
    assert blocco.index("garlasco-quattro") < blocco.index("garlasco-due") < blocco.index("garlasco-uno")
    # le altre notizie di oggi restano, ma tre e non sei, e non ripetono quelle di sopra
    altre = html.split('<section class="blk altre">')[1].split("</section>")[0]
    assert altre.count("<li>") == 3 and "garlasco" not in altre
    # una storia senza legami tiene le sei notizie del giorno
    sola = leggi(sito / "s" / "2026-12-07-borse-inflazione.html")
    assert "blk vicine" not in sola and sola.split('<section class="blk altre">')[1].split("</section>")[0].count("<li>") == 6


def test_le_pagine_vecchie_prendono_le_storie_vicine_e_non_dicono_oggi(sito):
    vecchia = "2026-12-05-it-garlasco-uno"
    _con_archivio(sito, vecchie={vecchia, "2026-12-01-riempitivo-0"})
    altre = ('<section class="blk altre"><h2 class="blk-h">Le altre notizie di oggi</h2><ol class="altre-l"><li><a href="/s/2026-12-11-uno">Uno</a></li>'
             '<li><a href="/s/2026-12-10-due">Due</a></li></ol></section>')
    for sid in (vecchia, "2026-12-01-riempitivo-0"):
        (sito / "s" / f"{sid}.html").write_text(f"<!doctype html><html><head><title>T</title></head><body><main>\n<article>Testo</article>\n{altre}\n</main></body></html>", encoding="utf-8")
    share_pages.main(str(sito))
    html = leggi(sito / "s" / f"{vecchia}.html")
    assert html.count('<section class="blk vicine">') == 1 and "it-garlasco-due" in html
    assert "notizie di oggi" not in html and "2026-12-11-uno" not in html
    # senza storie vicine restano le notizie di allora, con la loro data
    assert "Le altre notizie dell'11 dicembre" in leggi(sito / "s" / "2026-12-01-riempitivo-0.html")
    # rifarlo non aggiunge niente
    share_pages.main(str(sito))
    assert leggi(sito / "s" / f"{vecchia}.html") == html


def test_le_storie_vicine_ci_sono_anche_in_inglese(sito):
    _con_archivio(sito)
    f = sito / "data" / "tr" / "en.json"
    tr = json.loads(f.read_text(encoding="utf-8"))
    tr.update({impronta("Un sommario."): "A summary.", impronta("Un articolo."): "An article.",
               impronta("Garlasco: indagato il perito del Dna"): "Garlasco: DNA expert under investigation",
               impronta("Garlasco: la procura sente il perito"): "Garlasco: prosecutors question the expert"})
    f.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
    share_pages.main(str(sito))
    html = leggi(sito / "en" / "s" / "2026-12-16-it-garlasco-tre.html")
    blocco = html.split('<section class="blk vicine">')[1].split("</section>")[0]
    assert "Related stories" in blocco and 'href="/en/s/2026-12-18-it-garlasco-quattro"' in blocco
    assert "Garlasco: prosecutors question the expert" in blocco and "garlasco-due" not in blocco
    # il menu delle pagine inglesi porta all'archivio in inglese
    assert '<a href="/en/archivio">Archive</a>' in html and "in Italian" not in html


# ---------- la mail della domenica sulle pagine senza script ----------
def _modulo(html_):
    """il riquadro della mail, che c'è una volta sola"""
    trovati = re.findall(r'<section class="mail-dom[^"]*".*?</section>', html_, re.S)
    assert len(trovati) == 1, len(trovati)
    return trovati[0]


def test_sotto_ogni_storia_ci_si_iscrive_alla_mail_della_domenica(sito):
    vecchia = sito / "s" / "2026-12-05-it-garlasco-uno.html"
    _con_archivio(sito, vecchie=[vecchia.stem])
    vecchia.write_text("<!doctype html><html><head><title>T</title></head><body><main>\n<article>Testo</article>\n</main></body></html>", encoding="utf-8")
    share_pages.main(str(sito))
    for path, lingua in ((sito / "s" / "2026-12-07-ua-cremlino.html", "it"), (vecchia, "it"),
                         (sito / "en" / "s" / "2026-12-07-ua-cremlino.html", "en")):
        pag = leggi(path)
        m = _modulo(pag)
        assert '<form method="post" action="/api/mail/iscrivi">' in m and 'name="email" type="email" required' in m
        assert f'name="l" value="{lingua}"' in m and 'name="da" value="storia"' in m
        assert re.search(r'<input[^>]*name="sito"[^>]*tabindex="-1"', m), "il campo per i robot"
        assert re.search(r'<label[^>]*for="mail-e"', m)
        assert ("La mail della domenica" if lingua == "it" else "The Sunday email") in m
        # subito dopo l'articolo, prima delle altre storie
        assert pag.index("</article>") < pag.index(m) < pag.index('<section class="blk altre">' if "blk altre" in pag else "</main>")
    prima = leggi(vecchia)
    share_pages.main(str(sito))
    assert leggi(vecchia) == prima


def test_ogni_storia_si_gira_con_un_tocco(sito):
    from urllib.parse import quote
    vecchia = sito / "s" / "2026-12-05-it-garlasco-uno.html"
    _con_archivio(sito, vecchie=[vecchia.stem])
    vecchia.write_text(f'<!doctype html><html><head><title>T</title><link rel="canonical" href="{BASE}/s/{vecchia.stem}">'
                       '<meta property="og:title" content="Garlasco: l&#x27;atto &amp; il resto"></head><body><main>\n<article><div class="s-testo">\n<p>Testo</p>\n</div>\n'
                       '<section class="blk s-piede-fonti"></section></article>\n</main></body></html>', encoding="utf-8")
    for _giro in range(2):  # al secondo giro la riga non si ripete
        share_pages.main(str(sito))
        for path, titolo, nome in ((sito / "s" / "2026-12-07-ua-cremlino.html", TITOLO_LUNGO, "Condividi"), (vecchia, "Garlasco: l'atto & il resto", "Condividi"),
                                   (sito / "en" / "s" / "2026-12-07-ua-cremlino.html", EN[TITOLO_LUNGO], "Share")):
            pag, url = leggi(path), BASE + ("/en" if nome == "Share" else "") + "/s/" + path.stem
            righe = re.findall(r'<p class="s-temi s-cond">.*?</p>', pag, re.S)
            assert len(righe) == 1 and f"<span>{nome}</span>" in righe[0]
            link = [unescape(x) for x in re.findall(r'href="([^"]+)"', righe[0])]
            # chi apre un link girato si conta: ?da=c
            assert link == [f"https://wa.me/?text={quote(share_pages.grafie(titolo) if nome == 'Condividi' else titolo, safe='')}%20{quote(url + '?da=c', safe='')}",
                            f"https://www.facebook.com/sharer/sharer.php?u={quote(url + '?da=c', safe='')}",
                            f"https://t.me/share/url?url={quote(url + '?da=c', safe='')}&text={quote(share_pages.grafie(titolo) if nome == 'Condividi' else titolo, safe='')}"]
            assert pag.index('<div class="s-testo">') < pag.index(righe[0]) < pag.index("s-piede-fonti")


def test_anche_i_temi_e_l_archivio_hanno_il_modulo(sito):
    share_pages.main(str(sito))
    assert 'name="da" value="tema"' in _modulo(leggi(sito / "tema" / "ucraina.html"))
    for f in ("archivio.html", "archivio-2026-12.html", "en/archivio.html"):
        m = _modulo(leggi(sito / f))
        assert 'name="da" value="archivio"' in m and f'name="l" value="{"en" if f.startswith("en") else "it"}"' in m


def test_l_indice_inglese_per_la_ricerca(sito):
    """i titoli e i sommari delle pagine inglesi: servono alla ricerca di chi legge in inglese"""
    share_pages.main(str(sito))
    x = json.loads(leggi(sito / "data" / "archivio-en.json"))
    assert set(x) == {f.stem for f in (sito / "en" / "s").glob("*.html")}
    assert x["2026-12-07-ua-cremlino"]["t"] in unescape(re.sub(r"<[^>]+>", "", leggi(sito / "en" / "s" / "2026-12-07-ua-cremlino.html"))) and x["2026-12-07-ua-cremlino"]["s"]


def test_il_testo_dell_avviso_del_mattino(sito):
    """le storie dell'ultimo giorno, nell'ordine della prima pagina; un titolo non ancora tradotto resta in italiano"""
    ed = json.loads(leggi(sito / "data" / "edition.json"))
    ed["stories"].append(storia("2026-12-06-prima", "La storia di ieri, ancora prima in classifica", "Sommario.", "Testo.", rank=0, updated="2026-12-06T13:21:16+01:00"))
    ed["stories"].append(storia("2026-12-07-fr-paese", "Una storia di un paese", "Sommario.", "Testo.", rank=0, scope="paese"))
    (sito / "data" / "edition.json").write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    share_pages.main(str(sito))
    d = json.loads(leggi(sito / "data" / "avviso.json"))
    terza = "Una storia appena uscita e non ancora tradotta in inglese"
    assert d == {"giorno": "2026-12-07", "it": {"t": TITOLO_LUNGO, "b": TITOLO_CORTO + " · " + terza},
                 "en": {"t": EN[TITOLO_LUNGO], "b": EN[TITOLO_CORTO] + " · " + terza}}


def test_le_storie_della_settimana_per_la_mail(sito):
    share_pages.main(str(sito))
    d = json.loads(leggi(sito / "data" / "settimana.json"))["storie"]
    x = {s["id"]: s for s in d}
    assert x["2026-12-07-ua-cremlino"]["en"]["t"] == EN[TITOLO_CORTO] or x["2026-12-07-ua-cremlino"]["en"]["t"]
    assert x["2026-12-07-ua-cremlino"]["s"] and x["2026-12-07-ua-cremlino"]["en"]["s"]
    assert "en" not in x["2026-12-07-it-senza-traduzione"]
    # le storie di un paese solo si riconoscono: a parità di letture nella mail vengono dopo le principali
    ed = json.loads(leggi(sito / "data" / "edition.json"))
    [s for s in ed["stories"] if s["id"] == "2026-12-07-ua-cremlino"][0].update(scope="paese", country="GB")
    (sito / "data" / "edition.json").write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    share_pages.main(str(sito))
    y = {s["id"]: s for s in json.loads(leggi(sito / "data" / "settimana.json"))["storie"]}
    assert y["2026-12-07-ua-cremlino"]["p"] == "GB" and "p" not in y["2026-12-07-it-senza-traduzione"]
    # solo gli ultimi giorni: il file resta piccolo anche quando l'archivio cresce
    arch = json.loads(leggi(sito / "data" / "archivio.json"))
    arch["storie"].append({"id": "2026-10-01-vecchia", "t": "Una storia di ottobre", "s": "Vecchia.", "sec": "mondo", "d": "2026-10-01T08:00:00+02:00", "u": "2026-10-01T08:00:00+02:00"})
    (sito / "data" / "archivio.json").write_text(json.dumps(arch, ensure_ascii=False), encoding="utf-8")
    (sito / "s" / "2026-10-01-vecchia.html").write_text(leggi(sito / "s" / "2026-12-07-ua-cremlino.html"), encoding="utf-8")
    share_pages.main(str(sito))
    assert "2026-10-01-vecchia" not in {s["id"] for s in json.loads(leggi(sito / "data" / "settimana.json"))["storie"]}


# ---------- i temi: doppioni uniti, pagine povere fuori da Google, introduzioni ----------
def _temi(sito, storie):
    """mette nell'edizione storie con le etichette date: [(id, [etichette])]"""
    f = sito / "data" / "edition.json"
    ed = json.loads(f.read_text(encoding="utf-8"))
    for i, (sid, tags) in enumerate(storie):
        g = f"2026-12-{i % 20 + 1:02d}T08:00:00+01:00"
        ed["stories"].append(storia(sid, f"Titolo di {sid}", "Un sommario.", "Un articolo.", tags=tags, section="mondo", rank=20 + i, firstSeen=g, updated=g))
    f.write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")


def test_due_nomi_dello_stesso_tema_sono_una_pagina_sola(sito):
    _temi(sito, [(f"2026-12-01-a{i}", ["Migranti"]) for i in range(3)] + [(f"2026-12-02-b{i}", ["Immigrazione"]) for i in range(3)])
    share_pages.main(str(sito))
    una = leggi(sito / "tema" / "immigrazione.html")
    assert all(f"2026-12-01-a{i}" in una and f"2026-12-02-b{i}" in una for i in range(3))
    # il vecchio indirizzo porta alla pagina giusta, anche senza script
    vecchia = leggi(sito / "tema" / "migranti.html")
    assert '<meta http-equiv="refresh" content="0; url=/tema/immigrazione">' in vecchia and 'rel="canonical" href="' + BASE + '/tema/immigrazione"' in vecchia
    assert 'href="/tema/immigrazione"' in leggi(sito / "s" / "2026-12-01-a0.html")
    sm = leggi(sito / "sitemap.xml")
    assert "/tema/immigrazione<" in sm and "/tema/migranti<" not in sm


def test_i_temi_con_poche_storie_o_troppo_larghi_non_vanno_su_google(sito):
    _temi(sito, [(f"2026-12-01-a{i}", ["Giustizia", "Colombia"] if i < 4 else ["Giustizia", "Nvidia"]) for i in range(10)])
    share_pages.main(str(sito))
    sm = leggi(sito / "sitemap.xml")
    for k, indicizzata in (("colombia", False), ("giustizia", False), ("nvidia", True)):
        pag = leggi(sito / "tema" / f"{k}.html")
        assert ('<meta name="robots" content="noindex, follow">' in pag) != indicizzata, k
        assert bool(re.search(rf"/tema/{k}</loc><lastmod>2026-12-", sm)) == indicizzata, k
        assert (f"/tema/{k})" in leggi(sito / "llms.txt")) == indicizzata, k


def test_un_tema_con_l_introduzione_dice_a_che_punto_e_la_vicenda(sito, tmp_path, monkeypatch):
    cartella = tmp_path / "temi"
    cartella.mkdir()
    (cartella / "ucraina.md").write_text("aggiornato: 2026-12-20\n\nIl primo paragrafo, con [una storia](2026-12-07-ua-cremlino) e [una che non c'è](2026-01-01-niente).\n\nIl secondo & ultimo.\n", encoding="utf-8")
    monkeypatch.setattr(share_pages, "INTRODUZIONI", str(cartella))
    share_pages.main(str(sito))
    pag = leggi(sito / "tema" / "ucraina.html")
    intro = pag.split('<div class="tema-intro">')[1].split("</div>")[0]
    assert '<a href="/s/2026-12-07-ua-cremlino">una storia</a>' in intro and "una che non c'è" in unescape(intro) and "2026-01-01-niente" not in intro
    assert intro.count("<p>") == 2 and "Il secondo &amp; ultimo." in intro
    assert '<time datetime="2026-12-20">20 dicembre 2026</time>' in intro
    assert "su questo tema, dalla più recente. Ognuna è scritta" not in pag



# ---------- le correzioni ----------

def test_una_correzione_si_legge_nella_pagina_della_storia(sito):
    """il sito promette che una correzione resta scritta: deve vedersi anche nella pagina che si apre da Google"""
    ed = json.loads((sito / "data" / "edition.json").read_text(encoding="utf-8"))
    ed["stories"][0]["history"] = [{"at": "2026-12-08T11:30:00+01:00", "text": "Correzione: il portavoce si chiama Dmitrij Peskov."},
                                   {"at": "2026-12-07T13:21:16+01:00", "text": "Prima notizia."}]
    (sito / "data" / "edition.json").write_text(json.dumps(ed), encoding="utf-8")
    tr = json.loads((sito / "data" / "tr" / "en.json").read_text(encoding="utf-8"))
    dove = tr["testi"] if "testi" in tr else tr
    dove[impronta("Correzione: il portavoce si chiama Dmitrij Peskov.")] = "Correction: the spokesman is Dmitrij Peskov."
    (sito / "data" / "tr" / "en.json").write_text(json.dumps(tr), encoding="utf-8")
    share_pages.main(str(sito))
    t = leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    nota = re.search(r'<p class="s-corr">(.*?)</p>', t, re.S).group(1)
    assert "Correzione dell'8 dicembre 2026." in unescape(re.sub(r"<[^>]+>", "", nota))
    assert "Il portavoce si chiama Dmitrij Peskov." in nota
    assert "Prima notizia" not in t
    assert t.index('class="s-corr"') > t.index('class="s-testo"')
    en = leggi(sito / "en" / "s" / "2026-12-07-ua-cremlino.html")
    nota = unescape(re.sub(r"<[^>]+>", "", re.search(r'<p class="s-corr">(.*?)</p>', en, re.S).group(1)))
    assert nota == "Correction, 8 December 2026. The spokesman is Dmitrij Peskov."
    assert 's-corr' not in leggi(sito / "s" / "2026-12-07-borse-inflazione.html")


def test_le_storie_uscite_dall_edizione_si_correggono_dal_file_delle_correzioni(sito, tmp_path, monkeypatch):
    quando = {"firstSeen": "2026-10-01T10:00:00+02:00", "updated": "2026-10-01T10:00:00+02:00"}
    vecchia = storia("2026-10-01-us-trump-fondi", "Trump Trump firma i fondi", "Il governatore Rossi approva.", "Il governatore Rossi approva i fondi.", **quando)
    altra = storia("2026-10-02-us-senato", "Il Senato discute dei fondi", "Il voto è giovedì.", "Il Senato discute.", prev="2026-10-01-us-trump-fondi", **quando)
    f = sito / "data" / "edition.json"
    ed = json.loads(f.read_text(encoding="utf-8"))
    f.write_text(json.dumps(dict(ed, stories=ed["stories"] + [vecchia, altra])), encoding="utf-8")
    share_pages.main(str(sito))
    f.write_text(json.dumps(ed), encoding="utf-8")  # le due storie escono dall'edizione: restano le pagine e l'indice
    assert "Trump Trump firma" in leggi(sito / "s" / "2026-10-02-us-senato.html")
    f = tmp_path / "correzioni.json"
    f.write_text(json.dumps([
        {"id": "2026-10-01-us-trump-fondi", "giorno": "2026-12-22", "titolo": ["Trump Trump firma i fondi", "Trump firma i fondi"],
         "testo": [["Il governatore Rossi", "Il governatore Bianchi"]], "nota": "Il governatore è Bianchi. Prima l'articolo indicava un altro nome."},
        {"id": "2026-10-09-non-c-e", "giorno": "2026-12-22", "titolo": ["Una storia che non c'è più", "Una storia"]}]), encoding="utf-8")
    monkeypatch.setattr(share_pages, "CORREZIONI", str(f))
    for _giro in range(2):  # due giri: la seconda volta non cambia più niente
        share_pages.main(str(sito))
        t = leggi(sito / "s" / "2026-10-01-us-trump-fondi.html")
        assert "Trump Trump" not in t and "<h1>Trump firma i fondi</h1>" in re.sub(r"<h1[^>]*>", "<h1>", t)
        assert "Rossi" not in t and "Il governatore Bianchi approva i fondi." in t
        assert t.count('class="s-corr"') == 1 and "Correzione del 22 dicembre 2026." in unescape(re.sub(r"<[^>]+>", "", t))
        assert "Trump Trump" not in leggi(sito / "s" / "2026-10-02-us-senato.html")
        assert "Trump Trump" not in leggi(sito / "archivio-2026-10.html")
        voce = [x for x in json.loads((sito / "data" / "archivio.json").read_text(encoding="utf-8"))["storie"] if x["id"] == "2026-10-01-us-trump-fondi"][0]
        assert voce["t"] == "Trump firma i fondi" and voce["s"] == "Il governatore Bianchi approva."


def test_il_titolo_non_si_spezza_dentro_le_parole_e_le_date():
    f = share_pages.titolo_intero
    assert f("Trump a Mar-a-Lago il 19 marzo") == 'Trump a <span class="nb">Mar-a-Lago</span> il 19&nbsp;marzo'
    assert f("Sassonia-Anhalt, l'F-16 & 3 morti") == 'Sassonia-Anhalt, l&#x27;<span class="nb">F-16</span> &amp; 3 morti'


def test_i_titoli_non_si_spezzano_nemmeno_nelle_liste(sito):
    ed = json.loads(leggi(sito / "data" / "edition.json"))
    titolo, intero = "Eisenkot incontra Trump a Mar-a-Lago il 22 dicembre", '>Eisenkot incontra Trump a <span class="nb">Mar-a-Lago</span> il 22&nbsp;dicembre</span>'
    ed["stories"][1]["title"] = titolo
    (sito / "data" / "edition.json").write_text(json.dumps(ed), encoding="utf-8")
    share_pages.main(str(sito))
    x = {"id": "a", "t": titolo, "d": "2026-12-22", "sec": "mondo"}
    altre = leggi(sito / "s" / (ed["stories"][0]["id"] + ".html")).split('<section class="blk altre">')[1].split("</section>")[0]
    for dove in (altre, share_pages.riga_lista(x), share_pages.elenco_datato("Leggi anche", [(x, ("/s/a", titolo))], "it")):
        assert intero in dove, dove[:300]
    # non è una classifica: niente numeri
    assert "altre-n" not in altre


def test_un_titolo_con_il_trattino_si_corregge_anche_in_testa_alla_pagina():
    c = [{"id": "x", "titolo": ["Trump Trump a Mar-a-Lago il 19 marzo", "Trump a Mar-a-Lago il 19 marzo"]}]
    assert share_pages.correggi("<h1>" + share_pages.titolo_intero(c[0]["titolo"][0]) + "</h1>", "x", "it", c) == "<h1>" + share_pages.titolo_intero(c[0]["titolo"][1]) + "</h1>"


def test_una_correzione_che_aggiunge_parole_si_applica_una_volta_sola(tmp_path, monkeypatch):
    """la correzione si rifà a ogni pubblicazione: «Rossi» → «Mario Rossi» diventava «Mario Mario Mario Rossi»"""
    c = [{"id": "x", "giorno": "2026-12-22", "titolo": ["Rossi parla", "Rossi parla a Roma"], "testo": [["Rossi ha", "Mario Rossi ha"], [" nella notte", ""]]}]
    t = '<h1>Rossi parla</h1><div class="s-testo"><p>Ieri Rossi ha parlato nella notte.</p></div>'
    for _giro in range(3):
        t = share_pages.correggi(t, "x", "it", c)
        assert t == '<h1>Rossi parla a Roma</h1><div class="s-testo"><p>Ieri Mario Rossi ha parlato.</p></div>'
    # il titolo nuovo si scrive in più modi («19&nbsp;marzo» in testa alla pagina, «19 marzo» nei dati): anche così una volta sola
    d = [{"id": "x", "titolo": ["Rossi parla", "Rossi parla a Mar-a-Lago il 19 marzo"]}]
    t = share_pages.correggi("<title>Rossi parla</title>", "x", "it", d)
    assert t.count("marzo") == 1 and share_pages.correggi(t, "x", "it", d) == t
    monkeypatch.setattr(share_pages, "correzioni", lambda: c)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "archivio.json").write_text(json.dumps({"temi": {}, "storie": [{"id": "x", "t": "Rossi parla a Roma", "s": "Ieri Mario Rossi ha parlato."}]}), encoding="utf-8")
    x = share_pages.leggi_indice(str(tmp_path))["storie"][0]
    assert (x["t"], x["s"]) == ("Rossi parla a Roma", "Ieri Mario Rossi ha parlato.")


def test_una_grafia_sola_per_nome_senza_toccare_indirizzi_e_testate():
    g = share_pages.grafie
    assert g('<p>Droni su Kyiv, dicono gli houthi a Hodeidah.</p>') == '<p>Droni su Kiev, dicono gli Houthi a Hodeida.</p>'
    for resta in ('<a href="https://x.it/news/Kyiv-attack">Kyiv Independent</a>', 'https://x.it/houthi/2026', '"/s/2026-12-20-ye-houthi-ras-isa"', "Tehran Times", "gli Houthi"):
        assert g(resta) == resta


def test_il_file_delle_correzioni_del_sito_e_in_ordine():
    """ogni correzione riguarda una storia che c'è, ha un giorno e dice cosa cambia; dopo la pubblicazione il testo vecchio non c'è più"""
    radice = Path(QUI).parent
    for c in json.loads((radice / "redazione" / "correzioni.json").read_text(encoding="utf-8")):
        assert (radice / "site" / "s" / (c["id"] + ".html")).exists(), c["id"]
        assert re.match(r"^\d{4}-\d{2}-\d{2}$", c["giorno"])
        coppie = c.get("testo", []) + c.get("testo_en", []) + [c[k] for k in ("titolo", "titolo_en") if k in c]
        assert coppie and all(len(p) == 2 and p[0] and p[0] != p[1] for p in coppie), c["id"]
        assert all(len(c[k][0]) > 25 for k in ("titolo", "titolo_en") if k in c), "un titolo si cambia in tutte le pagine: intero"
        assert set(c) <= {"id", "giorno", "titolo", "titolo_en", "testo", "testo_en", "nota", "nota_en"}
        assert bool(c.get("nota")) == bool(c.get("nota_en")) or not (radice / "site" / "en" / "s" / (c["id"] + ".html")).exists()


def test_il_numero_in_grande_e_all_inglese_solo_nelle_pagine_inglesi(sito):
    ed = json.loads(leggi(sito / "data" / "edition.json"))
    ed["stories"][1]["figure"] = {"value": "-2,9%", "label": "il calo delle Borse"}
    (sito / "data" / "edition.json").write_text(json.dumps(ed), encoding="utf-8")
    f = sito / "data" / "tr" / "en.json"
    f.write_text(json.dumps(json.loads(leggi(f)) | {impronta("il calo delle Borse"): "the fall in stocks"}), encoding="utf-8")
    # una pagina inglese di un giro passato, con il numero all'italiana
    (sito / "en" / "s").mkdir(parents=True)
    vecchia = sito / "en" / "s" / "2026-12-01-vecchia.html"
    vecchia.write_text('<!doctype html><html lang="en"><head><title>T</title></head><body><main>\n<article><b class="cf-v lungo">1,1 mld A$</b></article>\n</main></body></html>', encoding="utf-8")
    for _giro in range(2):  # al secondo giro il numero già inglese non si tocca
        share_pages.main(str(sito))
        assert '<b class="cf-v" lang="en">-2.9%</b>' in leggi(sito / "en" / "s" / "2026-12-07-borse-inflazione.html")
        assert '<b class="cf-v">-2,9%</b>' in leggi(sito / "s" / "2026-12-07-borse-inflazione.html")
        assert '<b class="cf-v lungo" lang="en">A$1.1bn</b>' in leggi(vecchia)


def test_le_pagine_inglesi_usano_le_virgolette_inglesi(sito):
    tr = json.loads((sito / "data" / "tr" / "en.json").read_text(encoding="utf-8"))
    tr[impronta(ARTICOLO_A)] = "The spokesman said: «No talks»."
    (sito / "data" / "tr" / "en.json").write_text(json.dumps(tr), encoding="utf-8")
    vecchia = sito / "en" / "s" / "2026-10-01-vecchia.html"
    vecchia.parent.mkdir(parents=True, exist_ok=True)
    vecchia.write_text('<!doctype html><html lang="en"><head><title>T</title></head><body><main>\n<h1>He called it «a lie»</h1>\n</main></body></html>', encoding="utf-8")
    share_pages.main(str(sito))
    assert "“No talks”" in leggi(sito / "en" / "s" / "2026-12-07-ua-cremlino.html")
    assert "“a lie”" in leggi(vecchia) and "«" not in leggi(vecchia)


def test_chi_legge_in_inglese_ha_il_suo_feed(sito):
    """dalle pagine in inglese il lettore di notizie (Feedly e simili) trovava solo il feed in italiano"""
    (sito / "en" / "s").mkdir(parents=True)
    vecchia = sito / "en" / "s" / "2026-11-01-vecchia.html"  # uscita dall'edizione: si corregge, non si rifà
    vecchia.write_text('<head><link rel="alternate" type="application/rss+xml" title="GERICO" href="/feed.xml">\n</head><body></body>', encoding="utf-8")
    share_pages.main(str(sito))
    inglese = leggi(sito / "en" / "feed.xml")
    assert "<language>en</language>" in inglese and f'<atom:link href="{BASE}/en/feed.xml" rel="self"' in inglese
    assert re.findall(r"<item><title>(.*?)</title><link>(.*?)</link>", inglese) == [
        (EN[TITOLO_LUNGO], f"{BASE}/en/s/2026-12-07-ua-cremlino"), (EN[TITOLO_CORTO], f"{BASE}/en/s/2026-12-07-borse-inflazione")]
    assert "<category>World</category>" in inglese and EN[SOMMARIO_A].replace("'", "&#x27;") in inglese
    for p in (sito / "en" / "s" / "2026-12-07-ua-cremlino.html", vecchia, sito / "en" / "archivio.html"):
        assert 'type="application/rss+xml" title="GERICO in English" href="/en/feed.xml"' in leggi(p) and 'href="/feed.xml"' not in leggi(p), p
    # in italiano resta com'era, con anche la storia non ancora tradotta
    assert leggi(sito / "feed.xml").count("<item>") == 3 and 'href="/feed.xml"' in leggi(sito / "s" / "2026-12-07-ua-cremlino.html")
    assert f"{BASE}/en/feed.xml" in leggi(sito / "llms.txt")
