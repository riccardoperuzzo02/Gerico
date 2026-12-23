"""Prove dell'interfaccia (Web Interface Guidelines): il colore della barra del browser e il nome che i traduttori non toccano.

    python3 -m pytest -q tests/test_interfaccia.py -p no:cacheprovider

Chrome con Playwright sul sito statico in locale, come tests/test_ricerca_pagina.py."""
import glob
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

SITO = Path(__file__).resolve().parent.parent / "site"
CHROME = "/usr/bin/google-chrome"
CHIARO, SCURO = "#FFFFFF", "#0A1428"


def porta_libera():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def base():
    p = porta_libera()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(p), "-d", str(SITO), "--bind", "127.0.0.1"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", p), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield f"http://127.0.0.1:{p}"
    srv.terminate()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        yield b
        b.close()


def barra(browser, base, schema, tema, pagina="/index.html"):
    """i colori delle meta theme-color con il sistema in «schema» e il tema scelto nel menu «tema» (None: quello del sistema)"""
    ctx = browser.new_context(color_scheme=schema, viewport={"width": 390, "height": 800})
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')" + (f";localStorage.setItem('gerico.theme',{json.dumps(json.dumps(tema))})" if tema else "") + "}catch(e){}")
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.goto(base + pagina)
    # i colori della barra li mette lo script della pagina: si aspetta che abbia girato, poi un attimo per i cambi di tema
    pg.wait_for_function("() => window.G && document.readyState === 'complete'", timeout=5000)
    pg.wait_for_timeout(300)
    colori = pg.evaluate("() => [...document.querySelectorAll('meta[name=theme-color]')].map(m => m.content.toUpperCase())")
    sfondo = pg.evaluate("() => getComputedStyle(document.body).backgroundColor")
    ctx.close()
    return colori, sfondo


def test_barra_chiara_uguale_alla_pagina():
    for f in ("index.html", "storia.html", "come-funziona.html", "privacy.html", "collabora.html", "glossario.html"):
        html = open(SITO / f, encoding="utf-8").read()
        assert f'<meta name="theme-color" content="{CHIARO}" media="(prefers-color-scheme: light)">' in html, f
    man = json.load(open(SITO / "manifest.webmanifest", encoding="utf-8"))
    assert man["theme_color"].upper() == CHIARO and man["background_color"].upper() == CHIARO


def test_barra_segue_il_tema_scelto(browser, base):
    colori, sfondo = barra(browser, base, "light", "dark")
    assert colori and all(c == SCURO for c in colori) and sfondo == "rgb(10, 20, 40)"
    colori, sfondo = barra(browser, base, "dark", "light")
    assert colori and all(c == CHIARO for c in colori) and sfondo == "rgb(255, 255, 255)"


def test_barra_senza_scelta_segue_il_sistema(browser, base):
    colori, _ = barra(browser, base, "light", None)
    assert sorted(colori) == sorted([CHIARO, SCURO])


def test_il_nome_non_si_traduce():
    # «Gerico» in italiano è la città di Jericho: il traduttore del browser non deve cambiare il marchio
    pagine = glob.glob(str(SITO / "*.html")) + [str(SITO.parent / "worker" / "admin.html")]
    for f in pagine:
        html = open(f, encoding="utf-8").read()
        for m in re.finditer(r'<a class="brand"[^>]*>|<div class="intro-word"[^>]*>', html):
            assert 'translate="no"' in m.group(0), (os.path.basename(f), m.group(0))


def test_il_contatto_del_sito_e_redazione_non_l_email_personale():
    # il repository è pubblico: nelle pagine c'è l'indirizzo del sito, che inoltra all'email di Riccardo
    radice = Path(__file__).resolve().parent.parent / "site"
    for f in radice.rglob("*.html"):
        if "data" in f.relative_to(radice).parts:
            continue
        assert "@gmail.com" not in f.read_text(encoding="utf-8"), f
    for f in ("come-funziona.html", "collabora.html", "privacy.html"):
        assert "mailto:redazione@gericonews.com" in (radice / f).read_text(encoding="utf-8"), f


def test_prima_pagina_piu_pulita(browser, base):
    # 10 dicembre: il navy profondo, le etichette in parole normali (il maiuscoletto resta solo all'occhiello della sezione),
    # più spazio fra le storie
    ctx = browser.new_context(color_scheme="light", viewport={"width": 390, "height": 800})
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.goto(base + "/index.html")
    pg.wait_for_function("() => window.G && document.readyState === 'complete' && document.querySelector('.list .item .k-sec')", timeout=8000)
    v = pg.evaluate("""() => {
      const cs = (s) => { const e = document.querySelector(s); return e ? getComputedStyle(e) : null; };
      const brand = getComputedStyle(document.querySelector('.brand')).color;
      return {
        brand, ultim: cs('.ultim-l')?.textTransform, edizione: cs('.home .edition-sub')?.textTransform,
        occhiello: cs('.list .item .k-sec')?.textTransform,
        spazio: parseFloat(cs('.list .item').paddingTop),
      };
    }""")
    ctx.close()
    assert v["brand"] in ("rgb(15, 34, 94)", "oklch(0.28 0.11 266)"), v["brand"]
    assert v["ultim"] == "none" and v["edizione"] == "none", v
    assert v["occhiello"] == "uppercase", v
    assert v["spazio"] >= 30, v


