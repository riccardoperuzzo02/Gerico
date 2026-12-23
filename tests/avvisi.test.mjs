// L'avviso del mattino: chi lo attiva, quando parte, cosa si manda ai servizi dei browser (finti) e chi si toglie da solo.
// Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js?avvisi")).default;

const SITO = "https://gericonews.com";
const MATTINA = Date.UTC(2026, 11, 24, 6, 40); // giovedì 24 dicembre 2026, 7:40 a Roma
const APPLE = "https://web.push.apple.com/", GOOGLE = "https://fcm.googleapis.com/fcm/send/";
let mandati = [], risposta = () => 201, giornoEdizione = "2026-12-24";
globalThis.fetch = async (url, init) => {
  if (String(url).startsWith("https://api.github.com/")) return new Response(null, { status: 204 });
  mandati.push({ url: String(url), metodo: init.method, h: new Headers(init.headers), corpo: init.body });
  return new Response("{}", { status: risposta(String(url)) });
};
const ASSETS = { fetch: async () => new Response(JSON.stringify({ giorno: giornoEdizione, it: { t: "Titolo", b: "" } })) };
const DB = d1();
const nuovoEnv = () => {
  for (const x of ["avvisi", "limiti", "errori"]) { try { DB.sqlite.exec("DELETE FROM " + x); } catch (e) { /* non ancora creata */ } }
  mandati = []; risposta = () => 201; giornoEdizione = "2026-12-24";
  return { DB, ASSETS, STATS_SALT: "prova" };
};
let n = 0;
const chiedi = async (env, metodo, via, corpo, origine = SITO) => {
  const attese = [];
  const r = await worker.fetch(new Request(SITO + via, { method: metodo, body: corpo && JSON.stringify(corpo),
    headers: Object.assign({ "CF-Connecting-IP": "10.8.0." + (++n % 250) }, origine ? { Origin: origine } : {}) }), env, { waitUntil: (p) => attese.push(p) });
  await Promise.all(attese);
  return r;
};
const minuto = async (env, ms = MATTINA) => {
  const attese = [];
  await worker.scheduled({ scheduledTime: ms, cron: "* * * * *" }, env, { waitUntil: (p) => attese.push(p) });
  await Promise.all(attese);
};
const metti = (e, ultimo = "2026-12-23") => DB.sqlite.prepare("INSERT INTO avvisi (endpoint, creata, ultimo) VALUES (?, 1, ?)").run(e, ultimo);
const righe = () => DB.sqlite.prepare("SELECT endpoint, ultimo FROM avvisi ORDER BY endpoint").all().map((x) => ({ ...x }));
const daB64 = (s) => Uint8Array.from(Buffer.from(s, "base64url"));

