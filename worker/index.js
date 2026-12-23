// GERICO: il Worker. Le pagine e i dati del sito restano file statici (cartella site/, serviti da Cloudflare senza
// passare di qui). Il Worker risponde solo sotto /api/ (account, preferenze, conteggi delle visite, errori) e a /admin,
// il gestionale di Riccardo. Niente librerie: WebCrypto, fetch e le API di Cloudflare (D1 nel binding DB).
//
// Segreti (impostazioni del Worker su Cloudflare, mai nel repository):
//   ADMIN_TOKEN  il codice che Riccardo scrive una volta in /admin, dopo l'accesso con la sua passkey: da lì il suo
//                account è l'amministratore e il segreto si può togliere
//   RESEND_API_KEY  la chiave del servizio che manda la mail della domenica (worker/mail.js); senza, l'iscrizione è spenta
//   STATS_SALT   la chiave da cui nasce il sale di ogni giorno per contare i visitatori unici (hash dell'IP che non
//                si può rifare il giorno dopo); senza, i visitatori unici non si contano
import SCHEMA from "./schema.sql";
import ADMIN_HTML from "./admin.html";
import { verificaIscrizione, verificaAccesso, ErrorePasskey, ALGORITMI, b64u, casuali, sha256 } from "./webauthn.js";
import { avvia, quandoRoma } from "./orari.js";
import { SITO, scegliStorie, mailConferma, mailDomenica, pagina as paginaMail, linguaDi, resend, mittente } from "./mail.js";
import { creaYahoo } from "./yahoo.js";
import { indirizzo, chiavi, manda } from "./avvisi.js";

const COOKIE = "__Host-gerico_s";
const SESSIONE_MS = 400 * 864e5;     // chi entra resta dentro finché non esce: l'accesso dura 400 giorni (il massimo che un browser
                                     // tiene un cookie) e si rinnova a ogni visita, al più una volta al giorno
const SFIDA_MS = 5 * 60 * 1000;       // una sfida delle passkey vale 5 minuti, una volta sola
const enc = new TextEncoder();

class Fallito extends Error {
  constructor(stato, codice) { super(codice); this.stato = stato; this.codice = codice; }
}

// ---------- risposte ----------
const BASE = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "same-origin",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"
};
const json = (dati, stato = 200, extra) => {
  const h = new Headers(BASE);
  h.set("Content-Type", "application/json; charset=utf-8");
  for (const [k, v] of Object.entries(extra || {})) h.append(k, v);
  return new Response(JSON.stringify(dati), { status: stato, headers: h });
};
const vuota = () => new Response(null, { status: 204, headers: BASE });
const cookieSessione = (tok) => `${COOKIE}=${tok}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${SESSIONE_MS / 1000}`;
const cookieVia = () => `${COOKIE}=; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=0`;
const leggiCookie = (request, nome) => {
  for (const p of (request.headers.get("Cookie") || "").split(/;\s*/)) {
    const i = p.indexOf("=");
    if (i > 0 && p.slice(0, i) === nome) return p.slice(i + 1);
  }
  return "";
};

// ---------- tempo, hash, testi ----------
const fGiorno = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Rome", year: "numeric", month: "2-digit", day: "2-digit" });
const giornoRoma = (t) => fGiorno.format(new Date(t));
// il giorno n giorni prima o dopo («2026-11-10», -1 → «2026-11-09»): conti sulle date, mai sulle ore (l'ora legale)
const spostaGiorno = (g, n) => new Date(Date.parse(g + "T12:00:00Z") + n * 864e5).toISOString().slice(0, 10);
const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
const sha256hex = async (s) => hex(await sha256(enc.encode(s)));
// un testo che arriva da chi legge: niente caratteri di controllo o invisibili, spazi semplici, lunghezza giusta
const pulisci = (s) => (typeof s === "string" ? s.normalize("NFC").replace(/[\u0000-\u001f\u007f-\u009f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb]/g, "").replace(/\s+/g, " ").trim() : "");
const EMAIL = /^[^\s@<>()[\]\\,;:"]{1,64}@[^\s@<>()[\]\\,;:"_]{1,180}\.[A-Za-z]{2,24}$/;

// il sale di oggi per gli hash dell'IP: nasce da STATS_SALT e dalla data, non si salva da nessuna parte e domani è un altro.
// Senza STATS_SALT un sale casuale di questo processo: basta per i limiti dei tentativi, non per contare i visitatori unici
let saleCache = { giorno: "", chiave: null };
let saleProcesso = null; // casuale, fatto alla prima richiesta (fuori da una richiesta i numeri casuali non si possono chiedere)
async function saleDi(env, giorno) {
  if (saleCache.giorno === giorno && saleCache.chiave) return saleCache.chiave;
  if (!env.STATS_SALT && !saleProcesso) saleProcesso = casuali(32);
  const segreto = env.STATS_SALT ? enc.encode(env.STATS_SALT) : saleProcesso;
  const k = await crypto.subtle.importKey("raw", segreto, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sale = new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode("gerico-" + giorno)));
  saleCache = { giorno, chiave: sale };
  return sale;
}
// per contare le visite l'indirizzo si accorcia prima di tutto (come chiede il Garante per le statistiche senza consenso):
// IPv4 senza l'ultimo numero, IPv6 solo i primi tre gruppi. I limiti contro gli abusi usano l'indirizzo intero
function mascheraIp(ip) {
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)) return ip.replace(/\.\d{1,3}$/, ".0");
  if (ip.includes(":")) {
    const g = ip.split("::")[0].split(":").filter(Boolean);
    return g.slice(0, 3).join(":") + "::";
  }
  return "";
}
async function impronta(request, env, giorno, conAgent) {
  const intero = request.headers.get("CF-Connecting-IP") || "";
  const ip = conAgent ? mascheraIp(intero) : intero;
  const ua = conAgent ? request.headers.get("User-Agent") || "" : "";
  const sale = await saleDi(env, giorno);
  const resto = enc.encode("|" + ip + "|" + ua.slice(0, 200));
  const dati = new Uint8Array(sale.length + resto.length);
  dati.set(sale, 0);
  dati.set(resto, sale.length);
  return hex(await sha256(dati)).slice(0, 32);
}

// ---------- schema: le migrazioni di schema.sql, applicate una volta ----------
const MIGRAZIONI = (() => {
  const out = [];
  let cur = null;
  for (const riga of SCHEMA.split("\n")) {
    const m = /^--\s*migrazione\s+(\d+)/i.exec(riga);
    if (m) { cur = { n: Number(m[1]), sql: "" }; out.push(cur); continue; }
    if (cur && !/^\s*--/.test(riga)) cur.sql += riga + "\n";
  }
  return out.map((x) => ({ n: x.n, istruzioni: x.sql.split(/;\s*\n/).map((s) => s.trim()).filter(Boolean) }));
})();
// Si ricorda solo che è fatto (un sì, non una promessa): su Cloudflare una promessa nata in una richiesta non si risolve
// più se quella richiesta finisce prima (chi legge chiude la pagina mentre parte la visita), e le altre richieste che la
// aspettassero resterebbero appese. Così ogni richiesta, finché non è fatto, prepara per conto suo; se due lo fanno
// insieme, quella che arriva seconda trova la migrazione già applicata e va avanti
let schemaPronto = false;
const versioneDi = async (db) => { const r = await db.prepare("SELECT MAX(n) AS n FROM versione").first(); return (r && r.n) || 0; };
async function prepara(db) {
  if (schemaPronto) return;
  await db.prepare("CREATE TABLE IF NOT EXISTS versione (n INTEGER PRIMARY KEY, applicata INTEGER NOT NULL)").run();
  const at = await versioneDi(db);
  for (const m of MIGRAZIONI) {
    if (m.n <= at) continue;
    try {
      await db.batch([...m.istruzioni.map((s) => db.prepare(s)), db.prepare("INSERT OR IGNORE INTO versione (n, applicata) VALUES (?1, ?2)").bind(m.n, Date.now())]);
    } catch (e) {
      if (await versioneDi(db) < m.n) throw e;
    }
  }
  schemaPronto = true;
}

// ---------- contesto di una richiesta ----------
function contesto(request, env, ctx) {
  const url = new URL(request.url);
  const c = {
    request, env, ctx, url, db: env.DB, rpId: url.hostname, origine: url.origin, ora: Date.now(), _s: undefined,
    async corpo(max = 20000) {
      const t = await request.text();
      if (t.length > max) throw new Fallito(413, "troppo-grande");
      try { const v = JSON.parse(t); if (v && typeof v === "object" && !Array.isArray(v)) return v; } catch (e) { /* sotto */ }
      throw new Fallito(400, "json");
    },
    // al massimo n richieste al minuto per questo indirizzo (un hash che dura un minuto, mai l'IP) e per questa azione
    async limite(azione, n, globale) {
      const minuto = Math.floor(c.ora / 60000);
      const chiave = globale ? azione + ":tutti" : azione + ":" + (await impronta(request, env, giornoRoma(c.ora), false));
      const r = await c.db.prepare("INSERT INTO limiti (chiave, minuto, n) VALUES (?1, ?2, 1) ON CONFLICT (chiave, minuto) DO UPDATE SET n = n + 1 RETURNING n").bind(chiave, minuto).first();
      if (r && r.n > n) throw new Fallito(429, "troppi-tentativi");
    },
    async sessione() {
      if (c._s !== undefined) return c._s;
      c._s = null;
      const tok = leggiCookie(request, COOKIE);
      if (!/^[A-Za-z0-9_-]{43}$/.test(tok)) return null;
      const hash = await sha256hex(tok);
      const r = await c.db.prepare("SELECT s.scade, s.creata AS sc, u.* FROM sessioni s JOIN utenti u ON u.id = s.utente WHERE s.hash = ?1").bind(hash).first();
      if (!r) return null;
      if (r.scade < c.ora) { await c.db.prepare("DELETE FROM sessioni WHERE hash = ?1").bind(hash).run(); return null; }
      c._s = { tok, hash, scade: r.scade, utente: r };
      return c._s;
    },
    async serveAccesso() {
      const s = await c.sessione();
      if (!s) throw new Fallito(401, "senza-accesso");
      return s;
    },
    async serveAdmin() {
      const s = await c.sessione();
      if (!s || !s.utente.admin) throw new Fallito(404, "non-trovato");
      return s;
    }
  };
  return c;
}
// le richieste che cambiano dati arrivano solo dalle pagine di GERICO: stessa origine, oppure (browser che non mandano
// Origin) Sec-Fetch-Site uguale a same-origin
const stessaOrigine = (c) => {
  const o = c.request.headers.get("Origin");
  if (o) return o === c.origine;
  return c.request.headers.get("Sec-Fetch-Site") === "same-origin";
};

