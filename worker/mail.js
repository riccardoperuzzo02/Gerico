// La mail della domenica: i testi delle mail (in italiano e in inglese), le pagine di risposta ai clic e la chiamata al
// servizio di invio. Il servizio è Resend (gratis fino a 3.000 mail al mese, 100 al giorno). Segreto del Worker:
// RESEND_API_KEY; senza, l'iscrizione resta spenta. Chi manda: MAIL_DA, se c'è, altrimenti «GERICO
// <redazione@gericonews.com>» (il dominio va verificato su Resend). Le mail sono semplici: tabelle e stili scritti
// dentro, come vogliono i programmi di posta.

export const SITO = "https://gericonews.com";
const NAVY = "#0F225E";
const MESI = {
  it: ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"],
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
};
// i testi, tutti qui: le mail, le pagine che rispondono ai clic e il modulo
const TESTI = {
  it: {
    sezioni: { italia: "Italia", mondo: "Mondo", economia: "Economia", mercati: "Mercati", tecnologia: "Tecnologia" }, notizie: "Notizie", prima: "/", primaMail: "/?da=m", domenica: "Domenica",
    settimana: (n) => `La settimana in ${n} ${n === 1 ? "storia" : "storie"}`, oggetto: (x, n) => x + (n > 2 ? ` e altre ${n - 1} storie` : n === 2 ? " e un'altra storia" : ""), nome: "La settimana di GERICO", tutte: "Tutte le notizie di oggi su GERICO",
    girata: "Te l'ha girata qualcuno?", girataLink: "Iscriviti alla mail della domenica", iscriviti: "/archivio?da=m#mail-h",
    piede: "Le storie più lette della settimana su GERICO. Articoli scritti con l'intelligenza artificiale a partire dalle fonti citate.", via: "Non voglio più ricevere questa mail",
    piedeTesto: "Articoli scritti con l'intelligenza artificiale a partire dalle fonti citate.\nPer non ricevere più questa mail:",
    conferma: {
      oggetto: "Conferma la mail della domenica di GERICO", titolo: "Conferma l'iscrizione", bottone: "Conferma l'iscrizione",
      uno: "Ciao, qualcuno (speriamo tu) ha chiesto di ricevere la mail della domenica di GERICO: ogni domenica mattina le storie più lette della settimana.",
      due: "Per cominciare conferma il tuo indirizzo.", tre: "Se non sei stato tu, ignora questa mail: senza conferma non ti scriveremo più.",
      piede: "GERICO, notizie scritte confrontando le testate. Questa mail è partita perché il tuo indirizzo è stato scritto su gericonews.com."
    },
    pagine: {
      posta: ["Controlla la posta", "Ti abbiamo scritto a {email}: apri la mail e tocca «Conferma l'iscrizione». Se non la trovi, guarda nello spam."],
      sbagliata: ["Controlla l'indirizzo", "L'email non sembra giusta: correggila qui sotto."],
      tentativi: ["Troppi tentativi", "Aspetta un minuto e riprova."],
      domani: ["Riprova domani", "Oggi le iscrizioni sono più di quelle che riusciamo a confermare. Domani funziona di nuovo."],
      invio: ["Non è andata", "La mail di conferma non è partita. Riprova tra poco."],
      spenta: ["Iscrizioni chiuse", "In questo momento non si può chiedere la mail della domenica."],
      nonValido: ["Link non valido", "Questo link non vale più: forse è scaduto. Puoi iscriverti di nuovo dalla prima pagina di GERICO."],
      gia: ["Iscrizione già confermata", "Ricevi già le storie più lette della settimana, ogni domenica mattina."],
      chiedi: ["Conferma l'iscrizione", "Un tocco e ogni domenica mattina ricevi le storie più lette della settimana. In ogni mail c'è il link per smettere."],
      fatta: ["Iscrizione confermata", "Da domenica prossima ricevi le storie più lette della settimana. Per non perderle nello spam salva redazione@gericonews.com tra i contatti. In ogni mail c'è il link per smettere."],
      nonIscritto: ["Non sei iscritto", "Questo indirizzo non riceve la mail della domenica. Se cambi idea, ti puoi iscrivere dalla prima pagina."],
      smetti: ["Smettere di ricevere la mail?", "Con un tocco togliamo il tuo indirizzo e non ti scriviamo più."],
      via: ["Non ricevi più la mail", "Abbiamo tolto il tuo indirizzo: non ti scriveremo più. Se cambi idea, ti puoi iscrivere di nuovo dalla prima pagina."]
    },
    bConferma: "Conferma l'iscrizione", bVia: "Non voglio più la mail", bIscriviti: "Iscriviti", campo: "La tua email", torna: "Torna alla pagina di prima", casa: "Vai alla prima pagina"
  },
  en: {
    sezioni: { italia: "Italy", mondo: "World", economia: "Economy", mercati: "Markets", tecnologia: "Technology" }, notizie: "News", prima: "/?lang=en", primaMail: "/?lang=en&da=m", domenica: "Sunday",
    settimana: (n) => `The week in ${n} ${n === 1 ? "story" : "stories"}`, oggetto: (x, n) => x + (n > 2 ? `, and ${n - 1} more stories` : n === 2 ? ", and one more story" : ""), nome: "The week on GERICO", tutte: "All of today's news on GERICO",
    girata: "Did someone forward this to you?", girataLink: "Sign up for the Sunday email", iscriviti: "/en/archivio?da=m#mail-h",
    piede: "The most read stories of the week on GERICO. Articles written with artificial intelligence from the sources cited.", via: "I don't want this email any more",
    piedeTesto: "Articles written with artificial intelligence from the sources cited.\nTo stop receiving this email:",
    conferma: {
      oggetto: "Confirm GERICO's Sunday email", titolo: "Confirm your subscription", bottone: "Confirm your subscription",
      uno: "Hello, someone (hopefully you) asked to receive GERICO's Sunday email: every Sunday morning, the most read stories of the week.",
      due: "To start, confirm your address.", tre: "If it wasn't you, ignore this email: without a confirmation we won't write again.",
      piede: "GERICO, news written by comparing news outlets. You got this email because your address was entered on gericonews.com."
    },
    pagine: {
      posta: ["Check your inbox", "We've written to {email}: open the email and tap “Confirm your subscription”. If you can't find it, look in your spam folder."],
      sbagliata: ["Check the address", "The email doesn't look right: correct it below."],
      tentativi: ["Too many attempts", "Wait a minute and try again."],
      domani: ["Try again tomorrow", "Today we have more sign-ups than we can confirm. Tomorrow it will work again."],
      invio: ["That didn't work", "The confirmation email wasn't sent. Try again shortly."],
      spenta: ["Sign-ups are closed", "You can't ask for the Sunday email right now."],
      nonValido: ["This link isn't valid", "This link no longer works: it may have expired. You can sign up again from GERICO's front page."],
      gia: ["Already confirmed", "You already receive the most read stories of the week, every Sunday morning."],
      chiedi: ["Confirm your subscription", "One tap and every Sunday morning you get the most read stories of the week. Every email has a link to stop."],
      fatta: ["You're subscribed", "From next Sunday you'll get the most read stories of the week. To keep them out of spam, save redazione@gericonews.com in your contacts. Every email has a link to stop."],
      nonIscritto: ["You're not subscribed", "This address doesn't receive the Sunday email. If you change your mind, you can sign up from the front page."],
      smetti: ["Stop receiving the email?", "One tap and we remove your address and stop writing to you."],
      via: ["You won't get the email any more", "We've removed your address and won't write to you again. If you change your mind, you can sign up again from the front page."]
    },
    bConferma: "Confirm your subscription", bVia: "I don't want the email any more", bIscriviti: "Subscribe", campo: "Your email", torna: "Back to the previous page", casa: "Go to the front page"
  }
};
export const linguaDi = (l) => (l === "en" ? "en" : "it");

