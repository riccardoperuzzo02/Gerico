// Il passaggio degli account dal vecchio indirizzo (gerico.financialnews.workers.dev) a gericonews.com, sul Worker vero:
// D1 finto sopra SQLite, passkey finte con WebCrypto. Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";
import { nuovaPasskey, crea, firma } from "./aiuti/passkey.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;

const VECCHIO = "https://gerico.financialnews.workers.dev", NUOVO = "https://gericonews.com";
const env = { DB: d1(), ASSETS: { fetch: () => new Response("pagina") }, STATS_SALT: "prova" };
let ip = 0;

// una chiamata come la fa la pagina: stessa origine, il cookie dell'accesso se c'è, un indirizzo IP diverso ogni volta
// (i limiti dei tentativi non c'entrano con queste prove)
async function chiama(sito, metodo, via, corpo, cookie) {
  const h = { "CF-Connecting-IP": "10.0.0." + (++ip % 250), Origin: sito };
  if (corpo !== undefined) h["Content-Type"] = "application/json";
  if (cookie) h.Cookie = cookie;
  const r = await worker.fetch(new Request(sito + "/api/" + via, { method: metodo, headers: h, body: corpo === undefined ? undefined : JSON.stringify(corpo) }), env, { waitUntil() {} });
  const sc = r.headers.get("Set-Cookie") || "";
  return { stato: r.status, d: await r.json(), cookie: sc ? sc.split(";")[0] : "" };
}

// un account vero sul vecchio indirizzo, creato con la passkey come dalla pagina
async function iscritto(nome) {
  const o = await chiama(VECCHIO, "POST", "registra/opzioni", { nome });
  assert.equal(o.stato, 200);
  const pk = await nuovaPasskey();
  const v = await chiama(VECCHIO, "POST", "registra/verifica", { sfida: o.d.sfida, credenziale: await crea(pk, o.d.publicKey, VECCHIO) });
  assert.equal(v.stato, 200);
  const id = env.DB.sqlite.prepare("SELECT id FROM utenti WHERE nome = ?").get(nome).id;
  return { cookie: v.cookie, pk, id };
}
async function codiceDi(u) {
  const r = await chiama(VECCHIO, "POST", "trasloco", {}, u.cookie);
  assert.equal(r.stato, 200, JSON.stringify(r.d));
  const m = /^https:\/\/gericonews\.com\/#trasloco=([A-Za-z0-9_-]{43})$/.exec(r.d.url);
  assert.ok(m, r.d.url);
  return m[1];
}

test("dal vecchio indirizzo un account prende un codice per il dominio nuovo", async () => {
  const u = await iscritto("Anna");
  await codiceDi(u);
  // il codice si salva solo come hash
  const righe = env.DB.sqlite.prepare("SELECT id, dati FROM sfide WHERE tipo = 'trasloco'").all();
  assert.ok(righe.length >= 1 && righe.every((x) => /^[0-9a-f]{64}$/.test(x.id)));
});

test("senza accesso, o sul dominio nuovo, il codice non si dà", async () => {
  assert.equal((await chiama(VECCHIO, "POST", "trasloco", {})).stato, 401);
  const u = await iscritto("Bruno");
  const c = await codiceDi(u);
  const qui = await chiama(NUOVO, "POST", "trasloco/usa", { codice: c, conferma: true });
  assert.equal((await chiama(NUOVO, "POST", "trasloco", {}, qui.cookie)).d.errore, "gia-qui");
});

test("sul dominio nuovo il codice mostra il nome, poi diventa l'accesso allo stesso account, una volta sola", async () => {
  const u = await iscritto("Carla");
  const c = await codiceDi(u);
  const vedi = await chiama(NUOVO, "POST", "trasloco/usa", { codice: c });
  assert.equal(vedi.stato, 200);
  assert.deepEqual(vedi.d, { nome: "Carla" });
  assert.equal(vedi.cookie, "");
  const usa = await chiama(NUOVO, "POST", "trasloco/usa", { codice: c, conferma: true });
  assert.equal(usa.stato, 200);
  assert.equal(usa.d.utente.nome, "Carla");
  assert.match(usa.cookie, /^__Host-gerico_s=[A-Za-z0-9_-]{43}$/);
  const io = await chiama(NUOVO, "GET", "io", undefined, usa.cookie);
  assert.equal(io.d.utente.nome, "Carla");
  // una seconda volta no
  const di_nuovo = await chiama(NUOVO, "POST", "trasloco/usa", { codice: c, conferma: true });
  assert.equal(di_nuovo.stato, 400);
  assert.equal(di_nuovo.d.errore, "trasloco-scaduto");
});