def test_terminal_senza_filo_sopra_i_primi_riquadri(browser, base):
    # il filo chiaro sta sopra ogni riquadro del Terminal, ma non sopra il primo (al telefono) o i primi due affiancati
    # (al computer): lì sopra c'è già il riquadro dei prezzi in diretta
    def fili(larg):
        ctx = browser.new_context(viewport={"width": larg, "height": 900})
        pg = ctx.new_page()
        pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
        pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
        pg.goto(base + "/terminal.html")
        pg.wait_for_function("() => window.G && document.readyState === 'complete'", timeout=5000)
        v = pg.evaluate("() => Object.fromEntries(['map-panel', 'p-agenda', 'p-grafici'].map(id => [id, getComputedStyle(document.getElementById(id), '::before').display]))")
        ctx.close()
        return v
    tel, pc = fili(390), fili(1280)
    assert tel["map-panel"] == "none" and tel["p-agenda"] != "none", tel
    assert pc["map-panel"] == "none" and pc["p-agenda"] == "none" and pc["p-grafici"] != "none", pc


def test_chi_legge_in_inglese_trova_l_archivio_in_inglese(browser, base):
    for lingua, archivio, pensiero in (("it", "archivio", True), ("en", "/en/archivio", False)):
        pg = browser.new_page(viewport={"width": 1280, "height": 800})
        pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
        pg.goto(base + "/glossario.html?lang=" + lingua)
        pg.wait_for_function("() => window.G && document.readyState === 'complete' && !/intro/.test(document.documentElement.className)", timeout=8000)
        pg.locator(".menu-btn:visible").first.click()
        nome = "Archivio" if lingua == "it" else "Archive"
        for dove in ("#menu .menu-links a", ".foot-line a"):
            assert pg.locator(dove, has_text=nome).first.get_attribute("href") == archivio, (lingua, dove)
        # il pensiero del giorno, solo in italiano, si trova anche dal menu
        assert pg.locator("#menu .menu-links a", has_text="Il pensiero del giorno").is_visible() == pensiero, lingua
        pg.close()


def test_il_menu_c_e_ovunque_e_porta_alla_prima_pagina(browser, base):
    from playwright.sync_api import expect
    # nelle pagine del sito il menu ha in cima Prima pagina e Terminal
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.goto(base + "/glossario.html")
    pg.wait_for_function("() => window.G && document.readyState === 'complete'", timeout=5000)
    pg.locator(".menu-btn:visible").first.click()
    voci = pg.locator("#menu .menu-links a").all_inner_texts()
    assert voci[:2] == ["Prima pagina", "Terminal"], voci
    ctx.close()
    # nelle pagine statiche (archivio, storie, pensiero) c'è un menu che funziona anche senza script
    radice = Path(__file__).resolve().parent.parent / "site"
    storia = sorted((radice / "s").glob("*.html"))[0].relative_to(radice).as_posix()
    for pagina in ("archivio.html", storia, "pensiero.html", "404.html"):
        for larg in (390, 1280):
            ctx = browser.new_context(viewport={"width": larg, "height": 800}, java_script_enabled=False)
            pg = ctx.new_page()
            pg.goto(base + "/" + pagina)
            m = pg.locator("details.menu-s > summary")
            expect(m).to_be_visible()
            m.click()
            prima = pg.locator("details.menu-s nav a", has_text="Prima pagina")
            expect(prima).to_be_visible()
            assert prima.get_attribute("href") == "/"
            assert pg.evaluate("() => document.documentElement.scrollWidth") <= larg, (pagina, larg)
            ctx.close()


def test_le_sezioni_del_terminal_seguono_la_pagina():
    # le voci di «Sezioni» e i tasti F nell'ordine in cui i riquadri si incontrano scorrendo
    radice = Path(__file__).resolve().parent.parent / "site"
    html = (radice / "terminal.html").read_text(encoding="utf-8")
    voci = re.findall(r'<button type="button" data-cmd="([^"]+)"(?: hidden)?>(?:<span class="fk">(F\d+)</span>)?', html)
    attese = ["MAPPA", "AGENDA", "INDICI", "VALUTE", "MATERIE PRIME", "NOTIZIE", "TASSI", "SENTIMENT", "MACRO", "TRIMESTRALI", "TITOLI", "SEC"]
    assert [v for v, _ in voci] == attese, voci
    assert [f for _, f in voci if f] == ["F" + str(i) for i in range(1, 11)], voci
    js = (radice / "assets" / "js" / "terminal.js").read_text(encoding="utf-8")
    fk = dict(re.findall(r'(F\d+): "([A-Z ]+)"', re.search(r"const FKEYS = \{([^}]*)\}", js).group(1)))
    assert [fk["F" + str(i)] for i in range(1, 11)] == attese[:10], fk


