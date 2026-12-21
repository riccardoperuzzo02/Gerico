// La mail della domenica: iscrizione con doppia conferma, invio la domenica alle 9 di Roma con le storie più lette della
// settimana, disiscrizione con un clic (anche dal pulsante del programma di posta). Il servizio di invio (Resend) è
// finto: le prove guardano cosa gli si manda. Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;

const SITO = "https://gericonews.com";
// domenica 20 dicembre 2026, 9:00 a Roma (8:00 UTC)
const DOMENICA_9 = Date.UTC(2026, 11, 20, 8, 0);
const storie = [
  { id: "2026-12-18-ue-bilancio", t: "Ue: accordo sul bilancio", s: "I governi trovano l'intesa.", sec: "economia", d: "2026-12-18T07:20:00+01:00" },
  { id: "2026-12-16-it-manovra", t: "Manovra: il voto in Senato", s: "La legge passa con la fiducia.", sec: "italia", d: "2026-12-16T13:20:00+01:00" },
  { id: "2026-12-01-vecchia", t: "Una storia di tre settimane fa", s: "Fuori dalla settimana.", sec: "mondo", d: "2026-12-01T07:20:00+01:00" }
];
const ARCHIVIO = JSON.stringify({ temi: {}, storie });

let inviate = [];
const veroFetch = globalThis.fetch;
globalThis.fetch = async (url, init) => {
  if (String(url).startsWith("https://api.resend.com/")) {
    const corpo = JSON.parse(init.body);
    inviate.push({ url: String(url), auth: init.headers.Authorization, corpo });
    const n = Array.isArray(corpo) ? corpo.length : 1;
    return new Response(JSON.stringify(Array.isArray(corpo) ? { data: Array.from({ length: n }, (_, i) => ({ id: "m" + i })) } : { id: "m" }), { status: 200 });
  }
  if (String(url).startsWith("https://api.github.com/")) return new Response(null, { status: 204 });
  return veroFetch(url, init);
};

const assets = { fetch: async (r) => new URL(r.url || r).pathname === "/data/archivio.json" ? new Response(ARCHIVIO) : new Response("pagina") };
// un database solo (il Worker prepara lo schema una volta per processo), svuotato a ogni prova
const DB = d1();
const nuovoEnv = (extra = {}) => {
  for (const x of ["mail", "invii", "letture", "limiti"]) { try { DB.sqlite.exec("DELETE FROM " + x); } catch (e) { /* non ancora creata */ } }
  return Object.assign({ DB, ASSETS: assets, STATS_SALT: "prova", RESEND_API_KEY: "re_prova" }, extra);
};
let n = 0;
const chiedi = (env, metodo, via, corpo, origine = SITO) => worker.fetch(new Request(SITO + via, {
  method: metodo, body: corpo === undefined ? undefined : (typeof corpo === "string" ? corpo : JSON.stringify(corpo)),
  headers: Object.assign({ "CF-Connecting-IP": "10.9.0." + (++n % 250), "Content-Type": "application/json", "User-Agent": "Mozilla/5.0 Chrome/131" }, origine ? { Origin: origine } : {})
}), env, { waitUntil() {} });
const domenica = async (env, ms = DOMENICA_9) => {
  const attese = [];
  await worker.scheduled({ scheduledTime: ms, cron: "* * * * *" }, env, { waitUntil: (p) => attese.push(p) });
  await Promise.all(attese);
};
const riga = (env, email) => env.DB.sqlite.prepare("SELECT * FROM mail WHERE email = ?").get(email);
const linkIn = (html, via) => new URL(html.match(new RegExp('href="(https://gericonews\\.com' + via + '\\?t=[^"]+)"'))[1]);

test("senza la chiave del servizio di invio l'iscrizione è spenta", async () => {
  inviate = [];
  const r = await chiedi(nuovoEnv({ RESEND_API_KEY: "" }), "POST", "/api/mail/iscrivi", { email: "anna@example.com" });
  assert.equal(r.status, 503);
  assert.equal(inviate.length, 0);
});

test("ci si iscrive con l'email e si riceve solo la mail di conferma", async () => {
  inviate = [];
  const env = nuovoEnv();
  assert.equal((await chiedi(env, "POST", "/api/mail/iscrivi", { email: "abc" })).status, 400);
  const r = await chiedi(env, "POST", "/api/mail/iscrivi", { email: " Anna@Example.com " });
  assert.equal(r.status, 200);
  assert.equal(riga(env, "anna@example.com").stato, "attesa");
  assert.equal(inviate.length, 1);
  const m = inviate[0].corpo;
  assert.deepEqual(m.to, ["anna@example.com"]);
  assert.equal(inviate[0].auth, "Bearer re_prova");
  assert.ok(linkIn(m.html, "/api/mail/conferma"));
});

