# GERICO, sito pubblico

Le notizie del giorno in articoli scritti su tutte le fonti, con le voci di tutte le parti e la fonte di ogni dato; con il GERICO Terminal per i mercati.
Le pagine sono file statici: HTML, CSS e JavaScript senza framework e senza build. Un piccolo Worker su Cloudflare (`worker/`)
tiene solo gli account facoltativi, le preferenze, i conteggi delle visite e gli errori, nel database D1. Nessuna chiave nel repository.

## Struttura

```
site/                 la cartella pubblicata da Cloudflare
  index.html          prima pagina (sezioni con #mondo, #italia, ... e #seguiti)
  storia.html?id=...  una notizia: l'articolo di GERICO, cosa non si sa ancora, parere, cronologia, fonti
  terminal.html       GERICO Terminal: mappa a quadrati, indici, valute, tassi, materie prime, agenda, notizie
  come-funziona.html, collabora.html, privacy.html, glossario.html, 404.html
  archivio.html, archivio-AAAA-MM.html, tema/<tema>.html   l'archivio delle storie (pagine statiche, da share_pages.py)
  manifest.webmanifest, sw.js, offline.html   il sito installabile e la lettura senza connessione
  assets/             css, js, font (Atkinson Hyperlegible e Newsreader, licenza OFL) e immagini
  data/               i dati dell'edizione, scritti dalla pipeline
redazione/            i testi dei giri (notizie, chiusure europee, titoli da seguire) e il database in redazione/db
scripts/redazione.py  quale giro fare, controllo del database, pubblicazione (workflow «Redazione»)
scripts/export.py     dal database della redazione ai file di site/data
scripts/mappe.py      la mappa sopra ogni articolo (site/img/storie), con i confini di Natural Earth in scripts/mappe
scripts/set_site_url.py  scrive l'indirizzo pubblico nelle anteprime di condivisione
scripts/social.py     l'immagine del giorno per Instagram (site/img/social) e la didascalia (data/social.json)
pipeline/             i testi delle attività programmate su claude.ai, finché non passano su GitHub
worker/index.js       il Worker: /api/ (account con passkey, preferenze, visite, errori) e /admin, il gestionale
worker/webauthn.js    la verifica delle passkey (CBOR, chiavi COSE, firme ES256 e RS256 con WebCrypto)
worker/schema.sql     lo schema del database D1, in migrazioni numerate che il Worker applica da solo
worker/admin.html     la pagina del gestionale, che il Worker dà solo all'amministratore
```

## Da dove arrivano i dati

La redazione gira su GitHub Actions, nel workflow «Redazione» (`.github/workflows/redazione.yml`): ogni giorno alle 7:18
l'edizione completa e alle 13:18 l'aggiornamento di metà giornata, alle 9:47 le notizie nazionali di Stati Uniti, Regno
Unito, Francia, Germania e Spagna (storie con scope «paese», che vede solo chi ha scelto quel paese), nei giorni feriali alle
12:10 e alle 15:40 l'agenda del Terminal (`agenda.md`: completa gli eventi del giorno con il calendario di Forex Factory in
`site/data/calendario.json` e scrive i risultati usciti in `actual`, solo numeri) e alle
18:45 le chiusure delle Borse europee. Ogni giro avvia Claude Code con il suo testo in `redazione/` (`notizie.md`,
`paesi.md`, `agenda.md`, `chiusure.md`, `titoli.md`): legge le
testate e scrive il database, che è la cartella `redazione/db`, un file JSON per documento (`stories/<id>.json`,
`markets/snapshot.json`, `agenda/today.json`, `meta/status.json`, ...). Poi `python3 scripts/redazione.py pubblica <giro>`
cancella le storie archiviate da più di 7 giorni, esegue gli script di sempre (`check_dump.py`, `foto.py`, `export.py`, `brevi.py`,
`riepilogo.py`, `titoli.py`, `share_pages.py`, `check_site.py`), scrive l'esito in `meta/status.json` (`lastPublish` o
`publishError`) e fa commit e push su main. Se è cambiato il riepilogo, avvia «Dati del Terminal», che lo legge con la voce
sintetica di Gemini (segreto `GEMINI_API_KEY`, livello gratuito; la voce si sceglie con la variabile `GERICO_VOCE` dopo il
workflow «Prova delle voci»); senza chiave, o se il servizio non risponde, legge Kokoro. Cloudflare ripubblica il sito da solo: verso le 7:30, le 10, le 13:30 e le 19.