const profilo = (u) => {
  let prefs = {};
  try { prefs = JSON.parse(u.prefs || "{}") || {}; } catch (e) { prefs = {}; }
  return { nome: u.nome, email: u.email || "", creato: u.creato, ultimo: u.ultimo, admin: !!u.admin, prefs };
};
async function nuovaSessione(c, utente) {
  const tok = b64u(casuali(32));
  const st = c.db.prepare("INSERT INTO sessioni (hash, utente, creata, scade) VALUES (?1, ?2, ?3, ?4)").bind(await sha256hex(tok), utente, c.ora, c.ora + SESSIONE_MS);
  return { tok, st };
}
async function prendiSfida(c, id, tipo) {
  if (typeof id !== "string" || !/^[A-Za-z0-9_-]{22}$/.test(id)) throw new Fallito(400, "sfida");
  const r = await c.db.prepare("DELETE FROM sfide WHERE id = ?1 RETURNING sfida, tipo, dati, scade").bind(id).first();
  if (!r || r.tipo !== tipo || r.scade < c.ora) throw new Fallito(400, "sfida-scaduta");
  return r;
}
const passkey = async (fn) => {
  try { return await fn(); } catch (e) { if (e instanceof ErrorePasskey) throw new Fallito(400, "passkey-" + e.codice); throw e; }
};

// ---------- account ----------
const senzaAdmin = async (c) => !!c.env.ADMIN_TOKEN && !(await c.db.prepare("SELECT 1 AS x FROM utenti WHERE admin = 1 LIMIT 1").first());
async function io(c) {
  const s = await c.sessione();
  // «avvio»: c'è ADMIN_TOKEN e ancora nessun amministratore (lo chiede solo il gestionale)
  const avvio = c.url.searchParams.has("admin") ? await senzaAdmin(c) : undefined;
  if (!s) {
    // un cookie che non vale più si toglie
    return json({ attivo: true, utente: null, avvio, mail: !!c.env.RESEND_API_KEY }, 200, leggiCookie(c.request, COOKIE) ? { "Set-Cookie": cookieVia() } : undefined);
  }
  const extra = {};
  const st = [];
  if (s.scade - c.ora < SESSIONE_MS - 864e5) {
    st.push(c.db.prepare("UPDATE sessioni SET scade = ?1 WHERE hash = ?2").bind(c.ora + SESSIONE_MS, s.hash));
    extra["Set-Cookie"] = cookieSessione(s.tok);
  }
  if (c.ora - s.utente.ultimo > 3600000) {
    st.push(c.db.prepare("UPDATE utenti SET ultimo = ?1 WHERE id = ?2").bind(c.ora, s.utente.id));
    s.utente.ultimo = c.ora;
  }
  if (st.length) await c.db.batch(st);
  return json({ attivo: true, utente: profilo(s.utente), avvio, mail: !!c.env.RESEND_API_KEY }, 200, extra);
}

async function registraOpzioni(c) {
  await c.limite("registra", 10);
  const b = await c.corpo(2000);
  const nome = pulisci(b.nome), email = pulisci(b.email || "").toLowerCase();
  if (!nome || nome.length > 40) throw new Fallito(400, "nome");
  if (email && (email.length > 160 || !EMAIL.test(email))) throw new Fallito(400, "email");
  const utente = b64u(casuali(16)), sfida = b64u(casuali(32)), id = b64u(casuali(16));
  await c.db.prepare("INSERT INTO sfide (id, sfida, tipo, dati, scade) VALUES (?1, ?2, 'registra', ?3, ?4)")
    .bind(id, sfida, JSON.stringify({ nome, email, utente }), c.ora + SFIDA_MS).run();
  return json({
    sfida: id,
    publicKey: {
      challenge: sfida,
      rp: { name: "GERICO", id: c.rpId },
      user: { id: utente, name: email || nome, displayName: nome },
      pubKeyCredParams: ALGORITMI.map((alg) => ({ type: "public-key", alg })),
      timeout: SFIDA_MS,
      attestation: "none",
      authenticatorSelection: { residentKey: "required", requireResidentKey: true, userVerification: "required" }
    }
  });
}

async function registraVerifica(c) {
  await c.limite("registra-ok", 10);
  const b = await c.corpo(60000);
  const s = await prendiSfida(c, b.sfida, "registra");
  const v = await passkey(() => verificaIscrizione(b.credenziale, { sfida: s.sfida, origine: c.origine, rpId: c.rpId }));
  if (await c.db.prepare("SELECT 1 AS x FROM credenziali WHERE id = ?1").bind(v.id).first()) throw new Fallito(409, "passkey-esiste");
  const d = JSON.parse(s.dati);
  const { tok, st } = await nuovaSessione(c, d.utente);
  await c.db.batch([
    c.db.prepare("INSERT INTO utenti (id, nome, email, admin, creato, ultimo, prefs) VALUES (?1, ?2, ?3, 0, ?4, ?4, '{}')").bind(d.utente, d.nome, d.email || null, c.ora),
    c.db.prepare("INSERT INTO credenziali (id, utente, chiave, alg, contatore, trasporti, sincronizzata, creata, usata) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?8)")
      .bind(v.id, d.utente, JSON.stringify(v.jwk), v.alg, v.contatore, JSON.stringify(v.trasporti), v.sincronizzata ? 1 : 0, c.ora),
    st
  ]);
  const u = await c.db.prepare("SELECT * FROM utenti WHERE id = ?1").bind(d.utente).first();
  return json({ utente: profilo(u), nuovo: true }, 200, { "Set-Cookie": cookieSessione(tok) });
}

// ---------- una passkey in più per l'account di chi è dentro (per un altro dispositivo o un altro gestore di passkey) ----------
async function passkeyOpzioni(c) {
  const s = await c.serveAccesso();
  await c.limite("passkey", 10);
  const u = s.utente, sfida = b64u(casuali(32)), id = b64u(casuali(16));
  const gia = await c.db.prepare("SELECT id FROM credenziali WHERE utente = ?1").bind(u.id).all();
  await c.db.prepare("INSERT INTO sfide (id, sfida, tipo, dati, scade) VALUES (?1, ?2, 'aggiungi', ?3, ?4)")
    .bind(id, sfida, JSON.stringify({ utente: u.id }), c.ora + SFIDA_MS).run();
  return json({
    sfida: id,
    publicKey: {
      challenge: sfida,
      rp: { name: "GERICO", id: c.rpId },
      user: { id: u.id, name: u.email || u.nome, displayName: u.nome },
      pubKeyCredParams: ALGORITMI.map((alg) => ({ type: "public-key", alg })),
      timeout: SFIDA_MS,
      attestation: "none",
      // le passkey che l'account ha già: un dispositivo che ne ha una per questo indirizzo non ne fa un'altra
      excludeCredentials: (gia.results || []).map((r) => ({ type: "public-key", id: r.id })),
      authenticatorSelection: { residentKey: "required", requireResidentKey: true, userVerification: "required" }
    }
  });
}
async function passkeyVerifica(c) {
  const s = await c.serveAccesso();
  await c.limite("passkey-ok", 10);
  const b = await c.corpo(60000);
  const sf = await prendiSfida(c, b.sfida, "aggiungi");
  if (JSON.parse(sf.dati).utente !== s.utente.id) throw new Fallito(400, "sfida-scaduta");
  const v = await passkey(() => verificaIscrizione(b.credenziale, { sfida: sf.sfida, origine: c.origine, rpId: c.rpId }));
  if (await c.db.prepare("SELECT 1 AS x FROM credenziali WHERE id = ?1").bind(v.id).first()) throw new Fallito(409, "passkey-esiste");
  await c.db.prepare("INSERT INTO credenziali (id, utente, chiave, alg, contatore, trasporti, sincronizzata, creata, usata) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?8)")
    .bind(v.id, s.utente.id, JSON.stringify(v.jwk), v.alg, v.contatore, JSON.stringify(v.trasporti), v.sincronizzata ? 1 : 0, c.ora).run();
  return json({ aggiunta: true });
}

// ---------- entrare su un altro dispositivo con un codice ----------
// Per i computer dove il QR delle passkey non funziona (il telefono parla al computer via Bluetooth, che sui PC aziendali
// spesso è spento): dal dispositivo dove è già dentro, la persona chiede un codice di 8 caratteri e lo scrive sull'altro.
// Vale 5 minuti e una volta sola, si salva solo come hash. 32 simboli (niente 0/O, 1/I) fanno 40 bit: con 10 tentativi al
// minuto per indirizzo e 100 in tutto, indovinarne uno in 5 minuti ha una probabilità di circa uno su due miliardi
const SIMBOLI = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
const CODICE_MS = 5 * 60 * 1000;
async function codice(c) {
  const s = await c.serveAccesso();
  await c.limite("codice", 5);
  const b = casuali(8);
  const k = Array.from(b, (x) => SIMBOLI[x & 31]).join("");
  await c.db.prepare("INSERT INTO sfide (id, sfida, tipo, dati, scade) VALUES (?1, '', 'codice', ?2, ?3)")
    .bind(await sha256hex("gerico-codice|" + k), JSON.stringify({ utente: s.utente.id }), c.ora + CODICE_MS).run();
  return json({ codice: k.slice(0, 4) + "-" + k.slice(4), minuti: CODICE_MS / 60000 });
}
async function codiceUsa(c) {
  await c.limite("codice-usa", 10);
  await c.limite("codice-usa", 100, true);
  const b = await c.corpo(500);
  const k = typeof b.codice === "string" ? b.codice.toUpperCase().replace(/[\s-]/g, "") : "";
  if (!new RegExp("^[" + SIMBOLI + "]{8}$").test(k)) throw new Fallito(400, "codice-scaduto");
  const r = await c.db.prepare("DELETE FROM sfide WHERE id = ?1 AND tipo = 'codice' RETURNING dati, scade").bind(await sha256hex("gerico-codice|" + k)).first();
  if (!r || r.scade < c.ora) throw new Fallito(400, "codice-scaduto");
  const u = await c.db.prepare("SELECT * FROM utenti WHERE id = ?1").bind(JSON.parse(r.dati).utente).first();
  if (!u) throw new Fallito(400, "codice-scaduto");
  const { tok, st } = await nuovaSessione(c, u.id);
  await c.db.batch([st, c.db.prepare("UPDATE utenti SET ultimo = ?1 WHERE id = ?2").bind(c.ora, u.id)]);
  u.ultimo = c.ora;
  return json({ utente: profilo(u) }, 200, { "Set-Cookie": cookieSessione(tok) });
}

