// Le scritture che chiunque può fare (errori delle pagine, segnalazioni) hanno un tetto nel database: il limite per
// persona sta nella memoria di un'istanza del Worker, e le istanze sono tante. Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;
const SITO = "https://gericonews.com";
const env = { DB: d1(), ASSETS: { fetch: () => new Response("pagina") }, STATS_SALT: "prova" };
let ip = 0;
const manda = (via, corpo) => worker.fetch(new Request(SITO + "/api/" + via, { method: "POST",
  headers: { "CF-Connecting-IP": "10.6." + Math.floor(++ip / 250) + "." + (ip % 250), Origin: SITO, "Content-Type": "application/json", "User-Agent": "Mozilla/5.0 Chrome/131" },
  body: JSON.stringify(corpo) }), env, { waitUntil() {} });
const righe = (sql) => env.DB.sqlite.prepare(sql).get().n;

test("oltre 200 errori diversi delle pagine, i nuovi non si annotano; quelli già visti continuano a contare", async () => {
  for (let i = 0; i < 230; i++) await manda("errore", { m: "errore inventato " + i, f: "/assets/js/common.js", r: i, p: "prima-pagina" });
  assert.equal(righe("SELECT COUNT(*) AS n FROM errori WHERE tipo = 'js'"), 200);
  await manda("errore", { m: "errore inventato 0", f: "/assets/js/common.js", r: 0, p: "prima-pagina" });
  assert.equal(env.DB.sqlite.prepare("SELECT n FROM errori WHERE messaggio = 'errore inventato 0'").get().n, 2);
});

test("oltre 200 segnalazioni da leggere, le nuove si rifiutano", async () => {
  const storia = "2026-12-08-us-tesla-spacex-fusione-saltata";
  // 199 già arrivate (il limite al minuto non lascerebbe mandarle tutte ora)
  const ins = env.DB.sqlite.prepare("INSERT INTO segnalazioni (storia, testo, lingua, creata) VALUES (?, ?, 'it', ?)");
  for (let i = 0; i < 199; i++) ins.run(storia, "segnalazione vecchia " + i, Date.now());
  assert.equal((await manda("segnala", { s: storia, t: "La duecentesima segnalazione", l: "it" })).status, 200);
  const r = await manda("segnala", { s: storia, t: "Una di troppo, finta", l: "it" });
  assert.equal(r.status, 429);
  assert.equal(righe("SELECT COUNT(*) AS n FROM segnalazioni WHERE letta = 0"), 200);
  env.DB.sqlite.prepare("UPDATE segnalazioni SET letta = 1").run();
  assert.equal((await manda("segnala", { s: storia, t: "Un'altra segnalazione vera", l: "it" })).status, 200);
});
