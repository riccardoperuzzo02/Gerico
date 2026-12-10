// Il database si prepara (migrazioni di schema.sql) una volta per processo, ma nessuna richiesta aspetta il lavoro di
// un'altra: su Cloudflare una promessa nata in una richiesta che finisce (chi legge chiude la pagina) non si risolve più,
// e chi la aspetta resta appeso («This promise was created by a request that has since ended»).
// Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
// un modulo nuovo, con lo stato di un processo appena avviato
const worker = (await import("../worker/index.js?schema-" + Date.now())).default;

const SITO = "https://gericonews.com";
const ASSETS = { fetch: () => new Response("pagina") };
const visita = (env) => worker.fetch(new Request(SITO + "/api/visita", {
  method: "POST",
  headers: { "CF-Connecting-IP": "10.3.0.1", Origin: SITO, "Content-Type": "text/plain", "User-Agent": "Mozilla/5.0 Chrome/131" },
  body: JSON.stringify({ p: "prima-pagina", c: "IT", l: "it", d: "computer" })
}), env, { waitUntil() {} });

// un database che non risponde mai: la richiesta interrotta a metà
const appeso = () => { const mai = new Promise(() => {}); const s = { bind: () => s, first: () => mai, all: () => mai, run: () => mai }; return { prepare: () => s, batch: () => mai }; };

test("una richiesta rimasta a metà mentre prepara il database non blocca le altre", async () => {
  visita({ DB: appeso(), ASSETS, STATS_SALT: "prova" }); // parte e non finisce
  const db = d1();
  const r = await Promise.race([visita({ DB: db, ASSETS, STATS_SALT: "prova" }), new Promise((ok) => setTimeout(() => ok("appesa"), 2000))]);
  assert.notEqual(r, "appesa", "la seconda richiesta aspetta la prima");
  assert.ok(r.status < 300, String(r.status));
  assert.equal(db.sqlite.prepare("SELECT SUM(n) AS n FROM visite").get().n, 1);
});

test("due richieste che preparano insieme lo stesso database vanno a buon fine tutte e due", async () => {
  const w = (await import("../worker/index.js?schema2-" + Date.now())).default;
  const db = d1(), env = { DB: db, ASSETS, STATS_SALT: "prova" };
  const una = () => w.fetch(new Request(SITO + "/api/visita", { method: "POST", headers: { "CF-Connecting-IP": "10.3.0.2", Origin: SITO, "Content-Type": "text/plain", "User-Agent": "Mozilla/5.0 Chrome/131" }, body: JSON.stringify({ p: "prima-pagina", c: "IT", l: "it", d: "computer" }) }), env, { waitUntil() {} });
  const [a, b] = await Promise.all([una(), una()]);
  assert.ok(a.status < 300 && b.status < 300, a.status + " " + b.status);
  assert.equal(db.sqlite.prepare("SELECT SUM(n) AS n FROM visite").get().n, 2);
});