async function accediOpzioni(c) {
  await c.limite("accedi", 20);
  const sfida = b64u(casuali(32)), id = b64u(casuali(16));
  await c.db.prepare("INSERT INTO sfide (id, sfida, tipo, dati, scade) VALUES (?1, ?2, 'accedi', '{}', ?3)").bind(id, sfida, c.ora + SFIDA_MS).run();
  return json({ sfida: id, publicKey: { challenge: sfida, rpId: c.rpId, timeout: SFIDA_MS, userVerification: "required", allowCredentials: [] } });
}

async function accediVerifica(c) {
  await c.limite("accedi-ok", 20);
  const b = await c.corpo(20000);
  const s = await prendiSfida(c, b.sfida, "accedi");
  const cred = b.credenziale || {};
  if (typeof cred.id !== "string" || !/^[A-Za-z0-9_-]{16,1400}$/.test(cred.id)) throw new Fallito(400, "passkey-credenziale");
  const k = await c.db.prepare("SELECT id, utente, chiave, alg, contatore FROM credenziali WHERE id = ?1").bind(cred.id).first();
  if (!k) throw new Fallito(404, "passkey-sconosciuta");
  const uh = cred.response && cred.response.userHandle;
  if (uh && uh !== k.utente) throw new Fallito(400, "passkey-utente");
  const v = await passkey(() => verificaAccesso(cred, { sfida: s.sfida, origine: c.origine, rpId: c.rpId, chiave: { alg: k.alg, jwk: JSON.parse(k.chiave) } }));
  // il contatore delle firme: le passkey sincronizzate (iCloud, Google) tengono sempre 0; le chiavi fisiche salgono a ogni
  // uso. Si tiene il più alto visto, senza bloccare chi ha un dispositivo che lo azzera: un account di un sito di notizie
  // non vale il rischio di lasciare fuori qualcuno per sempre
  const { tok, st } = await nuovaSessione(c, k.utente);
  await c.db.batch([
    c.db.prepare("UPDATE credenziali SET contatore = MAX(contatore, ?1), usata = ?2 WHERE id = ?3").bind(v.contatore, c.ora, k.id),
    c.db.prepare("UPDATE utenti SET ultimo = ?1 WHERE id = ?2").bind(c.ora, k.utente),
    st
  ]);
  const u = await c.db.prepare("SELECT * FROM utenti WHERE id = ?1").bind(k.utente).first();
  return json({ utente: profilo(u) }, 200, { "Set-Cookie": cookieSessione(tok) });
}

async function esci(c) {
  const s = await c.sessione();
  if (s) await c.db.prepare("DELETE FROM sessioni WHERE hash = ?1").bind(s.hash).run();
  return json({ uscito: true }, 200, { "Set-Cookie": cookieVia() });
}

// cancellare l'account cancella tutto, subito: l'account, le sue passkey (le chiavi pubbliche), le sessioni, le preferenze
async function cancella(c) {
  const s = await c.serveAccesso();
  const id = s.utente.id;
  const creds = (await c.db.prepare("SELECT id FROM credenziali WHERE utente = ?1").bind(id).all()).results || [];
  await c.db.batch([
    c.db.prepare("DELETE FROM credenziali WHERE utente = ?1").bind(id),
    c.db.prepare("DELETE FROM sessioni WHERE utente = ?1").bind(id),
    c.db.prepare("DELETE FROM utenti WHERE id = ?1").bind(id)
  ]);
  return json({ cancellato: true, passkey: creds.map((r) => r.id) }, 200, { "Set-Cookie": cookieVia() });
}

// le preferenze che seguono l'account: temi seguiti, paese, interessi (profilo della parte 5)
const SLUG = /^[a-z0-9-]{1,32}$/;
const INTERESSI = { sezioni: 12, temi: 40, mercati: 12, lettura: 6, terminal: 4 };
function validaPreferenze(b) {
  const out = {};
  if ("temi" in b) {
    if (!Array.isArray(b.temi) || b.temi.length > 300) throw new Fallito(400, "temi");
    const visti = new Set();
    out.temi = [];
    for (const t of b.temi) {
      const x = pulisci(t);
      if (!x || x.length > 80) throw new Fallito(400, "temi");
      if (!visti.has(x)) { visti.add(x); out.temi.push(x); }
    }
  }
  if ("paese" in b) {
    if (typeof b.paese !== "string" || !/^[A-Z]{2}$/.test(b.paese)) throw new Fallito(400, "paese");
    out.paese = b.paese;
  }
  if ("interessi" in b) {
    const i = b.interessi;
    if (!i || typeof i !== "object" || Array.isArray(i)) throw new Fallito(400, "interessi");
    const o = {};
    for (const [k, v] of Object.entries(i)) {
      if (k === "fatto") { o.fatto = v === true; continue; }
      if (!(k in INTERESSI)) throw new Fallito(400, "interessi");
      if (!Array.isArray(v) || v.length > INTERESSI[k]) throw new Fallito(400, "interessi");
      const lista = k === "temi" ? v.map((t) => pulisci(t)).filter((t) => t && t.length <= 80) : v.filter((x) => typeof x === "string" && SLUG.test(x));
      if (lista.length !== v.length) throw new Fallito(400, "interessi");
      o[k] = Array.from(new Set(lista));
    }
    out.interessi = o;
  }
  // i Principali dei mercati in prima pagina: i simboli scelti, al massimo sei (la pagina ne mostra sei)
  if ("principali" in b) {
    const v = b.principali;
    if (!Array.isArray(v) || v.length > 12 || !v.every((x) => typeof x === "string" && /^[A-Za-z0-9^=.\-]{1,20}$/.test(x))) throw new Fallito(400, "principali");
    out.principali = Array.from(new Set(v)).slice(0, 6);
  }
  return out;
}
async function preferenze(c) {
  const s = await c.serveAccesso();
  const nuove = validaPreferenze(await c.corpo(30000));
  const prefs = Object.assign(profilo(s.utente).prefs, nuove, { aggiornate: c.ora });
  const testo = JSON.stringify(prefs);
  if (testo.length > 30000) throw new Fallito(413, "troppo-grande");
  await c.db.prepare("UPDATE utenti SET prefs = ?1 WHERE id = ?2").bind(testo, s.utente.id).run();
  return json({ prefs });
}

// i tuoi dati, tutti: per vederli nel menu (?vedi=1) o scaricarli in un file
async function mieiDati(c) {
  const s = await c.serveAccesso();
  const u = s.utente, p = profilo(u);
  const [cr, se] = await c.db.batch([
    c.db.prepare("SELECT alg, sincronizzata, trasporti, creata, usata, chiave FROM credenziali WHERE utente = ?1 ORDER BY creata").bind(u.id),
    c.db.prepare("SELECT creata, scade FROM sessioni WHERE utente = ?1 AND scade > ?2 ORDER BY creata").bind(u.id, c.ora)
  ]);
  const iso = (t) => (t ? new Date(t).toISOString() : null);
  const dati = {
    sito: c.origine,
    scaricati: iso(c.ora),
    account: { nome: p.nome, email: p.email || null, iscritto: iso(p.creato), ultimoAccesso: iso(p.ultimo) },
    preferenze: { temiSeguiti: p.prefs.temi || [], paese: p.prefs.paese || null, interessi: p.prefs.interessi || null, principali: p.prefs.principali || null, aggiornate: iso(p.prefs.aggiornate) },
    passkey: (cr.results || []).map((r) => {
      let tr = [];
      try { tr = JSON.parse(r.trasporti); } catch (e) { tr = []; }
      return { creata: iso(r.creata), usata: iso(r.usata), algoritmo: r.alg === -7 ? "ES256" : "RS256", sincronizzata: !!r.sincronizzata, trasporti: tr, chiavePubblica: JSON.parse(r.chiave) };
    }),
    sessioni: (se.results || []).map((r) => ({ iniziata: iso(r.creata), scade: iso(r.scade) })),
    nota: "Sono tutti i dati che GERICO conserva sul tuo account. Le visite e gli errori delle pagine si contano senza legarli a te."
  };
  const extra = c.url.searchParams.get("vedi") ? undefined : { "Content-Disposition": 'attachment; filename="gerico-i-miei-dati.json"' };
  return json(dati, 200, extra);
}

