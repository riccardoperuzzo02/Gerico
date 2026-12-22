# Analisi della settimana

Il registro dell'analisi del mercoledì. Ogni giro aggiunge una sezione con la data.

## Da controllare a ogni giro

- **Preferiti di Google.** Il 21 dicembre GERICO non compariva nello strumento dei preferiti
  (https://www.google.com/preferences/favorites). Serve un account Google, quindi il controllo lo fa
  Riccardo: ricordaglielo nel messaggio solo una volta al mese. Quando compare, nel piede delle pagine va il
  link `https://www.google.com/preferences/favorites?q=gericonews.com` con il testo «Aggiungi a preferiti su
  Google»: solo il link, senza lo script di news.google.com (niente script di terzi).
- **Titoli e pareri nuovi, dal 22 dicembre.** Le storie nate dopo le 11 del 22 dicembre hanno titoli di al massimo
  65 caratteri e un parere che dice una cosa sola che l'articolo non dice (IL PARERE in `redazione/stile.md`). Al
  primo giro conta quante rispettano le due regole, leggi dieci pareri e controlla che i fatti del passato citati
  stiano nelle fonti o nelle storie del database. Se i pareri hanno preso un'altra formula fissa, o un titolo corto ha
  perso un'attribuzione, scrivilo a Riccardo con due esempi. Togli questa voce quando è a posto.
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
  versione di ogni giorno di `redazione/db/agenda/today.json` (discorsi e verbali non ne hanno). Se sono meno della metà, la
  pagina non si apre o è cambiata: leggi l'esito dei giri e correggi le istruzioni.
- **Pagine inglesi, dal 22 dicembre.** Uscivano di solito più di due ore dopo quelle italiane. Ora la traduzione fa partire la
  pubblicazione (giro «pubblica»). Il ritardo deve stare sotto la mezz'ora: se è di più, guarda i giri di Traduzione.
- **Testate dei paesi che si aprono.** Fino al 22 dicembre Regno Unito, Germania e Spagna erano scritte quasi sempre dai
  titoli dei feed, perché le loro testate non si aprivano. Ora la redazione parte da ITV News, LBC, ZDFheute, taz, t-online,
  elDiario.es e Infobae España. Leggi `paesiRun.esito` in `redazione/db/meta/status.json`: se una non si apre per tre giorni
  di fila, proponi a Riccardo di toglierla da `redazione/paesi.md` e cercarne un'altra.