const E = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const giornoLeggibile = (g, l) => { const [a, m, d] = g.split("-").map(Number); return `${d} ${MESI[l][m - 1]} ${a}`; };

// le storie della settimana che finisce nel giorno «oggi» (AAAA-MM-GG): prima le più lette; a parità, le notizie principali
// prima di quelle di un paese solo (p), poi le più recenti; al massimo sei. letture: {id: n}. In inglese solo le storie tradotte (en: {t, s} in data/settimana.json)
export function scegliStorie(archivio, letture, oggi, lingua = "it", quante = 6) {
  const dal = new Date(Date.parse(oggi + "T12:00:00Z") - 7 * 864e5).toISOString().slice(0, 10);
  const lista = ((archivio && archivio.storie) || []).filter((x) => x && /^[a-z0-9][a-z0-9-]{0,150}$/.test(String(x.id || "")) && String(x.d || "").slice(0, 10) >= dal && String(x.d || "").slice(0, 10) <= oggi);
  return lista.filter((x) => lingua === "it" || (x.en && x.en.t))
    .sort((a, b) => (letture[b.id] || 0) - (letture[a.id] || 0) || !!a.p - !!b.p || String(b.d).localeCompare(String(a.d))).slice(0, quante)
    .map((x) => (lingua === "it" ? x : { ...x, t: x.en.t, s: x.en.s || "" }));
}

