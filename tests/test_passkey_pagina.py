"""L'account nella pagina: una passkey in più dal menu (autenticatore virtuale di Chrome), niente più passaggio dal vecchio
indirizzo, il conteggio della visita. Le API sono finte (page.route).

    python3 -m pytest -q tests/test_passkey_pagina.py -p no:cacheprovider
"""
import json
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
CODICE = "A" * 40 + "b_-"
UTENTE = {"nome": "Riccardo", "email": "", "admin": True, "prefs": {}, "creato": 1, "ultimo": 1}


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
    # «localhost» e non 127.0.0.1: le passkey vogliono un nome di dominio
    yield f"http://localhost:{p}"
    srv.terminate()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        yield b
        b.close()


def pagina(browser, base, dentro=False):
    """una pagina con le API finte: chiamate registra in pg.chiamate [(via, corpo)]"""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    pg.chiamate = []
    nota = "localStorage.setItem('gerico.conto', JSON.stringify({nome: 'Riccardo', admin: true}));" if dentro else ""
    pg.add_init_script("try{sessionStorage.setItem('gerico.intro','1');" + nota + "}catch(e){}")
    # un autenticatore come quello di un telefono, con la passkey dentro e il volto già riconosciuto
    cdp = ctx.new_cdp_session(pg)
    cdp.send("WebAuthn.enable")
    cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
                                                              "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True}})

    def api(route):
        req = route.request
        via = req.url.split("/api/", 1)[1].split("?")[0]
        corpo = json.loads(req.post_data) if req.post_data else None
        pg.chiamate.append((via, corpo))
        if via == "io":
            return route.fulfill(json={"attivo": True, "utente": UTENTE if dentro else None})
        if via == "passkey/opzioni":
            return route.fulfill(json={"sfida": "s" * 22, "publicKey": {
                "challenge": "Y2hhbGxlbmdlLWRpLXByb3ZhLWRpLXRyZW50YWR1ZQ", "rp": {"name": "GERICO", "id": "localhost"},
                "user": {"id": "dXRlbnRlLWRpLXByb3Zh", "name": "Riccardo", "displayName": "Riccardo"},
                "pubKeyCredParams": [{"type": "public-key", "alg": -7}], "timeout": 60000, "attestation": "none", "excludeCredentials": [],
                "authenticatorSelection": {"residentKey": "required", "requireResidentKey": True, "userVerification": "required"}}})
        if via == "passkey/verifica":
            return route.fulfill(json={"aggiunta": True})
        return route.fulfill(status=204, body="")

    pg.route("**/api/**", api)
    return ctx, pg


def apri_menu(pg):
    pg.locator(".menu-btn:visible").first.click()
    expect(pg.locator("#menu")).to_be_visible()


def test_una_passkey_in_piu_dal_menu(browser, base):
    ctx, pg = pagina(browser, base, dentro=True)
    pg.goto(base + "/index.html")
    apri_menu(pg)
    pg.get_by_role("button", name="Aggiungi una passkey").click()
    expect(pg.locator(".toast, #toast, [role=status]").filter(has_text="passkey")).to_be_visible()
    assert any(v == "passkey/verifica" for v, _ in pg.chiamate)
    ctx.close()


def test_il_menu_non_porta_piu_l_account_altrove(browser, base):
    ctx, pg = pagina(browser, base, dentro=True)
    pg.goto(base + "/index.html")
    apri_menu(pg)
    expect(pg.get_by_role("button", name="Aggiungi una passkey")).to_be_visible()
    expect(pg.get_by_role("button", name=re.compile("Porta l'account"))).to_have_count(0)
    ctx.close()


def test_un_vecchio_codice_nell_indirizzo_non_apre_niente(browser, base):
    # chi ha ancora un link con #trasloco= vede la pagina e basta, e la visita si conta come le altre
    ctx, pg = pagina(browser, base)
    pg.goto(base + "/index.html#trasloco=" + CODICE)
    expect(pg.locator("main, #app, body").first).to_be_visible()
    pg.wait_for_function("() => document.readyState === 'complete'")
    for _ in range(50):
        if any(v == "visita" for v, _ in pg.chiamate):
            break
        pg.wait_for_timeout(100)
    assert any(v == "visita" for v, _ in pg.chiamate)
    assert not any(v.startswith("trasloco") for v, _ in pg.chiamate)
    expect(pg.locator("#conto-d[open]")).to_have_count(0)
    ctx.close()
