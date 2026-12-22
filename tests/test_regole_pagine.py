"""Le regole di sicurezza delle pagine (site/_headers) non devono bloccare quello che le pagine fanno: un modulo che
manda una richiesta ha bisogno di form-action 'self'. Le prove nel browser servono le pagine senza queste regole, che
valgono solo su Cloudflare: per questo si controllano qui, leggendo il file."""
import fnmatch
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

SITO = Path(__file__).resolve().parent.parent / "site"


def regole():
    out, percorso = {}, None
    for riga in (SITO / "_headers").read_text(encoding="utf-8").splitlines():
        if riga.startswith("/"):
            percorso = riga.strip()
        elif percorso and "Content-Security-Policy:" in riga:
            out[percorso] = riga.split(":", 1)[1]
    return out


def csp_di(indirizzo, r):
    # Cloudflare usa la prima regola che corrisponde, tranne /* che vale per tutto il resto
    for percorso, csp in r.items():
        if percorso != "/*" and fnmatch.fnmatch(indirizzo, percorso):
            return csp
    return r.get("/*", "")


def test_le_pagine_con_un_modulo_possono_mandarlo():
    r = regole()
    controllate = 0
    for f in sorted(SITO.rglob("*.html")):
        rel = f.relative_to(SITO).as_posix()
        if rel.startswith(("data/", "assets/")):
            continue
        if not re.search(r"<form\b[^>]*\baction=", f.read_text(encoding="utf-8")):
            continue
        indirizzo = "/" + rel[:-5]
        for i in {indirizzo, "/" + rel}:
            csp = csp_di(i, r)
            assert "form-action 'none'" not in csp, (i, "blocca il modulo della pagina")
        controllate += 1
    assert controllate > 0


@pytest.mark.parametrize("indirizzo, salvate, titolo", [
    ("/s/non-esiste", {"theme": "dark"}, "Questa pagina non c'è"), ("/tema/non-esiste", {"theme": "dark"}, "Questa pagina non c'è"),
    ("/archivio-2020-01", {"theme": "dark"}, "Questa pagina non c'è"), ("/pensiero/2020-01-01", {"theme": "dark"}, "Questa pagina non c'è"),
    # la lingua: quella scelta dal lettore, e per chi non l'ha scelta quella dell'indirizzo
    ("/en/s/non-esiste", {}, "This page doesn't exist"), ("/en/s/non-esiste", {"lang": "it"}, "Questa pagina non c'è"), ("/s/non-esiste", {"lang": "en"}, "This page doesn't exist")])
def test_la_pagina_che_non_c_e_ha_la_lingua_e_il_tema_giusti(indirizzo, salvate, titolo):
    # sotto /s/, /tema/... Cloudflare dà la 404 con le regole di quelle pagine, che non hanno script: il suo restava bloccato
    r = regole()
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page()
        bloccati = []
        pg.on("console", lambda m: bloccati.append(m.text) if m.type == "error" and "Security" in m.text else None)
        pg.route("**/*", lambda x: x.fulfill(status=404, content_type="text/html; charset=utf-8", body=(SITO / "404.html").read_text(encoding="utf-8"),
                                             headers={"Content-Security-Policy": csp_di(indirizzo, r).strip()})
                 if x.request.resource_type == "document" else x.fulfill(path=SITO / x.request.url.split("?")[0].split("/", 3)[3]))
        for k, v in salvate.items():
            pg.add_init_script(f"localStorage.setItem('gerico.{k}', JSON.stringify('{v}'))")
        pg.goto("http://localhost:9" + indirizzo)
        visto = (pg.inner_text("h1").strip(), pg.get_attribute("html", "data-theme"), bloccati)
        lingua = pg.evaluate("localStorage.getItem('gerico.lang')")
        b.close()
    assert visto == (titolo, salvate.get("theme"), [])
    # da una 404 in inglese anche la ricerca e la prima pagina si aprono in inglese
    assert ("page" in titolo) == (lingua == '"en"')
