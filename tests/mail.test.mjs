// La mail della domenica: iscrizione con doppia conferma, invio la domenica alle 9 di Roma con le storie più lette della
// settimana, disiscrizione con un clic (anche dal pulsante del programma di posta). Il servizio di invio (Resend) è
// finto: le prove guardano cosa gli si manda. Uso: node --test tests/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { register } from "node:module";
import { d1 } from "./aiuti/d1.mjs";

register("./aiuti/testo.mjs", import.meta.url);
const worker = (await import("../worker/index.js")).default;

const SITO = "https://gericonews.com";
// domenica 20 dicembre 2026, 9:00 a Roma (8:00 UTC)
const DOMENICA_9 = Date.UTC(2026, 11, 20, 8, 0);
const storie = [
  { id: "2026-12-18-ue-bilancio", t: "Ue: accordo sul bilancio", s: "I governi trovano l'intesa.", sec: "economia", d: "2026-12-18T07:20:00+01:00", en: { t: "EU: deal on the budget", s: "Governments reach an agreement." } },
  { id: "2026-12-16-it-manovra", t: "Manovra: il voto in Senato", s: "La legge passa con la fiducia.", sec: "italia", d: "2026-12-16T13:20:00+01:00" },
  { id: "2026-12-01-vecchia", t: "Una storia di tre settimane fa", s: "Fuori dalla settimana.", sec: "mondo", d: "2026-12-01T07:20:00+01:00" }
];
const ARCHIVIO = JSON.stringify({ temi: {}, storie });

let inviate = [];
let guasto = 0; // quante chiamate a Resend vanno male, una dopo l'altra
const veroFetch = globalThis.fetch;
globalThis.fetch = async (url, init) => {
  if (String(url).startsWith("https://api.resend.com/")) {
    if (guasto) { guasto--; return new Response("{}", { status: 500 }); }
    const corpo = JSON.parse(init.body);
    inviate.push({ url: String(url), auth: init.headers.Authorization, corpo });
    const n = Array.isArray(corpo) ? corpo.length : 1;
    return new Response(JSON.stringify(Array.isArray(corpo) ? { data: Array.from({ length: n }, (_, i) => ({ id: "m" + i })) } : { id: "m" }), { status: 200 });
  }
  if (String(url).startsWith("https://api.github.com/")) return new Response(null, { status: 204 });
  return veroFetch(url, init);
};

