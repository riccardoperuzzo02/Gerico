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


def pagina(browser, base, dentro=False, mail=False):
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
            return route.fulfill(json={"attivo": True, "utente": UTENTE if dentro else None, "mail": mail})
        if via == "registra/verifica":
            return route.fulfill(json={"utente": dict(UTENTE, nome="Gaia", admin=False)})
        if via == "mail/iscrivi":
            return route.fulfill(json={"fatto": True})
        if via in ("passkey/opzioni", "registra/opzioni"):
            return route.fulfill(json={"sfida": "s" * 22, "publicKey": {
                "challenge": "Y2hhbGxlbmdlLWRpLXByb3ZhLWRpLXRyZW50YWR1ZQ", "rp": {"name": "GERICO", "id": "localhost"},
                "user": {"id": "dXRlbnRlLWRpLXByb3Zh", "name": "Riccardo", "displayName": "Riccardo"},
                "pubKeyCredParams": [{"type": "public-key", "alg": -7}], "timeout": 60000, "attestation": "none", "excludeCredentials": [],
                "authenticatorSelection": {"residentKey": "required", "requireResidentKey": True, "userVerification": "required"}}})
        if via == "passkey/verifica":
            return route.fulfill(json={"aggiunta": True})
        if via == "codice":
            return route.fulfill(json={"codice": "ABCD-EF23", "minuti": 5})
        if via == "codice/usa":
            if re.sub(r"[\s-]", "", (corpo or {}).get("codice", "")).upper() == "ABCDEF23":
                return route.fulfill(json={"utente": UTENTE})
            return route.fulfill(status=400, json={"errore": "codice-scaduto"})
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
    # dal 21 dicembre le voci che servono di rado stanno sotto «Gestisci l'account»
    pg.get_by_role("button", name="Gestisci l'account").click()
    pg.get_by_role("button", name="Aggiungi una passkey").click()
    expect(pg.locator(".toast, #toast, [role=status]").filter(has_text="passkey")).to_be_visible()
    assert any(v == "passkey/verifica" for v, _ in pg.chiamate)
    ctx.close()


def test_il_menu_non_porta_piu_l_account_altrove(browser, base):
    ctx, pg = pagina(browser, base, dentro=True)
    pg.goto(base + "/index.html")
    apri_menu(pg)
    pg.get_by_role("button", name="Gestisci l'account").click()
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


def test_dal_telefono_il_codice_per_un_altro_dispositivo(browser, base):
    ctx, pg = pagina(browser, base, dentro=True)
    pg.goto(base + "/index.html")
    apri_menu(pg)
    pg.get_by_role("button", name="Entra su un altro dispositivo").click()
    foglio = pg.locator("#conto-d")
    expect(foglio).to_contain_text("ABCD-EF23")
    expect(foglio).to_contain_text("5 minuti")
    pg.set_viewport_size({"width": 320, "height": 640})
    pg.wait_for_timeout(300)
    assert pg.evaluate("() => { const d = document.querySelector('#conto-d'); return d.scrollWidth <= d.clientWidth && document.documentElement.scrollWidth <= 320; }")
    ctx.close()


def test_sul_computer_si_entra_con_il_codice(browser, base):
    ctx, pg = pagina(browser, base)
    pg.goto(base + "/index.html")
    apri_menu(pg)
    pg.get_by_role("button", name="Entra con un codice").click()
    foglio = pg.locator("#conto-d")
    campo = foglio.get_by_label("Il codice")
    # sta nello schermo anche sul telefono più stretto
    pg.set_viewport_size({"width": 320, "height": 640})
    pg.wait_for_timeout(300)
    assert pg.evaluate("() => { const d = document.querySelector('#conto-d'); return d.scrollWidth <= d.clientWidth && document.documentElement.scrollWidth <= 320; }")
    # un codice sbagliato: l'errore si legge, il campo resta
    campo.fill("zzzz-zzzz")
    foglio.get_by_role("button", name="Entra", exact=True).click()
    expect(foglio.locator(".conto-err")).to_contain_text("scaduto")
    campo.fill("abcd ef23")
    foglio.get_by_role("button", name="Entra", exact=True).click()
    expect(pg.locator(".toast").filter(has_text="Riccardo")).to_be_visible()
    assert ("codice/usa", {"codice": "abcd ef23"}) in pg.chiamate
    ctx.close()


def test_entra_con_un_codice_c_e_anche_senza_passkey(browser, base):
    # il computer aziendale può avere un browser che non sa usare le passkey: il codice serve proprio lì
    ctx, pg = pagina(browser, base)
    pg.add_init_script("try{delete window.PublicKeyCredential; window.PublicKeyCredential = undefined;}catch(e){}")
    pg.goto(base + "/index.html")
    apri_menu(pg)
    expect(pg.get_by_role("button", name="Entra con un codice")).to_be_visible()
    ctx.close()


def test_chi_crea_l_account_puo_chiedere_anche_la_mail_della_domenica(browser, base):
    """la casella c'è solo se la mail parte davvero, non è spuntata, e senza di lei l'email dell'account non serve a scrivere"""
    for mail, spunta, email in ((True, True, "gaia@example.com"), (True, False, "gaia@example.com"), (False, False, "")):
        ctx, pg = pagina(browser, base, mail=mail)
        pg.goto(base + "/index.html")
        pg.wait_for_function("() => sessionStorage.getItem('gerico.mail') === " + ("'1'" if mail else "'0'") + " || !" + str(mail).lower(), timeout=8000)
        apri_menu(pg)
        pg.get_by_role("button", name="Crea l'account").first.click()
        foglio = pg.locator("#conto-d")
        casella = foglio.get_by_label(re.compile("mail della domenica"))
        expect(casella).to_have_count(1 if mail else 0)
        foglio.locator("input[name=nome]").fill("Gaia")
        if mail:
            expect(casella).not_to_be_checked()
        if spunta:
            casella.check()
            foglio.get_by_role("button", name="Crea l'account con una passkey").click()
            expect(foglio.locator(".conto-err")).to_contain_text("email")
        foglio.locator("input[name=email]").fill(email)
        foglio.get_by_role("button", name="Crea l'account con una passkey").click()
        for _ in range(60):
            if any(v == "registra/verifica" for v, _c in pg.chiamate):
                break
            pg.wait_for_timeout(100)
        pg.wait_for_timeout(400)
        inviate = [c for v, c in pg.chiamate if v == "mail/iscrivi"]
        assert inviate == ([{"email": email, "l": "it", "da": "account"}] if spunta else []), (mail, spunta)
        ctx.close()
