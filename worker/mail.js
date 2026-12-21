// La mail della domenica: i testi delle mail, le pagine di risposta ai clic e la chiamata al servizio di invio.
// Il servizio è Resend (gratis fino a 3.000 mail al mese, 100 al giorno). Segreto del Worker: RESEND_API_KEY; senza,
// l'iscrizione resta spenta. Chi manda: MAIL_DA, se c'è, altrimenti «GERICO <redazione@gericonews.com>» (il dominio
// va verificato su Resend). Le mail sono semplici: tabelle e stili scritti dentro, come vogliono i programmi di posta.

export const SITO = "https://gericonews.com";
const NAVY = "#0F225E";
const SEZIONI = { italia: "Italia", mondo: "Mondo", economia: "Economia", mercati: "Mercati", tecnologia: "Tecnologia", scienza: "Scienza", cultura: "Cultura", sport: "Sport" };
const MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];

const E = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const giornoLeggibile = (g) => { const [a, m, d] = g.split("-").map(Number); return `${d} ${MESI[m - 1]} ${a}`; };

// le storie della settimana che finisce nel giorno «oggi» (AAAA-MM-GG): prima le più lette, poi le più recenti; al
// massimo sei. letture: {id: n}
export function scegliStorie(archivio, letture, oggi, quante = 6) {
  const dal = new Date(Date.parse(oggi + "T12:00:00Z") - 7 * 864e5).toISOString().slice(0, 10);
  const lista = ((archivio && archivio.storie) || []).filter((x) => x && /^[a-z0-9][a-z0-9-]{0,150}$/.test(String(x.id || "")) && String(x.d || "").slice(0, 10) >= dal && String(x.d || "").slice(0, 10) <= oggi);
  return lista.sort((a, b) => (letture[b.id] || 0) - (letture[a.id] || 0) || String(b.d).localeCompare(String(a.d))).slice(0, quante);
}

function guscio(titolo, corpo, piede) {
  return `<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${E(titolo)}</title></head>` +
    `<body style="margin:0;padding:0;background:#F3F5F9;">` +
    `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F3F5F9;"><tr><td align="center" style="padding:24px 12px;">` +
    `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#FFFFFF;border:1px solid rgba(15,34,94,0.12);border-radius:10px;">` +
    `<tr><td style="padding:22px 28px;border-bottom:1px solid rgba(15,34,94,0.12);font-family:Georgia,'Times New Roman',serif;font-size:26px;font-weight:700;letter-spacing:0.04em;color:${NAVY};">GERICO</td></tr>` +
    `<tr><td style="padding:24px 28px;font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;font-size:16px;line-height:1.5;color:#1F2430;">${corpo}</td></tr>` +
    `<tr><td style="padding:18px 28px 24px;border-top:1px solid rgba(15,34,94,0.12);font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;font-size:13px;line-height:1.5;color:#5E6472;">${piede}</td></tr>` +
    `</table></td></tr></table></body></html>`;
}

export function mailConferma(link) {
  const corpo = `<p style="margin:0 0 16px;">Ciao, qualcuno (speriamo tu) ha chiesto di ricevere la mail della domenica di GERICO: ogni domenica mattina le storie più lette della settimana.</p>` +
    `<p style="margin:0 0 24px;">Per cominciare conferma il tuo indirizzo.</p>` +
    `<p style="margin:0 0 24px;"><a href="${E(link)}" style="display:inline-block;padding:12px 20px;background:${NAVY};color:#FFFFFF;text-decoration:none;border-radius:6px;font-weight:600;">Conferma l'iscrizione</a></p>` +
    `<p style="margin:0;color:#5E6472;font-size:14px;">Se non sei stato tu, ignora questa mail: senza conferma non ti scriveremo più.</p>`;
  return {
    subject: "Conferma la mail della domenica di GERICO",
    html: guscio("Conferma l'iscrizione", corpo, "GERICO, notizie scritte confrontando le testate. Questa mail è partita perché il tuo indirizzo è stato scritto su gericonews.com."),
    text: `Ciao, qualcuno (speriamo tu) ha chiesto di ricevere la mail della domenica di GERICO.\n\nPer cominciare conferma il tuo indirizzo:\n${link}\n\nSe non sei stato tu, ignora questa mail: senza conferma non ti scriveremo più.`
  };
}

