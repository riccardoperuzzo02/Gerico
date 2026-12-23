-- GERICO: lo schema del database D1 (binding DB), in migrazioni numerate.
-- Il Worker le applica da solo, una volta, alla prima richiesta: la tabella versione ricorda l'ultima applicata.
-- Una migrazione nuova si aggiunge in fondo con il numero dopo; quelle vecchie non si cambiano più.
-- Le ore sono millisecondi dal 1970 (Date.now()); i giorni sono date di Roma, «2026-11-10».

-- migrazione 1: account, passkey, sessioni, limiti, visite, errori
CREATE TABLE IF NOT EXISTS utenti (
  id TEXT PRIMARY KEY,
  nome TEXT NOT NULL,
  email TEXT,
  admin INTEGER NOT NULL DEFAULT 0,
  creato INTEGER NOT NULL,
  ultimo INTEGER NOT NULL,
  prefs TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS credenziali (
  id TEXT PRIMARY KEY,
  utente TEXT NOT NULL,
  chiave TEXT NOT NULL,
  alg INTEGER NOT NULL,
  contatore INTEGER NOT NULL DEFAULT 0,
  trasporti TEXT NOT NULL DEFAULT '[]',
  sincronizzata INTEGER NOT NULL DEFAULT 0,
  creata INTEGER NOT NULL,
  usata INTEGER
);
CREATE INDEX IF NOT EXISTS credenziali_utente ON credenziali (utente);
CREATE TABLE IF NOT EXISTS sessioni (
  hash TEXT PRIMARY KEY,
  utente TEXT NOT NULL,
  creata INTEGER NOT NULL,
  scade INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessioni_utente ON sessioni (utente);
CREATE TABLE IF NOT EXISTS sfide (
  id TEXT PRIMARY KEY,
  sfida TEXT NOT NULL,
  tipo TEXT NOT NULL,
  dati TEXT NOT NULL DEFAULT '{}',
  scade INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS limiti (
  chiave TEXT NOT NULL,
  minuto INTEGER NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (chiave, minuto)
);
CREATE TABLE IF NOT EXISTS visite (
  giorno TEXT NOT NULL,
  pagina TEXT NOT NULL,
  paese TEXT NOT NULL,
  lingua TEXT NOT NULL,
  dispositivo TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (giorno, pagina, paese, lingua, dispositivo)
);
CREATE TABLE IF NOT EXISTS unici (
  giorno TEXT NOT NULL,
  hash TEXT NOT NULL,
  PRIMARY KEY (giorno, hash)
);
CREATE TABLE IF NOT EXISTS giorni (
  giorno TEXT PRIMARY KEY,
  unici INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS errori (
  firma TEXT PRIMARY KEY,
  tipo TEXT NOT NULL,
  messaggio TEXT NOT NULL,
  file TEXT NOT NULL DEFAULT '',
  riga INTEGER NOT NULL DEFAULT 0,
  pagina TEXT NOT NULL DEFAULT '',
  n INTEGER NOT NULL,
  primo INTEGER NOT NULL,
  ultimo INTEGER NOT NULL
);

-- migrazione 2: da dove arrivano le visite, le storie lette, le segnalazioni di errori nelle storie
CREATE TABLE IF NOT EXISTS provenienze (
  giorno TEXT NOT NULL,
  fonte TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (giorno, fonte)
);
CREATE TABLE IF NOT EXISTS letture (
  giorno TEXT NOT NULL,
  storia TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (giorno, storia)
);
CREATE TABLE IF NOT EXISTS segnalazioni (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  storia TEXT NOT NULL,
  testo TEXT NOT NULL,
  lingua TEXT NOT NULL DEFAULT 'it',
  creata INTEGER NOT NULL,
  letta INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS segnalazioni_creata ON segnalazioni (creata);

-- migrazione 3: le reti da cui le visite non si contano (la casa dell'amministratore, scelta dal gestionale).
-- Solo un'impronta della rete (HMAC con STATS_SALT), mai l'indirizzo; scade dopo 30 giorni
CREATE TABLE IF NOT EXISTS esclusi (
  hash TEXT PRIMARY KEY,
  creato INTEGER NOT NULL,
  scade INTEGER NOT NULL
);

-- migrazione 4: la mail della domenica. L'email di chi si iscrive (con o senza account), un codice per confermare e
-- per disiscriversi, lo stato (attesa finché non conferma, poi attivo). Le iscrizioni non confermate si cancellano
-- dopo 7 giorni. invii: le domeniche in cui la mail è già partita, perché non parta due volte
CREATE TABLE IF NOT EXISTS mail (
  email TEXT PRIMARY KEY,
  token TEXT NOT NULL UNIQUE,
  stato TEXT NOT NULL,
  lingua TEXT NOT NULL DEFAULT 'it',
  creata INTEGER NOT NULL,
  confermata INTEGER
);
CREATE TABLE IF NOT EXISTS invii (
  giorno TEXT PRIMARY KEY,
  n INTEGER NOT NULL,
  quando INTEGER NOT NULL
);

-- migrazione 5: la mail della domenica con più iscritti di quante mail al giorno manda il servizio gratuito. ultima: la
-- domenica dell'ultima mail ricevuta (AAAA-MM-GG), così l'invio continua nei giorni dopo e nessuno la riceve due volte.
-- da: il tipo di pagina da cui è arrivata l'iscrizione (prima, storia, tema, archivio), per sapere quale riquadro serve.
-- invii: una riga per ogni giorno di invio, con quante mail sono partite
ALTER TABLE mail ADD COLUMN ultima TEXT;
ALTER TABLE mail ADD COLUMN da TEXT;

-- migrazione 6: l'avviso del mattino (worker/avvisi.js). avvisi: solo l'indirizzo che il browser dà per mandargli una
-- notifica, quando è stato attivato e il giorno dell'ultima edizione avvisata. chiavi: la chiave con cui il Worker firma
-- gli avvisi, creata da lui la prima volta
CREATE TABLE IF NOT EXISTS avvisi (
  endpoint TEXT PRIMARY KEY,
  creata INTEGER NOT NULL,
  ultimo TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chiavi (
  nome TEXT PRIMARY KEY,
  valore TEXT NOT NULL
);

-- migrazione 7: le visite sospette. unici: quante pagine ha aperto ogni visitatore del giorno (n) e se ha fatto almeno
-- una cosa da lettore (vera, vedi conta() in worker/index.js). giorni: a fine giornata, quando le impronte si cancellano,
-- restano i visitatori sospetti e le loro visite. I giorni prima di questa migrazione restano tutti tra i lettori
ALTER TABLE unici ADD COLUMN n INTEGER NOT NULL DEFAULT 0;
ALTER TABLE unici ADD COLUMN vera INTEGER NOT NULL DEFAULT 1;
ALTER TABLE giorni ADD COLUMN sospetti INTEGER NOT NULL DEFAULT 0;
ALTER TABLE giorni ADD COLUMN sospette INTEGER NOT NULL DEFAULT 0;
