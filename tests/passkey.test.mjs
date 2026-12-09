// Le passkey dell'account su gericonews.com, sul Worker vero: D1 finto sopra SQLite, passkey finte con WebCrypto.
// Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";
import { nuovaPasskey, crea, firma } from "./aiuti/passkey.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;

const SITO = "https://gericonews.com";
const env = { DB: d1(), ASSETS: { fetch: () => new Response("pagina") }, STATS_SALT: "prova" };
let ip = 0;

// una chiamata come la fa la pagina: stessa origine, il cookie dell'accesso se c'è, un indirizzo IP diverso ogni volta
async function chiama(metodo, via, corpo, cookie) {
  const h = { "CF-Connecting-IP": "10.0.0." + (++ip % 250), Origin: SITO };
  if (corpo !== undefined) h["Content-Type"] = "application/json";
  if (cookie) h.Cookie = cookie;
  const r = await worker.fetch(new Request(SITO + "/api/" + via, { method: metodo, headers: h, body: corpo === undefined ? undefined : JSON.stringify(corpo) }), env, { waitUntil() {} });
  const sc = r.headers.get("Set-Cookie") || "";
  return { stato: r.status, d: await r.json().catch(() => ({})), cookie: sc ? sc.split(";")[0] : "" };
}

// un account vero, creato con la passkey come dalla pagina
async function iscritto(nome) {
  const o = await chiama("POST", "registra/opzioni", { nome });
  assert.equal(o.stato, 200);
  const pk = await nuovaPasskey();
  const v = await chiama("POST", "registra/verifica", { sfida: o.d.sfida, credenziale: await crea(pk, o.d.publicKey, SITO) });
  assert.equal(v.stato, 200);
  const id = env.DB.sqlite.prepare("SELECT id FROM utenti WHERE nome = ?").get(nome).id;
  return { cookie: v.cookie, pk, id };
}

test("il passaggio dal vecchio indirizzo non c'è più", async () => {
  const u = await iscritto("Anna");
  assert.equal((await chiama("POST", "trasloco", {}, u.cookie)).stato, 404);
  assert.equal((await chiama("POST", "trasloco/usa", { codice: "A".repeat(43), conferma: true })).stato, 404);
});

test("chi è dentro aggiunge una passkey e con quella rientra, amministratore come prima", async () => {
  const u = await iscritto("Riccardo");
  env.DB.sqlite.prepare("UPDATE utenti SET admin = 1 WHERE id = ?").run(u.id);
  const o = await chiama("POST", "passkey/opzioni", {}, u.cookie);
  assert.equal(o.stato, 200);
  assert.equal(o.d.publicKey.rp.id, "gericonews.com");
  assert.equal(o.d.publicKey.user.id, u.id);
  assert.ok(o.d.publicKey.excludeCredentials.some((x) => x.id === Buffer.from(u.pk.id).toString("base64url")));
  const pk = await nuovaPasskey();
  const v = await chiama("POST", "passkey/verifica", { sfida: o.d.sfida, credenziale: await crea(pk, o.d.publicKey, SITO) }, u.cookie);
  assert.equal(v.stato, 200, JSON.stringify(v.d));
  assert.equal(env.DB.sqlite.prepare("SELECT COUNT(*) AS n FROM credenziali WHERE utente = ?").get(u.id).n, 2);
  const a = await chiama("POST", "accedi/opzioni", {});
  const dentro = await chiama("POST", "accedi/verifica", { sfida: a.d.sfida, credenziale: await firma(pk, a.d.publicKey, SITO, u.id) });
  assert.equal(dentro.stato, 200, JSON.stringify(dentro.d));
  assert.equal(dentro.d.utente.nome, "Riccardo");
  assert.equal(dentro.d.utente.admin, true);
});

test("una passkey in più si aggiunge solo all'account di chi è dentro", async () => {
  assert.equal((await chiama("POST", "passkey/opzioni", {})).stato, 401);
  const a = await iscritto("Elena"), b = await iscritto("Franco");
  const o = await chiama("POST", "passkey/opzioni", {}, a.cookie);
  const pk = await nuovaPasskey();
  // la sfida di Elena usata da Franco
  const v = await chiama("POST", "passkey/verifica", { sfida: o.d.sfida, credenziale: await crea(pk, o.d.publicKey, SITO) }, b.cookie);
  assert.equal(v.stato, 400);
  assert.equal(env.DB.sqlite.prepare("SELECT COUNT(*) AS n FROM credenziali WHERE utente = ?").get(b.id).n, 1);
});
