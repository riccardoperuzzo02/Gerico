// Le pagine statiche (storie /s/ e /en/s/, temi, archivio, pensieri) non hanno JavaScript: la visita la conta il Worker
// quando consegna la pagina, con le stesse regole di /api/visita (niente cookie, niente robot, un'impronta del giorno).
// Sono le pagine dove arriva chi viene da Google o da un link condiviso. Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;

const SITO = "https://gericonews.com";
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1";
const MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36";
// quello che un browser vero manda quando apri una pagina (Chrome, Firefox e Safari dal 2023)
const BROWSER = { "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Accept-Language": "it-IT,it;q=0.9" };
const DB = d1();
const assets = { fetch: async (r) => new URL(r.url).pathname.includes("non-esiste") ? new Response("nulla", { status: 404 }) : new Response("<html>pagina</html>", { headers: { "Content-Type": "text/html" } }) };
const nuovoEnv = () => {
  for (const x of ["visite", "provenienze", "letture", "unici"]) { try { DB.sqlite.exec("DELETE FROM " + x); } catch (e) { /* non ancora creata */ } }
  return { DB, ASSETS: assets, STATS_SALT: "prova" };
};
let n = 0;
async function apri(env, via, { ua = IPHONE, ref, metodo = "GET", paese = "IT", altro = {} } = {}) {
  const req = new Request(SITO + via, { method: metodo, headers: Object.assign({ "User-Agent": ua, "CF-Connecting-IP": "10.7.0." + (++n % 250) }, BROWSER, ref ? { Referer: ref } : {}, altro) });
  Object.defineProperty(req, "cf", { value: { country: paese } });
  const attese = [];
  const r = await worker.fetch(req, env, { waitUntil: (p) => attese.push(p) });
  await Promise.all(attese);
  return r;
}
const righe = (sql) => DB.sqlite.prepare(sql).all().map((x) => ({ ...x }));

test("chi apre una storia da Google viene contato, con la storia e da dove arriva", async () => {
  const env = nuovoEnv();
  const r = await apri(env, "/s/2026-12-17-bce-tassi", { ref: "https://www.google.com/" });
  assert.equal(r.status, 200);
  assert.equal(await r.text(), "<html>pagina</html>");
  assert.deepEqual(righe("SELECT pagina, paese, lingua, dispositivo, n FROM visite"), [{ pagina: "storia", paese: "XX", lingua: "it", dispositivo: "telefono", n: 1 }]);
  assert.deepEqual(righe("SELECT fonte, n FROM provenienze"), [{ fonte: "google", n: 1 }]);
  assert.deepEqual(righe("SELECT storia, n FROM letture"), [{ storia: "2026-12-17-bce-tassi", n: 1 }]);
  assert.equal(righe("SELECT * FROM unici").length, 1);
});

test("le storie in inglese, i temi, l'archivio e i pensieri si contano come pagine loro", async () => {
  const env = nuovoEnv();
  await apri(env, "/en/s/2026-12-17-bce-tassi", { ua: MAC, paese: "GB" });
  await apri(env, "/tema/bce", { ua: MAC });
  await apri(env, "/archivio", { ua: MAC });
  await apri(env, "/pensiero/2026-12-17", { ua: MAC });
  assert.deepEqual(righe("SELECT pagina, paese, lingua, dispositivo FROM visite ORDER BY pagina"), [
    { pagina: "archivio", paese: "XX", lingua: "it", dispositivo: "computer" },
    { pagina: "pensiero", paese: "XX", lingua: "it", dispositivo: "computer" },
    { pagina: "storia", paese: "XX", lingua: "en", dispositivo: "computer" },
    { pagina: "tema", paese: "XX", lingua: "it", dispositivo: "computer" }
  ]);
  // il paese della connessione non si usa (la privacy promette solo quello scelto nel sito); chi arriva senza
  // provenienza è «diretto»
  assert.deepEqual(righe("SELECT fonte, n FROM provenienze"), [{ fonte: "diretto", n: 4 }]);
});

test("chi apre un link girato da un lettore si conta come link condiviso", async () => {
  const env = nuovoEnv();
  // WhatsApp e Telegram non dicono da dove si arriva
  await apri(env, "/s/2026-12-17-bce-tassi?da=c");
  await apri(env, "/s/2026-12-17-bce-tassi?da=altro");
  // Facebook lo dice: resta Facebook
  await apri(env, "/s/2026-12-17-bce-tassi?da=c", { ref: "https://l.facebook.com/" });
  assert.deepEqual(righe("SELECT fonte, n FROM provenienze ORDER BY fonte"), [{ fonte: "condiviso", n: 1 }, { fonte: "diretto", n: 1 }, { fonte: "facebook", n: 1 }]);
  assert.deepEqual(righe("SELECT storia, n FROM letture"), [{ storia: "2026-12-17-bce-tassi", n: 3 }]);
});

test("chi arriva dalla mail della domenica o dalla posta non si conta come ricerca di Google", async () => {
  const env = nuovoEnv();
  // Gmail nel browser dice mail.google.com: finiva tra le visite da Google
  await apri(env, "/s/2026-12-17-bce-tassi?da=m", { ref: "https://mail.google.com/" });
  await apri(env, "/s/2026-12-17-bce-tassi?da=m");
  for (const ref of ["https://mail.google.com/", "android-app://com.google.android.gm/", "https://outlook.live.com/"]) await apri(env, "/s/2026-12-17-bce-tassi", { ref });
  // le app su Android dicono il loro nome, non quello del sito
  await apri(env, "/s/2026-12-17-bce-tassi", { ref: "android-app://org.telegram.messenger/" });
  await apri(env, "/s/2026-12-17-bce-tassi", { ref: "android-app://com.google.android.apps.magazines/" });
  await apri(env, "/s/2026-12-17-bce-tassi", { ref: "android-app://com.google.android.googlequicksearchbox/" });
  assert.deepEqual(righe("SELECT fonte, n FROM provenienze ORDER BY fonte"), [{ fonte: "domenica", n: 2 }, { fonte: "google", n: 1 }, { fonte: "google-news", n: 1 }, { fonte: "posta", n: 3 }, { fonte: "telegram", n: 1 }]);
});