export function mailDomenica(storie, oggi, via) {
  const righe = storie.map((x, i) => {
    const url = `${SITO}/s/${x.id}`;
    return `<tr><td style="padding:${i ? "20px" : "4px"} 0 20px;${i < storie.length - 1 ? "border-bottom:1px solid rgba(15,34,94,0.10);" : ""}">` +
      `<p style="margin:0 0 4px;font-size:12px;letter-spacing:0.04em;color:#5E6472;">${E(SEZIONI[x.sec] || "Notizie")}</p>` +
      `<p style="margin:0 0 6px;font-family:Georgia,'Times New Roman',serif;font-size:20px;line-height:1.3;font-weight:700;"><a href="${E(url)}" style="color:${NAVY};text-decoration:none;">${E(x.t)}</a></p>` +
      (x.s ? `<p style="margin:0;color:#3A4050;">${E(x.s)}</p>` : "") + `</td></tr>`;
  }).join("");
  const corpo = `<p style="margin:0 0 4px;font-size:13px;color:#5E6472;">Domenica ${E(giornoLeggibile(oggi))}</p>` +
    `<p style="margin:0 0 20px;font-family:Georgia,'Times New Roman',serif;font-size:24px;line-height:1.25;font-weight:700;color:#1F2430;">La settimana in ${storie.length} storie</p>` +
    `<table role="presentation" width="100%" cellpadding="0" cellspacing="0">${righe}</table>` +
    `<p style="margin:20px 0 0;"><a href="${SITO}/" style="color:${NAVY};font-weight:600;">Tutte le notizie di oggi su GERICO</a></p>`;
  const piede = `Le storie più lette della settimana su GERICO. Articoli scritti con l'intelligenza artificiale a partire dalle fonti citate. ` +
    `<a href="${E(via)}" style="color:#5E6472;">Non voglio più ricevere questa mail</a>`;
  return {
    subject: storie.length ? `La settimana: ${storie[0].t}` : "La settimana di GERICO",
    html: guscio("La settimana di GERICO", corpo, piede),
    text: `GERICO, la settimana in ${storie.length} storie (domenica ${giornoLeggibile(oggi)})\n\n` +
      storie.map((x) => `${x.t}\n${x.s || ""}\n${SITO}/s/${x.id}`).join("\n\n") +
      `\n\nArticoli scritti con l'intelligenza artificiale a partire dalle fonti citate.\nPer non ricevere più questa mail: ${via}`
  };
}

// la pagina che si apre dopo un clic in una mail. Con `azione` ({url, etichetta}) c'è un pulsante: l'azione la fa
// lui, non l'apertura del link, perché i filtri della posta aziendale aprono da soli i link delle mail
export function pagina(titolo, testo, stato = 200, azione = null) {
  const html = `<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">` +
    `<title>${E(titolo)} · GERICO</title><style>body{margin:0;min-height:100dvh;display:grid;place-items:center;background:#F3F5F9;color:#1F2430;font:17px/1.5 -apple-system,"Segoe UI",Roboto,Arial,sans-serif}` +
    `main{max-width:30rem;margin:24px;padding:28px;background:#FFF;border:1px solid rgb(15 34 94 / 0.12);border-radius:10px}b{display:block;font:700 22px Georgia,serif;color:${NAVY};letter-spacing:.04em;margin-bottom:16px}` +
    `h1{font:700 22px/1.3 Georgia,serif;margin:0 0 8px}p{margin:0 0 16px}a{color:${NAVY};font-weight:600}` +
    `button{min-height:48px;padding:0 20px;border:0;border-radius:8px;background:${NAVY};color:#FFF;font:700 16px/1 -apple-system,"Segoe UI",Roboto,Arial,sans-serif;cursor:pointer}form{margin:0 0 16px}` +
    `@media (prefers-color-scheme:dark){body{background:#0A1428;color:#E6E9F0}main{background:#14203A;border-color:rgb(255 255 255 / 0.12)}b,a{color:#C9D6F2}button{background:#C9D6F2;color:#0A1428}}</style></head>` +
    `<body><main><b>GERICO</b><h1>${E(titolo)}</h1><p>${E(testo)}</p>` +
    (azione ? `<form method="post" action="${E(azione.url)}"><button type="submit">${E(azione.etichetta)}</button></form>` : "") +
    `<p><a href="/">Vai alla prima pagina</a></p></main></body></html>`;
  return new Response(html, { status: stato, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin" } });
}

// una chiamata a Resend: true se è andata
export async function resend(env, percorso, corpo) {
  const r = await fetch("https://api.resend.com/" + percorso, {
    method: "POST",
    headers: { Authorization: "Bearer " + String(env.RESEND_API_KEY).trim(), "Content-Type": "application/json" },
    body: JSON.stringify(corpo)
  });
  if (!r.ok) throw new Error("Resend ha risposto " + r.status);
  return true;
}

export const mittente = (env) => env.MAIL_DA || "GERICO <redazione@gericonews.com>";