test("un codice scaduto, inventato o portato sul vecchio indirizzo non apre niente", async () => {
  const u = await iscritto("Dario");
  const c = await codiceDi(u);
  assert.equal((await chiama(VECCHIO, "POST", "trasloco/usa", { codice: c, conferma: true })).stato, 404);
  assert.equal((await chiama(NUOVO, "POST", "trasloco/usa", { codice: "x".repeat(43), conferma: true })).d.errore, "trasloco-scaduto");
  assert.equal((await chiama(NUOVO, "POST", "trasloco/usa", { codice: "corto", conferma: true })).d.errore, "trasloco-scaduto");
  env.DB.sqlite.prepare("UPDATE sfide SET scade = 0 WHERE tipo = 'trasloco'").run();
  assert.equal((await chiama(NUOVO, "POST", "trasloco/usa", { codice: c, conferma: true })).d.errore, "trasloco-scaduto");
});

test("dopo il passaggio l'account crea la passkey del dominio nuovo e con quella rientra, amministratore come prima", async () => {
  const u = await iscritto("Riccardo");
  env.DB.sqlite.prepare("UPDATE utenti SET admin = 1 WHERE id = ?").run(u.id);
  const usa = await chiama(NUOVO, "POST", "trasloco/usa", { codice: await codiceDi(u), conferma: true });
  assert.equal(usa.d.utente.admin, true);
  // la passkey nuova: per gericonews.com, legata allo stesso account
  const o = await chiama(NUOVO, "POST", "passkey/opzioni", {}, usa.cookie);
  assert.equal(o.stato, 200);
  assert.equal(o.d.publicKey.rp.id, "gericonews.com");
  assert.equal(o.d.publicKey.user.id, u.id);
  assert.ok(o.d.publicKey.excludeCredentials.some((x) => x.id === Buffer.from(u.pk.id).toString("base64url")));
  const pk = await nuovaPasskey();
  const v = await chiama(NUOVO, "POST", "passkey/verifica", { sfida: o.d.sfida, credenziale: await crea(pk, o.d.publicKey, NUOVO) }, usa.cookie);
  assert.equal(v.stato, 200, JSON.stringify(v.d));
  assert.equal(env.DB.sqlite.prepare("SELECT COUNT(*) AS n FROM credenziali WHERE utente = ?").get(u.id).n, 2);
  // rientro da un altro browser sul dominio nuovo, con la passkey nuova
  const a = await chiama(NUOVO, "POST", "accedi/opzioni", {});
  const dentro = await chiama(NUOVO, "POST", "accedi/verifica", { sfida: a.d.sfida, credenziale: await firma(pk, a.d.publicKey, NUOVO, u.id) });
  assert.equal(dentro.stato, 200, JSON.stringify(dentro.d));
  assert.equal(dentro.d.utente.nome, "Riccardo");
  assert.equal(dentro.d.utente.admin, true);
  // e la passkey vecchia continua a valere sul vecchio indirizzo
  const av = await chiama(VECCHIO, "POST", "accedi/opzioni", {});
  assert.equal((await chiama(VECCHIO, "POST", "accedi/verifica", { sfida: av.d.sfida, credenziale: await firma(u.pk, av.d.publicKey, VECCHIO, u.id) })).stato, 200);
});

test("una passkey in più si aggiunge solo all'account di chi è dentro", async () => {
  assert.equal((await chiama(NUOVO, "POST", "passkey/opzioni", {})).stato, 401);
  const a = await iscritto("Elena"), b = await iscritto("Franco");
  const o = await chiama(VECCHIO, "POST", "passkey/opzioni", {}, a.cookie);
  const pk = await nuovaPasskey();
  // la sfida di Elena usata da Franco
  const v = await chiama(VECCHIO, "POST", "passkey/verifica", { sfida: o.d.sfida, credenziale: await crea(pk, o.d.publicKey, VECCHIO) }, b.cookie);
  assert.equal(v.stato, 400);
  assert.equal(env.DB.sqlite.prepare("SELECT COUNT(*) AS n FROM credenziali WHERE utente = ?").get(b.id).n, 1);
});