Claude Code usa l'abbonamento Claude di Riccardo con il segreto `CLAUDE_CODE_OAUTH_TOKEN` (Settings › Secrets and variables ›
Actions), creato con `claude setup-token` e valido un anno: nessuna chat su claude.ai (se il token incollato va a capo, perché
il terminale lo spezza a 80 caratteri, il workflow toglie spazi e a capo prima di usarlo). Può scrivere solo in `redazione/db` e
usare solo `date` e gli script di `scripts/`; il token di GitHub lo vede solo il passo della pubblicazione. La trascrizione di
ogni giro resta 7 giorni tra gli artifact del run; le azioni negate a Claude sono elencate nel passo «Giro». Un giro che non
riesce a cominciare (token rifiutato, limite dell'abbonamento) non pubblica niente e il run risulta fallito. Il giro «prova»
(Actions › Redazione › Run workflow) controlla il token e la pubblicazione senza cambiare niente. Gli orari li tiene Cloudflare: il Worker si sveglia ogni minuto e all'ora giusta avvia il workflow su GitHub
(`worker/orari.js`: redazione, prezzi, paesi, dati del Terminal), con il segreto `GITHUB_AVVIO` del Worker, un token di
GitHub limitato a questo repository con il solo permesso «Actions: read and write». GitHub da solo fa partire i suoi cron
quando può, a volte con ore di ritardo: i cron della redazione restano come riserva dieci minuti dopo, e si fermano subito se
il giro c'è già stato o se partono con più di 4 ore di ritardo. GitHub ragiona in UTC: ogni giro ha un cron per l'ora legale e uno per l'ora solare, e
`scripts/redazione.py giro` fa partire solo quello giusto. Due giri non partono mai insieme (`concurrency`).

Fino al 10 novembre 2026 i giri erano attività programmate su claude.ai, che scrivevano nel database dell'app privata e
aprivano una chat a ogni giro (i loro testi restano in `pipeline/`). Quella sera le attività sono state spente, il loro
database è stato copiato in `redazione/db` e gli orari del workflow si sono accesi. Un cambio a un giro si fa nel suo file
di `redazione/`.

- `edition.json`: storie live in ordine di importanza, più le archiviate degli ultimi 7 giorni
- `markets.json`, `agenda.json`: mercati per classe e agenda del giorno
- `terminal.json`: variazioni degli indici della mappa (finché manca `terminal/snapshot` nel database, sono ricavate dai mercati)
- `weights.json`: pesi della mappa dai factsheet MSCI (documento `terminal/weights` del database), aggiornati una volta al mese
- `indici/<CODICE>.json`, `indici/elenco.json`: i titoli dentro gli indici della mappa (S&P 500, Nikkei 225, FTSE 100...), con
  peso stimato e variazione della seduta. Li scrive `scripts/indici.py` a ogni giro di «Dati del Terminal»: l'elenco dei titoli da
  Wikipedia ogni quattro settimane, flottante e prezzi da Yahoo Finance. Il workflow «Indici» rifà a mano le composizioni
- `tr/en.json`, `tr/it.json`: le traduzioni, vedi «Due lingue»
- `../img/storie/<id>.svg`: l'immagine di ogni storia live, una mappa del luogo disegnata da `scripts/mappe.py` durante
  `export.py`, con i paesi di `places` (sigle ISO, il primo è quello dove succede) e il punto di `city` {name, lat, lon}, che
  si disegna solo se cade nel paese. Confini: Natural Earth 4.1 (pubblico dominio) dal pacchetto world-atlas 2.0.2 (licenza
  ISC, in `scripts/mappe/LICENSE-world-atlas`); nomi dei paesi: tabella `scripts/mappe/paesi.json`, fatta da pycountry

I prezzi arrivano dalla Borsa, non dalle testate. Il workflow «Prezzi» (`.github/workflows/prezzi.yml`) gira ogni mezz'ora
nelle ore di mercato dei giorni feriali e scarica solo `quotes.json` con yfinance (Yahoo Finance): indici di tutte le Borse
della mappa, future sugli indici Usa, valute, tassi Usa, materie prime e cripto, con apertura, chiusura precedente e Borsa
aperta o chiusa, e la linea della giornata (`intra`: l'ultima seduta ogni cinque minuti, al massimo 60 punti). In prima pagina
diventano i riquadri dei mercati, a gruppi (`renderTicker` e `renderSide` in `home.js`); la scheda Principali la sceglie chi legge
(`G.principali`, anche nell'account); un riquadro porta al suo grafico nel Terminal con `terminal?q=<simbolo>`. Dura circa un
minuto. Lo stesso file lo scrive anche «Dati del Terminal» quattro volte al giorno, che fa anche il resto (macro, SEC, tono delle
notizie, riepilogo a voce, screener); i due non girano mai insieme. Sul sito i numeri di `quotes.json` hanno la precedenza su
quelli della redazione quando sono più recenti (`G.withQuotes` e `G.mapItems` in `common.js`): della redazione restano le
spiegazioni, le storie collegate e i dati che la Borsa non dà (Btp, Bund, spread). Le pagine aperte controllano ogni tre minuti
se sono usciti prezzi nuovi e li mostrano da sole. I timer di GitHub possono partire in ritardo, anche di un'ora: ogni prezzo
porta l'ora a cui si riferisce.

## Due lingue

Il sito si legge in italiano e in inglese: la lingua si sceglie nel menu (resta nel browser) o con `?lang=en` nell'indirizzo.
Le scritte dell'interfaccia stanno nel codice, accanto alla versione italiana (`G.L(italiano, inglese)` e il dizionario `EN`
in `common.js`, per le scritte fisse delle pagine e i nomi). Come funziona e Privacy hanno le due versioni nella pagina
(`data-only="it"` e `data-only="en"`). Date e numeri seguono la lingua.

I contenuti li traduce il workflow «Traduzione» (`.github/workflows/traduzione.yml`, `scripts/traduci.py`) dopo ogni edizione
e dopo i dati del Terminal: i testi della redazione dall'italiano all'inglese (`site/data/tr/en.json`) e i titoli che arrivano
in inglese, Forex Factory e Yahoo Finance, dall'inglese all'italiano (`site/data/tr/it.json`). Ogni file è una mappa
{impronta del testo originale: traduzione}, con la stessa impronta in Python e nel sito (`G.hash`, cyrb53); `G.load` la
applica ai campi da tradurre. Si traducono solo i testi nuovi, con Gemini (segreto `GEMINI_API_KEY`; il modello lo sceglie lo
script tra i «flash», o la variabile `GERICO_GEMINI_TESTO`; «Run workflow» con «modelli» li elenca). Un testo non ancora
tradotto resta nella lingua originale e, per le storie, il sito lo dice («in Italian»). Il riepilogo a voce resta in italiano.

## Anteprima in locale

```
python3 -m http.server 8765 -d site
```

poi apri http://127.0.0.1:8765/ (senza account: le richieste a /api/ non rispondono). Con gli account e il gestionale:
`npx wrangler dev` con un database D1 locale e i segreti di prova in `.dev.vars` (`ADMIN_TOKEN`, `STATS_SALT`), poi
http://localhost:8787/ (le passkey vogliono `localhost`, non `127.0.0.1`).

## Pubblicazione su Cloudflare

Compute › Workers & Pages › Create › Import a repository, repository `Gerico`, nome del progetto `gerico`.
Build command vuoto, Deploy command `npx wrangler deploy`: `wrangler.toml` dice a Cloudflare di pubblicare la cartella `site`
come file statici (gratis, senza limiti di traffico) e il Worker di `worker/index.js`, che risponde a `/api/*` e `/admin` e conta le letture delle pagine senza script (storie, temi,
archivio, pensiero) prima di lasciarle passare (`run_worker_first`): le altre pagine non passano dal Worker. Ogni push su `main` ripubblica il sito; la pipeline ne fa circa 50 al mese.

Gli account vogliono, una volta sola: il database (Storage & Databases › D1 › Create, nome `gerico`, posizione Europa; il suo
Database ID va in `wrangler.toml`) e due segreti del Worker (Workers & Pages › gerico › Settings › Variables and Secrets ›
Add, tipo Secret): `ADMIN_TOKEN`, il codice che l'amministratore scrive una volta in `/admin` dopo l'accesso con la sua
passkey (poi si può togliere), e `STATS_SALT`, una stringa casuale lunga da cui nasce il sale di ogni giorno per contare i
visitatori unici. Le tabelle le crea il Worker alla prima richiesta (`worker/schema.sql`).
La mail della domenica (`worker/mail.js`) vuole un terzo segreto, `RESEND_API_KEY` (una chiave di Resend con il solo permesso «Sending access», con il dominio `gericonews.com` verificato su Resend). Senza la chiave il riquadro per iscriversi non compare. Parte la domenica alle 9 di Roma (riprova alle 9:15 e alle 9:30) con le storie più lette della settimana, in italiano o in inglese come il sito da cui ci si è iscritti (`site/data/settimana.json`, scritto da `scripts/share_pages.py`); il mittente si cambia con la variabile `MAIL_DA`. Il piano gratuito di Resend manda 100 mail al giorno: la domenica ne partono al massimo 80, gli altri iscritti la ricevono nei giorni dopo, e le conferme sono al massimo 60 al giorno. Con più di 560 iscritti una settimana non basta e serve un altro servizio: il gestionale lo dice. Il modulo per iscriversi sta sotto ogni storia, nei temi, nell'archivio e in prima pagina, tra le notizie e le brevi; sulle pagine senza script è un modulo normale e il Worker risponde con una pagina.
L'avviso del mattino (`worker/avvisi.js`) è una notifica al giorno a chi l'ha attivata dal menu. Non vuole segreti: la chiave con cui il Worker la firma nasce da sé la prima volta e resta nel D1 (tabella `chiavi`; cancellarla spegne gli avvisi di tutti). Parte tra le 7:40 e le 11 di Roma, appena `site/data/avviso.json` (scritto da `scripts/share_pages.py`) ha la data di oggi, a 40 dispositivi al minuto. Chi ha tolto il permesso si cancella da solo.
In alternativa funziona anche Cloudflare Pages: Framework preset `None`, Build command `exit 0`, Build output directory `site`.
L'indirizzo del sito è https://gericonews.com dal 9 dicembre 2026 (Cloudflare Registrar, collegato al Worker in `wrangler.toml`). Il vecchio https://gerico.financialnews.workers.dev è spento dal 9 dicembre 2026 (`workers_dev = false` in `wrangler.toml`; con `true` si riaccende). Le passkey valgono solo sull'indirizzo dove sono nate: quelle create sul vecchio indirizzo non servono più. Per cambiare di nuovo indirizzo: `python3 scripts/set_site_url.py https://<indirizzo>` e push; lo script cambia l'indirizzo vecchio anche nelle pagine scritte dalla pipeline (storie, temi, archivio, pensieri), nella sitemap, nel feed e in llms.txt. Poi: il dominio in Search Console e in Bing Webmaster Tools, la sitemap nuova e il workflow «Motori di ricerca» avviato a mano.

## Motori di ricerca

Ogni storia ha una pagina scritta in HTML, `site/s/<id>.html`, con l'articolo intero e i dati strutturati di una notizia
(NewsArticle): è il suo indirizzo canonico, quello della sitemap e dei link «Condividi» (con `?da=c`: il Worker conta chi li
apre come arrivato da un link girato, se l'app non dice da dove si arriva). `scripts/share_pages.py` le rifà a ogni
pubblicazione insieme a `sitemap.xml` (con i campi di Google News per le storie delle ultime 48 ore), a `feed.xml` ed `en/feed.xml` (RSS, in italiano e in inglese) e
all'elenco dei titoli in `index.html` per chi non esegue lo script. `storia.html?id=` resta la storia dentro l'app e indica
come canonica la pagina in `/s/`. I link dell'app hanno l'indirizzo pubblico `/s/<id>` e si aprono in `storia.html?id=` con un tocco
(`G.storyLink` in `common.js`): così anche Google, che esegue lo script, dalla prima pagina arriva alle storie.

La pagina di una storia ha come titolo il titolo della notizia, con « · GERICO» solo se il tutto sta in 65 caratteri (Google
taglia verso i 60 e il nome del sito lo mostra già sopra il risultato); la descrizione sta in 155 caratteri. Nei dati strutturati
c'è anche il percorso (GERICO › tema della storia, o il mese dell'archivio) che Google mostra al posto dell'indirizzo, e nella
pagina «Il parere di GERICO», come nell'app.

Ogni storia ha anche la pagina in inglese, `site/en/s/<id>.html`, appena `data/tr/en.json` ha il titolo, il sommario e
l'articolo tradotti: il workflow «Traduzione» parte dopo ogni giro e, se ha tradotto testi nuovi, fa ripartire la
pubblicazione (giro «pubblica», senza Claude), così la pagina inglese esce pochi minuti dopo quella italiana. Le due pagine si
indicano a vicenda con hreflang e la sitemap ha entrambe. Se una storia cambia e il testo nuovo non è ancora tradotto, la
pagina inglese resta com'era fino alla traduzione.

Per gli assistenti come ChatGPT, Perplexity e Claude, `share_pages.py` scrive `llms.txt` (cos'è GERICO, le pagine principali,
le storie di oggi in italiano e in inglese, i temi) e `llms-full.txt` (il testo intero delle storie in prima pagina). Google
non li mostra tra i risultati (`X-Robots-Tag: noindex` in `_headers`). robots.txt lascia entrare tutti i motori e tutti gli
assistenti.

Le storie restano anche quando escono dall'edizione: `share_pages.py` tiene l'indice `data/archivio.json` (le storie con una
pagina in `/s/`, i temi) e ne fa l'archivio statico, un mese per pagina e una pagina per ogni tema con almeno tre storie. Lo stesso indice serve alla ricerca del menu, che si fa tutta nel browser;
per chi legge in inglese i titoli e i sommari vengono da `data/archivio-en.json`. Il glossario sta in
`data/glossario.json`: `share_pages.py` ne scrive la pagina (`glossario.html`, tra i segni `<!--glossario-->`) e collega la prima
volta di ogni parola negli articoli di `/s/`; nell'app lo fa `G.glossario` in `common.js`.

Le pagine di tema hanno un'introduzione quando c'è il file `redazione/temi/<tema>.md`: la prima riga è `aggiornato: AAAA-MM-GG`, poi
due o tre paragrafi scritti solo con i fatti delle storie di GERICO, con i rimandi `[testo](id-della-storia)` e `[testo](tema:nome)`.
Le controlla `tests/test_temi.py` e le tiene aggiornate l'analisi della settimana (il mercoledì sera). I nomi doppi di uno stesso
tema si uniscono in `TEMI_UGUALI` di `share_pages.py`. Un tema con meno di cinque storie, o troppo generico, resta leggibile ma sta
fuori dalla sitemap e da Google.

Un errore si corregge così. Se la storia è ancora in `redazione/db/stories`, si corregge lì e si aggiunge in cima alla sua `history`
una voce che comincia con «Correzione:»: la nota compare sotto l'articolo, con la data, in italiano e in inglese. Se la storia non è
più nel database, si scrive in `redazione/correzioni.json` (testo vecchio, testo nuovo, nota): `share_pages.py` la applica alla
pagina, all'archivio e agli elenchi dove compare il titolo. Un errore di battitura si corregge senza nota. Le grafie dei nomi
(Kiev, Houthi...) stanno in `GRAFIE` di `share_pages.py`. `python3 scripts/redazione.py cariche` elenca le cariche con più di un
nome nelle storie degli ultimi 30 giorni: serve a trovare i nomi scritti a memoria.
