"""L'avviso del mattino visto da chi legge: la voce del menu, il foglio per attivarlo, la notifica che mostra sw.js.

    python3 -m pytest -q tests/test_avvisi.py -p no:cacheprovider

I servizi dei browser non si raggiungono da qui: l'iscrizione è finta, l'avviso lo consegna Chrome (DevTools) al service
worker vero. Il server è quello di test_senza_rete.py."""
import json
import re
import threading
from functools import partial
from http.server import ThreadingHTTPServer

import pytest
from playwright.sync_api import expect, sync_playwright

from test_senza_rete import CHROME, SITO, ComeCloudflare

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"
AVVISO = {"giorno": "2026-12-24", "it": {"t": "La prima notizia", "b": "La seconda"}, "en": {"t": "The first story", "b": "The second"}}
CHIAVE = "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7DkM"
# un'iscrizione finta: ricorda se c'è, e la chiave con cui è stata chiesta
FINTA = """(() => {
  const fai = () => ({ endpoint: 'https://fcm.googleapis.com/fcm/send/prova', unsubscribe: async () => { localStorage.removeItem('finta'); return true; } });
  PushManager.prototype.getSubscription = async () => localStorage.getItem('finta') ? fai() : null;
  PushManager.prototype.subscribe = async (o) => { if (!o.userVisibleOnly || new Uint8Array(o.applicationServerKey).length !== 65) throw new Error('chiave'); localStorage.setItem('finta', '1'); return fai(); };
})()"""


class Server(ComeCloudflare):
    def do_GET(self):
        if self.path.startswith("/data/avviso.json"):
            t = json.dumps(AVVISO).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(t)))
            self.end_headers()
            self.wfile.write(t)
            return
        super().do_GET()


@pytest.fixture(scope="module")
def base():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Server, directory=str(SITO)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        yield b
        b.close()


def apri(browser, base, permesso="granted", lingua="it", init="", **kw):
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, **kw)
    if permesso == "granted":
        ctx.grant_permissions(["notifications"], origin=base)
    chieste = []

    def api(r):
        q = r.request
        chieste.append((q.method, q.url.split("/api/")[1], q.post_data_json if q.method == "POST" and "avvisi" in q.url else None))
        if q.url.endswith("/api/avvisi") and q.method == "GET":
            return r.fulfill(json={"k": CHIAVE})
        return r.fulfill(json={"ok": True}) if "avvisi" in q.url else r.fulfill(status=404, body="{}")
    ctx.route("**/api/**", api)
    ctx.set_default_timeout(8000)
    pg = ctx.new_page()
    pg.add_init_script("sessionStorage.setItem('gerico.intro','1');" + (f"localStorage.setItem('gerico.lang','\"{lingua}\"');" if lingua != "it" else "") + init)
    pg.goto(base + "/glossario")
    return ctx, pg, chieste


def foglio(pg, nome="Avvisi del mattino"):
    pg.locator(".pb-i", has_text="Menu").click()
    pg.locator("dialog.menu[open]").get_by_role("button", name=nome).click()
    return pg.locator("#conto-d")


def test_si_attivano_e_si_spengono_dal_menu(browser, base):
    ctx, pg, chieste = apri(browser, base, init=FINTA)
    f = foglio(pg)
    f.get_by_role("button", name="Attiva gli avvisi").click()
    expect(f).to_contain_text("Gli avvisi sono attivi")
    assert ("POST", "avvisi", {"e": "https://fcm.googleapis.com/fcm/send/prova"}) in chieste
    pg.reload()
    f = foglio(pg)
    f.get_by_role("button", name="Spegni gli avvisi").click()
    expect(f.get_by_role("button", name="Attiva gli avvisi")).to_be_visible()
    assert ("POST", "avvisi/via", {"e": "https://fcm.googleapis.com/fcm/send/prova"}) in chieste
    ctx.close()


def test_se_il_permesso_e_negato_lo_dice(browser, base):
    ctx, pg, chieste = apri(browser, base, permesso=None, init=FINTA + ";Notification.requestPermission = async () => 'denied';")
    f = foglio(pg)
    f.get_by_role("button", name="Attiva gli avvisi").click()
    expect(f.locator(".conto-err")).to_contain_text("impostazioni")
    assert not [c for c in chieste if c[:2] == ("POST", "avvisi")]
    ctx.close()


def test_su_iphone_prima_si_aggiunge_alla_schermata_home(browser, base):
    ctx, pg, _ = apri(browser, base, permesso=None, user_agent=IPHONE, init="delete window.PushManager;")
    f = foglio(pg)
    expect(f).to_contain_text("Aggiungi alla schermata Home")
    assert f.get_by_role("button", name="Attiva gli avvisi").count() == 0
    ctx.close()


def test_dove_non_si_puo_la_voce_non_c_e(browser, base):
    ctx, pg, _ = apri(browser, base, permesso=None, init="delete window.PushManager;")
    pg.locator(".pb-i", has_text="Menu").click()
    assert pg.locator("[data-avvisi]:visible").count() == 0
    ctx.close()


def test_se_l_iscrizione_si_perde_si_rifa_da_sola_senza_avvisare(browser, base):
    ctx, pg, chieste = apri(browser, base, init=FINTA + ";localStorage.setItem('gerico.avvisi','true');")
    pg.wait_for_function("localStorage.getItem('finta') === '1'", timeout=15000)
    pg.wait_for_timeout(300)
    assert ("POST", "avvisi", {"e": "https://fcm.googleapis.com/fcm/send/prova", "zitto": True}) in chieste
    ctx.close()


@pytest.mark.parametrize("lingua", ["it", "en"])
def test_l_avviso_mostra_le_notizie_nella_lingua_di_chi_legge(browser, base, lingua):
    ctx, pg, _ = apri(browser, base, lingua=lingua, init=FINTA)
    f = foglio(pg, "Avvisi del mattino" if lingua == "it" else "Morning alerts")
    f.get_by_role("button", name=re.compile("Attiva|Turn on")).click()
    expect(f.get_by_role("button", name=re.compile("Spegni|Turn off"))).to_be_visible()
    cdp = ctx.new_cdp_session(pg)
    reg = []
    cdp.on("ServiceWorker.workerRegistrationUpdated", lambda e: reg.extend(x["registrationId"] for x in e["registrations"] if x["scopeURL"] == base + "/"))
    cdp.send("ServiceWorker.enable")
    pg.wait_for_timeout(500)
    cdp.send("ServiceWorker.deliverPushMessage", {"origin": base, "registrationId": reg[-1], "data": ""})
    n = None
    for _ in range(30):
        n = pg.evaluate("async () => (await (await navigator.serviceWorker.ready).getNotifications()).map((n) => [n.title, n.body, n.lang])")
        if n:
            break
        pg.wait_for_timeout(200)
    assert n == [[AVVISO[lingua]["t"], AVVISO[lingua]["b"], lingua]]
    ctx.close()
