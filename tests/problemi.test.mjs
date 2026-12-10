// I problemi del gestionale: un errore già sistemato si toglie dall'elenco con «Risolto» (se si ripresenta, torna);
// gli orari riprovano dopo una pausa quando GitHub risponde con un guasto passeggero (502, 503...).
// Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";
import { nuovaPasskey, crea } from "./aiuti/passkey.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;
const orari = await import("../worker/orari.js");

const SITO = "https://gericonews.com";
const env = { DB: d1(), ASSETS: { fetch: () => new Response("pagina") }, STATS_SALT: "prova" };
let ip = 0;
async function chiama(metodo, via, corpo, cookie) {
  const h = { "CF-Connecting-IP": "10.4.0." + (++ip % 250), Origin: SITO, "User-Agent": "Mozilla/5.0 Chrome/131" };
  if (corpo !== undefined) h["Content-Type"] = "application/json";
  if (cookie) h.Cookie = cookie;
  const r = await worker.fetch(new Request(SITO + "/api/" + via, { method: metodo, headers: h, body: corpo === undefined ? undefined : JSON.stringify(corpo) }), env, { waitUntil() {} });
  const sc = r.headers.get("Set-Cookie") || "";
  return { stato: r.status, d: await r.json().catch(() => ({})), cookie: sc ? sc.split(";")[0] : "" };
}
async function amministratore() {
  const o = await chiama("POST", "registra/opzioni", { nome: "Riccardo" });
  const v = await chiama("POST", "registra/verifica", { sfida: o.d.sfida, credenziale: await crea(await nuovaPasskey(), o.d.publicKey, SITO) });
  env.DB.sqlite.prepare("UPDATE utenti SET admin = 1").run();
  return v.cookie;
}

test("un errore segnato come risolto sparisce dall'elenco, e torna se si ripresenta", async () => {
  const admin = await amministratore();
  const errore = { m: "Transition was skipped", f: "/assets/js/common.js", r: 12, p: "prima-pagina" };
  const pe = await chiama("POST", "errore", errore); assert.ok(pe.stato < 300, String(pe.stato));
  let d = (await chiama("GET", "admin/dati", undefined, admin)).d;
  const e = d.errori.find((x) => x.messaggio === "Transition was skipped");
  assert.ok(e && e.firma, JSON.stringify(d.errori));
  // chi non è amministratore non può
  const io = await chiama("POST", "registra/opzioni", { nome: "Bruno" });
  const altro = (await chiama("POST", "registra/verifica", { sfida: io.d.sfida, credenziale: await crea(await nuovaPasskey(), io.d.publicKey, SITO) })).cookie;
  assert.equal((await chiama("POST", "admin/errore", { firma: e.firma, azione: "risolto" }, altro)).stato, 404); // il gestionale non si fa vedere
  assert.equal((await chiama("POST", "admin/errore", { firma: e.firma, azione: "risolto" }, admin)).stato, 200);
  d = (await chiama("GET", "admin/dati", undefined, admin)).d;
  assert.ok(!d.errori.some((x) => x.firma === e.firma));
  await chiama("POST", "errore", errore);
  d = (await chiama("GET", "admin/dati", undefined, admin)).d;
  assert.equal(d.errori.find((x) => x.firma === e.firma).n, 1);
  assert.equal((await chiama("POST", "admin/errore", { firma: "", azione: "risolto" }, admin)).stato, 400);
});

test("gli orari riprovano dopo una pausa quando GitHub ha un guasto passeggero", async () => {
  const risposte = [502, 503, 204], viste = [], note = [];
  const prima = globalThis.fetch;
  globalThis.fetch = async () => { viste.push(Date.now()); return new Response(null, { status: risposte[viste.length - 1] }); };
  orari.PAUSE.splice(0, orari.PAUSE.length, 30, 60);
  try {
    const ms = Date.UTC(2026, 11, 10, 18, 30); // il giro delle chiusure
    const da = orari.daAvviare(ms);
    assert.ok(da.length >= 1, "nessun workflow a quest'ora: scegliere un'altra ora per la prova");
    const fatti = await orari.avvia({ GITHUB_AVVIO: "x" }, ms, async (m) => note.push(m));
    assert.equal(fatti[0].esito, "ok");
    assert.equal(note.length, 0);
    assert.ok(viste[1] - viste[0] >= 25 && viste[2] - viste[1] >= 55, JSON.stringify(viste.map((t) => t - viste[0])));
  } finally { globalThis.fetch = prima; }
});