// anteprima: le parole che il telefono mostra accanto all'oggetto, prima di aprire la mail; dentro la mail non si vedono
function guscio(lingua, titolo, corpo, piede, anteprima = "") {
  return `<!doctype html><html lang="${lingua}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${E(titolo)}</title></head>` +
    `<body style="margin:0;padding:0;background:#F3F5F9;">` +
    (anteprima ? `<div style="display:none;max-height:0;overflow:hidden;mso-hide:all;">${E(anteprima)}</div>` : "") +
    `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F3F5F9;"><tr><td align="center" style="padding:24px 12px;">` +
    `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#FFFFFF;border:1px solid rgba(15,34,94,0.12);border-radius:10px;">` +
    `<tr><td style="padding:22px 28px;border-bottom:1px solid rgba(15,34,94,0.12);font-family:Georgia,'Times New Roman',serif;font-size:28px;font-weight:700;letter-spacing:-0.018em;color:${NAVY};">Gerico.</td></tr>` +
    `<tr><td style="padding:24px 28px;font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;font-size:16px;line-height:1.5;color:#1F2430;">${corpo}</td></tr>` +
    `<tr><td style="padding:18px 28px 24px;border-top:1px solid rgba(15,34,94,0.12);font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;font-size:13px;line-height:1.5;color:#5E6472;">${piede}</td></tr>` +
    `</table></td></tr></table></body></html>`;
}

export function mailConferma(link, lingua = "it") {
  const c = TESTI[lingua].conferma;
  const corpo = `<p style="margin:0 0 16px;">${E(c.uno)}</p><p style="margin:0 0 24px;">${E(c.due)}</p>` +
    `<p style="margin:0 0 24px;"><a href="${E(link)}" style="display:inline-block;padding:12px 20px;background:${NAVY};color:#FFFFFF;text-decoration:none;border-radius:6px;font-weight:600;">${E(c.bottone)}</a></p>` +
    `<p style="margin:0;color:#5E6472;font-size:14px;">${E(c.tre)}</p>`;
  return { subject: c.oggetto, html: guscio(lingua, c.titolo, corpo, E(c.piede)), text: `${c.uno}\n\n${c.due}\n${link}\n\n${c.tre}` };
}

export function mailDomenica(storie, oggi, via, lingua = "it") {
  const L = TESTI[lingua], data = `${L.domenica} ${giornoLeggibile(oggi, lingua)}`, titolo = L.settimana(storie.length);
  // ?da=m: il Worker conta chi arriva dalla mail (contaStatica). Gmail nel browser dice «google.com», gli altri niente
  const url = (x) => `${SITO}/${lingua === "en" ? "en/" : ""}s/${x.id}?da=m`;
  const righe = storie.map((x, i) => `<tr><td style="padding:${i ? "20px" : "4px"} 0 20px;${i < storie.length - 1 ? "border-bottom:1px solid rgba(15,34,94,0.10);" : ""}">` +
      `<p style="margin:0 0 4px;font-size:12px;letter-spacing:0.04em;color:#5E6472;">${E(L.sezioni[x.sec] || L.notizie)}</p>` +
      `<p style="margin:0 0 6px;font-family:Georgia,'Times New Roman',serif;font-size:20px;line-height:1.3;font-weight:700;"><a href="${E(url(x))}" style="color:${NAVY};text-decoration:none;">${E(x.t)}</a></p>` +
      (x.s ? `<p style="margin:0;color:#3A4050;">${E(x.s)}</p>` : "") + `</td></tr>`).join("");
  const corpo = `<p style="margin:0 0 4px;font-size:13px;color:#5E6472;">${E(data)}</p>` +
    `<p style="margin:0 0 20px;font-family:Georgia,'Times New Roman',serif;font-size:24px;line-height:1.25;font-weight:700;color:#1F2430;">${E(titolo)}</p>` +
    `<table role="presentation" width="100%" cellpadding="0" cellspacing="0">${righe}</table>` +
    `<p style="margin:20px 0 0;"><a href="${E(SITO + L.primaMail)}" style="color:${NAVY};font-weight:600;">${E(L.tutte)}</a></p>` +
    `<p style="margin:12px 0 0;font-size:14px;color:#5E6472;">${E(L.girata)} <a href="${SITO}${L.iscriviti}" style="color:${NAVY};font-weight:600;">${E(L.girataLink)}</a></p>`;
  return {
    subject: storie.length ? L.oggetto(storie[0].t, storie.length) : L.nome,
    html: guscio(lingua, L.nome, corpo, `${E(L.piede)} <a href="${E(via)}" style="color:#5E6472;">${E(L.via)}</a>`, storie.slice(1).map((x) => x.t).join(" · ")),
    text: `GERICO. ${titolo} (${data})\n\n` + storie.map((x) => `${x.t}\n${x.s || ""}\n${url(x)}`).join("\n\n") + `\n\n${L.girata} ${L.girataLink}: ${SITO}${L.iscriviti}\n\n${L.piedeTesto} ${via}`
  };
}

