"""Il passaggio dell'account dal vecchio indirizzo a gericonews.com, nella pagina: il pulsante nel menu, l'arrivo con il
codice, la conferma del nome, la passkey nuova (autenticatore virtuale di Chrome). Le API sono finte (page.route).

    python3 -m pytest -q tests/test_trasloco_pagina.py -p no:cacheprovider
"""
import json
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


def pagina(browser, base, dentro=False, scaduto=False):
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
        if via == "trasloco":
            return route.fulfill(json={"url": base + "/?arrivo=1#trasloco=" + CODICE})
        if via == "trasloco/usa":
            if scaduto:
                return route.fulfill(status=400, json={"errore": "trasloco-scaduto"})
            return route.fulfill(json={"utente": UTENTE} if (corpo or {}).get("conferma") else {"nome": "Riccardo"})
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


def test_dal_vecchio_indirizzo_il_menu_porta_l_account(browser, base):
    ctx, pg = pagina(browser, base, dentro=True)
    pg.goto(base + "/index.html")
    apri_menu(pg)
    b = pg.get_by_role("button", name="Porta l'account su gericonews.com")
    expect(b).to_be_visible()
    b.click()
    # la pagina va all'indirizzo che ha dato il Worker e lì comincia l'arrivo
    pg.wait_for_url("**/?arrivo=1*")
    expect(pg.locator("#conto-d")).to_contain_text("Riccardo")
    assert ("trasloco", {}) in pg.chiamate
    ctx.close()


def test_arrivo_conferma_e_passkey_nuova(browser, base):
    ctx, pg = pagina(browser, base)
    pg.goto(base + "/index.html#trasloco=" + CODICE)
    foglio = pg.locator("#conto-d")
    expect(foglio).to_contain_text("Riccardo")
    # il codice non resta nell'indirizzo (cronologia, segnalibri, chi guarda lo schermo)
    assert "trasloco" not in pg.url
    # prima di usarlo si chiede solo di chi è
    assert pg.chiamate[[c[0] for c in pg.chiamate].index("trasloco/usa")] == ("trasloco/usa", {"codice": CODICE})
    foglio.get_by_role("button", name="Porta l'account").click()
    expect(foglio).to_contain_text("Sei dentro come Riccardo")
    assert ("trasloco/usa", {"codice": CODICE, "conferma": True}) in pg.chiamate
    foglio.get_by_role("button", name="Crea la passkey").click()
    expect(foglio).to_contain_text("la passkey per questo indirizzo è pronta")
    inviata = next(c for v, c in pg.chiamate if v == "passkey/verifica")
    assert inviata["sfida"] == "s" * 22 and inviata["credenziale"]["response"]["attestationObject"]
    ctx.close()


def test_arrivo_con_un_codice_scaduto(browser, base):
    ctx, pg = pagina(browser, base, scaduto=True)
    pg.goto(base + "/index.html#trasloco=" + CODICE)
    expect(pg.locator("#conto-d")).to_contain_text("scaduto")
    assert "trasloco" not in pg.url
    ctx.close()


def test_una_passkey_in_piu_dal_menu(browser, base):
    ctx, pg = pagina(browser, base, dentro=True)
    pg.goto(base + "/index.html")
    apri_menu(pg)
    pg.get_by_role("button", name="Aggiungi una passkey").click()
    expect(pg.locator(".toast, #toast, [role=status]").filter(has_text="passkey")).to_be_visible()
    assert any(v == "passkey/verifica" for v, _ in pg.chiamate)
    ctx.close()


def test_l_arrivo_con_il_codice_non_e_una_visita(browser, base):
    # una pagina normale si conta; quella dell'arrivo no: è il passaggio dell'account, prima ancora di entrare
    ctx, pg = pagina(browser, base)
    pg.goto(base + "/index.html")
    pg.wait_for_timeout(800)
    assert any(v == "visita" for v, _ in pg.chiamate)
    ctx.close()
    ctx, pg = pagina(browser, base)
    pg.goto(base + "/#trasloco=" + CODICE)
    expect(pg.locator("#conto-d")).to_contain_text("Riccardo")
    pg.wait_for_timeout(800)
    assert not any(v == "visita" for v, _ in pg.chiamate)
    ctx.close()