// ---------- conteggi: visite e errori delle pagine, senza cookie e senza IP ----------
const PAGINE = new Set(["prima-pagina", "storia", "terminal", "come-funziona", "privacy", "glossario", "collabora", "tema", "archivio", "pensiero"]);
const STORIA = /^[a-z0-9][a-z0-9-]{0,150}$/;
// da dove arriva una visita: il nome del sito di provenienza (solo quello, mai l'indirizzo intero), raggruppato. «diretto»:
// senza provenienza (indirizzo scritto, preferiti, app che non la dicono, come WhatsApp)
const FONTI = [
  // la posta letta nel browser o nell'app di Gmail, prima di Google; e le app che su Android dicono il loro nome
  [/(^|\.)(mail\.google\.com|mail\.yahoo\.com|outlook\.(live|office|office365)\.com)$|^com\.google\.android\.gm$/, "posta"],
  [/^com\.google\.android\.apps\.magazines$/, "google-news"], [/^org\.telegram\./, "telegram"], [/^com\.linkedin\.android$/, "linkedin"],
  // gli assistenti prima dei motori dello stesso gruppo: gemini.google.com non è la ricerca di Google
  [/(^|\.)gemini\.google\.com$/, "gemini"], [/(^|\.)copilot\.microsoft\.com$/, "copilot"], [/(^|\.)search\.brave\.com$/, "brave"],
  [/(^|\.)news\.google\./, "google-news"], [/(^|\.)google\./, "google"], [/(^|\.)bing\.com$/, "bing"], [/(^|\.)duckduckgo\.com$/, "duckduckgo"],
  [/(^|\.)yahoo\./, "yahoo"], [/(^|\.)ecosia\.org$/, "ecosia"], [/(^|\.)qwant\.com$/, "qwant"], [/(^|\.)instagram\.com$/, "instagram"],
  [/(^|\.)(facebook\.com|fb\.me|messenger\.com)$/, "facebook"], [/(^|\.)(whatsapp\.com|wa\.me)$/, "whatsapp"], [/(^|\.)(t\.co|x\.com|twitter\.com)$/, "x"],
  [/(^|\.)(linkedin\.com|lnkd\.in)$/, "linkedin"], [/(^|\.)(t\.me|telegram\.org)$/, "telegram"], [/(^|\.)reddit\.com$/, "reddit"],
  [/(^|\.)threads\.(net|com)$/, "threads"], [/(^|\.)(chatgpt\.com|openai\.com)$/, "chatgpt"], [/(^|\.)perplexity\.ai$/, "perplexity"], [/(^|\.)claude\.ai$/, "claude"]
];
// i due indirizzi di GERICO sono lo stesso sito: chi passa dall'uno all'altro non arriva da nessuna parte
const NOSTRI = /^(gericonews\.com|gerico\.financialnews\.workers\.dev)$/;
// ?da= nei link che escono da GERICO: i pulsanti «Condividi» (WhatsApp e Telegram non dicono da dove si arriva) e la mail
// della domenica (Gmail nel browser sembra Google); «a» è l'avviso del mattino
const DA = { c: "condiviso", m: "domenica", a: "avviso" };
const fonteDi = (r) => {
  const h = String(r || "").toLowerCase().replace(/^www\./, "");
  if (!h) return "diretto";
  if (Object.values(DA).includes(h)) return h; // le pagine con lo script leggono ?da= da sole
  if (NOSTRI.test(h)) return "";
  if (!/^[a-z0-9.-]{1,80}$/.test(h) || !h.includes(".")) return "";
  for (const [re, k] of FONTI) if (re.test(h)) return k;
  return h.slice(0, 60);
};
const DISPOSITIVI = new Set(["telefono", "tablet", "computer"]);
// un tetto per indirizzo e minuto, tenuto solo nella memoria di questo processo: nessuna scrittura in più nel database
const finestre = new Map();
const tetto = (chiave, n) => {
  const m = Math.floor(Date.now() / 60000);
  if (finestre.size > 5000) finestre.clear();
  const f = finestre.get(chiave);
  if (!f || f.m !== m) { finestre.set(chiave, { m, n: 1 }); return true; }
  f.n += 1;
  return f.n <= n;
};
// ---------- le visite dell'amministratore non si contano ----------
// Né con il suo account (la sessione), né dalle reti che ha escluso dal gestionale: casa sua, con tutti i dispositivi e i
// browser collegati, anche quelli dove non è entrato. Della rete si tiene solo un'impronta (HMAC con il segreto), che
// scade dopo RETE_GIORNI giorni perché l'indirizzo di casa cambia; quello di chi legge si confronta solo in memoria e
// non si salva. IPv4 intero (la /24 comprenderebbe anche i vicini), IPv6 la /64 (la seconda metà cambia da sola)
const RETE_GIORNI = 30;
function reteDi(request) {
  const ip = request.headers.get("CF-Connecting-IP") || "";
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)) return ip;
  if (!ip.includes(":")) return "";
  const [a, b = ""] = ip.split("::");
  const sx = a ? a.split(":") : [], dx = b ? b.split(":") : [];
  const tutti = ip.includes("::") ? sx.concat(Array(Math.max(0, 8 - sx.length - dx.length)).fill("0"), dx) : sx;
  return tutti.slice(0, 4).map((g) => (parseInt(g || "0", 16) || 0).toString(16)).join(":") + "::/64";
}
async function impRete(env, request) {
  const rete = reteDi(request);
  if (!rete) return "";
  if (!env.STATS_SALT && !saleProcesso) saleProcesso = casuali(32);
  const k = await crypto.subtle.importKey("raw", env.STATS_SALT ? enc.encode(env.STATS_SALT) : saleProcesso, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode("gerico-rete|" + rete)))).slice(0, 32);
}
// le reti escluse, tenute in memoria per 5 minuti: una lettura del database ogni tanto, non una per visita
let reti = { t: 0, set: new Set() };
async function retiEscluse(c) {
  if (c.ora - reti.t > 300000) {
    const r = await c.db.prepare("SELECT hash FROM esclusi WHERE scade > ?1").bind(c.ora).all();
    reti = { t: c.ora, set: new Set((r.results || []).map((x) => x.hash)) };
  }
  return reti.set;
}
async function dellAmministratore(c) {
  const s = await c.sessione();
  if (s && s.utente.admin) return true;
  const esclusi = await retiEscluse(c);
  return esclusi.size > 0 && esclusi.has(await impRete(c.env, c.request));
}

// i robot che eseguono il JavaScript delle pagine (Googlebot, Bingbot, le anteprime, i browser senza finestra, Lighthouse)
// mandano la visita come un browser: dal nome che dichiarano non si contano. Senza nome, nemmeno
const ROBOT = /bot\b|bot\/|crawl|spider|slurp|headless|lighthouse|pagespeed|preview|facebookexternalhit|embedly|python|curl|wget|node-fetch|axios|go-http|java\/|whatsapp|mastodon|iframely|googleother|google-|feedfetcher|externalagent|externalfetcher|-user\/|monitor|uptime/i;
const robot = (request) => { const ua = request.headers.get("User-Agent") || ""; return !ua || ROBOT.test(ua); };

let ultimaPulizia = 0;
async function visita(c) {
  const b = await c.corpo(1000);
  const p = String(b.p || ""), paese = String(b.c || ""), lingua = String(b.l || ""), disp = String(b.d || "");
  if (!PAGINE.has(p) || !/^[A-Z]{2}$/.test(paese) || !["it", "en"].includes(lingua) || !DISPOSITIVI.has(disp)) throw new Fallito(400, "visita");
  // la provenienza arriva solo con la prima pagina di una visita; la storia, con le pagine delle storie
  await conta(c, { p, paese, lingua, disp, fonte: typeof b.r === "string" ? fonteDi(b.r) : "", storia: p === "storia" && typeof b.s === "string" ? b.s : "" });
  return vuota();
}
// una visita: la conta /api/visita (pagine con lo script) o il Worker quando consegna una pagina statica.
// sospetta: una pagina statica aperta senza dire da dove si arriva. Chi in un giorno fa solo visite così è probabilmente un
// programma che si finge un browser, e nel gestionale sta a parte; una provenienza, un'altra pagina aperta da GERICO o una
// pagina con lo script lo rimettono tra i lettori, con tutte le sue visite di quel giorno. È una stima
async function conta(c, { p, paese, lingua, disp, fonte, storia, sospetta }) {
  if (robot(c.request) || await dellAmministratore(c)) return;
  const giorno = giornoRoma(c.ora);
  const chi = await impronta(c.request, c.env, giorno, true);
  if (!tetto("v" + chi, 60)) return;
  const st = [c.db.prepare("INSERT INTO visite (giorno, pagina, paese, lingua, dispositivo, n) VALUES (?1, ?2, ?3, ?4, ?5, 1) ON CONFLICT (giorno, pagina, paese, lingua, dispositivo) DO UPDATE SET n = n + 1")
    .bind(giorno, p, paese, lingua, disp)];
  if (fonte) st.push(c.db.prepare("INSERT INTO provenienze (giorno, fonte, n) VALUES (?1, ?2, 1) ON CONFLICT (giorno, fonte) DO UPDATE SET n = n + 1").bind(giorno, fonte));
  if (storia && STORIA.test(storia)) {
    st.push(c.db.prepare("INSERT INTO letture (giorno, storia, n) VALUES (?1, ?2, 1) ON CONFLICT (giorno, storia) DO UPDATE SET n = n + 1").bind(giorno, storia));
  }
  if (c.env.STATS_SALT) st.push(c.db.prepare("INSERT INTO unici (giorno, hash, n, vera) VALUES (?1, ?2, 1, ?3) ON CONFLICT (giorno, hash) DO UPDATE SET n = n + 1, vera = MAX(vera, excluded.vera)").bind(giorno, chi, sospetta ? 0 : 1));
  await c.db.batch(st);
  if (c.ora - ultimaPulizia > 3600000) { ultimaPulizia = c.ora; c.ctx.waitUntil(pulizia(c.env).catch(() => {})); }
}

// ---------- le pagine statiche (storie, temi, archivio, pensieri) non hanno script: la visita la conta il Worker
// quando le consegna, dalla richiesta stessa. Sono le pagine dove arriva chi viene da Google o da un link condiviso ----------
const STATICHE = [
  [/^\/(en\/)?s\/([a-z0-9][a-z0-9-]{0,150})(\.html)?\/?$/, "storia"],
  [/^\/(en\/)?tema\/[a-z0-9-]{1,80}(\.html)?\/?$/, "tema"],
  [/^\/(en\/)?archivio(-[0-9]{4}-[0-9]{2})?(\.html)?\/?$/, "archivio"],
  [/^\/(en\/)?pensiero\/[0-9]{4}-[0-9]{2}-[0-9]{2}(\.html)?\/?$/, "pensiero"]
];
const dispositivoDi = (ua) => /iPad|Tablet|Android(?!.*Mobile)/i.test(ua) ? "tablet" : /Mobi|iPhone|Android/i.test(ua) ? "telefono" : "computer";
async function contaStatica(request, env, ctx, pagina, m) {
  // le anteprime del browser e i link aperti «in sottofondo» non sono visite
  if (request.method !== "GET" || /prefetch|prerender/i.test(request.headers.get("Sec-Purpose") || request.headers.get("Purpose") || "")) return;
  // solo un browser vero che apre la pagina (Chrome, Firefox e Safari lo dicono così): i programmi che scaricano le
  // pagine, anche quando si presentano come Chrome, non mandano queste intestazioni
  const h = request.headers;
  // chi è già stato sul sito passa dal service worker (sw.js), che chiede la pagina con Dest «empty» e Mode «navigate»
  const dest = h.get("Sec-Fetch-Dest");
  if ((dest !== "document" && dest !== "empty") || h.get("Sec-Fetch-Mode") !== "navigate" || !h.get("Accept-Language")) return;
  const c = contesto(request, env, ctx);
  await prepara(c.db);
  let fonte = DA[new URL(request.url).searchParams.get("da")] || "diretto";
  const ref = request.headers.get("Referer");
  if (ref && fonte !== DA.m) { try { fonte = fonteDi(new URL(ref).hostname); } catch (e) { fonte = ""; } }
  // il paese no: la privacy promette quello scelto nel sito, non quello della connessione, e qui non c'è una scelta
  await conta(c, {
    p: pagina, paese: "XX", lingua: m[1] ? "en" : "it",
    disp: dispositivoDi(request.headers.get("User-Agent") || ""), fonte, storia: pagina === "storia" ? m[2] : "",
    sospetta: fonte === "diretto" && dest === "document" // «empty» è il service worker: su quel dispositivo GERICO c'era già stato
  });
}