// la pagina che si apre dopo un clic in una mail o dopo il modulo senza script. quale: una voce di TESTI.pagine. Con `url`
// c'è un pulsante: l'azione la fa lui, non l'apertura del link, perché i filtri della posta aziendale aprono da soli i link
// delle mail. Con `modulo` ({email, da}) c'è di nuovo il campo, per correggere. torna: l'indirizzo della pagina di prima. email: quella
// appena scritta, da rileggere
export function pagina(quale, lingua = "it", { stato = 200, url = "", etichetta = "", modulo = null, torna = "", email = "" } = {}) {
  const L = TESTI[lingua], [titolo, testo] = L.pagine[quale];
  const html = `<!doctype html><html lang="${lingua}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">` +
    `<title>${E(titolo)} · GERICO</title><style>*{box-sizing:border-box}body{margin:0;min-height:100dvh;display:grid;place-items:center;background:#F3F5F9;color:#1F2430;font:17px/1.5 -apple-system,"Segoe UI",Roboto,Arial,sans-serif}` +
    `main{width:calc(100% - 32px);max-width:30rem;margin:24px 0;padding:28px;background:#FFF;border:1px solid rgb(15 34 94 / 0.12);border-radius:10px}b{display:block;font:700 26px Georgia,serif;color:${NAVY};letter-spacing:-.018em;margin-bottom:16px}` +
    `h1{font:700 22px/1.3 Georgia,serif;margin:0 0 8px}p{margin:0 0 16px;overflow-wrap:anywhere}p:last-child{margin:0}a{color:${NAVY};font-weight:600}label{display:block;margin:0 0 6px;font-weight:600}` +
    `input[type=email]{width:100%;height:48px;margin:0 0 12px;padding:0 14px;border:1px solid rgb(15 34 94 / 0.3);border-radius:8px;background:#FFF;color:inherit;font:inherit}` +
    `button{min-height:48px;padding:0 20px;border:0;border-radius:8px;background:${NAVY};color:#FFF;font:700 16px/1 -apple-system,"Segoe UI",Roboto,Arial,sans-serif;cursor:pointer}form{margin:0 0 20px}:focus-visible{outline:2px solid ${NAVY};outline-offset:2px}` +
    `@media (prefers-color-scheme:dark){body{background:#0A1428;color:#E6E9F0}main{background:#14203A;border-color:rgb(255 255 255 / 0.12)}b,a{color:#C9D6F2}input[type=email]{background:#0A1428;border-color:rgb(255 255 255 / 0.3)}button{background:#C9D6F2;color:#0A1428}:focus-visible{outline-color:#C9D6F2}}</style></head>` +
    `<body><main><b translate="no">Gerico.</b><h1>${E(titolo)}</h1><p>${E(testo).replace("{email}", () => `<strong translate="no">${E(email)}</strong>`)}</p>` +
    (url ? `<form method="post" action="${E(url)}"><button type="submit">${E(L[etichetta])}</button></form>` : "") +
    (modulo ? `<form method="post" action="/api/mail/iscrivi"><input type="hidden" name="l" value="${lingua}"><input type="hidden" name="da" value="${E(modulo.da)}">` +
      `<label for="e">${E(L.campo)}</label><input id="e" name="email" type="email" required maxlength="160" autocomplete="email" value="${E(modulo.email)}"><button type="submit">${E(L.bIscriviti)}</button></form>` : "") +
    `<p>${torna ? `<a href="${E(torna)}">${E(L.torna)}</a>` : `<a href="${L.prima}">${E(L.casa)}</a>`}</p></main></body></html>`;
  return new Response(html, { status: stato, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin" } });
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