test("con il clic sulla conferma l'iscrizione vale; chi si riscrive non riceve un'altra conferma", async () => {
  inviate = [];
  const env = nuovoEnv();
  await chiedi(env, "POST", "/api/mail/iscrivi", { email: "bea@example.com" });
  const link = linkIn(inviate[0].corpo.html, "/api/mail/conferma");
  // aprire il link (lo fanno da soli anche i filtri della posta aziendale) mostra solo il pulsante: non conferma
  const r = await chiedi(env, "GET", link.pathname + link.search, undefined, null);
  assert.equal(r.status, 200);
  assert.match(r.headers.get("Content-Type"), /text\/html/);
  const pagina = await r.text();
  assert.match(pagina, new RegExp('<form method="post" action="' + (link.pathname + link.search).replace(/[?]/g, "\\?") + '">'));
  assert.equal(riga(env, "bea@example.com").stato, "attesa");
  // con «no-referrer» il browser manderebbe il modulo con Origin «null» e il Worker lo rifiuterebbe
  assert.equal(r.headers.get("Referrer-Policy"), "same-origin");
  // il pulsante conferma
  assert.equal((await chiedi(env, "POST", link.pathname + link.search, "")).status, 200);
  assert.equal(riga(env, "bea@example.com").stato, "attivo");
  assert.equal((await chiedi(env, "POST", "/api/mail/iscrivi", { email: "bea@example.com" })).status, 200);
  assert.equal(inviate.length, 1);
  // un codice sbagliato non conferma niente
  assert.equal((await chiedi(env, "POST", "/api/mail/conferma?t=sbagliato", "")).status, 404);
});

test("la domenica alle 9 parte una mail sola, solo a chi ha confermato, con le storie della settimana", async () => {
  inviate = [];
  const env = nuovoEnv();
  for (const e of ["cara@example.com", "dino@example.com"]) await chiedi(env, "POST", "/api/mail/iscrivi", { email: e });
  const link = linkIn(inviate[0].corpo.html, "/api/mail/conferma");
  await chiedi(env, "POST", link.pathname + link.search, "");
  // la storia del 16 è la più letta della settimana: viene prima
  env.DB.sqlite.prepare("INSERT INTO letture (giorno, storia, n) VALUES ('2026-12-17', '2026-12-16-it-manovra', 40), ('2026-12-18', '2026-12-18-ue-bilancio', 5)").run();
  inviate = [];
  await domenica(env, DOMENICA_9 - 60000);
  assert.equal(inviate.length, 0, "alle 8:59 non parte niente");
  await domenica(env);
  assert.equal(inviate.length, 1);
  assert.match(inviate[0].url, /\/emails\/batch$/);
  const lotto = inviate[0].corpo;
  assert.deepEqual(lotto.map((x) => x.to[0]), ["cara@example.com"]);
  const m = lotto[0];
  assert.ok(m.html.indexOf("Manovra: il voto in Senato") < m.html.indexOf("Ue: accordo sul bilancio"));
  assert.ok(!m.html.includes("tre settimane fa"));
  assert.ok(m.html.includes('href="https://gericonews.com/s/2026-12-16-it-manovra"'));
  assert.match(m.headers["List-Unsubscribe"], /^<https:\/\/gericonews\.com\/api\/mail\/via\?t=[\w-]+>$/);
  assert.equal(m.headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click");
  assert.ok(m.text.includes("Manovra: il voto in Senato"));
  // la stessa domenica non riparte
  await domenica(env, DOMENICA_9 + 15 * 60000);
  assert.equal(inviate.length, 1);
});

test("ci si disiscrive con un clic, anche dal pulsante del programma di posta", async () => {
  inviate = [];
  const env = nuovoEnv();
  for (const e of ["elia@example.com", "fede@example.com"]) {
    await chiedi(env, "POST", "/api/mail/iscrivi", { email: e });
    const l = linkIn(inviate.at(-1).corpo.html, "/api/mail/conferma");
    await chiedi(env, "POST", l.pathname + l.search, "");
  }
  inviate = [];
  await domenica(env);
  const [a, b] = inviate[0].corpo;
  // il link nella mail: aprirlo mostra il pulsante e non cancella niente; il pulsante cancella
  const la = linkIn(a.html, "/api/mail/via");
  assert.equal((await chiedi(env, "GET", la.pathname + la.search, undefined, null)).status, 200);
  assert.ok(riga(env, "elia@example.com"));
  assert.equal((await chiedi(env, "POST", la.pathname + la.search, "")).status, 200);
  assert.equal(riga(env, "elia@example.com"), undefined);
  // il pulsante «Annulla iscrizione» di Gmail: una POST da fuori, senza Origin di GERICO
  const lb = new URL(b.headers["List-Unsubscribe"].slice(1, -1));
  const r = await chiedi(env, "POST", lb.pathname + lb.search, "List-Unsubscribe=One-Click", "https://mail.google.com");
  assert.equal(r.status, 200);
  assert.equal(riga(env, "fede@example.com"), undefined);
});
