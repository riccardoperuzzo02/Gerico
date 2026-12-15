// Le visite vere: i robot non si contano, i due indirizzi di GERICO sono lo stesso sito (né una provenienza né due persone).
// Sul Worker vero, con il D1 finto sopra SQLite. Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;

const VECCHIO = "https://gerico.financialnews.workers.dev", NUOVO = "https://gericonews.com";
const CHROME = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
let n = 0;
// un database solo (lo schema si applica una volta per processo), svuotato a ogni prova
const ENV = { DB: d1(), ASSETS: { fetch: () => new Response("pagina") }, STATS_SALT: "prova" };
const nuovoEnv = () => {
  for (const t of ["visite", "unici", "provenienze"]) { try { ENV.DB.sqlite.exec("DELETE FROM " + t); } catch (e) { /* non ancora creata */ } }
  return ENV;
};

async function visita(env, sito, ua, extra = {}, ip) {
  const h = { "CF-Connecting-IP": ip || "10.1.0." + (++n % 250), Origin: sito, "Content-Type": "text/plain", "User-Agent": ua };
  const r = await worker.fetch(new Request(sito + "/api/visita", { method: "POST", headers: h, body: JSON.stringify(Object.assign({ p: "prima-pagina", c: "IT", l: "it", d: "computer" }, extra)) }), env, { waitUntil() {} });
  assert.ok(r.status < 300, String(r.status));
}
const conta = (env, t) => env.DB.sqlite.prepare("SELECT COALESCE(SUM(" + (t === "unici" ? "1" : "n") + "), 0) AS k FROM " + t).get().k;

test("una persona con un browser si conta", async () => {
  const env = nuovoEnv();
  await visita(env, NUOVO, CHROME);
  assert.equal(conta(env, "visite"), 1);
  assert.equal(conta(env, "unici"), 1);
});

test("i robot e i browser automatici non si contano", async () => {
  const env = nuovoEnv();
  for (const ua of [
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Googlebot/2.1; +http://www.google.com/bot.html) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm) Chrome/116.0.1938.76 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Linux; Android 11; moto g power (2022)) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 Chrome-Lighthouse",
    "Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)",
    ""
  ]) await visita(env, NUOVO, ua);
  assert.equal(conta(env, "visite"), 0);
  assert.equal(conta(env, "unici"), 0);
});

test("chi passa dal vecchio indirizzo al nuovo non porta una provenienza", async () => {
  const env = nuovoEnv();
  await visita(env, NUOVO, CHROME, { r: "gerico.financialnews.workers.dev" });
  await visita(env, VECCHIO, CHROME, { r: "gericonews.com" });
  await visita(env, NUOVO, CHROME, { r: "www.gericonews.com" });
  assert.equal(conta(env, "visite"), 3);
  assert.equal(env.DB.sqlite.prepare("SELECT COUNT(*) AS k FROM provenienze").get().k, 0);
  // una provenienza vera resta
  await visita(env, NUOVO, CHROME, { r: "www.google.com" });
  assert.deepEqual(env.DB.sqlite.prepare("SELECT fonte, n FROM provenienze").all().map((x) => ({ ...x })), [{ fonte: "google", n: 1 }]);
});

test("la stessa persona sui due indirizzi, lo stesso giorno, è un visitatore solo", async () => {
  const env = nuovoEnv();
  await visita(env, VECCHIO, CHROME, {}, "93.40.1.7");
  await visita(env, NUOVO, CHROME, {}, "93.40.1.7");
  assert.equal(conta(env, "visite"), 2);
  assert.equal(conta(env, "unici"), 1);
});

test("chi arriva dagli assistenti AI si distingue dai motori di ricerca", async () => {
  const env = nuovoEnv();
  for (const r of ["gemini.google.com", "copilot.microsoft.com", "search.brave.com", "www.google.it", "chatgpt.com"]) await visita(env, NUOVO, CHROME, { r });
  const fonti = env.DB.sqlite.prepare("SELECT fonte FROM provenienze ORDER BY fonte").all().map((x) => x.fonte);
  assert.deepEqual(fonti, ["brave", "chatgpt", "copilot", "gemini", "google"]);
});