test("passando da una pagina di GERICO all'altra non si conta una provenienza nuova", async () => {
  const env = nuovoEnv();
  await apri(env, "/s/2026-12-17-bce-tassi", { ref: SITO + "/archivio" });
  assert.equal(righe("SELECT * FROM visite").length, 1);
  assert.equal(righe("SELECT * FROM provenienze").length, 0);
});

test("robot, anteprime, richieste HEAD e pagine che non esistono non si contano", async () => {
  const env = nuovoEnv();
  await apri(env, "/s/2026-12-17-bce-tassi", { ua: "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)" });
  await apri(env, "/s/2026-12-17-bce-tassi", { ua: "" });
  await apri(env, "/s/2026-12-17-bce-tassi", { metodo: "HEAD" });
  await apri(env, "/s/2026-12-17-bce-tassi", { altro: { "Sec-Purpose": "prefetch" } });
  const r = await apri(env, "/s/non-esiste");
  assert.equal(r.status, 404);
  assert.equal(righe("SELECT * FROM visite").length, 0);
});

test("Cloudflare manda queste pagine al Worker prima di servirle", () => {
  const toml = readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8");
  const primo = toml.match(/run_worker_first\s*=\s*\[([^\]]*)\]/)[1];
  for (const p of ["/s/*", "/en/s/*", "/tema/*", "/archivio", "/pensiero/*"]) assert.ok(primo.includes(`"${p}"`), p);
});

test("chi scarica la pagina senza essere un browser non si conta, anche se si presenta come Chrome", async () => {
  // dal 18 dicembre le visite alle storie erano un centinaio al giorno mentre da Google arrivavano zero clic:
  // programmi che scaricano le pagine (anteprime di WhatsApp, assistenti AI, scraper) passavano per lettori
  const env = nuovoEnv();
  const senza = { "Sec-Fetch-Dest": null, "Sec-Fetch-Mode": null, "Accept-Language": null };
  await apri(env, "/s/2026-12-17-bce-tassi", { ua: MAC, altro: senza });
  await apri(env, "/s/2026-12-17-bce-tassi", { altro: { "Sec-Fetch-Dest": "empty", "Sec-Fetch-Mode": "cors" } });
  for (const ua of ["WhatsApp/2.24.25.78 A", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ChatGPT-User/1.0; +https://openai.com/bot)",
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Perplexity-User/1.0)", "Mozilla/5.0 (compatible; GoogleOther)",
    "meta-externalagent/1.1", "Mozilla/5.0 (compatible; Claude-User/1.0)", "Mastodon/4.3.1 (http.rb/5.2.0)"]) {
    await apri(env, "/s/2026-12-17-bce-tassi", { ua });
  }
  assert.deepEqual(righe("SELECT n FROM visite"), []);
  // un lettore vero, invece, sì
  await apri(env, "/s/2026-12-17-bce-tassi");
  assert.deepEqual(righe("SELECT n FROM visite"), [{ n: 1 }]);
});

test("l'archivio in inglese si conta come archivio, in inglese, e passa dal Worker", async () => {
  const env = nuovoEnv();
  await apri(env, "/en/archivio", { ref: "https://www.google.com/" });
  assert.deepEqual(righe("SELECT pagina, lingua FROM visite"), [{ pagina: "archivio", lingua: "en" }]);
  assert.match(readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8"), /"\/en\/archivio"/);
});

test("chi torna si conta: la pagina la chiede il service worker, che manda Sec-Fetch-Dest vuoto", async () => {
  // misurato in Chromium il 22 dicembre: fetch(e.request) in sw.js manda «empty» + «navigate»
  const env = nuovoEnv();
  await apri(env, "/s/2026-12-17-bce-tassi", { altro: { "Sec-Fetch-Dest": "empty", "Sec-Fetch-Mode": "navigate" } });
  assert.deepEqual(righe("SELECT n FROM visite"), [{ n: 1 }]);
});

test("ogni provenienza che il Worker riconosce ha un nome e un gruppo nel gestionale", async () => {
  const w = readFileSync(new URL("../worker/index.js", import.meta.url), "utf8"), a = readFileSync(new URL("../site/assets/js/admin.js", import.meta.url), "utf8");
  const fonti = w.slice(w.indexOf("const FONTI = ["), w.indexOf("const NOSTRI"));
  const chiavi = new Set([...fonti.matchAll(/, "([a-z-]+)"\]/g)].map((m) => m[1]).concat([...w.match(/const DA = \{([^}]+)\}/)[1].matchAll(/"([a-z]+)"/g)].map((m) => m[1]), "diretto"));
  assert.ok(chiavi.size > 20 && chiavi.has("posta") && chiavi.has("domenica"));
  const nomi = a.slice(a.indexOf("const FONTE = {"), a.indexOf("const GRUPPI = [")), gruppi = a.slice(a.indexOf("const GRUPPI = ["), a.indexOf("const perGruppo"));
  for (const k of chiavi) {
    assert.match(nomi, new RegExp(`(^|[\\s{,"])${k}"?: `), k + " senza nome");
    assert.ok(gruppi.includes(`"${k}"`), k + " senza gruppo");
  }
});
