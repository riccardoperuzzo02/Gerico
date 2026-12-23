// Le visite sospette: chi apre solo pagine senza script, senza una provenienza, è probabilmente un programma che si finge
// un browser. Nel gestionale sta a parte; se nello stesso giorno fa qualcosa da lettore, torna tra i lettori.
// Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js?sospette")).default;

const SITO = "https://gericonews.com", TOK = "B".repeat(43);
const MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36";
const env = { DB: d1(), ASSETS: { fetch: async () => new Response("pagina") }, STATS_SALT: "prova" };
const s = env.DB.sqlite;
const chiama = async (via, ip, h = {}, corpo) => {
  const attese = [];
  const r = await worker.fetch(new Request(SITO + via, { method: corpo ? "POST" : "GET", body: corpo && JSON.stringify(corpo), headers: { "User-Agent": MAC, "CF-Connecting-IP": ip, ...h } }), env, { waitUntil: (p) => attese.push(p) });
  await Promise.all(attese);
  return r;
};
const pagina = (via, ip, h) => chiama(via, ip, { "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Accept-Language": "it", ...h });
const conScript = (ip) => chiama("/api/visita", ip, { Origin: SITO }, { p: "prima-pagina", c: "IT", l: "it", d: "computer", r: "" });
const giorno = (piu) => new Intl.DateTimeFormat("sv", { timeZone: "Europe/Rome" }).format(new Date(Date.now() + piu * 864e5));
const vuota = async () => {
  await conScript("10.9.0.1"); // prepara il database
  for (const t of ["visite", "unici", "provenienze", "letture", "giorni"]) s.exec("DELETE FROM " + t);
};
const dati = async () => {
  s.exec("INSERT OR IGNORE INTO utenti (id, nome, admin, creato, ultimo, prefs) VALUES ('u1', 'R', 1, 1, 1, '{}')");
  s.prepare("INSERT OR IGNORE INTO sessioni (hash, utente, creata, scade) VALUES (?, 'u1', 1, ?)").run(createHash("sha256").update(TOK).digest("hex"), Date.now() + 864e5);
  const r = await chiama("/api/admin/dati", "10.9.9.9", { Cookie: "__Host-gerico_s=" + TOK });
  assert.equal(r.status, 200);
  return r.json();
};

test("un programma che scorre le storie sta a parte, i lettori no", async () => {
  await vuota();
  for (let i = 0; i < 5; i++) await pagina("/s/2026-12-17-storia-" + i, "10.20.0.1");
  await pagina("/s/2026-12-17-storia-1", "10.21.0.1", { Referer: "https://www.google.com/" });
  await pagina("/s/2026-12-17-storia-1?da=c", "10.22.0.1");
  await pagina("/s/2026-12-17-storia-1", "10.23.0.1", { "Sec-Fetch-Dest": "empty" }); // il service worker: era già stato qui
  await conScript("10.24.0.1");
  const d = await dati(), oggi = d.serie.at(-1);
  assert.deepEqual([oggi.visite, oggi.unici, oggi.sospette, oggi.sospetti], [4, 4, 5, 1]);
  const fonti = Object.fromEntries(d.provenienze.map((x) => [x.k, x.n]));
  assert.deepEqual(fonti, { google: 1, condiviso: 1, diretto: 2 });
});

test("chi apre una storia direttamente e poi legge altro torna tra i lettori", async () => {
  await vuota();
  await pagina("/s/2026-12-17-storia-1", "10.30.0.1");
  assert.equal((await dati()).serie.at(-1).sospette, 1);
  await pagina("/s/2026-12-17-storia-2", "10.30.0.1", { Referer: SITO + "/s/2026-12-17-storia-1" });
  await pagina("/s/2026-12-17-storia-3", "10.30.0.1");
  const oggi = (await dati()).serie.at(-1);
  assert.deepEqual([oggi.visite, oggi.unici, oggi.sospette, oggi.sospetti], [3, 1, 0, 0]);
});

test("a fine giornata le impronte si cancellano e i due numeri restano, anche nella settimana", async () => {
  await vuota();
  const ieri = giorno(-1);
  s.prepare("INSERT INTO visite (giorno, pagina, paese, lingua, dispositivo, n) VALUES (?, 'storia', 'XX', 'it', 'computer', 10)").run(ieri);
  s.prepare("INSERT INTO provenienze (giorno, fonte, n) VALUES (?, 'diretto', 9)").run(ieri);
  s.prepare("INSERT INTO unici (giorno, hash, n, vera) VALUES (?, 'a', 7, 0), (?, 'b', 3, 1)").run(ieri, ieri);
  // la pulizia parte al più una volta l'ora: tra due ore la fa la prima visita
  const vera = Date.now;
  Date.now = () => vera() + 2 * 3600000;
  try { await conScript("10.31.0.1"); } finally { Date.now = vera; }
  assert.equal(s.prepare("SELECT COUNT(*) AS k FROM unici WHERE giorno = ?").get(ieri).k, 0);
  const w = (await dati()).settimana;
  assert.deepEqual([w.visite, w.unici, w.sospette, w.sospetti], [3, 1, 7, 1]);
  assert.deepEqual(w.fonti.filter((x) => x.k === "diretto").map((x) => x.ora), [2]);
});
