/* GERICO: il gestionale di Riccardo. La pagina la manda il Worker (/admin) solo all'amministratore (e, finché un
   amministratore non c'è, a chi ha il codice ADMIN_TOKEN); i numeri arrivano da /api/admin/dati, che controlla la
   sessione a ogni richiesta. I grafici sono fatti qui, senza librerie: una serie per grafico, i valori nel riquadro
   che compare toccando una barra (o con le frecce della tastiera) e nella tabella sotto ogni grafico. */
G.page("admin", async function (P) {
  "use strict";
  G.initPrefs();
  const $ = (id) => document.getElementById(id), esc = G.esc, L = G.L;
  const box = $("ad"), sub = $("ad-sub");
  if (!box) return;
  const LOC = G.en ? "en-GB" : "it-IT";
  const nf = new Intl.NumberFormat(LOC, { useGrouping: "always" });
  const fGiorno = new Intl.DateTimeFormat(LOC, { day: "numeric", month: "short", timeZone: "UTC" });
  const fGiornoL = new Intl.DateTimeFormat(LOC, { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
  const fQuando = new Intl.DateTimeFormat(LOC, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Rome" });
  const giornoTxt = (g, lungo) => (lungo ? fGiornoL : fGiorno).format(new Date(g + "T12:00:00Z")).replace(".", "");
  const quando = (t) => (t ? fQuando.format(new Date(t)).replace(".", "") : "—");
  const n = (v) => nf.format(v || 0);
  const PERIODI = [7, 30, 90];
  let giorni = G.ls.get("gerico.admin.giorni", 30);
  if (!PERIODI.includes(giorni)) giorni = 30;
  let turno = 0;

  const PAGINA = { "prima-pagina": L("Prima pagina", "Front page"), storia: L("Storie", "Stories"), terminal: "Terminal", "come-funziona": L("Come funziona", "How it works"), privacy: "Privacy", glossario: L("Glossario", "Glossary"), collabora: L("Collabora", "Collaborate"), tema: L("Pagine dei temi", "Topic pages"), archivio: L("Archivio", "Archive"), pensiero: L("Pensieri del giorno", "Thoughts of the day") };
  // da dove arrivano le visite: i nomi dei siti raggruppati dal Worker; gli altri siti col loro nome
  const FONTE = {
    diretto: L("Diretto o da un'app", "Direct or from an app"), condiviso: L("Link girato da un lettore", "Link shared by a reader"),
    domenica: L("La mail della domenica", "The Sunday email"), avviso: L("L'avviso del mattino", "The morning alert"), posta: L("Un link ricevuto per mail", "A link received by email"), google: "Google", "google-news": "Google News", bing: "Bing", duckduckgo: "DuckDuckGo", yahoo: "Yahoo",
    ecosia: "Ecosia", qwant: "Qwant", instagram: "Instagram", facebook: "Facebook", whatsapp: "WhatsApp", x: "X", linkedin: "LinkedIn", telegram: "Telegram",
    reddit: "Reddit", threads: "Threads", chatgpt: "ChatGPT", perplexity: "Perplexity", claude: "Claude",
    gemini: "Gemini", copilot: "Copilot", brave: "Brave"
  };
  // le provenienze per gruppo: per vedere in un colpo se il lavoro sulla ricerca e sulle AI porta gente
  const GRUPPI = [
    [L("Motori di ricerca", "Search engines"), ["google", "google-news", "bing", "duckduckgo", "yahoo", "ecosia", "qwant", "brave"]],
    [L("Assistenti AI", "AI assistants"), ["chatgpt", "perplexity", "claude", "gemini", "copilot"]],
    [L("Social e link girati", "Social and shared links"), ["condiviso", "instagram", "facebook", "whatsapp", "x", "linkedin", "telegram", "reddit", "threads"]],
    [L("Posta e avvisi", "Email and alerts"), ["domenica", "avviso", "posta"]],
    [L("Diretto o da un'app", "Direct or from an app"), ["diretto"]]
  ];
  const perGruppo = (righe) => {
    const somme = GRUPPI.map(([nome]) => ({ k: nome, n: 0 }));
    const altri = { k: L("Altri siti", "Other sites"), n: 0 };
    for (const x of righe) {
      const i = GRUPPI.findIndex(([, chiavi]) => chiavi.includes(x.k));
      (i < 0 ? altri : somme[i]).n += x.n;
    }
    return somme.concat(altri).filter((x) => x.n > 0).sort((a, b) => b.n - a.n);
  };
  const LINGUA = { it: "Italiano", en: "English" };
  const DISP = { telefono: L("Telefono", "Phone"), tablet: "Tablet", computer: L("Computer", "Computer") };
  const ERR = {
    "troppi-tentativi": L("Troppi tentativi: riprova tra un minuto.", "Too many attempts: try again in a minute."),
    codice: L("Il codice non è quello giusto.", "That code isn't right."),
    "non-attivi": L("Il database degli account non è ancora collegato al Worker.", "The accounts database isn't connected to the Worker yet.")
  };
  const messaggio = (e) => ERR[e && e.message] || (G.conto && G.conto.spiega ? G.conto.spiega(e) : L("Qualcosa non è andato: riprova.", "Something went wrong: try again."));

  // ---------- chi sei ----------
  const vista = async () => {
    turno += 1;
    box.classList.remove("ad-on");
    let st = null;
    try { st = await G.conto.io({ admin: true }); } catch (e) { st = { errore: e }; }
    if (!st || st.errore) {
      box.innerHTML = '<section class="ad-card"><h2>' + L("Il Worker non risponde", "The Worker isn't answering") + "</h2><p>" + esc(messaggio(st && st.errore)) + '</p><button type="button" class="btn-retry" id="ad-riprova">' + L("Riprova", "Try again") + "</button></section>";
      $("ad-riprova").addEventListener("click", vista);
      sub.textContent = "";
      return;
    }
    if (!st.utente) return accesso();
    if (!st.utente.admin) return st.avvio ? codice(st.utente) : nonAdmin(st.utente);
    return pannello();
  };

  const accesso = () => {
    sub.textContent = L("Serve la passkey dell'amministratore", "The administrator's passkey is needed");
    box.innerHTML = '<section class="ad-card"><h2>' + L("Accedi", "Sign in") + "</h2><p>" +
      L("Il gestionale si apre con la passkey del tuo account GERICO: Face ID, Touch ID, l'impronta o il codice del telefono.", "The dashboard opens with your GERICO account's passkey: Face ID, Touch ID, fingerprint or your phone's passcode.") + "</p>" +
      '<button type="button" class="conto-b primario" id="ad-accedi">' + L("Accedi con la passkey", "Sign in with a passkey") + "</button>" +
      '<p class="ad-nota">' + L("Non hai ancora un account?", "No account yet?") + ' <button type="button" class="btn-text ad-inline" id="ad-nuovo">' + L("Crealo adesso", "Create one now") + "</button>" +
      L(", poi scrivi qui il codice.", ", then type the code here.") + '</p><p class="conto-err" role="alert" id="ad-err"></p></section>';
    $("ad-accedi").addEventListener("click", async () => {
      const b = $("ad-accedi");
      b.disabled = true;
      $("ad-err").textContent = "";
      try { await G.conto.accedi(); }
      catch (e) { const err = $("ad-err"); if (err) err.textContent = messaggio(e); }
      finally { if (b.isConnected) b.disabled = false; }
    });
    $("ad-nuovo").addEventListener("click", () => G.conto.apri("nuovo"));
  };

  const codice = (u) => {
    sub.textContent = L("Primo accesso al gestionale", "First visit to the dashboard");
    box.innerHTML = '<section class="ad-card"><h2>' + L("Diventa l'amministratore", "Become the administrator") + "</h2><p>" +
      L("Sei entrato come ", "You're signed in as ") + "<b>" + esc(u.nome) + "</b>. " +
      L("Scrivi il codice che hai messo nel segreto ADMIN_TOKEN su Cloudflare. Basta una volta: da lì il gestionale si apre solo con questo account e il segreto si può togliere.",
        "Type the code you put in the ADMIN_TOKEN secret on Cloudflare. Once is enough: from then on the dashboard opens only with this account and the secret can be removed.") + "</p>" +
      '<form id="ad-form" class="ad-form" autocomplete="off"><label class="conto-campo"><span>' + L("Codice", "Code") + '</span><input type="password" id="ad-codice" required maxlength="200" autocomplete="off" spellcheck="false"></label>' +
      '<button type="submit" class="conto-b primario">' + L("Conferma", "Confirm") + '</button></form><p class="conto-err" role="alert" id="ad-err"></p></section>';
    $("ad-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const b = e.target.querySelector("button");
      b.disabled = true;
      $("ad-err").textContent = "";
      try { await G.conto.api("admin/attiva", { codice: $("ad-codice").value }); await vista(); }
      catch (err) { const el = $("ad-err"); if (el) el.textContent = messaggio(err); }
      finally { if (b.isConnected) b.disabled = false; }
    });
  };

  const nonAdmin = (u) => {
    sub.textContent = "";
    box.innerHTML = '<section class="ad-card"><h2>' + L("Questo account non è l'amministratore", "This account isn't the administrator") + "</h2><p>" +
      L("Sei entrato come ", "You're signed in as ") + "<b>" + esc(u.nome) + "</b>. " + L("Esci dal menu ed entra con l'account dell'amministratore.", "Sign out from the menu and sign in with the administrator's account.") + "</p></section>";
  };

  // ---------- le visite dell'amministratore: su questo dispositivo si contano o no ----------
  const nonContate = () => G.ls.get("gerico.nonContare", false) === true;
  const mieBottone = () => (nonContate() ? L("Contale", "Count them") : L("Non contarle", "Don't count them"));
  const mieStato = () => (nonContate() ? L("non si conta", "not counted") : L("si conta", "counted"));
  // il visitatore unico di oggi che eri tu, da questo dispositivo: via dal conto (le visite già contate restano)
  const togliOggi = () => G.conto.api("admin/visite", { azione: "togli-oggi" }).catch(() => {});

  // ---------- il pannello ----------
  const pannello = async () => {
    box.classList.add("ad-on");
    // il primo arrivo qui da amministratore toglie questo dispositivo dai conti delle visite (si può cambiare sotto)
    if (G.ls.get("gerico.nonContare", null) === null) G.ls.set("gerico.nonContare", true);
    if (nonContate()) togliOggi();
    box.innerHTML = '<div class="ad-filtri"><div class="seg" id="ad-periodo" role="group" aria-label="' + L("Periodo", "Period") + '">' +
      PERIODI.map((g) => '<button type="button" data-giorni="' + g + '" aria-pressed="' + (g === giorni) + '">' + g + L(" giorni", " days") + "</button>").join("") +
      '</div><button type="button" class="btn-text" id="ad-agg">' + L("Aggiorna", "Refresh") + '</button></div><div id="ad-corpo" class="ad-corpo"></div>';
    G.seg($("ad-periodo"), true);
    $("ad-periodo").addEventListener("click", (e) => {
      const b = e.target.closest("[data-giorni]");
      if (!b || Number(b.dataset.giorni) === giorni) return;
      giorni = Number(b.dataset.giorni);
      G.ls.set("gerico.admin.giorni", giorni);
      $("ad-periodo").querySelectorAll("[data-giorni]").forEach((x) => x.setAttribute("aria-pressed", String(Number(x.dataset.giorni) === giorni)));
      G.seg($("ad-periodo"));
      aggiorna();
    });
    $("ad-agg").addEventListener("click", aggiorna);
    await aggiorna();
  };

  const aggiorna = async () => {
    const corpo = $("ad-corpo");
    if (!corpo) return;
    const mio = ++turno;
    corpo.classList.add("ad-carico");
    corpo.setAttribute("aria-busy", "true");
    let d, stato, arch, social;
    try {
      [d, stato, arch, social] = await Promise.all([
        G.conto.api("admin/dati?giorni=" + giorni),
        fetch("data/stato.json", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
        fetch("data/archivio.json", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
        fetch("data/social.json", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null)
      ]);
    } catch (e) {
      if (mio !== turno) return;
      if (e.stato === 401 || e.stato === 404) { vista(); return; }
      corpo.classList.remove("ad-carico");
      corpo.removeAttribute("aria-busy");
      corpo.innerHTML = '<p class="ad-nota">' + esc(messaggio(e)) + "</p>";
      return;
    }
    if (mio !== turno) return;
    titoli = {};
    ((arch && arch.storie) || []).forEach((x) => { if (x && x.id) titoli[x.id] = x.t; });
    corpo.innerHTML = disegna(d, stato, social);
    corpo.classList.remove("ad-carico");
    corpo.removeAttribute("aria-busy");
    corpo.querySelectorAll(".ad-cols").forEach(grafico);
    corpo.querySelectorAll("[data-segn]").forEach((b) => b.addEventListener("click", async () => {
      const li = b.closest("[data-sid]");
      b.disabled = true;
      try { await G.conto.api("admin/segnalazione", { id: Number(li.dataset.sid), azione: b.dataset.segn }); await aggiorna(); }
      catch (e) { b.disabled = false; G.toast(messaggio(e)); }
    }));
    corpo.querySelectorAll("[data-risolto]").forEach((b) => b.addEventListener("click", async () => {
      const li = b.closest("[data-firma]");
      b.disabled = true;
      try { await G.conto.api("admin/errore", { firma: li.dataset.firma, azione: "risolto" }); await aggiorna(); G.toast(L("Tolto dall'elenco: se si ripresenta, torna.", "Removed from the list: if it happens again, it comes back.")); }
      catch (e) { b.disabled = false; G.toast(messaggio(e)); }
    }));
    const copia = $("ad-copia");
    if (copia) copia.addEventListener("click", async () => {
      const t = $("ad-didascalia");
      try { await navigator.clipboard.writeText(t.value); G.toast(L("Didascalia copiata", "Caption copied")); }
      catch (e) { t.focus(); t.select(); G.toast(L("Selezionata: copiala con il menu", "Selected: copy it from the menu")); }
    });
    const cerca = $("ad-cerca");
    if (cerca) cerca.addEventListener("input", () => filtra(cerca.value));
    const mie = $("ad-mie");
    if (mie) mie.addEventListener("click", () => {
      G.ls.set("gerico.nonContare", !nonContate());
      $("ad-mie-t").textContent = mieStato();
      mie.textContent = mieBottone();
      if (nonContate()) togliOggi();
    });
    const rete = $("ad-rete");
    if (rete) rete.addEventListener("click", async () => {
      rete.disabled = true;
      try { await G.conto.api("admin/visite", { azione: rete.dataset.az }); await aggiorna(); }
      catch (e) { rete.disabled = false; G.toast(messaggio(e)); }
    });
    const dalF = $("ad-dal-f");
    if (dalF) dalF.addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await G.conto.api("admin/visite", { azione: "dal", dal: $("ad-dal").value || "" }); await aggiorna(); }
      catch (x) { G.toast(messaggio(x)); }
    });
    const dalX = $("ad-dal-x");
    if (dalX) dalX.addEventListener("click", async () => {
      try { await G.conto.api("admin/visite", { azione: "dal", dal: "" }); await aggiorna(); }
      catch (x) { G.toast(messaggio(x)); }
    });
    sub.textContent = L("Aggiornato alle ", "Updated at ") + new Intl.DateTimeFormat(LOC, { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Rome" }).format(new Date(d.ora)) +
      L(" · ultimi ", " · last ") + d.giorni + L(" giorni", " days");
  };

  // ---------- pezzi del pannello ----------
  let titoli = {};
  const titolo = (k) => titoli[k] || k;
  const tessera = (etichetta, valore, nota) => '<div class="ad-t"><p class="ad-t-l">' + esc(etichetta) + '</p><p class="ad-t-v">' + esc(valore) + "</p>" + (nota ? '<p class="ad-t-n">' + esc(nota) + "</p>" : "") + "</div>";

  // un grafico a colonne: una serie, i giorni in fila, la scala con numeri tondi
  // la cima della scala: un numero tondo e pari, così anche la riga a metà è un numero intero
  const tondo = (max) => {
    if (max <= 4) return 4;
    const p = Math.pow(10, Math.floor(Math.log10(max)));
    for (const k of [1, 1.2, 1.6, 2, 3, 4, 5, 6, 8, 10]) { const t = Math.round(k * p); if (t >= max && t % 2 === 0) return t; }
    return 10 * p;
  };
  const colonne = (serie, campo, titolo, unita) => {
    const vals = serie.map((x) => x[campo] || 0), tot = vals.reduce((a, b) => a + b, 0), max = Math.max(0, ...vals), top = tondo(max);
    const iMax = vals.indexOf(max);
    const desc = titolo + L(", ultimi ", ", last ") + serie.length + L(" giorni: in tutto ", " days: ") + n(tot) + (tot && max ? L(", il giorno con più ", ", the busiest day ") + giornoTxt(serie[iMax].giorno) + L(" con ", " with ") + n(max) : "");
    return '<figure class="ad-fig"><figcaption class="ad-fig-t">' + esc(titolo) + '<span class="ad-fig-s">' + n(tot) + L(" in tutto", " in total") + "</span></figcaption>" +
      '<div class="ad-cols' + (serie.length > 45 ? " fitto" : "") + '" tabindex="0" role="img" aria-label="' + esc(desc) + '" data-unita="' + esc(unita) + '" data-vals="' + vals.join(",") + '" data-giorni="' + serie.map((x) => x.giorno).join(",") + '">' +
      '<div class="ad-y" aria-hidden="true"><span>' + n(top) + "</span><span>" + n(top / 2) + "</span><span>0</span></div>" +
      '<div class="ad-plot" aria-hidden="true"><i class="ad-g" style="bottom:100%"></i><i class="ad-g" style="bottom:50%"></i><i class="ad-g ad-g0" style="bottom:0"></i>' +
      vals.map((v, i) => '<span class="ad-col" data-i="' + i + '" style="height:' + (top ? (100 * v / top).toFixed(2) : 0) + '%"></span>').join("") +
      '</div><div class="ad-x" aria-hidden="true"><span>' + esc(giornoTxt(serie[0].giorno)) + "</span><span>" + esc(giornoTxt(serie[serie.length - 1].giorno)) + "</span></div>" +
      '<div class="ad-tip" hidden></div></div>' +
      '<details class="ad-tab"><summary>' + L("I numeri giorno per giorno", "The numbers day by day") + "</summary><table><thead><tr><th scope=\"col\">" + L("Giorno", "Day") + '</th><th scope="col">' + esc(G.cap(unita)) + "</th></tr></thead><tbody>" +
      serie.slice().reverse().map((x) => "<tr><td>" + esc(giornoTxt(x.giorno, true)) + "</td><td>" + n(x[campo]) + "</td></tr>").join("") + "</tbody></table></details></figure>";
  };
  // il riquadro con il valore: segue il dito o il mouse sulla colonna più vicina; con la tastiera le frecce
  const grafico = (el) => {
    const plot = el.querySelector(".ad-plot"), tip = el.querySelector(".ad-tip"), cols = Array.from(el.querySelectorAll(".ad-col"));
    const vals = el.dataset.vals.split(",").map(Number), giorniG = el.dataset.giorni.split(","), unita = el.dataset.unita;
    let cur = -1;
    const mostra = (i) => {
      if (i < 0 || i >= cols.length) return;
      if (cur >= 0) cols[cur].classList.remove("on");
      cur = i;
      cols[i].classList.add("on");
      tip.innerHTML = "<b>" + n(vals[i]) + "</b> <span>" + esc(unita) + "</span><br><span>" + esc(giornoTxt(giorniG[i], true)) + "</span>";
      tip.hidden = false;
      const r = cols[i].getBoundingClientRect(), b = el.getBoundingClientRect();
      const w = tip.offsetWidth;
      tip.style.left = Math.max(0, Math.min(b.width - w, r.left - b.left + r.width / 2 - w / 2)) + "px";
    };
    const nascondi = () => { if (cur >= 0) cols[cur].classList.remove("on"); cur = -1; tip.hidden = true; };
    const vicina = (x) => {
      let best = 0, d = Infinity;
      cols.forEach((c, i) => { const r = c.getBoundingClientRect(), dd = Math.abs(r.left + r.width / 2 - x); if (dd < d) { d = dd; best = i; } });
      return best;
    };
    plot.addEventListener("pointermove", (e) => mostra(vicina(e.clientX)));
    plot.addEventListener("pointerdown", (e) => mostra(vicina(e.clientX)));
    plot.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") nascondi(); });
    el.addEventListener("focus", () => mostra(cur >= 0 ? cur : cols.length - 1));
    el.addEventListener("blur", nascondi);
    el.addEventListener("keydown", (e) => {
      const k = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (k) { e.preventDefault(); mostra(Math.max(0, Math.min(cols.length - 1, (cur < 0 ? cols.length - 1 : cur) + k))); }
      else if (e.key === "Home") { e.preventDefault(); mostra(0); }
      else if (e.key === "End") { e.preventDefault(); mostra(cols.length - 1); }
      else if (e.key === "Escape") nascondi();
    });
  };

  // una classifica: righe con il nome, il numero e una barra sottile, la più lunga in cima
  // la settimana: gli ultimi sette giorni pieni contro i sette prima, e cosa guardare. Le osservazioni sono regole
  // semplici sui numeri, non opinioni: servono a capire dove mettere le mani
  const variaz = (ora, prima) => !prima ? (ora ? L("nuovo", "new") : "=") : (ora >= prima ? "+" : "−") + Math.round(Math.abs(ora - prima) / prima * 100) + "%";
  const settimana = (s, m) => {
    if (!s) return "";
    const gruppiOra = perGruppo(s.fonti.map((x) => ({ k: x.k, n: x.ora }))), gruppiPrima = perGruppo(s.fonti.map((x) => ({ k: x.k, n: x.prima })));
    const primaDi = (k) => (gruppiPrima.find((x) => x.k === k) || { n: 0 }).n;
    const totOra = gruppiOra.reduce((a, x) => a + x.n, 0);
    const note = [];
    if (s.conteggioNuovo) note.push(L("Dal 18 dicembre si contano anche le storie, i temi, l'archivio e i pensieri aperti da un link o da Google (prima no): il confronto con la settimana prima sale per questo, non per i lettori.",
      "Since 18 December stories, topics, archive and thoughts opened from a link or from Google are counted too (before they weren't): the comparison rises because of this, not because of readers."));
    if (!s.separate) note.push(L("I probabili programmi automatici si tolgono dal 24 dicembre: i giorni prima li contano ancora tra i lettori, quindi per due settimane il confronto inganna. Un calo può essere solo questo.",
      "Likely automated programs have been set apart since 24 December: earlier days still count them as readers, so for two weeks the comparison misleads. A drop may be just this."));
    if (s.parziale) note.push(L("Una parte della settimana prima è prima del giorno da cui conti le visite: il confronto vale poco.", "Part of the previous week is before the day you count visits from: the comparison means little."));
    if (!s.conteggioNuovo && s.separate && s.visitePrima >= 20 && s.visite < s.visitePrima * 0.8) {
      const giu = gruppiPrima.map((x) => ({ k: x.k, d: x.n - ((gruppiOra.find((y) => y.k === x.k) || { n: 0 }).n) })).sort((a, b) => b.d - a.d)[0];
      note.push(L("Le visite calano: ", "Visits are falling: ") + variaz(s.visite, s.visitePrima) + (giu && giu.d > 0 ? L(". Il calo più forte è da «", ". The biggest drop is from «") + giu.k + L("» (", "» (") + "−" + n(giu.d) + ")." : "."));
    }
    const ricerca = gruppiOra.find((x) => x.k === L("Motori di ricerca", "Search engines"));
    if (totOra >= 10 && (!ricerca || ricerca.n / totOra < 0.15)) note.push(L("Dai motori di ricerca arriva meno di un lettore su sette: in Search Console guarda «Pagine» (quante storie sono indicizzate) e «Risultati di ricerca».",
      "Fewer than one reader in seven comes from search engines: in Search Console check «Pages» (how many stories are indexed) and «Search results»."));
    const ai = gruppiOra.find((x) => x.k === L("Assistenti AI", "AI assistants"));
    if (ai) note.push(L("Gli assistenti AI ti hanno portato ", "AI assistants brought you ") + n(ai.n) + L(" lettori questa settimana.", " readers this week."));
    const lette = s.storie.reduce((a, x) => a + x.n, 0);
    if (s.storie[0] && lette >= 10 && s.storie[0].n / lette > 0.4) note.push(L("Una storia sola ha fatto quasi metà delle letture delle prime cinque: guarda da dove arrivava, è il tipo di storia che funziona.",
      "One story alone made almost half of the top five's reads: check where its readers came from, that's the kind of story that works."));
    return '<section class="ad-sec" aria-labelledby="ad-h-sett"><h2 id="ad-h-sett">' + L("La settimana", "The week") + "</h2>" +
      '<p class="ad-nota">' + L("Dal ", "From ") + esc(giornoTxt(s.dal, true)) + L(" al ", " to ") + esc(giornoTxt(s.al, true)) + L(", contro i sette giorni prima", ", against the seven days before") + "</p>" +
      '<div class="ad-tiles">' +
      tessera(L("Visite", "Visits"), n(s.visite), variaz(s.visite, s.visitePrima) + L(" (prima ", " (before ") + n(s.visitePrima) + ")") +
      tessera(L("Persone diverse", "Different people"), n(s.unici), variaz(s.unici, s.uniciPrima) + L(" (prima ", " (before ") + n(s.uniciPrima) + ")") +
      tessera(L("Probabili programmi", "Likely programs"), n(s.sospette), L("visite a parte, da ", "visits set apart, from ") + n(s.sospetti) + L(" «visitatori»", " “visitors”")) +
      (m ? tessera(L("Iscritti nuovi alla mail", "New email subscribers"), n(m.nuovi), variaz(m.nuovi, m.nuoviPrima) + L(" (prima ", " (before ") + n(m.nuoviPrima) + ")") : "") +
      (s.iscritti != null ? tessera(L("Account nuovi", "New accounts"), n(s.iscritti), variaz(s.iscritti, s.iscrittiPrima) + L(" (prima ", " (before ") + n(s.iscrittiPrima) + ")") : "") + "</div>" +
      (gruppiOra.length || gruppiPrima.length ? '<ul class="ad-sett">' + gruppiOra.concat(gruppiPrima.filter((x) => !gruppiOra.some((y) => y.k === x.k)).map((x) => ({ k: x.k, n: 0 })))
        .map((x) => "<li><b>" + esc(x.k) + "</b> " + n(x.n) + ' <span class="ad-nota">' + variaz(x.n, primaDi(x.k)) + "</span></li>").join("") + "</ul>" : "") +
      (s.storie.length ? '<h3 class="ad-h3">' + L("Le più lette", "Most read") + '</h3><ol class="ad-sett">' + s.storie.map((x) => '<li><a href="/s/' + esc(x.k) + '">' + esc(titoli[x.k] || x.k) + "</a> " + n(x.n) + "</li>").join("") + "</ol>" : "") +
      (note.length ? '<h3 class="ad-h3">' + L("Cosa guardare", "What to look at") + "</h3>" + note.map((x) => '<p class="ad-avviso">' + esc(x) + "</p>").join("") : "") +
      "</section>";
  };
  const classifica = (titolo, righe, nome) => {
    const tot = righe.reduce((a, r) => a + r.n, 0), max = Math.max(1, ...righe.map((r) => r.n));
    return '<div class="ad-rank"><h3>' + esc(titolo) + "</h3>" + (righe.length ? '<ol class="ad-rl">' + righe.slice(0, 12).map((r) => '<li><span class="ad-rk">' + nome(r.k) + '</span><span class="ad-rv">' + n(r.n) +
      ' <small>' + Math.round(100 * r.n / (tot || 1)) + '%</small></span><span class="ad-rb" aria-hidden="true"><i style="width:' + (100 * r.n / max).toFixed(1) + '%"></i></span></li>').join("") + "</ol>"
      : '<p class="ad-nota">' + L("Ancora nessuna visita.", "No visits yet.") + "</p>") + "</div>";
  };

  const interessiTxt = (i, paese) => (i && G.interessi ? G.interessi.testo(i, paese || "IT") : "");
  const iscritto = (u) => '<li data-q="' + esc((u.nome + " " + u.email).toLowerCase()) + '"><p class="ad-u-n">' + esc(u.nome) + (u.admin ? ' <span class="ad-badge">' + L("amministratore", "administrator") + "</span>" : "") + "</p>" +
    '<p class="ad-u-e">' + (u.email ? esc(u.email) : L("senza email", "no email")) + "</p>" +
    '<p class="ad-u-m">' + L("Iscritto ", "Joined ") + esc(quando(u.creato)) + " · " + L("ultimo accesso ", "last seen ") + esc(quando(u.ultimo)) +
    (u.paese ? " · " + G.flag(u.paese) + " " + esc(G.paeseNome(u.paese)) : "") + " · " + n(u.temi) + (u.temi === 1 ? L(" tema", " topic") : L(" temi", " topics")) +
    " · " + n(u.passkey) + " passkey</p>" + (interessiTxt(u.interessi, u.paese) ? '<p class="ad-u-m">' + esc(interessiTxt(u.interessi, u.paese)) + "</p>" : "") + "</li>";
  const filtra = (q) => {
    q = q.trim().toLowerCase();
    let k = 0;
    document.querySelectorAll(".ad-users > li").forEach((li) => { const on = !q || li.dataset.q.includes(q); li.hidden = !on; if (on) k += 1; });
    const none = $("ad-nessuno");
    if (none) none.hidden = k > 0;
  };

  // «Risolto» toglie l'errore dall'elenco; se si ripresenta torna, contato da capo
  const errori = (lista, vuoto) => (lista.length ? '<ul class="ad-errs">' + lista.map((e) => '<li data-firma="' + esc(e.firma || "") + '"><p class="ad-e-m">' + esc(e.messaggio) + "</p>" +
    '<p class="ad-e-w">' + (e.file ? esc(e.file) + (e.riga ? ":" + e.riga : "") + " · " : "") + (e.pagina ? esc(PAGINA[e.pagina] || e.pagina) + " · " : "") +
    "<b>" + n(e.n) + (e.n === 1 ? L(" volta", " time") : L(" volte", " times")) + "</b> · " + L("l'ultima ", "last ") + esc(quando(e.ultimo)) + (e.n > 1 ? L(", la prima ", ", first ") + esc(quando(e.primo)) : "") + "</p>" +
    (e.firma ? '<p class="ad-segn-az"><button type="button" class="btn-text" data-risolto>' + L("Risolto", "Resolved") + "</button></p>" : "") + "</li>").join("") + "</ul>"
    : '<p class="ad-nota">' + esc(vuoto) + "</p>");

  // le segnalazioni di errori nelle storie: prima quelle da leggere
  const segnalazioni = (lista) => (lista.length ? '<ul class="ad-errs ad-segn">' + lista.map((x) => '<li data-sid="' + x.id + '"' + (x.letta ? ' class="letta"' : "") + '><p class="ad-e-m">' + esc(x.testo) + "</p>" +
    '<p class="ad-e-w"><a href="/s/' + esc(x.storia) + '">' + esc(titolo(x.storia)) + "</a> · " + esc(quando(x.creata)) + (x.lingua === "en" ? " · English" : "") + (x.letta ? " · " + L("fatta", "done") : "") + "</p>" +
    '<p class="ad-segn-az"><button type="button" class="btn-text" data-segn="' + (x.letta ? "da-leggere" : "letta") + '">' + (x.letta ? L("Rimetti da leggere", "Mark as unread") : L("Fatta", "Done")) + "</button>" +
    '<button type="button" class="btn-text rischio" data-segn="cancella">' + L("Cancella", "Delete") + "</button></p></li>").join("") + "</ul>"
    : '<p class="ad-nota">' + L("Nessuna segnalazione.", "No reports.") + "</p>");
  // l'immagine e la didascalia per Instagram dell'ultima edizione (scripts/social.py)
  const kitSocial = (k) => {
    if (!k || !k.immagine) return '<p class="ad-nota">' + L("L'immagine arriva con la prossima pubblicazione della redazione.", "The image comes with the newsroom's next publication.") + "</p>";
    return '<div class="ad-social"><img src="' + esc(k.immagine) + '" alt="' + esc(L("L'immagine per Instagram di ", "The Instagram image of ") + (k.giorno || "")) + '" width="270" height="338" loading="lazy">' +
      '<div class="ad-social-t"><p class="ad-nota">' + esc(L("Fatta ", "Made ") + (k.quando && Date.parse(k.quando) ? quando(Date.parse(k.quando)) : k.giorno || "")) + "</p>" +
      '<a class="conto-b primario" href="' + esc(k.immagine) + '" download="' + esc("gerico-" + (k.giorno || "oggi") + ".png") + '">' + L("Scarica l'immagine", "Download the image") + "</a>" +
      '<label class="conto-campo"><span>' + L("Didascalia", "Caption") + '</span><textarea id="ad-didascalia" rows="9" readonly>' + esc(k.didascalia || "") + "</textarea></label>" +
      '<button type="button" class="conto-b" id="ad-copia">' + L("Copia la didascalia", "Copy the caption") + "</button></div></div>";
  };

  // le tue visite: questo dispositivo, questa rete, gli altri dispositivi, e da che giorno guardare le visite
  const sezMie = (d) => {
    const dataL = (ms) => new Intl.DateTimeFormat(LOC, { day: "numeric", month: "long", timeZone: "Europe/Rome" }).format(new Date(ms));
    const domani = new Date(Date.parse(d.oggi + "T12:00:00Z") + 864e5).toISOString().slice(0, 10);
    const rete = d.rete || {};
    return '<section class="ad-sec" aria-labelledby="ad-h-mie"><h2 id="ad-h-mie">' + L("Le tue visite", "Your visits") + "</h2>" +
      '<p class="ad-nota">' + L("Nei numeri non entrano le tue visite quando sei entrato con il tuo account, dai dispositivi dove le hai tolte e dalla rete che escludi qui sotto.",
        "Your visits are left out when you're signed in with your account, from the devices where you turned them off and from the network you exclude below.") + "</p>" +
      '<ul class="ad-mie-l">' +
      '<li><span><b>' + L("Questo dispositivo", "This device") + '</b> <span id="ad-mie-t">' + mieStato() + '</span></span><button type="button" class="btn-text" id="ad-mie">' + mieBottone() + "</button></li>" +
      '<li><span><b>' + L("Questa rete", "This network") + "</b> " + (rete.esclusa ? L("non si conta fino al ", "not counted until ") + esc(dataL(rete.scade)) : L("si conta", "counted")) + "</span>" +
      '<button type="button" class="btn-text" id="ad-rete" data-az="' + (rete.esclusa ? "conta-rete" : "escludi-rete") + '">' + (rete.esclusa ? L("Contala", "Count it") : L("Non contarla", "Don't count it")) + "</button>" +
      "<small>" + L("Vale per tutti i telefoni e i computer collegati a questa rete, anche dove non entri. Usalo solo a casa: in ufficio o al bar toglieresti anche le visite degli altri. Dura 30 giorni, perché l'indirizzo di casa cambia: poi rifallo da qui.",
        "It covers every phone and computer on this network, even where you don't sign in. Use it only at home: at the office or in a café you'd remove other people's visits too. It lasts 30 days, because your home address changes: then do it again from here.") + "</small></li>" +
      '<li><span><b>' + L("Un altro telefono o computer", "Another phone or computer") + "</b> " + L("apri una volta ", "open once ") + '<a href="/?conta=no">' + esc(location.host + "/?conta=no") + "</a></span></li></ul>" +
      '<form class="ad-dal" id="ad-dal-f"><label for="ad-dal">' + L("Mostra le visite dal", "Show visits from") + '</label><input type="date" id="ad-dal" value="' + esc(d.visiteDal || "") + '" max="' + domani + '">' +
      '<button type="submit" class="btn-text">' + L("Salva", "Save") + "</button>" + (d.visiteDal ? '<button type="button" class="btn-text" id="ad-dal-x">' + L("Da sempre", "From the start") + "</button>" : "") + "</form>" +
      '<p class="ad-nota">' + L("Le visite di prima restano salvate: solo non si vedono. Il conto va a giorni, quindi per vedere solo quelle degli altri scegli il giorno dopo quello in cui hai tolto i tuoi dispositivi.",
        "Earlier visits stay saved, they're just hidden. Counts go by day, so to see only other people's visits pick the day after you turned off your devices.") + "</p></section>";
  };

  // la mail della domenica: quanti la ricevono, da che pagina si iscrivono, cosa è partito
  const DA_MAIL = { storia: L("Sotto una storia", "Below a story"), prima: L("Prima pagina", "Front page"), tema: L("Pagina di un tema", "Topic page"), archivio: L("Archivio", "Archive"), pensiero: L("Il pensiero del giorno", "Today's opinion"), account: L("Creando l'account", "Creating an account"), "": L("Prima del 22 dicembre", "Before 22 December") };
  const mailDom = (m) => {
    if (!m) return "";
    const giorni = Math.ceil(m.attivi / m.alGiorno);
    const nota = !m.accesa ? L("Manca il segreto RESEND_API_KEY: il modulo non compare e la mail non parte.", "The RESEND_API_KEY secret is missing: the form doesn't show and the email isn't sent.")
      : giorni > 7 ? L("Con questi iscritti una settimana di invii non basta: il piano gratuito di Resend manda 100 mail al giorno. Serve un altro servizio.", "With this many subscribers a week of sending isn't enough: Resend's free plan sends 100 emails a day. Another service is needed.")
      : giorni > 1 ? L("La mail parte in ", "The email goes out over ") + giorni + L(" giorni, ", " days, ") + m.alGiorno + L(" al giorno: il piano gratuito di Resend ne manda 100.", " a day: Resend's free plan sends 100.") : "";
    return '<section class="ad-sec" aria-labelledby="ad-h-mail"><h2 id="ad-h-mail">' + L("La mail della domenica", "The Sunday email") + "</h2>" + (nota ? '<p class="ad-avviso">' + esc(nota) + "</p>" : "") +
      '<div class="ad-tiles">' + tessera(L("La ricevono", "Receive it"), n(m.attivi), m.nuovi ? "+" + n(m.nuovi) + L(" negli ultimi 7 giorni", " in the last 7 days") : L("nessuno nuovo negli ultimi 7 giorni", "none new in the last 7 days")) +
      tessera(L("Devono confermare", "Still to confirm"), n(m.attesa), L("dopo 7 giorni si cancellano", "deleted after 7 days")) +
      tessera(L("In inglese", "In English"), n(m.inglese), "") + "</div>" +
      (m.da.length ? '<div class="ad-ranks">' + classifica(L("Da dove si iscrivono", "Where they sign up"), m.da, (k) => esc(DA_MAIL[k] || k)) + "</div>" : "") +
      "<h3>" + L("Ultimi invii", "Latest sends") + "</h3>" + (m.invii.length ? '<ul class="ad-users">' + m.invii.map((x) => '<li><p class="ad-u-n">' + esc(giornoTxt(x.giorno, true)) + '</p><p class="ad-u-m">' + n(x.n) + L(" mail", " emails") + "</p></li>").join("") + "</ul>"
        : '<p class="ad-nota">' + L("Ancora nessun invio.", "Nothing sent yet.") + "</p>") + "</section>";
  };
  const disegna = (d, stato, social) => {
    // le visite e i visitatori dal giorno scelto in «Le tue visite» (prima ci sono anche le tue)
    const serieV = d.visiteDal ? d.serie.filter((x) => x.giorno >= d.visiteDal) : d.serie;
    const oggi = d.serie[d.serie.length - 1] || {}, periodo = serieV.reduce((a, x) => a + (x.visite || 0), 0);
    const nuovi = d.serie.reduce((a, x) => a + x.iscritti, 0);
    const js = d.errori.filter((e) => e.tipo === "js"), wk = d.errori.filter((e) => e.tipo !== "js");
    const recenti = d.errori.filter((e) => d.ora - e.ultimo < 864e5).length;
    const segn = d.segnalazioni || [], daLeggere = segn.filter((x) => !x.letta).length;
    const avvisi = [];
    if (d.segreti.adminToken) avvisi.push(L("Il segreto ADMIN_TOKEN è ancora impostato: il tuo account è già l'amministratore, quindi puoi toglierlo (Cloudflare, Workers e Pages, gerico, Settings, Variables and Secrets).",
      "The ADMIN_TOKEN secret is still set: your account is already the administrator, so you can remove it (Cloudflare, Workers & Pages, gerico, Settings, Variables and Secrets)."));
    if (d.segreti.githubAvvio === false) avvisi.push(L("Manca il segreto GITHUB_AVVIO: gli orari dei giri dipendono da GitHub, che a volte parte in ritardo o non parte.", "The GITHUB_AVVIO secret is missing: run times depend on GitHub, which sometimes starts late or not at all."));
    if (!d.segreti.statsSalt) avvisi.push(L("Manca il segreto STATS_SALT: le visite si contano, i visitatori unici no.", "The STATS_SALT secret is missing: visits are counted, unique visitors aren't."));
    const pubbl = stato && Array.isArray(stato.problemi) ? stato.problemi.slice().reverse() : [];
    let h = avvisi.map((a) => '<p class="ad-avviso">' + esc(a) + "</p>").join("");
    h += '<div class="ad-tiles">' +
      (d.mail ? tessera(L("Iscritti alla mail", "Email subscribers"), n(d.mail.attivi), d.mail.nuovi ? "+" + n(d.mail.nuovi) + L(" negli ultimi 7 giorni", " in the last 7 days") : L("nessuno nuovo negli ultimi 7 giorni", "none new in the last 7 days")) : "") +
      (d.avvisi ? tessera(L("Avvisi del mattino", "Morning alerts"), n(d.avvisi.attivi), d.avvisi.nuovi ? "+" + n(d.avvisi.nuovi) + L(" negli ultimi 7 giorni", " in the last 7 days") : L("nessuno nuovo negli ultimi 7 giorni", "none new in the last 7 days")) : "") +
      tessera(L("Account", "Accounts"), n(d.iscritti.totale), nuovi ? "+" + n(nuovi) + L(" negli ultimi ", " in the last ") + d.giorni + L(" giorni", " days") : L("nessuno nuovo nel periodo", "none new in the period")) +
      tessera(L("Visitatori unici oggi", "Unique visitors today"), oggi.unici === null || oggi.unici === undefined ? "—" : n(oggi.unici),
        !d.segreti.statsSalt ? L("serve STATS_SALT", "needs STATS_SALT") : oggi.unici === null ? L("contati dal ", "counted from ") + giornoTxt(d.visiteDal, true) : L("persone diverse, più o meno, senza di te", "different people, roughly, without you")) +
      tessera(L("Visite oggi", "Visits today"), oggi.visite === null || oggi.visite === undefined ? "—" : n(oggi.visite), n(periodo) + L(" nel periodo", " in the period")) +
      tessera(L("Probabili programmi oggi", "Likely programs today"), n(oggi.sospette || 0), L("visite a parte, non contate tra i lettori", "visits set apart, not counted as readers")) +
      tessera(L("Problemi nelle ultime 24 ore", "Problems in the last 24 hours"), n(recenti), recenti ? L("errori diversi", "distinct errors") : L("nessun errore", "no errors")) +
      tessera(L("Segnalazioni da leggere", "Reports to read"), n(daLeggere), segn.length ? n(segn.length) + L(" in tutto", " in total") : L("nessuna", "none")) + "</div>";
    h += settimana(d.settimana, d.mail);
    h += '<section class="ad-sec" aria-labelledby="ad-h-aff"><h2 id="ad-h-aff">' + L("Affluenza", "Traffic") + "</h2>" +
      (d.visiteDal ? '<p class="ad-nota">' + L("Visite contate dal ", "Visits counted from ") + esc(giornoTxt(d.visiteDal, true)) + L(" (si cambia in «Le tue visite»).", " (change it in «Your visits»).") + "</p>" : "") +
      (serieV.length ? (d.segreti.statsSalt ? colonne(serieV, "unici", L("Visitatori unici al giorno", "Unique visitors per day"), L("visitatori", "visitors")) : "") +
        colonne(serieV, "visite", L("Visite al giorno", "Visits per day"), L("visite", "visits"))
        : '<p class="ad-nota">' + L("Ancora niente da mostrare: le visite si contano dal ", "Nothing to show yet: visits are counted from ") + esc(giornoTxt(d.visiteDal, true)) + ".</p>") +
      '<div class="ad-ranks">' +
      classifica(L("Pagine", "Pages"), d.pagine, (k) => esc(PAGINA[k] || k)) +
      classifica(L("Paese scelto", "Chosen country"), d.paesi, (k) => k === "XX" ? L("Nessuno (storie aperte da un link)", "None (stories opened from a link)") : G.flag(k) + " " + esc(G.paeseNome(k))) +
      classifica(L("Lingua", "Language"), d.lingue, (k) => esc(LINGUA[k] || k)) +
      classifica(L("Dispositivo", "Device"), d.dispositivi, (k) => esc(DISP[k] || k)) +
      classifica(L("Da dove arrivano, per gruppo", "Where they come from, by group"), perGruppo(d.provenienze || []), esc) +
      classifica(L("Da dove arrivano", "Where they come from"), d.provenienze || [], (k) => esc(FONTE[k] || k)) +
      classifica(L("Le storie più lette", "Most read stories"), d.letture || [], (k) => '<a href="/s/' + esc(k) + '">' + esc(titolo(k)) + "</a>") +
      '</div><p class="ad-nota">' + L("Le visite si contano senza cookie e senza salvare indirizzi IP; i visitatori unici con un hash che cambia ogni giorno.", "Visits are counted without cookies and without storing IP addresses; unique visitors with a hash that changes every day.") + "</p>" +
      '<p class="ad-nota">' + L("Dal 24 dicembre i probabili programmi automatici stanno a parte: chi in un giorno apre solo storie, temi o archivio senza che si sappia da dove arriva. È una stima: ci può finire anche chi apre un link da una chat. Pagine, lingua, dispositivo e storie più lette comprendono anche loro.",
        "Since 24 December likely automated programs are set apart: those who in a day only open stories, topics or the archive without it being known where they come from. It's an estimate: someone opening a link from a chat can end up there too. Pages, language, device and most read stories include them too.") + "</p></section>";
    h += sezMie(d);
    h += '<section class="ad-sec" aria-labelledby="ad-h-seg"><h2 id="ad-h-seg">' + L("Segnalazioni di errori", "Error reports") + "</h2>" + segnalazioni(segn) + "</section>";
    h += '<section class="ad-sec" aria-labelledby="ad-h-soc"><h2 id="ad-h-soc">' + L("Per Instagram", "For Instagram") + "</h2>" + kitSocial(social) + "</section>";
    h += '<section class="ad-sec" aria-labelledby="ad-h-isc"><h2 id="ad-h-isc">' + L("Account", "Accounts") + "</h2>" +
      colonne(d.serie, "iscritti", L("Account nuovi al giorno", "New accounts per day"), L("account", "accounts")) +
      (d.iscritti.elenco.length > 8 ? '<input class="paesi-q ad-cerca" id="ad-cerca" type="search" autocomplete="off" spellcheck="false" placeholder="' + L("Cerca per nome o email", "Search by name or email") + '" aria-label="' + L("Cerca per nome o email", "Search by name or email") + '">' : "") +
      (d.iscritti.elenco.length ? '<ul class="ad-users">' + d.iscritti.elenco.map(iscritto).join("") + '</ul><p class="ad-nota" id="ad-nessuno" hidden>' + L("Nessun account con questo nome.", "No account with this name.") + "</p>"
        : '<p class="ad-nota">' + L("Ancora nessun account.", "No accounts yet.") + "</p>") + "</section>";
    h += mailDom(d.mail);
    h += '<section class="ad-sec" aria-labelledby="ad-h-pro"><h2 id="ad-h-pro">' + L("Problemi", "Problems") + "</h2>" +
      "<h3>" + L("Errori nelle pagine", "Errors in the pages") + "</h3>" + errori(js, L("Nessun errore di JavaScript negli ultimi 30 giorni.", "No JavaScript errors in the last 30 days.")) +
      "<h3>" + L("Errori del Worker", "Worker errors") + "</h3>" + errori(wk, L("Nessun errore del Worker negli ultimi 30 giorni.", "No Worker errors in the last 30 days.")) +
      "<h3>" + L("Pubblicazioni della redazione non riuscite", "Failed newsroom publications") + "</h3>" +
      (pubbl.length ? '<ul class="ad-errs">' + pubbl.map((p) => '<li><p class="ad-e-m">' + esc(p.message || "") + '</p><p class="ad-e-w">' + esc(quando(Date.parse(p.at))) + "</p></li>").join("") + "</ul>"
        : '<p class="ad-nota">' + L("Nessuna pubblicazione non riuscita.", "No failed publications.") + "</p>") + "</section>";
    return h;
  };

  // accesso o uscita (da qui o dal menu): la pagina si rifà per chi è entrato
  P.on(document, "gerico:conto", () => vista());
  await vista();
});