test("chi attiva gli avvisi ne riceve subito uno, firmato con la chiave che il browser conosce", async () => {
  const env = nuovoEnv();
  const { k } = await (await chiedi(env, "GET", "/api/avvisi")).json();
  assert.equal(daB64(k).length, 65);
  assert.equal((await chiedi(env, "POST", "/api/avvisi", { e: APPLE + "abc" })).status, 200);
  assert.equal(righe().length, 1);
  assert.equal(mandati.length, 1);
  const m = mandati[0], [, t, k2] = /^vapid t=([^,]+), k=(.+)$/.exec(m.h.get("Authorization"));
  assert.equal(m.url, APPLE + "abc");
  assert.equal(m.corpo, undefined);
  assert.ok(Number(m.h.get("TTL")) > 0);
  assert.equal(k2, k);
  const [testa, dati, firma] = t.split("."), d = JSON.parse(Buffer.from(dati, "base64url"));
  assert.equal(d.aud, "https://web.push.apple.com");
  assert.match(d.sub, /^https:/);
  assert.ok(d.exp * 1000 > Date.now() && d.exp * 1000 < Date.now() + 864e5);
  const pub = await crypto.subtle.importKey("raw", daB64(k), { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
  assert.ok(await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, pub, daB64(firma), Buffer.from(testa + "." + dati)));
  // la chiave resta quella: se cambiasse, gli avvisi già attivi non arriverebbero più
  assert.equal((await (await chiedi(env, "GET", "/api/avvisi")).json()).k, k);
});

test("chi si riscrive da solo, o due volte, non riceve un altro avviso", async () => {
  const env = nuovoEnv();
  await chiedi(env, "POST", "/api/avvisi", { e: APPLE + "z", zitto: true });
  await chiedi(env, "POST", "/api/avvisi", { e: APPLE + "z" });
  assert.equal(righe().length, 1);
  assert.equal(mandati.length, 0);
});

test("si accettano solo gli indirizzi dei servizi dei browser, e solo dalle pagine di GERICO", async () => {
  const env = nuovoEnv();
  for (const e of ["http://web.push.apple.com/x", "https://esempio.it/x", "https://push.apple.com.esempio.it/x", "https://u:p@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "", 5, GOOGLE + "a".repeat(1600)])
    assert.equal((await chiedi(env, "POST", "/api/avvisi", { e })).status, 400, String(e).slice(0, 60));
  assert.equal((await chiedi(env, "POST", "/api/avvisi", { e: APPLE + "x" }, "https://altro.it")).status, 403);
  assert.equal(righe().length + mandati.length, 0);
});

test("l'avviso parte dalle 7:40 di Roma, una volta sola, quando l'edizione di oggi è uscita", async () => {
  const env = nuovoEnv();
  metti(APPLE + "a"); metti(GOOGLE + "b");
  await minuto(env, MATTINA - 60000);
  assert.equal(mandati.length, 0, "prima delle 7:40");
  giornoEdizione = "2026-12-23";
  await minuto(env);
  assert.equal(mandati.length, 0, "l'edizione è ancora quella di ieri");
  giornoEdizione = "2026-12-24";
  await minuto(env, MATTINA + 5 * 60000);
  assert.equal(mandati.length, 2);
  await minuto(env, MATTINA + 6 * 60000);
  assert.equal(mandati.length, 2, "una volta sola");
  assert.ok(righe().every((x) => x.ultimo === "2026-12-24"));
  nuovoEnv(); metti(APPLE + "a");
  await minuto(env, MATTINA + 4 * 3600000);
  assert.equal(mandati.length, 0, "a metà mattina non è più l'avviso del mattino");
});

test("con tanti iscritti si continua il minuto dopo, sotto il limite di richieste del Worker", async () => {
  const env = nuovoEnv();
  for (let i = 0; i < 55; i++) metti(APPLE + i);
  await minuto(env);
  assert.equal(mandati.length, 40);
  await minuto(env, MATTINA + 60000);
  assert.equal(new Set(mandati.map((m) => m.url)).size, 55);
  assert.equal(mandati.length, 55);
});

test("chi ha tolto il permesso si cancella; un servizio fermo si riprova il minuto dopo", async () => {
  const env = nuovoEnv();
  metti(APPLE + "via"); metti(GOOGLE + "fermo");
  risposta = (u) => (u.startsWith(APPLE) ? 410 : 503);
  await minuto(env);
  assert.deepEqual(righe(), [{ endpoint: GOOGLE + "fermo", ultimo: "2026-12-23" }]);
  risposta = () => 201;
  await minuto(env, MATTINA + 60000);
  assert.equal(righe()[0].ultimo, "2026-12-24");
  assert.equal(DB.sqlite.prepare("SELECT COUNT(*) AS n FROM errori").get().n, 1, "nel gestionale resta scritto");
});

test("spegnere gli avvisi cancella l'indirizzo", async () => {
  const env = nuovoEnv();
  metti(APPLE + "a");
  assert.equal((await chiedi(env, "POST", "/api/avvisi/via", { e: APPLE + "a" })).status, 200);
  assert.equal(righe().length, 0);
});
