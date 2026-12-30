# Analisi della settimana

Il registro dell'analisi del mercoledì. Ogni giro aggiunge una sezione con la data.

## Da controllare a ogni giro

- **Google non legge le storie nuove, dal 19-20 dicembre.** Controlla con l'azione di sola lettura `inspect_url` di Windsor
  (connettore `searchconsole`, `execute_action`): prendi due storie per ogni giorno della settimana, in italiano e in inglese, e la
  prima pagina. Il 23 dicembre le storie provate del 15, del 16 e del 18 erano indicizzate, quella del 20 era «Discovered, currently
  not indexed» e quelle del 21, del 22 e del 23 «unknown to Google». Dal 23 dicembre la prima pagina porta di nuovo a `/s/<id>`
  anche dopo lo script (`G.storyLink`). Se le storie nate dal 24 dicembre in poi entrano nell'indice, il link era la causa o una
  parte; se dopo due settimane non entrano, non lo era: guarda «Azioni manuali» e «Statistiche di scansione» con Riccardo. Il 30 dicembre: sei storie
  provate, dal 24 al 29, tutte «unknown to Google»; la prima pagina era stata letta il 27. La prova finisce il 6 gennaio.
- **Preferiti di Google.** Il 21 dicembre GERICO non compariva nello strumento dei preferiti
  (https://www.google.com/preferences/favorites). Serve un account Google, quindi il controllo lo fa
  Riccardo: ricordaglielo nel messaggio solo una volta al mese. Quando compare, nel piede delle pagine va il
  link `https://www.google.com/preferences/favorites?q=gericonews.com` con il testo «Aggiungi a preferiti su
  Google»: solo il link, senza lo script di news.google.com (niente script di terzi).
- **Pareri con la stessa chiusa.** Dal 22 dicembre tutti i titoli nuovi stanno in 65 caratteri e i pareri dicono una cosa sola (letti
  dieci il 30 dicembre). Quattordici pareri su 75 però finiscono con «È un'interpretazione di GERICO», che la pagina dice già. Se la quota
  sale, proponi a Riccardo di toglierla in `redazione/stile.md`.
- **Meno storie e più forti, dal 22 dicembre.** Fino al 21 dicembre uscivano in media 18 storie al giorno: 10 della
  redazione principale e 8 dei paesi. Dal giro delle 13:18 del 22 dicembre sono al massimo 5 nuove alle 7:18, 2 alle 13:18 e
  2 per paese. Per una storia bastano 2 o 3 fonti (deciso da Riccardo il 22 dicembre). Il taglio cade sulle notizie di
  mondo, mercati e tecnologia perché tra il 1° e il 14 dicembre 86 di quelle storie hanno portato 1 clic da Google, le 98 dei
  paesi 21. A ogni giro confronta con quel periodo la quota di storie viste su Google nei primi 3 giorni (solo giorni con
  dati completi) e i clic per storia. Se dopo tre settimane la quota non è salita, il numero di storie non era il problema:
  scrivilo a Riccardo.
- **Introduzioni dei temi, dal 22 dicembre.** Ventidue pagine di tema si aprono con due o tre paragrafi (`redazione/temi/`).
  Ogni settimana si aggiornano quelle la cui vicenda è andata avanti, solo con fatti che stanno nelle storie di GERICO.
  Da misurare: fino al 21 dicembre le pagine dei temi non portavano nessun clic da Google. Se dopo sei settimane non si vedono
  ancora, le introduzioni non bastano: scrivilo a Riccardo.
- **Nomi scritti a memoria.** Il 12 e il 20 dicembre due storie avevano un governatore sbagliato, che le fonti non nominavano.
  `python3 scripts/redazione.py cariche` elenca le cariche con due nomi: controlla quelle nuove nelle fonti.
- **Iscritti alla mail.** Dal 22 dicembre il riquadro è sotto ogni storia, nei temi e nell'archivio, in due lingue. I numeri li
  vede solo Riccardo nel gestionale. Oltre circa 560 iscritti il piano gratuito di Resend non basta più.
- **Giro delle 13:18, dal 22 dicembre.** La prima volta con le regole nuove ha letto 9 articoli e non ha scritto storie nuove. Ora,
  prima di lasciare nelle brevi una notizia della mattina, cerca altre fonti per le due candidate più forti. Bastano 2 fonti. Conta
  le storie nate a metà giornata: se in una settimana sono meno di 3, il problema non erano le fonti. Scrivilo a Riccardo
  con gli esempi.
- **Link girati e altra lingua, dal 22 dicembre.** Sotto ogni storia ci sono i link per girarla e quello per leggerla nell'altra
  lingua. Chi apre un link girato si vede solo nel gestionale («Link girato da un lettore»). Su Google confronta le impressioni
  delle pagine inglesi prima e dopo: ora ognuna ha un link dalla sua pagina italiana.
- **Dati usciti nell'agenda, dal 22 dicembre.** Dall'8 al 22 dicembre solo 8 eventi su 122 avevano il risultato (`actual`).
  Ora la redazione lo legge dal calendario di Teleborsa. Conta gli eventi ad alto e medio impatto con il risultato nell'ultima
  versione di ogni giorno di `redazione/db/agenda/today.json` (discorsi e verbali non ne hanno). Il 22 dicembre erano 2 su 5, il 23
  0 su 5: la pagina si apre, ma alle 18:48 non aveva ancora i dati americani delle 14:30. Serve una seconda fonte: proposta a
  Riccardo il 23 dicembre, perché le istruzioni stanno in `redazione/agenda.md`.
- **Pagine inglesi, dal 22 dicembre.** Uscivano di solito più di due ore dopo quelle italiane. Ora la traduzione fa partire la
  pubblicazione (giro «pubblica»). Il ritardo deve stare sotto la mezz'ora: se è di più, guarda i giri di Traduzione.
- **Testate dei paesi che si aprono.** Fino al 22 dicembre Regno Unito, Germania e Spagna erano scritte quasi sempre dai
  titoli dei feed, perché le loro testate non si aprivano. Ora la redazione parte da ITV News, LBC, ZDFheute, taz, t-online,
  elDiario.es e Infobae España. Leggi `paesiRun.esito` in `redazione/db/meta/status.json`: se una non si apre per tre giorni
  di fila, proponi a Riccardo di toglierla da `redazione/paesi.md` e cercarne un'altra.
- **Feed in inglese, dal 30 dicembre.** `/en/feed.xml` deve avere le storie di oggi e nessuna pagina in `/en/s/` deve più indicare
  `/feed.xml`. Chi lo legge non si vede: guarda solo che funzioni.
- **Giri in coda.** Dal 30 dicembre «Redazione» e «Dati del Terminal» scaricano `main` com'è quando partono. Se un'edizione torna
  indietro ancora, cerca altrove: `git_push` di `scripts/redazione.py` fa vincere i file del giro quando c'è un conflitto.

## 30 dicembre 2026

**Salute.** Quasi 600 run in sette giorni, una fallita (Dati del Terminal, il 29) e una Redazione annullata. Edizioni complete: il 24 e il 25 dicembre
le Borse europee erano chiuse. La run fallita aveva una causa vera: il 29 un giro «pubblica» rimasto in coda è partito dai file di quando era
stato avviato e per tre minuti ha rimesso in prima pagina l'edizione di prima, con cinque immagini già tolte. Corretto e provato. Una prova era
rossa perché «7 porti» restava in italiano nella pagina inglese: corretto. Le prove sono tutte verdi, `check_site.py` è senza avvisi e le build sono
riuscite. Le pagine pubbliche non si sono potute aprire neanche stavolta (permesso di lettura non concesso).

**Ricerca.** Apparizioni ancora quasi a zero, stabili dal 18 dicembre, in italiano e in inglese, storie e temi insieme. Una storia inglese che a
metà mese si vedeva è ora «letta ma non indicizzata». Sitemap letta il 27 dicembre, senza errori; robots e canonici a posto. Google non
conosce le sei storie provate, nate tra il 24 e il 29 dicembre. Quella di Nexi era in prima pagina quando Google l'ha letta, il 27: il link
corretto il 23 non è bastato. Cercando su un altro
motore Nexi, il voto segreto in Germania, i droni nel Regno Unito, Cuba e Ucraina, GERICO non compare: al suo posto ci sono Euronews, Fanpage,
Rsi, Sky TG24, Open e, per i titoli dall'estero, Itv e Lbc.

**Temi.** Aggiornati Ucraina, Spagna, Francia, Manovra, Cina, Nvidia, Wall Street, Medio Oriente, Israele, Yemen, Petrolio, Stati Uniti,
Russia, Germania, Immigrazione, Regno Unito e Intelligenza artificiale. Nuove introduzioni: AfD e Cybersicurezza.

**Correzioni.** Il governatore di Zaporizhzhia è Mykhailo Semikin: la storia del 30 dicembre nominava ancora Ivan Fedorov, che ha lasciato a
settembre. È la terza volta. Il Partito popolare spagnolo ha 132 deputati, non 133. Il messaggio di Trump sui chip è del 27 dicembre,
non del 28. Le altre cariche con due nomi sono a posto.

**Cambiato.** C'è il feed RSS in inglese. Chi aggiungeva GERICO a un lettore di notizie da una pagina inglese riceveva le storie in italiano.
Con Google fermo serve una strada che non passi da lì.

**La prossima ipotesi.** In `index.html` l'elenco dei titoli sta dentro `<noscript>`, e gli altri link alle storie li scrive lo script: se Google
legge la pagina senza eseguirlo non trova nessuna storia. Se il 6 gennaio le storie sono ancora sconosciute, prova a mettere i link nell'HTML
fuori da `<noscript>`.

**Da misurare.** Le stesse storie del 24-29 dicembre con `inspect_url` il 6 gennaio. Le storie nate a metà giornata sono state 3 in una settimana, al
limite. Nell'agenda i risultati usciti sono stati 3 su 15 (alto e medio impatto): serve ancora una seconda fonte. ITV non si apre da quattro
giorni e Independent da cinque: proposto a Riccardo di sostituirle.

## 29 dicembre 2026 (controllo chiesto da Riccardo)

**Ricerca.** Le apparizioni sono ancora quasi a zero dal 18 dicembre. Nessuna azione manuale; le pagine indicizzate sono stabili, crescono
quelle «rilevate ma non indicizzate»: Google conosce le storie nuove e non le legge. Robots, canonici e sitemap a posto.

**Cambiato.** I link a `/storia?id=` e `/?segui=` nelle pagine statiche hanno `rel="nofollow"`: erano due indirizzi in più per ogni storia.

**Scartato.** Togliere da Google le storie delle edizioni dei paesi per mostrargli meno pagine: prima del calo quasi tutti i clic
arrivavano proprio da quelle, perché in italiano e in inglese ne scrivono in pochi. Non riproporlo senza numeri nuovi che dicano il contrario.

**Da misurare.** Se le «rilevate ma non indicizzate» scendono (le vede solo Riccardo in Search Console) e se le apparizioni risalgono.

## 23 dicembre 2026

**Salute.** Dal 16 dicembre nessuna run fallita (una sola Traduzione annullata). Edizioni complete ogni giorno: 4 nei feriali, 3 nel
weekend. Prove tutte verdi, `check_site.py` senza avvisi, build di Cloudflare riuscite. Le pagine pubbliche non si sono potute aprire da
questo giro (permesso di lettura non concesso): che la prima pagina rispondeva lo dice Google, che l'ha letta il 22 dicembre.

**Ricerca.** Apparizioni in forte calo, fino quasi a zero dal 18 dicembre, in italiano e in inglese, storie e temi insieme. Le pagine già
indicizzate lo sono ancora, senza errori, con il canonico giusto; robots.txt e sitemap sono a posto e Google scarica la sitemap ogni
giorno. Il problema sono le storie nuove, che non vengono più lette. Un guasto vero trovato: lo script della prima pagina cambiava i link
da `/s/<id>` a `/storia?id=`, noindex dal 14 dicembre, quindi Google da lì non arrivava a nessuna storia. È una causa probabile, non
provata: anche le pagine indicizzate hanno perso apparizioni, e un sito nato il 9 dicembre può calare da solo dopo i primi giorni.
Cercando su un altro motore i titoli di tre storie della settimana e «ultime notizie» per Garlasco, Nvidia e manovra, GERICO non compare:
al suo posto ci sono La Nazione, Il Foglio, Il Sole 24 Ore, Sky TG24, Arab News e Reuters su Internazionale.

**Temi.** Aggiornati Manovra, Spagna, Israele, Gaza, Iran-Usa, Nvidia, Medio Oriente e Ucraina. Nuove introduzioni: Wall Street e
Immigrazione.

**Correzioni.** La tregua di Natale in Ucraina dura 48 ore, non tre giorni. Per Calenzano il sommario dava per deciso un processo che è
stato solo chiesto, e il parere dimenticava un imputato di Eni. Le quattro cariche con due nomi sono a posto: Hanzha è il governatore di
Dnipropetrovsk, nominato in un articolo che parla anche di Zaporizhzhia.

**Cambiato.** I link alle storie in prima pagina, nel Terminal e dentro una storia hanno l'indirizzo pubblico. Con un tocco la storia si
apre come prima; in una scheda nuova si apre la sua pagina.

**Da misurare.** Quante storie nate dal 24 dicembre Google indicizza, e se le apparizioni risalgono. Nei pareri conta le frasi che
cominciano con «Finché»: il 23 dicembre erano 3 su 13. Le storie nate a metà giornata: nessuna il 22, una il 23.
