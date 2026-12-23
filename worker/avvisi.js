// L'avviso del mattino: una notifica al giorno, quando esce l'edizione, a chi l'ha attivata dal menu.
// Funziona con i servizi dei browser (Apple, Google, Mozilla, Microsoft), gratis e senza un account da loro. A ogni
// dispositivo si manda un segnale vuoto, firmato con la chiave di GERICO (VAPID, RFC 8292): il testo lo prende il service
// worker (sw.js) da /data/avviso.json, nella lingua di chi legge. Così ai servizi dei browser non passa nessun contenuto e
// qui si tiene solo l'indirizzo a cui mandare il segnale.
import { b64u } from "./webauthn.js";
import { SITO } from "./mail.js";

// si scrive solo a questi servizi: l'indirizzo arriva dal browser di chi legge, e non deve poter essere uno qualsiasi
const SERVIZI = /^([a-z0-9-]+\.push\.apple\.com|fcm\.googleapis\.com|([a-z0-9-]+\.)*push\.services\.mozilla\.com|([a-z0-9-]+\.)+notify\.windows\.com)$/;
export function indirizzo(x) {
  if (typeof x !== "string" || x.length > 1500) return "";
  let u;
  try { u = new URL(x); } catch (e) { return ""; }
  return u.protocol === "https:" && !u.port && !u.username && !u.password && SERVIZI.test(u.hostname) ? u.href : "";
}

// la coppia di chiavi nasce qui la prima volta e resta nel database: cambiarla spegnerebbe gli avvisi già attivi. Se due
// richieste la creano insieme vale la prima
const EC = { name: "ECDSA", namedCurve: "P-256" };
export async function chiavi(db) {
  const leggi = async () => { const r = await db.prepare("SELECT valore FROM chiavi WHERE nome = 'avvisi'").first(); return r && JSON.parse(r.valore); };
  let c = await leggi();
  if (!c) {
    const p = await crypto.subtle.generateKey(EC, true, ["sign", "verify"]);
    const nuova = { pub: b64u(new Uint8Array(await crypto.subtle.exportKey("raw", p.publicKey))), jwk: await crypto.subtle.exportKey("jwk", p.privateKey) };
    await db.prepare("INSERT OR IGNORE INTO chiavi (nome, valore) VALUES ('avvisi', ?1)").bind(JSON.stringify(nuova)).run();
    c = await leggi();
  }
  return c;
}

// una firma per servizio, valida 12 ore; si riusa per un'ora (Apple chiede di non rifarla più spesso)
const firme = new Map();
async function firma(c, origine) {
  const ora = Math.floor(Date.now() / 1000), f = firme.get(origine);
  if (f && f.pub === c.pub && ora - f.fatta < 3600) return f.testo;
  const enc = new TextEncoder(), parte = (x) => b64u(enc.encode(JSON.stringify(x)));
  const t = parte({ typ: "JWT", alg: "ES256" }) + "." + parte({ aud: origine, exp: ora + 12 * 3600, sub: SITO + "/collabora" });
  const k = await crypto.subtle.importKey("jwk", c.jwk, EC, false, ["sign"]);
  const testo = "vapid t=" + t + "." + b64u(new Uint8Array(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, k, enc.encode(t)))) + ", k=" + c.pub;
  firme.set(origine, { pub: c.pub, fatta: ora, testo });
  return testo;
}

// manda il segnale: "ok", "via" (il dispositivo non c'è più o ha tolto il permesso), "riprova" o "no", con il perché
export async function manda(c, endpoint) {
  const u = new URL(endpoint);
  try {
    const r = await fetch(endpoint, { method: "POST", headers: { Authorization: await firma(c, u.origin), TTL: "14400", Urgency: "high", Topic: "edizione" } });
    if (r.ok) return { esito: "ok" };
    if (r.status === 404 || r.status === 410) return { esito: "via" };
    const testo = (await r.text().catch(() => "")).replace(/\s+/g, " ").slice(0, 80);
    return { esito: r.status === 429 || r.status >= 500 ? "riprova" : "no", perche: u.hostname + " ha risposto " + r.status + " " + testo };
  } catch (e) { return { esito: "riprova", perche: u.hostname + ": " + String((e && e.message) || e).slice(0, 80) }; }
}