const firmaErrore = async (e) => (await sha256hex([e.tipo, e.messaggio, e.file, e.riga].join("|"))).slice(0, 32);
async function annotaErrore(db, e, ora) {
  const firma = await firmaErrore(e);
  await db.prepare("INSERT INTO errori (firma, tipo, messaggio, file, riga, pagina, n, primo, ultimo) VALUES (?1, ?2, ?3, ?4, ?5, ?6, 1, ?7, ?7) ON CONFLICT (firma) DO UPDATE SET n = n + 1, ultimo = ?7, pagina = ?6")
    .bind(firma, e.tipo, e.messaggio, e.file, e.riga, e.pagina, ora).run();
}
async function errore(c) {
  const b = await c.corpo(2000);
  const messaggio = pulisci(b.m).slice(0, 300), file = pulisci(b.f).slice(0, 200), riga = Number.isInteger(b.r) && b.r >= 0 && b.r < 1e7 ? b.r : 0, pagina = String(b.p || "");
  if (!messaggio || (file && !/^\/[\w./-]*$/.test(file)) || !(PAGINE.has(pagina) || pagina === "admin")) throw new Fallito(400, "errore");
  const chi = await impronta(c.request, c.env, giornoRoma(c.ora), false);
  if (!tetto("e" + chi, 20)) return vuota();
  // un tetto nel database (il limite qui sopra vale per un'istanza del Worker sola): oltre 200 errori diversi delle
  // pagine, uno nuovo non si annota; quelli già in elenco continuano a contare
  const e = { tipo: "js", messaggio, file, riga, pagina };
  const quanti = await c.db.prepare("SELECT COUNT(*) AS n FROM errori WHERE tipo = 'js'").first();
  if (quanti && quanti.n >= 200 && !(await c.db.prepare("SELECT 1 AS x FROM errori WHERE firma = ?1").bind(await firmaErrore(e)).first())) return vuota();
  await annotaErrore(c.db, e, c.ora);
  return vuota();
}

// ---------- segnalazioni: chi legge dice che in una storia c'è un errore. Solo il testo, la storia e la lingua: niente
// account, niente IP, niente email. Le legge Riccardo nel gestionale; dopo 180 giorni si cancellano ----------
async function segnala(c) {
  await c.limite("segnala", 5);
  await c.limite("segnala", 60, true);
  const b = await c.corpo(4000);
  const storia = String(b.s || ""), testo = pulisci(b.t), lingua = b.l === "en" ? "en" : "it";
  if (!STORIA.test(storia)) throw new Fallito(400, "storia");
  if (testo.length < 5 || testo.length > 1000) throw new Fallito(400, "testo");
  // un tetto: con 200 segnalazioni da leggere, le nuove aspettano che l'amministratore legga le vecchie
  const da = await c.db.prepare("SELECT COUNT(*) AS n FROM segnalazioni WHERE letta = 0").first();
  if (da && da.n >= 200) throw new Fallito(429, "troppi-tentativi");
  await c.db.prepare("INSERT INTO segnalazioni (storia, testo, lingua, creata) VALUES (?1, ?2, ?3, ?4)").bind(storia, testo, lingua, c.ora).run();
  return json({ ricevuta: true });
}

async function adminSegnalazione(c) {
  await c.serveAdmin();
  const b = await c.corpo(500);
  const id = Number(b.id);
  if (!Number.isInteger(id) || id < 1) throw new Fallito(400, "id");
  if (b.azione === "letta") await c.db.prepare("UPDATE segnalazioni SET letta = 1 WHERE id = ?1").bind(id).run();
  else if (b.azione === "da-leggere") await c.db.prepare("UPDATE segnalazioni SET letta = 0 WHERE id = ?1").bind(id).run();
  else if (b.azione === "cancella") await c.db.prepare("DELETE FROM segnalazioni WHERE id = ?1").bind(id).run();
  else throw new Fallito(400, "azione");
  return json({ fatto: true });
}

// un errore già sistemato si toglie dall'elenco; se si ripresenta torna, contato da capo
async function adminErrore(c) {
  await c.serveAdmin();
  const b = await c.corpo(500);
  const firma = typeof b.firma === "string" ? b.firma : "";
  if (!/^[0-9a-f]{32}$/.test(firma) || b.azione !== "risolto") throw new Fallito(400, "errore");
  await c.db.prepare("DELETE FROM errori WHERE firma = ?1").bind(firma).run();
  return json({ fatto: true });
}

// ---------- gestionale ----------
async function adminAttiva(c) {
  const s = await c.serveAccesso();
  await c.limite("admin", 5);
  await c.limite("admin", 20, true);
  if (!c.env.ADMIN_TOKEN) throw new Fallito(404, "non-trovato");
  const esiste = await c.db.prepare("SELECT id FROM utenti WHERE admin = 1 LIMIT 1").first();
  if (esiste && esiste.id !== s.utente.id) throw new Fallito(404, "non-trovato");
  const b = await c.corpo(2000);
  const a = await sha256(enc.encode(String(b.codice || ""))), t = await sha256(enc.encode(String(c.env.ADMIN_TOKEN)));
  if (!crypto.subtle.timingSafeEqual(a, t)) throw new Fallito(403, "codice");
  await c.db.prepare("UPDATE utenti SET admin = 1 WHERE id = ?1").bind(s.utente.id).run();
  return json({ admin: true });
}