const assets = { fetch: async (r) => new URL(r.url || r).pathname === "/data/settimana.json" ? new Response(ARCHIVIO) : new Response("pagina") };
// un database solo (il Worker prepara lo schema una volta per processo), svuotato a ogni prova
const DB = d1();
const nuovoEnv = (extra = {}) => {
  for (const x of ["mail", "invii", "letture", "limiti", "errori"]) { try { DB.sqlite.exec("DELETE FROM " + x); } catch (e) { /* non ancora creata */ } }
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
// le prove girano in un giorno qualsiasi: chi ha confermato risulta iscritto da prima della domenica finta
const daPrima = (env) => env.DB.sqlite.prepare("UPDATE mail SET confermata = ? WHERE confermata IS NOT NULL").run(DOMENICA_9 - 1000);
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
  daPrima(env);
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
  assert.ok(m.html.indexOf("/s/2026-12-16-it-manovra") < m.html.indexOf("/s/2026-12-18-ue-bilancio"));
  assert.ok(!m.html.includes("tre settimane fa"));
  // ?da=m: chi arriva dalla mail si conta come tale, anche da Gmail nel browser
  for (const x of [m.html, m.text]) assert.ok(x.includes("https://gericonews.com/s/2026-12-16-it-manovra?da=m"), x.slice(0, 900));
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
  daPrima(env);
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

// il modulo senza script delle pagine delle storie e dei temi: una richiesta normale del browser, che vuole una pagina
const modulo = (env, campi, extra = {}) => worker.fetch(new Request(SITO + "/api/mail/iscrivi", {
  method: "POST", body: new URLSearchParams(campi).toString(),
  headers: Object.assign({ "CF-Connecting-IP": "10.8.0." + (++n % 250), "Content-Type": "application/x-www-form-urlencoded", "User-Agent": "Mozilla/5.0 Chrome/131",
    Origin: SITO, Referer: SITO + "/s/2026-12-18-ue-bilancio" }, extra)
}), env, { waitUntil() {} });
const conferma = async (env, email) => {
  const r = riga(env, email);
  assert.equal((await chiedi(env, "POST", "/api/mail/conferma?t=" + r.token, "")).status, 200);
};

test("il modulo sotto un articolo iscrive senza script e risponde con una pagina che riporta all'articolo", async () => {
  inviate = [];
  const env = nuovoEnv();
  const r = await modulo(env, { email: "Gaia@example.com", l: "it", da: "storia", sito: "" });
  assert.equal(r.status, 200);
  assert.match(r.headers.get("Content-Type"), /text\/html/);
  const t = await r.text();
  assert.ok(t.includes("Controlla la posta") && t.includes('href="/s/2026-12-18-ue-bilancio"'));
  // l'indirizzo scritto si rilegge: un errore di battitura si vede subito, invece di aspettare una mail che non arriva
  assert.ok(t.includes("Ti abbiamo scritto a <strong translate=\"no\">Gaia@example.com</strong>"), t.slice(-700));
  assert.ok(!(await (await modulo(env, { email: "x@example.com<script>", l: "it", sito: "robot" })).text()).includes("<script"));
  assert.equal(inviate.length, 1);
  assert.equal(riga(env, "gaia@example.com").da, "storia");
  // una provenienza inventata non si salva
  await modulo(env, { email: "ivo@example.com", l: "it", da: "<b>" });
  assert.equal(riga(env, "ivo@example.com").da, null);
});

test("il modulo in inglese risponde in inglese e scrive in inglese", async () => {
  inviate = [];
  const env = nuovoEnv();
  const t = await (await modulo(env, { email: "jane@example.com", l: "en", da: "storia" }, { Referer: SITO + "/en/s/2026-12-18-ue-bilancio" })).text();
  assert.ok(t.includes('<html lang="en"') && t.includes("Check your inbox") && t.includes('href="/en/s/2026-12-18-ue-bilancio"'));
  assert.match(inviate[0].corpo.subject, /Sunday/);
  assert.ok(!/[Cc]onferma l'iscrizione/.test(inviate[0].corpo.html));
  const link = linkIn(inviate[0].corpo.html, "/api/mail/conferma");
  assert.ok((await (await chiedi(env, "GET", link.pathname + link.search, undefined, null)).text()).includes('<html lang="en"'));
});

test("un'email sbagliata si corregge nella stessa pagina, un modulo riempito da un robot non manda niente", async () => {
  inviate = [];
  const env = nuovoEnv();
  const r = await modulo(env, { email: "abc", l: "it", da: "tema" });
  assert.equal(r.status, 400);
  const t = await r.text();
  assert.ok(t.includes("<form") && t.includes('name="email"') && t.includes('value="abc"') && t.includes('value="tema"'));
  const robot = await modulo(env, { email: "robot@example.com", l: "it", sito: "https://spam.example" });
  assert.equal(robot.status, 200);
  assert.equal(riga(env, "robot@example.com"), undefined);
  assert.equal(inviate.length, 0);
  assert.equal((await modulo(env, { email: "zoe@example.com" }, { Origin: "https://altro.example" })).status, 403);
});

test("se la mail di conferma non parte si può riprovare subito, e il guasto si vede nel gestionale", async () => {
  inviate = [];
  const env = nuovoEnv();
  guasto = 1;
  assert.equal((await chiedi(env, "POST", "/api/mail/iscrivi", { email: "lia@example.com" })).status, 502);
  assert.equal(inviate.length, 0);
  assert.equal(env.DB.sqlite.prepare("SELECT COUNT(*) AS n FROM errori WHERE messaggio LIKE 'Mail di conferma%'").get().n, 1);
  assert.equal((await chiedi(env, "POST", "/api/mail/iscrivi", { email: "lia@example.com" })).status, 200);
  assert.equal(inviate.length, 1);
});

test("un tetto al giorno per le conferme: il servizio gratuito manda 100 mail al giorno in tutto", async () => {
  inviate = [];
  const env = nuovoEnv();
  const metti = env.DB.sqlite.prepare("INSERT INTO mail (email, token, stato, lingua, creata) VALUES (?, ?, 'attesa', 'it', ?)");
  await chiedi(env, "GET", "/api/io");
  for (let i = 0; i < 60; i++) metti.run(`p${i}@example.com`, "t" + i, Date.now() - 1000);
  const r = await chiedi(env, "POST", "/api/mail/iscrivi", { email: "mia@example.com" });
  assert.equal(r.status, 503);
  assert.equal((await r.json()).errore, "mail-domani");
  assert.equal(inviate.length, 0);
});

test("con più iscritti del tetto la mail parte in più giorni, una volta a testa, e chi arriva dopo aspetta la domenica dopo", async () => {
  inviate = [];
  const env = nuovoEnv();
  await chiedi(env, "GET", "/api/io");
  const metti = env.DB.sqlite.prepare("INSERT INTO mail (email, token, stato, lingua, creata, confermata) VALUES (?, ?, 'attivo', 'it', ?, ?)");
  for (let i = 0; i < 100; i++) metti.run(`q${String(i).padStart(3, "0")}@example.com`, "q" + i, DOMENICA_9 - 864e5, DOMENICA_9 - 864e5 + i);
  await domenica(env);
  await domenica(env, DOMENICA_9 + 15 * 60000);
  assert.deepEqual(inviate.map((x) => x.corpo.length), [80]);
  metti.run("tardi@example.com", "tardi", DOMENICA_9 + 36e5, DOMENICA_9 + 36e5);
  await domenica(env, DOMENICA_9 + 864e5);
  assert.deepEqual(inviate.map((x) => x.corpo.length), [80, 20]);
  const tutti = inviate.flatMap((x) => x.corpo.map((m) => m.to[0]));
  assert.equal(new Set(tutti).size, 100);
  assert.ok(!tutti.includes("tardi@example.com"));
  assert.ok(inviate[1].corpo[0].html.includes("20 dicembre 2026"), "il lunedì arriva la mail della domenica");
  await domenica(env, DOMENICA_9 + 2 * 864e5);
  assert.equal(inviate.length, 2, "il martedì non c'è più nessuno");
  await domenica(env, DOMENICA_9 + 7 * 864e5);
  assert.equal(inviate.length, 2, "senza storie della settimana non parte niente");
});

test("se la domenica alle 9 il servizio non risponde, si riprova alle 9:15", async () => {
  inviate = [];
  const env = nuovoEnv();
  await chiedi(env, "POST", "/api/mail/iscrivi", { email: "nina@example.com" });
  await conferma(env, "nina@example.com");
  daPrima(env);
  inviate = [];
  guasto = 1;
  await domenica(env);
  assert.equal(inviate.length, 0);
  await domenica(env, DOMENICA_9 + 15 * 60000);
  assert.equal(inviate.length, 1);
  await domenica(env, DOMENICA_9 + 30 * 60000);
  assert.equal(inviate.length, 1);
});

test("chi si è iscritto in inglese riceve la mail in inglese, con le storie tradotte", async () => {
  inviate = [];
  const env = nuovoEnv();
  await chiedi(env, "GET", "/api/io");
  env.DB.sqlite.prepare("INSERT INTO mail (email, token, stato, lingua, creata, confermata) VALUES ('kate@example.com', 'k', 'attivo', 'en', 1, 2), ('luca@example.com', 'l', 'attivo', 'it', 1, 3)").run();
  await domenica(env);
  const [k, l] = inviate[0].corpo;
  assert.equal(k.to[0], "kate@example.com");
  assert.ok(k.html.includes("EU: deal on the budget") && k.html.includes('href="https://gericonews.com/en/s/2026-12-18-ue-bilancio?da=m"') && k.html.includes('href="https://gericonews.com/?lang=en&amp;da=m"'));
  assert.ok(!k.html.includes("Manovra") && k.html.includes("20 December 2026") && k.html.includes("The week in 1 story"));
  assert.ok(l.html.includes("Ue: accordo sul bilancio") && l.html.includes("La settimana in 2 storie"));
});

test("l'oggetto comincia dalla notizia, l'anteprima dice le altre e chi riceve la mail girata trova dove iscriversi", async () => {
  const { mailDomenica } = await import("../worker/mail.js");
  const s = (t) => ({ id: "2026-12-18-x", t, s: "", sec: "mondo" }), via = SITO + "/api/mail/via?t=x";
  const sei = mailDomenica(["Stati Uniti: i sussidi", "Milano sale", "La fiducia", "Quattro", "Cinque", "Sei"].map(s), "2026-12-20", via);
  assert.equal(sei.subject, "Stati Uniti: i sussidi e altre 5 storie");
  // le prime parole della mail sono quelle che il telefono mostra accanto all'oggetto, prima di aprirla
  assert.match(sei.html.slice(sei.html.indexOf("<body")), /^<body[^>]*><div style="display:none[^"]*">Milano sale · La fiducia · Quattro/);
  for (const x of [sei.html, sei.text]) assert.ok(x.includes("https://gericonews.com/archivio?da=m#mail-h"), x.slice(-300));
  assert.equal(mailDomenica([s("Uno"), s("Due")], "2026-12-20", via).subject, "Uno e un'altra storia");
  assert.equal(mailDomenica([s("Uno")], "2026-12-20", via).subject, "Uno");
  const en = mailDomenica([s("One"), s("Two"), s("Three")], "2026-12-20", via, "en");
  assert.equal(en.subject, "One, and 2 more stories");
  assert.ok(en.html.includes("https://gericonews.com/en/archivio?da=m#mail-h"));
});

test("a parità di letture la mail sceglie le notizie principali prima di quelle di un paese solo", async () => {
  const { scegliStorie } = await import("../worker/mail.js");
  const s = (id, d, p) => ({ id, t: id, s: "", sec: "mondo", d, ...(p ? { p } : {}) });
  const archivio = { storie: [s("locale-nuova", "2026-12-19T09:50:00+01:00", "GB"), s("locale-letta", "2026-12-18T09:50:00+01:00", "US"), s("principale", "2026-12-16T07:20:00+01:00"), s("principale-dopo", "2026-12-17T07:20:00+01:00")] };
  assert.deepEqual(scegliStorie(archivio, { "locale-letta": 3 }, "2026-12-20").map((x) => x.id), ["locale-letta", "principale-dopo", "principale", "locale-nuova"]);
});

test("dopo la conferma la pagina dice come non perdere la mail nello spam", async () => {
  inviate = [];
  const env = nuovoEnv();
  await modulo(env, { email: "nora@example.com", l: "it", da: "storia" });
  const u = linkIn(inviate[0].corpo.html, "/api/mail/conferma");
  assert.ok((await (await chiedi(env, "POST", u.pathname + u.search, "")).text()).includes("redazione@gericonews.com"));
});

test("il gestionale dice quanti iscritti ha la mail, da che pagina arrivano e cosa è partito", async () => {
  inviate = [];
  const env = nuovoEnv();
  await chiedi(env, "GET", "/api/io");
  const s = env.DB.sqlite;
  for (const x of ["utenti", "sessioni"]) s.exec("DELETE FROM " + x);
  const tok = "A".repeat(43), hash = createHash("sha256").update(tok).digest("hex");
  s.prepare("INSERT INTO utenti (id, nome, admin, creato, ultimo, prefs) VALUES ('u1', 'R', 1, 1, 1, '{}')").run();
  s.prepare("INSERT INTO sessioni (hash, utente, creata, scade) VALUES (?, 'u1', 1, ?)").run(hash, Date.now() + 864e5);
  s.prepare("INSERT INTO mail (email, token, stato, lingua, creata, confermata, da) VALUES ('a@example.com', 'a', 'attivo', 'it', 1, ?, 'storia'), ('b@example.com', 'b', 'attivo', 'en', 1, ?, 'storia'), ('c@example.com', 'c', 'attesa', 'it', 1, NULL, 'tema')").run(Date.now() - 1000, Date.now() - 10 * 864e5);
  s.prepare("INSERT INTO invii (giorno, n, quando) VALUES ('2026-12-20', 2, 1)").run();
  const r = await worker.fetch(new Request(SITO + "/api/admin/dati", { headers: { Cookie: "__Host-gerico_s=" + tok, "CF-Connecting-IP": "10.7.0.1" } }), env, { waitUntil() {} });
  assert.equal(r.status, 200);
  assert.deepEqual((await r.json()).mail, { accesa: true, attivi: 2, nuovi: 1, nuoviPrima: 1, inglese: 1, attesa: 1, da: [{ k: "storia", n: 2 }], invii: [{ giorno: "2026-12-20", n: 2 }], alGiorno: 80 });
});
