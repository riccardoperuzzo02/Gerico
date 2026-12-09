// Entrare su un altro dispositivo con un codice (per i computer dove il QR delle passkey non funziona, per esempio senza
// Bluetooth): sul Worker vero, con il D1 finto sopra SQLite. Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";
import { nuovaPasskey, crea } from "./aiuti/passkey.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;

const SITO = "https://gericonews.com";
const env = { DB: d1(), ASSETS: { fetch: () => new Response("pagina") }, STATS_SALT: "prova" };
let ip = 0;

async function chiama(metodo, via, corpo, cookie, sito = SITO) {
  const h = { "CF-Connecting-IP": "10.2.0." + (++ip % 250), Origin: sito };
  if (corpo !== undefined) h["Content-Type"] = "application/json";
  if (cookie) h.Cookie = cookie;
  const r = await worker.fetch(new Request(SITO + "/api/" + via, { method: metodo, headers: h, body: corpo === undefined ? undefined : JSON.stringify(corpo) }), env, { waitUntil() {} });
  const sc = r.headers.get("Set-Cookie") || "";
  return { stato: r.status, d: await r.json().catch(() => ({})), cookie: sc ? sc.split(";")[0] : "" };
}
async function iscritto(nome) {
  const o = await chiama("POST", "registra/opzioni", { nome });
  const pk = await nuovaPasskey();
  const v = await chiama("POST", "registra/verifica", { sfida: o.d.sfida, credenziale: await crea(pk, o.d.publicKey, SITO) });
  assert.equal(v.stato, 200);
  return { cookie: v.cookie, id: env.DB.sqlite.prepare("SELECT id FROM utenti WHERE nome = ?").get(nome).id };
}
const FORMA = /^[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}$/;

test("chi è dentro chiede un codice, e chi non è dentro non può", async () => {
  assert.equal((await chiama("POST", "codice", {})).stato, 401);
  const u = await iscritto("Anna");
  const r = await chiama("POST", "codice", {}, u.cookie);
  assert.equal(r.stato, 200, JSON.stringify(r.d));
  assert.match(r.d.codice, FORMA);
  assert.equal(r.d.minuti, 5);
  // salvato solo come hash
  const righe = env.DB.sqlite.prepare("SELECT id FROM sfide WHERE tipo = 'codice'").all();
  assert.ok(righe.length >= 1 && righe.every((x) => /^[0-9a-f]{64}$/.test(x.id)));
});

test("con il codice, scritto anche in minuscolo e senza trattino, si entra nello stesso account, una volta sola", async () => {
  const u = await iscritto("Riccardo");
  env.DB.sqlite.prepare("UPDATE utenti SET admin = 1 WHERE id = ?").run(u.id);
  const { d } = await chiama("POST", "codice", {}, u.cookie);
  const scritto = " " + d.codice.replace("-", "").toLowerCase() + " ";
  const e = await chiama("POST", "codice/usa", { codice: scritto });
  assert.equal(e.stato, 200, JSON.stringify(e.d));
  assert.equal(e.d.utente.nome, "Riccardo");
  assert.equal(e.d.utente.admin, true);
  assert.match(e.cookie, /^__Host-gerico_s=[A-Za-z0-9_-]{43}$/);
  assert.notEqual(e.cookie, u.cookie);
  assert.equal((await chiama("GET", "io", undefined, e.cookie)).d.utente.nome, "Riccardo");
  const di_nuovo = await chiama("POST", "codice/usa", { codice: d.codice });
  assert.equal(di_nuovo.stato, 400);
  assert.equal(di_nuovo.d.errore, "codice-scaduto");
});

test("un codice scaduto, inventato o storto non apre niente", async () => {
  const u = await iscritto("Bruno");
  const { d } = await chiama("POST", "codice", {}, u.cookie);
  for (const c of ["ABCD-EFGH", "corto", "", 12345678, "ABCD-EFG1"]) {
    const r = await chiama("POST", "codice/usa", { codice: c });
    assert.equal(r.stato, 400, String(c));
    assert.equal(r.d.errore, "codice-scaduto");
    assert.equal(r.cookie, "");
  }
  env.DB.sqlite.prepare("UPDATE sfide SET scade = 0 WHERE tipo = 'codice'").run();
  assert.equal((await chiama("POST", "codice/usa", { codice: d.codice })).d.errore, "codice-scaduto");
});

test("i tentativi sono pochi: dopo 10 al minuto dallo stesso posto si aspetta", async () => {
  const fissa = "10.9.9.9";
  let ultimo;
  for (let i = 0; i < 12; i++) {
    const r = await worker.fetch(new Request(SITO + "/api/codice/usa", { method: "POST", headers: { "CF-Connecting-IP": fissa, Origin: SITO, "Content-Type": "application/json" }, body: JSON.stringify({ codice: "ABCD-EFGH" }) }), env, { waitUntil() {} });
    ultimo = r.status;
  }
  assert.equal(ultimo, 429);
});

test("da un altro sito il codice non si chiede e non si usa", async () => {
  const u = await iscritto("Carla");
  assert.equal((await chiama("POST", "codice", {}, u.cookie, "https://altro.example")).stato, 403);
  assert.equal((await chiama("POST", "codice/usa", { codice: "ABCD-EFGH" }, undefined, "https://altro.example")).stato, 403);
});