def test_cerca_accanto_a_tutte_e_nell_archivio(browser, base):
    from playwright.sync_api import expect
    def apri(url, larg=390):
        ctx = browser.new_context(viewport={"width": larg, "height": 800})
        pg = ctx.new_page()
        pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
        pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
        pg.goto(base + url)
        return ctx, pg
    # in prima pagina: la lente subito prima di «Tutte» apre la ricerca tra le notizie
    ctx, pg = apri("/index.html")
    btn = pg.locator(".sec-nav .sn-cerca")
    expect(btn).to_be_visible(timeout=8000)
    assert btn.get_attribute("aria-label") == "Cerca tra le notizie"
    expect(pg.locator("#sections a").first).to_have_text("Tutte", timeout=8000)
    assert pg.evaluate("() => document.querySelector('.sec-nav .sn-cerca').getBoundingClientRect().right <= document.querySelector('#sections a').getBoundingClientRect().left + 1")
    btn.click()
    expect(pg.locator(".cerca-q")).to_be_focused(timeout=3000)
    ctx.close()
    # con ?cerca= (dal campo dell'archivio) la ricerca si apre già scritta, e l'indirizzo torna pulito
    ctx, pg = apri("/index.html?cerca=tesla")
    expect(pg.locator(".cerca-q")).to_have_value("tesla", timeout=8000)
    assert "cerca=" not in pg.url
    ctx.close()
    # nell'archivio (anche senza script): un campo di ricerca che porta lì
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, java_script_enabled=False)
    pg = ctx.new_page()
    pg.goto(base + "/archivio.html")
    form = pg.locator("form.arch-cerca[role=search]")
    expect(form).to_be_visible()
    assert form.get_attribute("action") == "/" and form.locator("input[name=cerca]").count() == 1
    assert pg.evaluate("() => document.documentElement.scrollWidth") <= 390
    ctx.close()


def test_in_inglese_la_ricerca_trova_le_storie_passate_in_inglese(browser, base):
    """una storia uscita dall'edizione aveva il titolo in italiano anche per chi legge in inglese, e il link apriva la pagina
    italiana, anche quando quella inglese c'è"""
    arch = json.load(open(SITO / "data" / "archivio.json", encoding="utf-8"))["storie"]
    ed = json.load(open(SITO / "data" / "edition.json", encoding="utf-8"))
    dentro = {s["id"] for s in ed["stories"] + ed["archive"]}
    tradotta, italiana = [x["id"] for x in arch if x["id"] not in dentro][:2]
    ctx = browser.new_context(viewport={"width": 390, "height": 800})
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.route("**/data/archivio.json", lambda r: r.fulfill(json={"temi": {}, "storie": [
        {"id": italiana, "t": "Zanzibar: una storia solo in italiano", "s": "Nessuna traduzione.", "sec": "mondo", "d": "2026-12-21T10:00:00+01:00"},
        {"id": tradotta, "t": "Zanzibar: il porto resta chiuso", "s": "La decisione del governo.", "sec": "mondo", "d": "2026-12-10T10:00:00+01:00"}]}))
    pg.route("**/data/archivio-en.json", lambda r: r.fulfill(json={tradotta: {"t": "Zanzibar: the harbour stays closed", "s": "The government's decision."}}))
    pg.goto(base + "/index.html?lang=en&cerca=zanzibar")
    righe = pg.locator(".cerca-r a")
    expect(righe).to_have_count(2, timeout=8000)
    # prima quella in inglese, anche se è più vecchia; l'altra dice che è in italiano
    expect(righe.nth(0)).to_contain_text("the harbour stays closed")
    assert righe.nth(0).get_attribute("href") == "/en/s/" + tradotta
    expect(righe.nth(1)).to_contain_text("in Italian")
    assert righe.nth(1).get_attribute("href") == "/s/" + italiana
    # e si trova con le parole inglesi
    pg.locator(".cerca-q").fill("harbour")
    expect(righe).to_have_count(1, timeout=3000)
    # la pagina di una storia uscita dall'edizione, aperta da un link vecchio
    pg.goto(base + "/storia.html?lang=en&id=" + tradotta)
    expect(pg.locator("#story h1")).to_have_text("Zanzibar: the harbour stays closed", timeout=8000)
    assert pg.locator("#story a.primario").get_attribute("href") == "/en/s/" + tradotta
    ctx.close()