// il primo giorno intero con le visite sospette a parte (conta()): prima sono mescolate ai lettori
const SEPARATE_DAL = "2026-12-24";
async function adminDati(c) {
  const s = await c.serveAdmin();
  const giorni = Math.min(400, Math.max(7, Number(c.url.searchParams.get("giorni")) || 30));
  const oggi = giornoRoma(c.ora), dal = spostaGiorno(oggi, 1 - giorni);
  // le visite si guardano dal giorno scelto dall'amministratore (prima ci sono anche le sue): quelle di prima restano
  const vd = String(profilo(s.utente).prefs.visiteDal || "");
  const visiteDal = /^\d{4}-\d{2}-\d{2}$/.test(vd) ? vd : "";
  const dalV = visiteDal > dal ? visiteDal : dal;
  const rete = await impRete(c.env, c.request);
  const s7 = spostaGiorno(oggi, -7), s14 = spostaGiorno(oggi, -14);
  const q = (sql, ...a) => c.db.prepare(sql).bind(...a);
  const r = await c.db.batch([
    q("SELECT COUNT(*) AS n FROM utenti"),
    q("SELECT u.id, u.nome, u.email, u.admin, u.creato, u.ultimo, u.prefs, (SELECT COUNT(*) FROM credenziali k WHERE k.utente = u.id) AS passkey FROM utenti u ORDER BY u.creato DESC LIMIT 1000"),
    q("SELECT giorno, SUM(n) AS n FROM visite WHERE giorno >= ?1 GROUP BY giorno ORDER BY giorno", dalV),
    q("SELECT pagina AS k, SUM(n) AS n FROM visite WHERE giorno >= ?1 GROUP BY pagina ORDER BY n DESC", dalV),
    q("SELECT paese AS k, SUM(n) AS n FROM visite WHERE giorno >= ?1 GROUP BY paese ORDER BY n DESC", dalV),
    q("SELECT lingua AS k, SUM(n) AS n FROM visite WHERE giorno >= ?1 GROUP BY lingua ORDER BY n DESC", dalV),
    q("SELECT dispositivo AS k, SUM(n) AS n FROM visite WHERE giorno >= ?1 GROUP BY dispositivo ORDER BY n DESC", dalV),
    q("SELECT giorno, unici, sospetti, sospette FROM giorni WHERE giorno >= ?1", dalV),
    q("SELECT COUNT(*) AS unici, COALESCE(SUM(vera = 0), 0) AS sospetti, COALESCE(SUM(CASE WHEN vera = 0 THEN n END), 0) AS sospette FROM unici WHERE giorno = ?1 AND giorno >= ?2", oggi, dalV),
    q("SELECT firma, tipo, messaggio, file, riga, pagina, n, primo, ultimo FROM errori ORDER BY ultimo DESC LIMIT 200"),
    q("SELECT fonte AS k, SUM(n) AS n FROM provenienze WHERE giorno >= ?1 GROUP BY fonte ORDER BY n DESC LIMIT 40", dalV),
    q("SELECT storia AS k, SUM(n) AS n FROM letture WHERE giorno >= ?1 GROUP BY storia ORDER BY n DESC LIMIT 25", dalV),
    q("SELECT id, storia, testo, lingua, creata, letta FROM segnalazioni ORDER BY letta, creata DESC LIMIT 200"),
    q("SELECT scade FROM esclusi WHERE hash = ?1 AND scade > ?2", rete, c.ora),
    q("SELECT COUNT(*) AS n FROM esclusi WHERE scade > ?1", c.ora),
    // la settimana: gli ultimi sette giorni pieni (oggi no, non è finito) contro i sette prima
    q("SELECT (SELECT COALESCE(SUM(n), 0) FROM visite WHERE giorno >= ?1 AND giorno < ?2) AS v, (SELECT COALESCE(SUM(n), 0) FROM visite WHERE giorno >= ?3 AND giorno < ?1) AS vp, " +
      "(SELECT COALESCE(SUM(unici), 0) FROM giorni WHERE giorno >= ?1 AND giorno < ?2) AS u, (SELECT COALESCE(SUM(unici), 0) FROM giorni WHERE giorno >= ?3 AND giorno < ?1) AS up, " +
      "(SELECT COALESCE(SUM(sospette), 0) FROM giorni WHERE giorno >= ?1 AND giorno < ?2) AS sv, (SELECT COALESCE(SUM(sospette), 0) FROM giorni WHERE giorno >= ?3 AND giorno < ?1) AS svp, " +
      "(SELECT COALESCE(SUM(sospetti), 0) FROM giorni WHERE giorno >= ?1 AND giorno < ?2) AS su, (SELECT COALESCE(SUM(sospetti), 0) FROM giorni WHERE giorno >= ?3 AND giorno < ?1) AS sup", s7, oggi, s14),
    q("SELECT fonte AS k, SUM(CASE WHEN giorno >= ?1 THEN n ELSE 0 END) AS ora, SUM(CASE WHEN giorno < ?1 THEN n ELSE 0 END) AS prima FROM provenienze WHERE giorno >= ?3 AND giorno < ?2 GROUP BY fonte ORDER BY ora DESC, prima DESC LIMIT 40", s7, oggi, s14),
    q("SELECT storia AS k, SUM(n) AS n FROM letture WHERE giorno >= ?1 AND giorno < ?2 GROUP BY storia ORDER BY n DESC LIMIT 5", s7, oggi),
    // le iscrizioni degli ultimi 16 giorni: il giorno di Roma di ognuna si calcola qui sotto
    q("SELECT creato FROM utenti WHERE creato > ?1", c.ora - 16 * 864e5)
  ]);
  const righe = (i) => r[i].results || [];
  const iscrittiGiorno = {};
  const elenco = righe(1).map((u) => {
    const p = profilo(u).prefs;
    const g = giornoRoma(u.creato);
    if (g >= dal) iscrittiGiorno[g] = (iscrittiGiorno[g] || 0) + 1;
    return { nome: u.nome, email: u.email || "", admin: !!u.admin, creato: u.creato, ultimo: u.ultimo, passkey: u.passkey, paese: p.paese || "", temi: (p.temi || []).length, interessi: p.interessi || null };
  });
  // i visitatori di ogni giorno, i sospetti a parte (oggi le impronte ci sono ancora)
  const gente = {};
  for (const x of righe(7).concat(c.env.STATS_SALT ? righe(8).map((y) => ({ giorno: oggi, ...y })) : [])) {
    const g = gente[x.giorno] || (gente[x.giorno] = { unici: 0, sospetti: 0, sospette: 0 });
    for (const k of Object.keys(g)) g[k] += x[k];
  }
  // una visita sospetta è sempre «diretta»: dalle provenienze si toglie lì
  const senzaSospette = (lista, campo, tolte) => lista.map((x) => (x.k === "diretto" ? { ...x, [campo]: Math.max(0, x[campo] - tolte) } : x));
  const visite = {};
  righe(2).forEach((x) => { visite[x.giorno] = x.n; });
  const serie = [];
  for (let i = 1 - giorni; i <= 0; i++) {
    const g = spostaGiorno(oggi, i);
    const contato = g >= dalV, chi = gente[g] || { unici: 0, sospetti: 0, sospette: 0 };
    serie.push({ giorno: g, iscritti: iscrittiGiorno[g] || 0, visite: contato ? Math.max(0, (visite[g] || 0) - chi.sospette) : null,
      unici: c.env.STATS_SALT && contato ? chi.unici - chi.sospetti : null, sospette: contato ? chi.sospette : 0, sospetti: contato ? chi.sospetti : 0 });
  }
  const nuovi = righe(r.length - 1).map((x) => giornoRoma(x.creato));
  const sett = righe(r.length - 4)[0] || {};
  const settimana = {
    dal: s7, al: spostaGiorno(oggi, -1), visite: Math.max(0, sett.v - sett.sv), visitePrima: Math.max(0, sett.vp - sett.svp), unici: sett.u - sett.su, uniciPrima: sett.up - sett.sup,
    sospette: sett.sv, sospetti: sett.su,
    fonti: senzaSospette(senzaSospette(righe(r.length - 3), "ora", sett.sv), "prima", sett.svp), storie: righe(r.length - 2),
    iscritti: nuovi.filter((g) => g >= s7 && g < oggi).length, iscrittiPrima: nuovi.filter((g) => g >= s14 && g < s7).length,
    // dal 18 dicembre 2026 si contano anche le pagine statiche: un confronto a cavallo di quel giorno sale per il conteggio
    conteggioNuovo: s14 < "2026-12-18" && oggi > "2026-12-18", parziale: !!visiteDal && visiteDal > s14,
    separate: s14 >= SEPARATE_DAL
  };
  // la mail della domenica: iscritti confermati, quanti negli ultimi sette giorni e nei sette prima, da che pagina, e gli ultimi invii
  const m = (await c.db.batch([
    q("SELECT COUNT(*) AS attivi, COALESCE(SUM(confermata > ?1), 0) AS nuovi, COALESCE(SUM(confermata > ?2 AND confermata <= ?1), 0) AS nuoviPrima, " +
      "COALESCE(SUM(lingua = 'en'), 0) AS inglese FROM mail WHERE stato = 'attivo'", c.ora - 7 * 864e5, c.ora - 14 * 864e5),
    q("SELECT COUNT(*) AS n FROM mail WHERE stato = 'attesa'"),
    q("SELECT COALESCE(da, '') AS k, COUNT(*) AS n FROM mail WHERE stato = 'attivo' GROUP BY k ORDER BY n DESC"),
    q("SELECT giorno, n FROM invii WHERE n > 0 ORDER BY giorno DESC LIMIT 8"),
    q("SELECT COUNT(*) AS attivi, COALESCE(SUM(creata > ?1), 0) AS nuovi FROM avvisi", c.ora - 7 * 864e5)
  ])).map((x) => x.results || []);
  return json({
    ora: c.ora, oggi, giorni, settimana, avvisi: m[4][0],
    mail: { accesa: !!c.env.RESEND_API_KEY, ...m[0][0], attesa: m[1][0].n, da: m[2], invii: m[3], alGiorno: DOMENICA_AL_GIORNO },
    segreti: { adminToken: !!c.env.ADMIN_TOKEN, statsSalt: !!c.env.STATS_SALT, githubAvvio: !!c.env.GITHUB_AVVIO },
    iscritti: { totale: (righe(0)[0] || {}).n || 0, elenco },
    serie,
    pagine: righe(3), paesi: righe(4), lingue: righe(5), dispositivi: righe(6),
    errori: righe(9), provenienze: senzaSospette(righe(10), "n", serie.reduce((a, x) => a + x.sospette, 0)).filter((x) => x.n > 0), letture: righe(11), segnalazioni: righe(12),
    visiteDal, rete: { esclusa: righe(13).length > 0, scade: (righe(13)[0] || {}).scade || null }, retiEscluse: (righe(14)[0] || {}).n || 0
  });
}
// le visite dell'amministratore: questa rete esclusa o no, il suo dispositivo tolto dai visitatori unici di oggi, e da
// che giorno guardare le visite nel gestionale (nelle sue preferenze)
async function adminVisite(c) {
  const s = await c.serveAdmin();
  const b = await c.corpo(500);
  const oggi = giornoRoma(c.ora);
  // il visitatore unico di oggi che era lui, da questo dispositivo e questa rete
  const togliOggi = async () => c.db.prepare("DELETE FROM unici WHERE giorno = ?1 AND hash = ?2").bind(oggi, await impronta(c.request, c.env, oggi, true));
  if (b.azione === "togli-oggi") {
    await (await togliOggi()).run();
  } else if (b.azione === "escludi-rete" || b.azione === "conta-rete") {
    const h = await impRete(c.env, c.request);
    if (!h) throw new Fallito(400, "rete");
    if (b.azione === "escludi-rete") {
      await c.db.batch([
        c.db.prepare("INSERT INTO esclusi (hash, creato, scade) VALUES (?1, ?2, ?3) ON CONFLICT (hash) DO UPDATE SET scade = ?3").bind(h, c.ora, c.ora + RETE_GIORNI * 864e5),
        await togliOggi()
      ]);
    } else {
      await c.db.prepare("DELETE FROM esclusi WHERE hash = ?1").bind(h).run();
    }
    reti.t = 0;
  } else if (b.azione === "dal") {
    const dal = String(b.dal || "");
    if (dal && !/^\d{4}-\d{2}-\d{2}$/.test(dal)) throw new Fallito(400, "dal");
    const prefs = profilo(s.utente).prefs;
    if (dal) prefs.visiteDal = dal;
    else delete prefs.visiteDal;
    await c.db.prepare("UPDATE utenti SET prefs = ?1 WHERE id = ?2").bind(JSON.stringify(prefs), s.utente.id).run();
  } else {
    throw new Fallito(400, "azione");
  }
  return json({ fatto: true });
}

// la pagina del gestionale: solo per l'amministratore, e per tutti finché non c'è (con ADMIN_TOKEN impostato), per
// fare l'accesso e scrivere il codice. Per chiunque altro è una pagina che non c'è, come le altre (il 404 del sito)
let cspAdmin = "";
async function paginaAdmin(request, env) {
  if (!env.DB || !["GET", "HEAD"].includes(request.method)) return env.ASSETS.fetch(request);
  const c = contesto(request, env, null);
  await prepara(env.DB);
  const s = await c.sessione();
  const admin = s && s.utente.admin;
  const avvio = !admin && (await senzaAdmin(c));
  if (!admin && !avvio) return env.ASSETS.fetch(new Request(new URL("/admin", c.url), { method: "GET" }));
  // con la barra in fondo gli indirizzi relativi della pagina (assets/...) non tornerebbero
  if (c.url.pathname !== "/admin") return new Response(null, { status: 302, headers: { Location: "/admin", "Cache-Control": "no-store" } });
  if (!cspAdmin) {
    const hash = [];
    for (const m of ADMIN_HTML.matchAll(/<script>([\s\S]*?)<\/script>/g)) hash.push("'sha256-" + btoa(String.fromCharCode(...(await sha256(enc.encode(m[1]))))) + "'");
    cspAdmin = "default-src 'self'; script-src 'self' " + hash.join(" ") + "; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; manifest-src 'self'";
  }
  return new Response(request.method === "HEAD" ? null : ADMIN_HTML, {
    headers: {
      "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": cspAdmin,
      "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "same-origin", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
      "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()"
    }
  });
}

