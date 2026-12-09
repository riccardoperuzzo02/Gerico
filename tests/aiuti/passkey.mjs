// Un autenticatore finto per le prove: crea passkey ES256 e firma gli accessi come un telefono, senza attestazione
const enc = new TextEncoder();
export const b64u = (b) => Buffer.from(b).toString("base64url");
const daB64u = (s) => new Uint8Array(Buffer.from(s, "base64url"));
const sha256 = async (b) => new Uint8Array(await crypto.subtle.digest("SHA-256", b));
const unisci = (...p) => { const o = new Uint8Array(p.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of p) { o.set(x, i); i += x.length; } return o; };

// CBOR quanto basta: interi, byte, testo, mappe
function cbor(v) {
  const testa = (tipo, n) => (n < 24 ? Uint8Array.of((tipo << 5) | n) : n < 256 ? Uint8Array.of((tipo << 5) | 24, n) : Uint8Array.of((tipo << 5) | 25, n >> 8, n & 255));
  if (typeof v === "number") return v >= 0 ? testa(0, v) : testa(1, -1 - v);
  if (v instanceof Uint8Array) return unisci(testa(2, v.length), v);
  if (typeof v === "string") { const b = enc.encode(v); return unisci(testa(3, b.length), b); }
  const voci = v instanceof Map ? [...v.entries()] : Object.entries(v);
  return unisci(testa(5, voci.length), ...voci.flatMap(([k, x]) => [cbor(k), cbor(x)]));
}

export async function nuovaPasskey() {
  const chiavi = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
  return { chiavi, id: crypto.getRandomValues(new Uint8Array(16)), contatore: 0 };
}

// navigator.credentials.create(): quello che la pagina manda a /api/registra/verifica o /api/passkey/verifica
export async function crea(pk, publicKey, origine) {
  const jwk = await crypto.subtle.exportKey("jwk", pk.chiavi.publicKey);
  const cose = cbor(new Map([[1, 2], [3, -7], [-1, 1], [-2, daB64u(jwk.x)], [-3, daB64u(jwk.y)]]));
  const authData = unisci(await sha256(enc.encode(publicKey.rp.id)), Uint8Array.of(0x45), new Uint8Array(4), new Uint8Array(16),
    Uint8Array.of(pk.id.length >> 8, pk.id.length & 255), pk.id, cose);
  const client = enc.encode(JSON.stringify({ type: "webauthn.create", challenge: publicKey.challenge, origin: origine, crossOrigin: false }));
  return { id: b64u(pk.id), rawId: b64u(pk.id), type: "public-key",
    response: { clientDataJSON: b64u(client), attestationObject: b64u(cbor({ fmt: "none", attStmt: {}, authData })), transports: ["internal"] } };
}

// navigator.credentials.get(): la firma che la pagina manda a /api/accedi/verifica
export async function firma(pk, publicKey, origine, utente) {
  pk.contatore += 1;
  const c = pk.contatore;
  const authData = unisci(await sha256(enc.encode(publicKey.rpId)), Uint8Array.of(0x05), Uint8Array.of(c >>> 24, (c >> 16) & 255, (c >> 8) & 255, c & 255));
  const client = enc.encode(JSON.stringify({ type: "webauthn.get", challenge: publicKey.challenge, origin: origine, crossOrigin: false }));
  const grezza = new Uint8Array(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, pk.chiavi.privateKey, unisci(authData, await sha256(client))));
  // WebAuthn vuole la firma in DER: SEQUENCE di due INTEGER
  const intero = (x) => { let i = 0; while (i < x.length - 1 && x[i] === 0) i++; x = x.slice(i); if (x[0] & 0x80) x = unisci(Uint8Array.of(0), x); return unisci(Uint8Array.of(2, x.length), x); };
  const r = intero(grezza.slice(0, 32)), s = intero(grezza.slice(32));
  const der = unisci(Uint8Array.of(0x30, r.length + s.length), r, s);
  return { id: b64u(pk.id), rawId: b64u(pk.id), type: "public-key",
    response: { clientDataJSON: b64u(client), authenticatorData: b64u(authData), signature: b64u(der), userHandle: utente || null } };
}