def test_la_ricerca_mette_prima_le_storie_recenti(browser, base):
    """cercando «ucraina» le storie di novembre stavano sopra quella di ieri, solo perché avevano la parola anche nel sommario"""
    ctx = browser.new_context(viewport={"width": 390, "height": 800})
    pg = ctx.new_page()
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.goto(base + "/index.html")
    pg.wait_for_function("() => window.G && G.cerca && G.cerca.trova", timeout=8000)
    ordine = pg.evaluate("""() => {
      const giorni = (n) => new Date(Date.now() - n * 864e5).toISOString();
      const v = (id, n, t, g, s) => ({ x: { id, d: giorni(n), t }, t, g, s });
      const ix = { voci: [], storie: [v("novembre", 40, "ucraina: attacco su kiev", "ucraina", "in ucraina otto morti"), v("ieri", 1, "ucraina: fermo il ponte di crimea", "ucraina", "il traffico e sospeso"),
        v("citata", 0, "ue: vertice sul bilancio", "unione europea", "si parla anche di ucraina"), v("settimana", 7, "ucraina: tregua per le feste", "ucraina", "l'ucraina accetta")] };
      return [G.cerca.trova(ix, "ucraina").storie.map((x) => x.r.x.id), G.cerca.trova(ix, "ucraina kiev").storie.map((x) => x.r.x.id)];
    }""")
    assert ordine[0] == ["ieri", "settimana", "novembre", "citata"]
    assert ordine[1] == ["novembre"]
    ctx.close()