// ---------- pulizia: sessioni e sfide scadute, limiti vecchi, visitatori unici dei giorni passati ridotti a un numero ----------
async function pulizia(env) {
  if (!env.DB) return;
  await prepara(env.DB);
  const ora = Date.now(), oggi = giornoRoma(ora), vecchio = spostaGiorno(oggi, -400);
  await env.DB.batch([
    env.DB.prepare("DELETE FROM sessioni WHERE scade < ?1").bind(ora),
    env.DB.prepare("DELETE FROM sfide WHERE scade < ?1").bind(ora),
    env.DB.prepare("DELETE FROM limiti WHERE minuto < ?1").bind(Math.floor(ora / 60000) - 60),
    env.DB.prepare("INSERT INTO giorni (giorno, unici, sospetti, sospette) SELECT giorno, COUNT(*), SUM(vera = 0), COALESCE(SUM(CASE WHEN vera = 0 THEN n END), 0) FROM unici WHERE giorno < ?1 GROUP BY giorno " +
      "ON CONFLICT (giorno) DO UPDATE SET unici = giorni.unici + excluded.unici, sospetti = giorni.sospetti + excluded.sospetti, sospette = giorni.sospette + excluded.sospette").bind(oggi),
    env.DB.prepare("DELETE FROM unici WHERE giorno < ?1").bind(oggi),
    env.DB.prepare("DELETE FROM errori WHERE ultimo < ?1").bind(ora - 30 * 864e5),
    env.DB.prepare("DELETE FROM visite WHERE giorno < ?1").bind(vecchio),
    env.DB.prepare("DELETE FROM provenienze WHERE giorno < ?1").bind(vecchio),
    env.DB.prepare("DELETE FROM letture WHERE giorno < ?1").bind(vecchio),
    env.DB.prepare("DELETE FROM segnalazioni WHERE creata < ?1").bind(ora - 180 * 864e5),
    env.DB.prepare("DELETE FROM mail WHERE stato = 'attesa' AND creata < ?1").bind(ora - 7 * 864e5),
    env.DB.prepare("DELETE FROM esclusi WHERE scade < ?1").bind(ora),
    env.DB.prepare("DELETE FROM giorni WHERE giorno < ?1").bind(vecchio)
  ]);
}

// ---------- smistamento ----------
// ---------- la mail della domenica (worker/mail.js) ----------
const TOKEN_MAIL = /^[A-Za-z0-9_-]{32}$/;
const MAIL_DA = new Set(["prima", "storia", "tema", "archivio", "pensiero", "account"]); // il tipo di pagina da cui arriva l'iscrizione
// Resend gratis manda 100 mail al giorno in tutto: la domenica al massimo 80, così le conferme trovano posto anche quel
// giorno; e al massimo 60 conferme al giorno, così un robot che riempie il modulo non finisce le mail di tutti
const DOMENICA_AL_GIORNO = 80, CONFERME_AL_GIORNO = 60;
const guastoMail = (db, cosa, e) => annotaErrore(db, { tipo: "worker", messaggio: cosa + ": " + String((e && e.message) || e).slice(0, 200), file: "mail", riga: 0, pagina: "mail" }, Date.now());

// l'iscrizione: {email, l, da} in JSON dalla prima pagina, oppure il modulo senza script delle altre pagine, che vuole una
// pagina come risposta
async function mailIscrivi(c) {
  const modulo = /^application\/x-www-form-urlencoded/i.test(c.request.headers.get("Content-Type") || "");
  if (!modulo) { await chiediMail(c, await c.corpo(1000)); return json({ ok: true }); }
  const b = Object.fromEntries(new URLSearchParams((await c.request.text()).slice(0, 1000))), lingua = linguaDi(b.l);
  // la pagina da cui arriva, per tornarci: solo una pagina di GERICO
  let torna = "";
  try { const u = new URL(c.request.headers.get("Referer") || ""); if (u.origin === c.origine && /^\/[a-z0-9]/i.test(u.pathname) && !/^\/(api|admin)/.test(u.pathname)) torna = u.pathname; } catch (e) { /* niente */ }
  try {
    if (!b.sito) await chiediMail(c, b); // il campo nascosto lo riempiono solo i robot: stessa risposta, nessuna mail
    return paginaMail("posta", lingua, { torna, email: pulisci(b.email || "").slice(0, 160) });
  } catch (e) {
    if (!(e instanceof Fallito)) throw e;
    if (e.codice === "email") return paginaMail("sbagliata", lingua, { stato: 400, torna, modulo: { email: pulisci(b.email || "").slice(0, 160), da: MAIL_DA.has(b.da) ? b.da : "" } });
    return paginaMail({ "troppi-tentativi": "tentativi", "mail-domani": "domani", "mail-spenta": "spenta" }[e.codice] || "invio", lingua, { stato: e.stato, torna });
  }
}
async function chiediMail(c, b) {
  if (!c.env.RESEND_API_KEY) throw new Fallito(503, "mail-spenta");
  await c.limite("mail", 5);
  const email = pulisci(b.email || "").toLowerCase(), lingua = linguaDi(b.l), da = MAIL_DA.has(b.da) ? b.da : null;
  if (!email || email.length > 160 || !EMAIL.test(email)) throw new Fallito(400, "email");
  const r = await c.db.prepare("SELECT token, stato, creata FROM mail WHERE email = ?1").bind(email).first();
  // chi è già iscritto, o ha chiesto la conferma da meno di dieci minuti, non riceve un'altra mail (e la risposta è la
  // stessa: da qui non si scopre chi è iscritto)
  if (r && (r.stato === "attivo" || c.ora - r.creata < 10 * 60000)) return;
  const oggi = await c.db.prepare("SELECT COUNT(*) AS n FROM mail WHERE creata > ?1").bind(c.ora - 864e5).first();
  if (oggi && oggi.n >= CONFERME_AL_GIORNO) throw new Fallito(503, "mail-domani");
  const token = r ? r.token : b64u(casuali(24));
  await c.db.prepare("INSERT INTO mail (email, token, stato, lingua, creata, da) VALUES (?1, ?2, 'attesa', ?3, ?4, ?5) ON CONFLICT (email) DO UPDATE SET creata = ?4, lingua = ?3, da = ?5")
    .bind(email, token, lingua, c.ora, da).run();
  const m = mailConferma(`${SITO}/api/mail/conferma?t=${token}`, lingua);
  try { await resend(c.env, "emails", { from: mittente(c.env), to: [email], subject: m.subject, html: m.html, text: m.text }); }
  catch (e) {
    // non è partita: si toglie l'attesa di dieci minuti, così riprovare subito funziona
    await c.db.prepare("UPDATE mail SET creata = 0 WHERE email = ?1").bind(email).run();
    await guastoMail(c.db, "Mail di conferma", e);
    throw new Fallito(502, "invio");
  }
}
// un link che non vale più non dice la lingua di chi l'ha: vale quella del browser
const linguaBrowser = (c) => (/^(it|$)/i.test((c.request.headers.get("Accept-Language") || "").trim()) ? "it" : "en");
// chi è, dal codice nel link: null se il codice non vale
const iscrittoDi = async (c) => { const t = c.url.searchParams.get("t") || ""; return TOKEN_MAIL.test(t) ? c.db.prepare("SELECT token, stato, lingua FROM mail WHERE token = ?1").bind(t).first() : null; };
async function mailConferma_(c) {
  const r = await iscrittoDi(c);
  if (!r) return paginaMail("nonValido", linguaBrowser(c), { stato: 404 });
  // aprire il link mostra il pulsante; conferma solo il pulsante (POST): i filtri della posta aprono i link da soli
  if (c.request.method === "GET") {
    if (r.stato === "attivo") return paginaMail("gia", linguaDi(r.lingua));
    return paginaMail("chiedi", linguaDi(r.lingua), { url: `/api/mail/conferma?t=${r.token}`, etichetta: "bConferma" });
  }
  await c.db.prepare("UPDATE mail SET stato = 'attivo', confermata = ?2 WHERE token = ?1 AND stato != 'attivo'").bind(r.token, c.ora).run();
  return paginaMail("fatta", linguaDi(r.lingua));
}
async function mailVia(c) {
  const r = await iscrittoDi(c);
  // il link nella mail mostra il pulsante; cancella il pulsante, o il «Annulla iscrizione» del programma di posta (POST)
  if (c.request.method === "GET") {
    if (!r) return paginaMail("nonIscritto", linguaBrowser(c));
    return paginaMail("smetti", linguaDi(r.lingua), { url: `/api/mail/via?t=${r.token}`, etichetta: "bVia" });
  }
  if (r) await c.db.prepare("DELETE FROM mail WHERE token = ?1").bind(r.token).run();
  return paginaMail("via", r ? linguaDi(r.lingua) : linguaBrowser(c));
}
// la mail della domenica: alle 9 di Roma (e alle 9:15 e 9:30, se alle 9 non è partita) a chi ha confermato. Con più iscritti
// delle mail di un giorno continua nei giorni dopo, sempre con le storie di quella domenica. Chi conferma dopo l'inizio
// aspetta la domenica successiva
async function mailDellaDomenica(env, ms) {
  if (!env.DB || !env.RESEND_API_KEY) return;
  await prepara(env.DB);
  const g = quandoRoma(ms).g, oggi = giornoRoma(ms), domenica = spostaGiorno(oggi, -g), entro = ms - g * 864e5;
  const partite = ((await env.DB.prepare("SELECT n FROM invii WHERE giorno = ?1").bind(oggi).first()) || {}).n || 0;
  if (partite >= DOMENICA_AL_GIORNO) return;
  const mancano = await env.DB.prepare("SELECT 1 AS x FROM mail WHERE stato = 'attivo' AND confermata < ?1 AND (ultima IS NULL OR ultima < ?2) LIMIT 1").bind(entro, domenica).first();
  if (!mancano) return;
  const archivio = await (await env.ASSETS.fetch(new Request(SITO + "/data/settimana.json"))).json();
  const lette = (await env.DB.prepare("SELECT storia, SUM(n) AS n FROM letture WHERE giorno >= ?1 AND giorno <= ?2 GROUP BY storia").bind(spostaGiorno(domenica, -7), domenica).all()).results || [];
  const letture = Object.fromEntries(lette.map((x) => [x.storia, x.n])), storie = {};
  for (const l of ["it", "en"]) storie[l] = scegliStorie(archivio, letture, domenica, l);
  if (!storie.it.length) return;
  // si segna chi la riceve prima di mandare: se due minuti si sovrappongono, ognuno la riceve una volta sola
  const lotto = (await env.DB.prepare("UPDATE mail SET ultima = ?2 WHERE email IN (SELECT email FROM mail WHERE stato = 'attivo' AND confermata < ?1 AND (ultima IS NULL OR ultima < ?2) " +
    "ORDER BY confermata, email LIMIT ?3) RETURNING email, token, lingua, confermata").bind(entro, domenica, DOMENICA_AL_GIORNO - partite).all()).results || [];
  if (!lotto.length) return;
  lotto.sort((a, b) => a.confermata - b.confermata || a.email.localeCompare(b.email));
  const mail = lotto.map((x) => {
    // chi legge in inglese riceve le storie tradotte; se quella settimana non ce ne sono, quelle in italiano
    const l = linguaDi(x.lingua) === "en" && storie.en.length ? "en" : "it";
    const via = `${SITO}/api/mail/via?t=${x.token}`, m = mailDomenica(storie[l], domenica, via, l);
    return { from: mittente(env), to: [x.email], subject: m.subject, html: m.html, text: m.text, headers: { "List-Unsubscribe": `<${via}>`, "List-Unsubscribe-Post": "List-Unsubscribe=One-Click" } };
  });
  try { await resend(env, "emails/batch", mail); }
  catch (e) {
    // non è partita niente: tornano in attesa e si riprova al prossimo orario
    await env.DB.prepare("UPDATE mail SET ultima = NULL WHERE email IN (SELECT value FROM json_each(?1))").bind(JSON.stringify(lotto.map((x) => x.email))).run();
    await guastoMail(env.DB, "Mail della domenica", e);
    return;
  }
  await env.DB.prepare("INSERT INTO invii (giorno, n, quando) VALUES (?1, ?2, ?3) ON CONFLICT (giorno) DO UPDATE SET n = n + ?2").bind(oggi, lotto.length, Date.now()).run();
}

