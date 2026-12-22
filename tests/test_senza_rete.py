"""Il sito senza connessione (site/sw.js): le pagine già lette si aprono, le altre dicono che la rete non c'è.

    python3 -m pytest -q tests/test_senza_rete.py -p no:cacheprovider

Il server di prova fa come Cloudflare: un indirizzo che finisce in .html rimanda a quello senza."""
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

SITO = Path(__file__).resolve().parent.parent / "site"
CHROME = "/usr/bin/google-chrome"


class ComeCloudflare(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        via, _, resto = self.path.partition("?")
        if via.endswith(".html"):
            self.send_response(307)
            self.send_header("Location", via[:-5].removesuffix("index") + ("?" + resto if resto else ""))
            self.end_headers()
            return
        if "." not in via.rsplit("/", 1)[-1] and (SITO / (via.strip("/") + ".html")).is_file():
            self.path = via + ".html"
        super().do_GET()


@pytest.fixture(scope="module")
def senza_rete():
    """una pagina che ha aperto la prima pagina con la rete, e poi l'ha persa"""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(ComeCloudflare, directory=str(SITO)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 800})
        pg = ctx.new_page()
        pg.goto(base + "/glossario")
        pg.evaluate("""async () => { await navigator.serviceWorker.register('/sw.js'); await navigator.serviceWorker.ready;
          if (!navigator.serviceWorker.controller) await new Promise((r) => navigator.serviceWorker.addEventListener('controllerchange', r, { once: true })); }""")
        pg.goto(base + "/glossario")
        ctx.set_offline(True)
        yield pg, base
        b.close()
    srv.shutdown()


def test_una_pagina_gia_letta_si_apre(senza_rete):
    pg, base = senza_rete
    assert pg.goto(base + "/glossario").ok and "Glossario" in pg.title()


def test_una_pagina_mai_aperta_dice_che_manca_la_connessione(senza_rete):
    pg, base = senza_rete
    pg.goto(base + "/s/2026-01-01-mai-aperta")
    assert pg.inner_text("h1") == "Sei senza connessione"