def _contrasto(a, b):
    def lum(c):
        v = [int(x) / 255 for x in re.findall(r"\d+", c)[:3]]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    l1, l2 = sorted((lum(a), lum(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


@pytest.mark.parametrize("pagina", ["/index.html", "/terminal.html", "/glossario.html"])
@pytest.mark.parametrize("schema", ["light", "dark"])
def test_link_salta_si_legge_anche_col_mouse_sopra(browser, base, pagina, schema):
    # il link «Vai a…» compare col tasto Tab; col mouse sopra non deve sparire nel suo fondo
    pg = browser.new_page(color_scheme=schema)
    pg.route("**/api/**", lambda r: r.fulfill(status=503, body="{}"))
    pg.goto(base + pagina)
    pg.wait_for_function("document.readyState === 'complete' && !/intro/.test(document.documentElement.className)")
    pg.keyboard.press("Tab")
    s = pg.locator("a.skip")
    bb = s.bounding_box()
    pg.mouse.move(bb["x"] + 5, bb["y"] + 5)
    # i colori passano da una tela, così anche quelli in oklch arrivano come rgb
    sopra, colore, fondo = s.evaluate("""e => { const rgb = (c) => { const x = document.createElement('canvas').getContext('2d');
      x.fillStyle = c; x.fillRect(0, 0, 1, 1); return 'rgb(' + [...x.getImageData(0, 0, 1, 1).data].slice(0, 3) + ')'; };
      const s = getComputedStyle(e); return [e.matches(':hover'), rgb(s.color), rgb(s.backgroundColor)]; }""")
    assert sopra
    pg.close()
    assert _contrasto(colore, fondo) >= 4.5, (colore, fondo)


def _prima_pagina_con_mail(browser, base, attiva, risposta=None):
    pg = browser.new_page(viewport={"width": 390, "height": 800})
    pg.route("**/api/io*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"attivo": True, "utente": None, "mail": attiva})))
    pg.route("**/api/visita", lambda r: r.fulfill(status=204))
    if risposta:
        pg.route("**/api/mail/iscrivi", lambda r: r.fulfill(status=risposta[0], content_type="application/json", body=json.dumps(risposta[1])))
    pg.goto(base + "/index.html")
    pg.wait_for_function("document.readyState === 'complete' && !/intro/.test(document.documentElement.className)")
    return pg


def test_mail_della_domenica_spenta_non_si_vede(browser, base):
    pg = _prima_pagina_con_mail(browser, base, False)
    pg.wait_for_timeout(600)
    assert pg.locator(".mail-dom").count() == 0
    pg.close()


def test_mail_della_domenica_ci_si_iscrive(browser, base):
    pg = _prima_pagina_con_mail(browser, base, True, (200, {"ok": True}))
    box = pg.locator(".mail-dom")
    expect(box).to_be_visible()
    box.locator("input[type=email]").fill("anna@example.com")
    box.locator("button[type=submit]").click()
    expect(box.locator("[role=status]")).to_contain_text("Controlla la posta")
    pg.close()


def test_mail_della_domenica_tra_le_notizie_e_le_brevi(browser, base):
    pg = _prima_pagina_con_mail(browser, base, True)
    box = pg.locator("#feed .mail-dom")
    expect(box).to_have_count(1)
    # dopo l'elenco delle notizie e prima di «In breve», non in fondo a tutta la pagina
    ordine = pg.evaluate("""() => { const b = document.querySelector('#feed .mail-dom'), dopo = (x, y) => !!(x.compareDocumentPosition(y) & 4);
      return [dopo(document.querySelector('#feed .list'), b), dopo(b, document.querySelector('#brevi-h'))]; }""")
    assert ordine == [True, True]
    # sul telefono più stretto il pulsante resta dentro il riquadro
    pg.set_viewport_size({"width": 320, "height": 700})
    pg.wait_for_timeout(300)
    fuori = pg.evaluate("""() => { const b = document.querySelector('#feed .mail-dom').getBoundingClientRect();
      return [...document.querySelectorAll('#feed .mail-dom *')].filter(e => e.getBoundingClientRect().right > b.right + 0.5).map(e => e.tagName); }""")
    assert fuori == []
    # cambiando sezione l'elenco si ridisegna: il riquadro resta uno, con quello che c'era scritto
    box.locator("input[type=email]").fill("anna@exam")
    for sezione in ("#mondo", "#"):
        pg.evaluate(f"location.hash = '{sezione}'")
        pg.wait_for_timeout(900)
        expect(pg.locator("#feed .mail-dom")).to_have_count(1)
        expect(pg.locator("#feed .mail-dom input[type=email]")).to_have_value("anna@exam")
    pg.close()


def test_mail_della_domenica_email_sbagliata(browser, base):
    pg = _prima_pagina_con_mail(browser, base, True, (400, {"errore": "email"}))
    box = pg.locator(".mail-dom")
    box.locator("input[type=email]").fill("anna@example.com")
    box.locator("button[type=submit]").click()
    expect(box.locator("[role=status]")).to_contain_text("email")
    pg.close()


def test_in_inglese_niente_parole_italiane_nei_prezzi_e_niente_pensiero_in_italiano(browser, base):
    for lingua, pensieri in (("it", 1), ("en", 0)):
        pg = browser.new_page(viewport={"width": 390, "height": 800})
        pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
        oggi = pg.goto(base + "/data/pensiero.json").json()
        oggi["ultimo"]["date"] = pg.evaluate("new Date().toLocaleDateString('sv', { timeZone: 'Europe/Rome' })")
        pg.route("**/data/pensiero.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(oggi)))
        pg.goto(base + "/index.html?lang=" + lingua)
        expect(pg.locator("#feed .item").first).to_be_visible()
        # il pensiero del giorno esce solo in italiano: nella prima pagina in inglese non c'è
        assert pg.locator("#feed .pz-card").count() == pensieri, lingua
        letti = pg.evaluate("['101 punti', 'circa 68 $', 'poco sotto 50.000 punti', 'oltre 4.000 $', '23,8 mila', '107 pb'].map(G.numText)")
        assert letti == (["101 punti", "circa 68 $", "poco sotto 50.000 punti", "oltre 4.000 $", "23,8 mila", "107 pb"] if lingua == "it"
                         else ["101 points", "about 68 $", "just below 50,000 points", "over 4,000 $", "23.8K", "107 bp"])
        pg.close()


def test_in_inglese_anche_i_nomi_per_chi_usa_un_lettore_di_schermo(browser, base):
    for pagina, sel, attr, atteso in (("/index.html", "a.brand", "aria-label", "GERICO, front page"), ("/glossario.html", ".gl-ind", "aria-label", "Groups"),
                                      ("/terminal.html", "#tv-top .sr-only", None, "(opens in a new tab)")):
        pg = browser.new_page(viewport={"width": 1280, "height": 800})
        pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
        pg.goto(base + pagina + "?lang=en")
        e = pg.locator(sel).first
        if attr:
            expect(e).to_have_attribute(attr, atteso)
        else:
            expect(e).to_contain_text(atteso)
        pg.close()


@pytest.mark.parametrize("lingua, scritto", [("it", "220 mln €"), ("en", "€220m")])
def test_il_numero_in_grande_nella_lingua_di_chi_legge(browser, base, lingua, scritto):
    ed = json.loads((SITO / "data" / "edition.json").read_text(encoding="utf-8"))
    s = sorted(ed["stories"], key=lambda x: x["rank"])[1]
    s.update(section="economia", photo=None, figure={"value": "220 mln €", "label": "il valore dell'offerta", "en": "€220m"})
    pg = browser.new_page(viewport={"width": 390, "height": 800})
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.route("**/data/edition.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(ed)))
    pg.goto(base + "/index.html?lang=" + lingua)
    n = pg.locator(".item .cf-v").first
    expect(n).to_have_text(scritto)
    # nella miniatura il numero sta tutto dentro il riquadro
    assert n.evaluate("e => { const r = document.createRange(); r.selectNodeContents(e); return e.closest('figure').getBoundingClientRect().width - r.getBoundingClientRect().width; }") >= 10
    pg.close()


@pytest.mark.parametrize("lingua", ["it", "en"])
def test_l_ora_delle_brevi_sta_su_una_riga(browser, base, lingua):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    ieri = datetime.now(ZoneInfo("Europe/Rome")).replace(hour=12, minute=0) - timedelta(days=1)
    dati = json.loads((SITO / "data" / "brevi.json").read_text(encoding="utf-8"))
    lista = next(v for v in dati.values() if isinstance(v, list) and v)
    for i, b in enumerate(lista):  # metà con l'ora di ieri, metà solo con il giorno
        b.pop("at", None)
        b.pop("giorno", None)
        b.update({"at": ieri.isoformat()} if i % 2 else {"giorno": ieri.strftime("%Y-%m-%d")})
    pg = browser.new_page(viewport={"width": 390, "height": 800})
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.route("**/data/brevi.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(dati)))
    pg.goto(base + "/index.html?lang=" + lingua)
    expect(pg.locator(".b-time").first).to_be_visible()
    righe = pg.evaluate("""() => [...document.querySelectorAll('.b-time')].map(e => { const r = document.createRange(); r.selectNodeContents(e); return [e.textContent, r.getClientRects().length]; })""")
    assert righe and all(n == 1 for _t, n in righe), righe[:3]
    pg.close()


def test_la_correzione_ha_la_stessa_etichetta_della_pagina_statica(browser, base):
    ed = json.loads((SITO / "data" / "edition.json").read_text(encoding="utf-8"))
    s = ed["stories"][0]
    for giorno, etichetta in (("2026-12-22T11:20:00+01:00", "Correzione del 22 dicembre 2026."), ("2026-12-08T11:20:00+01:00", "Correzione dell'8 dicembre 2026.")):
        s["history"] = [{"at": giorno, "text": "Correzione: il nome giusto è Bianchi."}] + [h for h in s.get("history") or [] if not h["text"].startswith("Correzione")]
        pg = browser.new_page(viewport={"width": 390, "height": 800})
        pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
        pg.route("**/data/edition.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(ed)))
        pg.goto(base + "/storia.html?id=" + s["id"])
        expect(pg.locator("#story .s-corr").first).to_have_text(etichetta + " Il nome giusto è Bianchi.")
        # le altre notizie in fondo non sono una classifica: niente numeri
        assert pg.locator("#story .altre-n").count() == 0
        pg.close()


def test_mail_della_domenica_sotto_una_storia_aperta_in_gerico(browser, base):
    ed = json.loads((Path(__file__).resolve().parent.parent / "site" / "data" / "edition.json").read_text(encoding="utf-8"))
    pg = browser.new_page(viewport={"width": 390, "height": 800})
    inviati = []
    pg.route("**/api/io*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"attivo": True, "utente": None, "mail": True})))
    pg.route("**/api/visita", lambda r: r.fulfill(status=204))
    pg.route("**/api/mail/iscrivi", lambda r: (inviati.append(r.request.post_data_json), r.fulfill(status=200, content_type="application/json", body='{"ok": true}')))
    pg.goto(base + "/storia.html?id=" + ed["stories"][0]["id"])
    box = pg.locator("#story .mail-dom")
    expect(box).to_have_count(1)
    # dopo l'articolo, prima delle altre notizie
    assert pg.evaluate("document.querySelector('#story .mail-dom').compareDocumentPosition(document.querySelector('#story .altre')) & 4")
    box.locator("input[type=email]").fill("anna@example.com")
    box.locator("button[type=submit]").click()
    expect(box.locator("[role=status]")).to_contain_text("Controlla la posta")
    assert inviati == [{"email": "anna@example.com", "l": "it", "da": "storia"}]
    # chi si è iscritto da questo browser non ritrova il modulo a ogni pagina
    pg.goto(base + "/index.html")
    pg.wait_for_function("document.readyState === 'complete' && !/intro/.test(document.documentElement.className)")
    pg.wait_for_timeout(600)
    assert pg.locator(".mail-dom").count() == 0
    pg.close()


def _segui(browser, base, prop=None):
    pg = browser.new_page(viewport={"width": 390, "height": 800})
    pg.route("**/api/io*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"attivo": True, "utente": None})))
    pg.route("**/api/visita", lambda r: r.fulfill(status=204))
    if prop:
        pg.add_init_script("localStorage.setItem('gerico.proposta', JSON.stringify(%s))" % json.dumps(prop))
    pg.goto(base + "/index.html?segui=Iran")
    pg.wait_for_function("document.readyState === 'complete' && !/intro/.test(document.documentElement.className)")
    return pg


def test_segui_da_una_pagina_statica_segue_il_tema_e_propone_l_account(browser, base):
    pg = _segui(browser, base)
    pg.wait_for_function("JSON.parse(localStorage.getItem('gerico.follows') || '[]').includes('Iran')")
    assert "segui=" not in pg.url
    expect(pg.locator("dialog[open]")).to_contain_text("Un account GERICO", timeout=8000)
    expect(pg.locator("dialog[open]")).to_contain_text("password")
    pg.close()


def test_segui_non_ripropone_l_account_a_chi_ha_detto_non_ora(browser, base):
    pg = _segui(browser, base, prop={"ultima": 1, "no": 1})
    pg.wait_for_function("JSON.parse(localStorage.getItem('gerico.follows') || '[]').includes('Iran')")
    pg.wait_for_timeout(3500)
    assert pg.locator("dialog[open]").count() == 0
    pg.close()


@pytest.mark.parametrize("entrato", [False, True])
def test_nel_menu_il_tuo_account_e_la_prima_voce(browser, base, entrato):
    # sotto l'intestazione del menu, prima della ricerca e di «Leggi»: entrare o creare l'account si trova subito
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    if entrato:
        pg.add_init_script("localStorage.setItem('gerico.conto', JSON.stringify({nome: 'Riccardo'}))")
    utente = {"nome": "Riccardo", "prefs": {}} if entrato else None
    pg.route("**/api/io*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"attivo": True, "utente": utente})))
    pg.route("**/api/visita", lambda r: r.fulfill(status=204))
    pg.goto(base + "/glossario.html")
    pg.wait_for_function("() => window.G && document.readyState === 'complete'", timeout=5000)
    pg.locator(".menu-btn:visible").first.click()
    pg.wait_for_selector("#menu .conto-menu", state="attached")
    primo = pg.evaluate("() => { const x = [...document.querySelectorAll('#menu .menu-in > *')].find(e => e.offsetParent !== null && !e.matches('.grab, .menu-head')); return x && x.className; }")
    ctx.close()
    assert "conto-menu" in (primo or ""), primo


def test_account_nel_menu_corto_con_gestisci(browser, base):
    # da dentro: in vista il nome, «Entra su un altro dispositivo» ed «Esci»; le altre voci sotto «Gestisci l'account»
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    pg.add_init_script("localStorage.setItem('gerico.conto', JSON.stringify({nome: 'Riccardo'}))")
    pg.route("**/api/io*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"attivo": True, "utente": {"nome": "Riccardo", "prefs": {}}})))
    pg.route("**/api/visita", lambda r: r.fulfill(status=204))
    pg.goto(base + "/glossario.html")
    pg.wait_for_function("() => window.G && document.readyState === 'complete'", timeout=5000)
    pg.locator(".menu-btn:visible").first.click()
    box = pg.locator("#menu .conto-menu")
    visibili = lambda: [t.strip() for t in box.locator(".menu-links > button:visible, .menu-links > a:visible").all_inner_texts()]
    assert visibili() == ["Entra su un altro dispositivo", "Esci", "Gestisci l'account"], visibili()
    g = box.get_by_role("button", name="Gestisci l'account")
    assert g.get_attribute("aria-expanded") == "false"
    g.click()
    assert g.get_attribute("aria-expanded") == "true"
    assert "Cancella l'account" in visibili() and "I tuoi dati" in visibili()
    ctx.close()


def test_un_titolo_lungo_si_legge_intero(browser, base):
    # in inglese un titolo su otto passa gli 80 caratteri: in prima pagina e nella storia usciva tagliato («final vote on…»)
    lungo = "Trieste: il Tar sospende il divieto di assistere i migranti in piazza della Libertà"
    ed = json.load(open(SITO / "data/edition.json", encoding="utf-8"))
    viva = next(s for s in ed["stories"] if s.get("status") != "archived")
    viva["title"] = lungo
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, locale="it-IT", service_workers="block")
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.route("**/data/edition.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(ed)))
    pg.goto(base + "/index.html")
    voce = pg.locator(f'a[data-id="{viva["id"]}"]').first
    voce.wait_for(state="attached", timeout=8000)
    in_prima = voce.inner_text().replace("\xa0", " ").strip()
    pg.goto(base + "/storia.html?id=" + viva["id"])
    pg.wait_for_selector("#st-title", timeout=8000)
    nella_storia = pg.inner_text("#st-title").replace("\xa0", " ").strip()
    ctx.close()
    assert (in_prima, nella_storia) == (lungo, lungo)


def test_sotto_il_sommario_lo_stesso_spazio_con_una_foto_o_con_un_numero(browser, base):
    # il riquadro con il numero in grande toccava l'ultima riga del sommario, nella pagina interattiva
    ed = json.load(open(SITO / "data/edition.json", encoding="utf-8"))
    vive = [s for s in ed["stories"] if s.get("status") != "archived"]
    vive[0].pop("photo", None)
    vive[0].update(section="economia", figure={"value": "216", "label": "i sì alla fiducia"})
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, locale="it-IT", service_workers="block")
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.route("**/data/edition.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(ed)))
    spazi = {}
    for s in vive[:4]:
        pg.goto(base + "/storia.html?id=" + s["id"])
        pg.wait_for_selector("#story .st-media", timeout=8000)
        spazi[pg.get_attribute("#story .st-media", "class")] = pg.evaluate(
            "() => Math.round(document.querySelector('.st-media').getBoundingClientRect().top - document.querySelector('#story .sum').getBoundingClientRect().bottom)")
    ctx.close()
    assert any("cifra" in k for k in spazi) and len(set(spazi.values())) == 1, spazi


@pytest.mark.parametrize("schema", ["light", "dark"])
def test_nella_storia_freccia_fondi_e_righe_al_loro_posto(browser, base, schema):
    # sul telefono la freccia di «Prossima notizia» copriva la fine del titolo; in chiaro «Condividi» e «Le fonti» avevano il
    # margine di un riquadro ma il fondo bianco sul bianco, quindi sembravano rientrati; e in alto le due scritte non erano in riga
    ed = json.load(open(SITO / "data/edition.json", encoding="utf-8"))
    vive = [s for s in ed["stories"] if s.get("status") != "archived"]
    for s in vive:
        s["title"] = "Italian Sea Group: l'offerta di Sanlorenzo riapre la vendita a Sri Global"
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, locale="it-IT", color_scheme=schema, service_workers="block")
    pg = ctx.new_page()
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.route("**/data/edition.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(ed)))
    pg.goto(base + "/storia.html?id=" + vive[0]["id"])
    pg.wait_for_selector("#story .next a", state="attached", timeout=8000)
    m = pg.evaluate("""() => {
      const testo = (e) => { const r = document.createRange(); r.selectNodeContents(e); return [...r.getClientRects()]; };
      const a = document.querySelector('#story .next a'), f = getComputedStyle(a, '::after'), fondo = (s) => getComputedStyle(document.querySelector(s)).backgroundColor;
      const centro = (s) => { const r = testo(document.querySelector(s)).pop(); return (r.top + r.bottom) / 2; };
      return { titolo: Math.max(...testo(a.querySelector('.next-t')).map((r) => r.right)), freccia: a.getBoundingClientRect().right - parseFloat(f.right) - parseFloat(f.width),
        pagina: fondo('body'), condividi: fondo('#story .share'), fonti: fondo('#story .disc-block'), righe: Math.abs(centro('#story .back') - centro('#story .share')) }; }""")
    ctx.close()
    assert m["titolo"] <= m["freccia"], m
    assert m["pagina"] not in (m["condividi"], m["fonti"]), m
    assert m["righe"] < 1, m


def test_le_testate_in_fondo_hanno_il_bordo_sfumato_anche_da_ferme(browser, base):
    # con le animazioni tolte la fila si scorre a mano: il bordo dice che continua, invece di tagliare un nome
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, reduced_motion="reduce", service_workers="block")
    pg = ctx.new_page()
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.goto(base + "/glossario.html")
    pg.wait_for_selector(".fonti-v", state="attached", timeout=8000)
    pg.wait_for_timeout(200)
    fermo = pg.evaluate("() => { const e = document.querySelector('.fonti-v'), c = getComputedStyle(e); return [e.scrollWidth > e.clientWidth, (c.maskImage || c.webkitMaskImage) !== 'none']; }")
    ctx.close()
    assert fermo == [True, True]


def test_il_titolo_di_un_foglio_su_due_righe_sta_insieme(browser, base):
    # «A GERICO account, if you like», o il nome lungo di una società: le due righe erano lontane come in un elenco
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, service_workers="block")
    pg = ctx.new_page()
    pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
    pg.goto(base + "/glossario.html")
    pg.wait_for_function("() => window.G && G.conto && G.conto.foglio", timeout=8000)
    righe = pg.evaluate("""() => { G.conto.foglio('Canadian Imperial Bank of Commerce', '<p>x</p>'); const h = document.getElementById('conto-t'), r = document.createRange(); r.selectNodeContents(h);
      return [[...r.getClientRects()].length, parseFloat(getComputedStyle(h).lineHeight) / parseFloat(getComputedStyle(h).fontSize)]; }""")
    ctx.close()
    assert righe[0] == 2 and righe[1] <= 1.3, righe


def test_i_link_alle_storie_portano_alla_pagina_che_google_indicizza(browser, base):
    """Google esegue lo script della prima pagina: i link alle storie devono avere l'indirizzo pubblico (/s/<id>), non
    /storia?id=, che è noindex dal 14 dicembre 2026. Con un tocco la storia si apre comunque dentro l'app."""
    for lingua in ("it", "en"):
        ctx = browser.new_context(viewport={"width": 390, "height": 800})
        pg = ctx.new_page()
        pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1')}catch(e){}")
        pg.route("**/api/**", lambda r: r.fulfill(status=404, body="{}"))
        for pagina in ("/index.html", "/terminal.html"):
            pg.goto(base + pagina + "?lang=" + lingua)
            pg.wait_for_selector("a[data-app]", state="attached", timeout=8000)
            link = pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'))")
            assert not [h for h in link if h.startswith("storia.html")], (lingua, pagina)
            storie = [h for h in link if re.match(r"^/(en/)?s/", h)]
            assert storie, (lingua, pagina)
            for h in set(storie):
                assert (SITO / (h.lstrip("/") + ".html")).exists(), h
            assert any(h.startswith("/en/s/") for h in storie) == (lingua == "en"), (lingua, pagina)
        pg.goto(base + "/index.html")
        pg.evaluate("() => { window.stessaPagina = 1; }")
        a = pg.locator("#main a[data-app][data-id]").first
        sid = a.get_attribute("data-id")
        a.click()
        pg.wait_for_url("**/storia.html?id=" + sid, timeout=8000)
        assert pg.evaluate("() => window.stessaPagina") == 1, "la storia si apre senza ricaricare la pagina"
        # dalla storia, anche i link alle altre
        pg.wait_for_selector("#story a[data-app]", state="attached", timeout=8000)
        assert pg.locator("a[href^='storia.html']").count() == 0
        ctx.close()