// ---------- l'avviso del mattino (worker/avvisi.js) ----------
// Parte dalle 7:40 alle 11 di Roma, appena c'è l'edizione di oggi. 40 per minuto: il piano gratuito di Cloudflare permette
// 50 richieste verso fuori per ogni avvio del Worker
const AVVISI_MINUTO = 40, AVVISI_MAX = 5000, AVVISO_DALLE = 7 * 60 + 40, AVVISO_ALLE = 11 * 60;
const minutoRoma = (ms) => { const q = quandoRoma(ms); return q.h * 60 + q.m; };
const guastoAvvisi = (db, perche) => annotaErrore(db, { tipo: "worker", messaggio: "Avviso del mattino: " + perche, file: "avvisi", riga: 0, pagina: "avvisi" }, Date.now());
const avvisiChiave = async (c) => json({ k: (await chiavi(c.db)).pub });
async function avvisiAttiva(c) {
  const b = await c.corpo(2000), e = indirizzo(b.e);
  if (!e) throw new Fallito(400, "avvisi");
  await c.limite("avvisi", 6);
  const quanti = await c.db.prepare("SELECT COUNT(*) AS n FROM avvisi").first();
  if (quanti && quanti.n >= AVVISI_MAX) throw new Fallito(503, "avvisi-pieni");
  // chi attiva prima dell'avviso di oggi lo riceve anche oggi
  const oggi = giornoRoma(c.ora), ultimo = minutoRoma(c.ora) < AVVISO_DALLE ? spostaGiorno(oggi, -1) : oggi;
  const nuovo = await c.db.prepare("INSERT OR IGNORE INTO avvisi (endpoint, creata, ultimo) VALUES (?1, ?2, ?3) RETURNING endpoint").bind(e, c.ora, ultimo).first();
  // il primo arriva subito: chi legge vede com'è, e sa che funziona (non se la pagina rifà da sola un'iscrizione persa)
  if (nuovo && !b.zitto) c.ctx.waitUntil(chiavi(c.db).then((k) => manda(k, e)).then((r) => (r.perche ? guastoAvvisi(c.db, r.perche) : null)).catch(() => {}));
  return json({ ok: true });
}
async function avvisiVia(c) {
  const e = indirizzo((await c.corpo(2000)).e);
  if (e) await c.db.prepare("DELETE FROM avvisi WHERE endpoint = ?1").bind(e).run();
  return json({ ok: true });
}
async function avvisoDelMattino(env, ms) {
  if (!env.DB) return;
  await prepara(env.DB);
  const oggi = giornoRoma(ms);
  if (!(await env.DB.prepare("SELECT 1 AS x FROM avvisi WHERE ultimo < ?1 LIMIT 1").bind(oggi).first())) return;
  const r = await env.ASSETS.fetch(new Request(SITO + "/data/avviso.json"));
  if (!r.ok || (await r.json()).giorno !== oggi) return;
  // si segna chi lo riceve prima di mandare: se due minuti si sovrappongono, ognuno ne riceve uno solo
  const lotto = (await env.DB.prepare("UPDATE avvisi SET ultimo = ?1 WHERE endpoint IN (SELECT endpoint FROM avvisi WHERE ultimo < ?1 ORDER BY creata LIMIT ?2) RETURNING endpoint").bind(oggi, AVVISI_MINUTO).all()).results || [];
  if (!lotto.length) return;
  const k = await chiavi(env.DB), esiti = await Promise.all(lotto.map((x) => manda(k, x.endpoint)));
  const di = (e) => JSON.stringify(lotto.filter((_, i) => esiti[i].esito === e).map((x) => x.endpoint));
  await env.DB.batch([
    env.DB.prepare("DELETE FROM avvisi WHERE endpoint IN (SELECT value FROM json_each(?1))").bind(di("via")),
    env.DB.prepare("UPDATE avvisi SET ultimo = ?2 WHERE endpoint IN (SELECT value FROM json_each(?1))").bind(di("riprova"), spostaGiorno(oggi, -1))
  ]);
  for (const perche of new Set(esiti.map((x) => x.perche).filter(Boolean))) await guastoAvvisi(env.DB, perche);
}

const ROTTE = {
  "GET /api/avvisi": avvisiChiave,
  "POST /api/avvisi": avvisiAttiva,
  "POST /api/avvisi/via": avvisiVia,
  "GET /api/io": io,
  "POST /api/registra/opzioni": registraOpzioni,
  "POST /api/registra/verifica": registraVerifica,
  "POST /api/accedi/opzioni": accediOpzioni,
  "POST /api/accedi/verifica": accediVerifica,
  "POST /api/passkey/opzioni": passkeyOpzioni,
  "POST /api/passkey/verifica": passkeyVerifica,
  "POST /api/codice": codice,
  "POST /api/codice/usa": codiceUsa,
  "POST /api/esci": esci,
  "POST /api/cancella": cancella,
  "POST /api/preferenze": preferenze,
  "GET /api/miei-dati": mieiDati,
  "POST /api/visita": visita,
  "POST /api/errore": errore,
  "POST /api/segnala": segnala,
  "POST /api/mail/iscrivi": mailIscrivi,
  "GET /api/mail/conferma": mailConferma_,
  "POST /api/mail/conferma": mailConferma_,
  "GET /api/mail/via": mailVia,
  "POST /api/mail/via": mailVia,
  "POST /api/admin/segnalazione": adminSegnalazione,
  "POST /api/admin/errore": adminErrore,
  "POST /api/admin/attiva": adminAttiva,
  "GET /api/admin/dati": adminDati,
  "POST /api/admin/visite": adminVisite
};
const PERCORSI = new Set(Object.keys(ROTTE).map((k) => k.split(" ")[1]));
// la ricerca dei titoli del Terminal (worker/yahoo.js): non usa il database e non sa chi cerca
const YAHOO = creaYahoo();
const DA_YAHOO = new Set(["/api/cerca", "/api/titolo"]);

async function api(request, env, ctx) {
  const dove = new URL(request.url).pathname.replace(/\/+$/, "");
  if (DA_YAHOO.has(dove)) return request.method === "GET" ? YAHOO.rispondi(request) : json({ errore: "metodo" }, 405);
  const c = contesto(request, env, ctx);
  const via = c.url.pathname.replace(/\/+$/, "");
  const fn = ROTTE[request.method + " " + via];
  if (!fn) return json({ errore: PERCORSI.has(via) ? "metodo" : "non-trovato" }, PERCORSI.has(via) ? 405 : 404);
  if (!env.DB) return json({ errore: "non-attivi" }, 503);
  // la disiscrizione con un clic arriva dal programma di posta (RFC 8058), non da una pagina di GERICO: il codice basta
  if (request.method !== "GET" && !stessaOrigine(c) && via !== "/api/mail/via") return json({ errore: "origine" }, 403);
  try {
    await prepara(env.DB);
    return await fn(c);
  } catch (e) {
    if (e instanceof Fallito) return json({ errore: e.codice }, e.stato);
    // un errore del Worker si annota nel gestionale, raggruppato per messaggio, senza dati di chi ha chiesto
    try { await annotaErrore(env.DB, { tipo: "worker", messaggio: String((e && e.message) || e).slice(0, 300), file: via.slice(0, 200), riga: 0, pagina: "api" }, Date.now()); } catch (x) { /* niente */ }
    return json({ errore: "interno" }, 500);
  }
}

export default {
  async fetch(request, env, ctx) {
    const p = new URL(request.url).pathname;
    if (p === "/admin" || p === "/admin/" || p === "/admin.html") return paginaAdmin(request, env);
    if (p === "/api" || p.startsWith("/api/")) return api(request, env, ctx);
    const r = await env.ASSETS.fetch(request);
    const statica = r.status === 200 && env.DB && STATICHE.find(([re]) => re.test(p));
    if (statica) ctx.waitUntil(contaStatica(request, env, ctx, statica[1], p.match(statica[0])).catch(() => {}));
    return r;
  },
  // ogni minuto: gli orari dei workflow di GitHub (worker/orari.js); alle 2:17 UTC la pulizia del database
  async scheduled(event, env, ctx) {
    const ms = event.scheduledTime || Date.now(), d = new Date(ms);
    ctx.waitUntil(avvia(env, ms, async (messaggio, wf) => {
      try { if (env.DB) { await prepara(env.DB); await annotaErrore(env.DB, { tipo: "worker", messaggio: messaggio.slice(0, 300), file: wf, riga: 0, pagina: "orari" }, Date.now()); } } catch (x) { /* niente */ }
    }));
    // (event.cron «pulizia» serve alle prove in locale)
    if ((d.getUTCHours() === 2 && d.getUTCMinutes() === 17) || event.cron === "pulizia") ctx.waitUntil(pulizia(env));
    // la mail della domenica parte la domenica; negli altri giorni solo per chi è rimasto fuori dal tetto
    const roma = quandoRoma(ms);
    const m = roma.h * 60 + roma.m;
    if (m >= AVVISO_DALLE && m < AVVISO_ALLE) ctx.waitUntil(avvisoDelMattino(env, ms).catch((e) => guastoAvvisi(env.DB, String((e && e.message) || e).slice(0, 200)).catch(() => {})));
    if (roma.h === 9 && [0, 15, 30].includes(roma.m)) ctx.waitUntil(mailDellaDomenica(env, ms).catch((e) => guastoMail(env.DB, "Mail della domenica", e).catch(() => {})));
  }
};
