#!/usr/bin/env python3
"""Aiuti per i giri della redazione su GitHub Actions (workflow «Redazione»).

Uso:
    python3 scripts/redazione.py giro             quale giro fare adesso (notizie, paesi, chiusure, agenda, titoli, prova):
                                                  righe giro=, variante=, modello=, turni=
    python3 scripts/redazione.py live             le storie live del database: rank, id, ultimo aggiornamento, titolo
    python3 scripts/redazione.py cariche          le cariche con più di un nome nelle storie degli ultimi 30 giorni
    python3 scripts/redazione.py controlla        controlla il database con le regole del punto 8 del giro delle notizie
    python3 scripts/redazione.py pubblica <giro>  copia il database sul sito, scrive lastPublish o publishError, commit e push
    python3 scripts/redazione.py pubblica prova   come sopra su una copia: non cambia niente e non fa commit
    python3 scripts/redazione.py esito <file>     la risposta finale del giro dalla trascrizione (stream-json)

Il database è la cartella redazione/db, con lo stesso formato del dump di prima: un file JSON per documento
(stories/<id>.json, markets/snapshot.json, agenda/today.json, meta/status.json, terminal/..., brevi/today.json,
riepilogo/today.json, titoli/today.json). Claude Code lo legge e lo scrive; gli script di sempre lo copiano in site/data."""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brevi import front_page  # noqa: E402  stessa regola delle brevi e del sito
from share_pages import GRAFIE, TEMI_UGUALI  # noqa: E402  una grafia sola per nome; i nomi doppi dei temi, uniti nelle loro pagine

ROME = ZoneInfo("Europe/Rome")
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mappe", "paesi.json"), encoding="utf-8") as _f:
        PAESI = set(json.load(_f))
except (OSError, ValueError):
    PAESI = set()
DB = "redazione/db"
SITE = "site"
ARCHIVE_DAYS = 7
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]

# ora di Roma del giro -> come si chiama il giro nel testo (la prima riga del messaggio a Claude)
GIRI = {
    "notizie": {"ore": {7: "7:18", 13: "13:18"}, "modello": "claude-sonnet-5-5", "turni": 220},
    "chiusure": {"ore": {18: "18:45"}, "modello": "claude-sonnet-5-5", "turni": 40},
    # i risultati dei dati usciti (actual) nell'agenda del Terminal: dopo i dati europei e dopo quelli americani delle 14:30
    "agenda": {"ore": {12: "12:10", 15: "15:40"}, "modello": "claude-sonnet-5-5", "turni": 40},
    "paesi": {"ore": {9: "9:47"}, "modello": "claude-sonnet-5-5", "turni": 160},
    "titoli": {"ore": {7: "7:02"}, "modello": "claude-opus-5-5", "turni": 60},
    # una volta, a mano: riscrive nello stile nuovo (redazione/stile.md) gli articoli delle storie live, senza notizie nuove
    "riscrivi": {"ore": {}, "modello": "claude-sonnet-5-5", "turni": 200},
    # il commento del giorno (redazione/pensiero.md), dopo l'edizione delle 7:18
    "pensiero": {"ore": {8: "8:40"}, "modello": "claude-opus-5-5", "turni": 60},
    "prova": {"ore": {}, "modello": "claude-sonnet-5-5", "turni": 1},
    # solo la pubblicazione, senza Claude: dopo le traduzioni nuove (traduzione.yml, le pagine in inglese) o una correzione a mano
    "pubblica": {"ore": {}, "modello": "", "turni": 0},
}
# i cron sono in UTC: per ogni giro ce n'è uno per l'ora legale e uno per l'ora solare, e parte solo quello giusto
CRON = {
    "28 5 * * *": "notizie", "28 6 * * *": "notizie", "28 11 * * *": "notizie", "28 12 * * *": "notizie",
    "55 16 * * 1-5": "chiusure", "55 17 * * 1-5": "chiusure",
    "20 10 * * 1-5": "agenda", "20 11 * * 1-5": "agenda", "50 13 * * 1-5": "agenda", "50 14 * * 1-5": "agenda",
    "57 7 * * *": "paesi", "57 8 * * *": "paesi",
    "2 5 * * 1-5": "titoli", "2 6 * * 1-5": "titoli",
}
SECTIONS = {"mondo", "italia", "economia", "mercati", "tecnologia"}
# il giro dei paesi: ogni paese ha il suo blocco di rank (Stati Uniti 101, 102...; Regno Unito 201...)
BLOCCHI = {"US": 100, "GB": 200, "FR": 300, "DE": 400, "ES": 500}
CLASSES = ["indici", "azioni", "obbligazioni", "valute", "materie", "cripto"]
TZ_RE = re.compile(r"(Z|[+-]\d{2}:?\d{2})$")


def now_rome():
    return datetime.now(ROME).replace(microsecond=0)


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def parse_time(value):
    if not isinstance(value, str) or not TZ_RE.search(value.strip()):
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def stories(db=DB):
    d = os.path.join(db, "stories")
    out = []
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if name.endswith(".json"):
            s = load(os.path.join(d, name))
            if isinstance(s, dict):
                out.append((name[:-5], s))
    return out


# ---------- giro ----------

RITARDO_MAX = 4   # ore: un cron di GitHub che parte più tardi di così si salta
# dove ogni giro segna in meta/status che è stato fatto
SEGNO = {"notizie": ("lastRun",), "paesi": ("paesiRun", "at"), "chiusure": ("marketsRun", "at"),
         "agenda": ("agendaRun", "at")}


def stato_main():
    """meta/status com'è adesso su main (un cron in ritardo può essere partito da un commit vecchio)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo:
        p = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                            f"repos/{repo}/contents/{DB}/meta/status.json?ref=main"],
                           capture_output=True, text=True)
        if p.returncode == 0:
            try:
                return json.loads(p.stdout)
            except ValueError:
                pass
    return load(os.path.join(DB, "meta", "status.json"), {})


def gia_fatto(giro, nominale):
    """L'ora del giro già fatto oggi (dopo l'ora del cron meno un'ora), oppure None."""
    chiavi = SEGNO.get(giro)
    if not chiavi:
        return None
    v = stato_main()
    for k in chiavi:
        v = v.get(k) if isinstance(v, dict) else None
    t = parse_time(v)
    if not t:
        return None
    t = t.astimezone(ROME)
    return t if t.date() == nominale.date() and t >= nominale - timedelta(hours=1) else None


def chiusure_fatte(now):
    mk = load(os.path.join(DB, "markets", "snapshot.json"), {}) or {}
    t = parse_time(mk.get("asOf"))
    if not t or "hiusur" not in str(mk.get("label") or ""):
        return False
    t = t.astimezone(ROME)
    return t.date() == now.date() and (t.hour, t.minute) >= (17, 35)


def cmd_giro():
    """Per il workflow: stampa giro, variante, modello e turni; niente se a quest'ora non c'è un giro da fare."""
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    sched = os.environ.get("SCHEDULE", "").strip()
    scelta = os.environ.get("SCELTA", "").strip()
    now = now_rome()
    if event == "schedule":
        giro = CRON.get(sched)
        if not giro:
            print(f"Cron sconosciuto: «{sched}»", file=sys.stderr)
            return 0
        minute, hour = (int(x) for x in sched.split()[:2])
        day = datetime.now(timezone.utc).date()
        local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc).astimezone(ROME)
        if local > now + timedelta(minutes=5):
            local -= timedelta(days=1)   # partito dopo la mezzanotte UTC: il cron era di ieri
        variante = GIRI[giro]["ore"].get(local.hour)
        if not variante:
            print(f"Il cron «{sched}» oggi cade alle {local:%H:%M} di Roma: il giro {giro} lo fa l'altro cron.",
                  file=sys.stderr)
            return 0
        # GitHub fa partire i cron quando può, a volte con ore di ritardo: troppo tardi il giro lo recupera il
        # prossimo, e se intanto è stato fatto a mano non si rifà
        ritardo = now - local
        if ritardo > timedelta(hours=RITARDO_MAX):
            print(f"Il giro {giro} delle {variante} parte con {ritardo.total_seconds() / 3600:.1f} ore di ritardo: "
                  "lo salto, lo recupera il prossimo giro.", file=sys.stderr)
            return 0
        fatto = gia_fatto(giro, local)
        if fatto:
            print(f"Il giro {giro} delle {variante} oggi c'è già stato (alle {fatto:%H:%M}): non lo rifaccio.",
                  file=sys.stderr)
            return 0
    elif scelta in GIRI:
        giro = scelta
        # le chiusure partono alle 18:45 e di nuovo alle 19:30: il secondo giro serve solo se il primo non ha trovato
        # gli articoli di chiusura (allora Mercati non ha ancora l'etichetta della chiusura con l'ora di oggi)
        if giro == "chiusure" and chiusure_fatte(now):
            print("Le chiusure di oggi ci sono già: non le rifaccio.", file=sys.stderr)
            return 0
        voluta = os.environ.get("VARIANTE", "").strip()
        if giro == "notizie":
            variante = voluta if voluta in GIRI["notizie"]["ore"].values() else ("7:18" if now.hour < 11 else "13:18")
        elif giro == "agenda":
            variante = "12:10" if now.hour < 14 else "15:40"
        else:
            variante = next(iter(GIRI[giro]["ore"].values()), "")
    else:
        print(f"Giro sconosciuto: «{scelta}»", file=sys.stderr)
        return 1
    g = GIRI[giro]
    print(f"giro={giro}\nvariante={variante}\nmodello={g['modello']}\nturni={g['turni']}")
    return 0


# ---------- live ----------

def foto_recenti(giorni=10):
    """{voce di Wikipedia: [(data, id della storia)]} delle foto usate negli ultimi giorni (site/img/foto-storico.json)."""
    try:
        st = json.load(open(os.path.join(SITE, "img", "foto-storico.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    limite = (now_rome().date() - timedelta(days=giorni)).isoformat()
    out = {}
    for v in st.values():
        if isinstance(v, dict) and v.get("t") and v.get("d", "") >= limite:
            for i in v.get("ids") or []:
                out.setdefault(v["t"].strip().lower(), []).append((v["d"], i))
    return out


def cmd_foto():
    """Le voci di Wikipedia già usate per le foto negli ultimi 10 giorni: da non richiedere."""
    rec = foto_recenti()
    if not rec:
        print("Nessuna foto usata negli ultimi giorni.")
        return 0
    print("Voci già usate per le foto negli ultimi 10 giorni (non richiederle, scegline una diversa):")
    for t, usi in sorted(rec.items(), key=lambda x: -len(x[1])):
        print(f"  {t}: {len(usi)} volte, l'ultima il {max(u[0] for u in usi)}")
    return 0


def cmd_live():
    live = [(s.get("rank") if isinstance(s.get("rank"), int) else 99, sid, s) for sid, s in stories()
            if s.get("status") == "live"]
    live.sort(key=lambda x: (x[0], x[1]))
    for rank, sid, s in live:
        print(f"{rank:>2}  {sid}  {s.get('updated', '?')}  [{s.get('section', '?')}]  {s.get('title', '')}")
    archived = sum(1 for _sid, s in stories() if s.get("status") != "live")
    print(f"Storie live: {len(live)}. Archiviate nel database: {archived} (quelle di più di {ARCHIVE_DAYS} giorni "
          "le cancella la pubblicazione).")
    return 0


# ---------- controlla ----------

def check_time(value, where, problems):
    if value in (None, ""):
        return
    if parse_time(value) is None:
        problems.append(f"{where}: «{value}» non è un orario ISO 8601 con il fuso")


# le testate che non si nominano nel testo (stanno nel piè di pagina «Fonti»): queste più quelle tra le fonti della storia
TESTATE = ["ANSA", "Adnkronos", "AGI", "LaPresse", "Reuters", "Associated Press", "AP", "AFP", "France Presse", "Bloomberg",
           "Il Post", "Open", "Il Sole 24 Ore", "Sole 24 Ore", "Corriere della Sera", "Corriere", "Repubblica", "La Stampa",
           "Teleborsa", "Milano Finanza", "Domani", "Avvenire", "Il Fatto Quotidiano", "Euronews", "Al Jazeera", "Times of Israel",
           "Ynet", "Haaretz", "Arab News", "Kyiv Independent", "CNBC", "Axios", "CNN", "Cnn", "BBC", "Bbc", "Guardian", "Financial Times",
           "Wall Street Journal", "New York Times", "Washington Post", "Politico", "South China Morning Post", "Nikkei", "Japan Times",
           "Times of India", "CBS", "CBS News", "The Hill", "Sky News", "Independent", "franceinfo", "France 24", "20 Minutes",
           "Tagesschau", "Spiegel", "Der Spiegel", "Zeit", "Die Zeit", "RTVE", "El Mundo", "20minutos", "El País", "Le Monde",
           # le agenzie (anche quelle di Stato, che si attribuiscono ai media statali) e altre testate che tornano nelle fonti
           "Interfax", "Tass", "TASS", "Ria Novosti", "RIA Novosti", "Xinhua", "Irna", "IRNA", "Kcna", "KCNA", "Yonhap", "Kyodo", "Jiji",
           "EFE", "Europa Press", "Dpa", "DPA", "Anadolu", "Wafa", "WAFA", "Tasnim", "Fars", "Mehr", "Isna", "ISNA", "Ukrinform", "Unian",
           "UNIAN", "Il Messaggero", "Il Giornale", "Libero", "La Verità", "Il Foglio", "Il Manifesto", "Il Mattino", "Il Gazzettino",
           "Sky Tg24", "SkyTg24", "Tgcom24", "Rainews", "RaiNews", "Tg1", "La7", "Fanpage", "Le Figaro", "Libération", "Les Echos",
           "Mediapart", "Le Parisien", "BFMTV", "Frankfurter Allgemeine", "Süddeutsche Zeitung", "Handelsblatt", "Bild", "Die Welt",
           "El Confidencial", "La Vanguardia", "The Times", "Telegraph", "Daily Mail", "Economist", "Forbes", "Business Insider",
           "MarketWatch", "Fox News", "NBC", "NBC News", "ABC News", "MSNBC", "NPR", "Semafor", "The Information", "TechCrunch",
           "The Verge", "ITV", "ITV News", "LBC", "ZDF", "ZDFheute", "taz", "t-online", "elDiario.es", "Infobae", "Kommersant", "Izvestia", "Vedomosti", "Meduza", "Novaya Gazeta", "Al Arabiya", "Asharq Al-Awsat", "Hurriyet",
           "Daily Sabah", "Hindustan Times", "Straits Times", "Global Times", "Caixin", "Yomiuri", "Asahi", "Maariv", "Jerusalem Post"]
# nomi di testata che sono anche parole italiane: si cercano solo con la maiuscola
PAROLE_COMUNI = {"Libero", "Domani", "Open", "Fars", "Mehr"}
# «secondo Reuters», «riferisce l'Ansa», «scrive il Post», «citando la Cnn», «per Times of Israel», «(Reuters)», «stime raccolte
# da Bloomberg», «immagini diffuse da Al Jazeera». Chi parla a un giornale («ha detto alla Bbc», «sentito dal Corriere») no
VERBI_FONTE = (r"(?:secondo|riferisce|riferiscono|riferito|riporta|riportano|riportato|riportata|scrive|scrivono|scritto|"
               r"citando|cita|citato|citata|citati|citate|rilanciat[aoie]|ripres[aoie]|riprende|rivela|rivelat[aoie]|annuncia|"
               r"raccolt[aoie]|raccoglie|elaborat[aoie]|calcolat[aoie]|compilat[aoie]|ottenut[aoie]|visionat[aoie]|consultat[aoie]|"
               r"anticipat[aoie]|anticipa|pubblicat[aoie]|diffus[aoie]|trasmess[aoie]|sostiene|sostengono|spiega|spiegano|aggiunge|"
               r"aggiungono|afferma|affermano|nota|osserva|segnala|segnalano|segnalat[aoie]|racconta|raccontano|"
               r"per|fonte|fonti|stando a|come (?:scrive|riporta|riferisce))")
# «secondo i dati di Teleborsa», «secondo la ricostruzione di Open»
DATI_FONTE = (r"(?:(?:i|gli|le|la|il|un|una)\s+(?:dati|numeri|calcoli|conti|conteggi|conteggio|elaborazioni|rilevazioni|stime|stima|ricostruzione|ricostruzioni)\s+"
              r"(?:di\s+|del\s+|dell'|dell’|della\s+(?!repubblica)))?")
# «dall'agenzia russa Interfax», «il quotidiano israeliano Maariv»: il tipo di testata e i suoi aggettivi tra l'articolo e il
# nome. Fuori le agenzie di rating e spaziali e le istituzioni («agenzia delle Entrate»): sono fonti primarie
TIPO_TESTATA = (r"(?:agenzia|agenzie|quotidiano|quotidiani|giornale|giornali|emittente|emittenti|tv|televisione|rete|sito|radio|"
                r"settimanale|testata|testate|canale|network)")
AGGETTIVO = (r"(?:\s+(?:di\s+stampa|di\s+[Ss]tato|(?!(?:di|del|della|delle|dei|degli|dello|dell|per|con|che|e|ed|o|a|al|alla|in|nel|"
             r"nella|su|sul|sulla|da|dal|dalla|tra|fra|il|la|lo|le|gli|i|un|una|uno|rating|spaziale|spaziali)\b)[a-zà-ù]+)){0,3}")
ARTICOLO_FONTE = r"(?:da\s+|dal\s+|dalla\s+|dall'|dall’)?(?:l'|l’|il\s+|la\s+|lo\s+|i\s+|le\s+|gli\s+|the\s+)?"
# per una testata che non è nella lista serve un tipo che non lascia dubbi: «agenzia» da sola è anche Frontex o l'agenzia Onu
# per i rifugiati, «canale» è anche il canale Telegram di un ministero
TIPO_SICURO = (r"(?:agenzia\s+di\s+stampa|agenzie\s+di\s+stampa|quotidiano|quotidiani|giornale|giornali|emittente|emittenti|tv|"
               r"televisione|rete|sito|radio|settimanale|testata|testate)")


def testate_nel_testo(testo, nomi):
    """I nomi di testata usati come attribuzione nel testo («secondo Reuters», «riferisce l'Ansa», «(Reuters)», «citato
    dall'agenzia russa Interfax»), anche di testate che non sono nella lista quando il testo dice che sono un giornale o un'agenzia."""
    trovate = []
    # chi parla a un giornale («in un'intervista alla Cnn», «ha detto all'Ansa», «sentito dal Corriere») fa una dichiarazione:
    # non è una fonte
    testo = re.sub(r"\b(?:intervist\w*|ha detto|ha dichiarato|ha spiegato|ha raccontato|ha confermato|sentit[aoie]|interpellat[aoie]|contattat[aoie])"
                   r"\s+(?:concessa\s+)?(?:a|al|alla|allo|all'|all’|da|dal|dalla|dall'|dall’)\s*", "", testo, flags=re.I)
    # le parole prima del nome senza badare alle maiuscole («Secondo Open» a inizio frase), i nomi corti o comuni solo com'è scritto
    prima = r"(?i:\b" + VERBI_FONTE + r"\s+" + DATI_FONTE + ARTICOLO_FONTE + r"(?:" + TIPO_TESTATA + AGGETTIVO + r"\s+)?)"
    for n in sorted({x for x in nomi if x and len(x) >= 2}, key=len, reverse=True):
        nome = r"(?i:" + re.escape(n) + ")" if len(n) > 3 and n not in PAROLE_COMUNI else re.escape(n)
        rx = re.compile(r"(?:" + prima + nome + r"\b|\(" + nome + r"\)|\b(?i:dall'|dall’|dalla\s+|dal\s+)" + nome + r"\b)")
        if rx.search(testo):
            trovate.append(n)
    # una testata che non è nella lista: il testo dice che è un giornale o un'agenzia, e dopo c'è un nome con la maiuscola
    if not trovate:
        # le parole prima del nome senza badare alle maiuscole («Secondo» a inizio frase), il nome con la maiuscola
        rx = re.compile(r"(?i:\b" + VERBI_FONTE + r"\s+" + ARTICOLO_FONTE + TIPO_SICURO + r")" + AGGETTIVO + r"\s+([A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,3})")
        trovate += [m.group(1) for m in rx.finditer(testo)]
    return trovate


# le formule da assistente e da articolo fatto in serie (redazione/stile.md, LINGUA): si cercano fuori dalle citazioni «»
FRASI_FATTE = [
    (r"\bnon solo\b[^.!?;«»]{0,160}?\bma anche\b", "«non solo… ma anche»"),
    (r"\bnon (?:è|era|sarà|si tratta|si trattava) (?:solo|soltanto|semplicemente)\b", "«non è solo…»"),
    (r"\bin un contesto di\b", "«in un contesto di»"), (r"\bsi inserisc(?:e|ono) in\b", "«si inserisce in»"),
    (r"\bsegna(?:no)? una svolta\b", "«segna una svolta»"), (r"\ba testimonianza di\b", "«a testimonianza di»"),
    (r"\bsullo sfondo di\b", "«sullo sfondo di»"), (r"\bin un momento in cui\b", "«in un momento in cui»"),
    (r"\bè importante notare\b", "«è importante notare»"), (r"\bva sottolineat[oa]\b", "«va sottolineato»"),
    (r"\bresta da vedere\b", "«resta da vedere»"), (r"\bun mix di\b", "«un mix di»"), (r"\ba 360 gradi\b", "«a 360 gradi»"),
    (r"\buna mossa che\b", "«una mossa che»"), (r"\bgetta(?:no)? un['’]ombra\b", "«getta un'ombra»"),
    (r"\bla posta in gioco\b", "«la posta in gioco»"), (r"\bnon è un caso\b", "«non è un caso»"),
    (r"\buna cosa è certa\b", "«una cosa è certa»"), (r"\bma c['’]è di più\b", "«ma c'è di più»"),
    (r"\bin definitiva\b", "«in definitiva»"), (r"(?:^|[.!?]\s+)in conclusione\b", "«in conclusione»"),
    (r"\bcrucial[ei]\b", "«cruciale»"), (r"\bil vero (?:nodo|tema|punto|problema|banco di prova)\b", None),
]


def frasi_fatte(testo):
    """Le frasi fatte di FRASI_FATTE nel testo, una volta ciascuna; le citazioni «» restano come le hanno dette"""
    testo = re.sub(r"«[^»]*»", " ", str(testo or ""))
    out = []
    for rx, nome in FRASI_FATTE:
        m = re.search(rx, testo, re.I)
        if m:
            out.append(nome or "«" + " ".join(m.group(0).lower().split()) + "»")
    return out


# dal 22 dicembre: titoli che Google non taglia e pareri che non seguono uno schema. Vale per le storie nate da qui in poi
REGOLE_NUOVE_DAL = datetime(2026, 12, 22, 11, 0, tzinfo=ROME)
TITOLO_CORTO = 65
# poche storie e forti: le altre notizie sono brevi (QUANDO UNA NOTIZIA È UNA STORIA, SEZIONI E CRONACA e CONSUMO nel testo delle notizie)
LIVE_MINIME = 8
NUOVE_AL_MASSIMO = {"7:18": 5, "13:18": 2}
FORMULE_PARERE = [
    (r"\bcon certezza\b", "«con certezza»"), (r"\bda guardare\b", "«da guardare»"), (r"\bv(?:a|anno) guardat[oaie]\b", "«vanno guardati»"),
    (r"(?:^|[.!?]\s+)resta(?:no)? apert[oaie]\b", "«restano aperti»"),
]


def formule_parere(testo):
    """le formule con cui i pareri si assomigliavano tutti (redazione/stile.md, IL PARERE)"""
    return [nome for rx, nome in FORMULE_PARERE if re.search(rx, str(testo or ""), re.I)]


def titolo_gia_usato(sid, titolo, altri):
    """L'id di un'altra storia con lo stesso titolo (altri: {id: titolo}), o None. Due titoli uguali confondono chi legge
    l'archivio e Google, che mostra due risultati identici"""
    norma = lambda x: " ".join(str(x or "").casefold().split()).rstrip(".")
    t = norma(titolo)
    return next((i for i, x in altri.items() if i != sid and t and norma(x) == t), None)


# parole che in italiano si ripetono apposta, e nomi doppi
RIPETUTE_BUONE = {"via", "piano", "pian", "passo", "quasi", "così", "boutros", "sirhan", "duran", "bora", "gallo"}


def parole_ripetute(testo):
    """le parole scritte due volte di fila («Trump Trump»), una volta ciascuna"""
    return list(dict.fromkeys(m.group(0) for m in re.finditer(r"\b([A-Za-zÀ-ÿ']{2,})\s+\1\b", str(testo or ""), re.I) if m.group(1).lower() not in RIPETUTE_BUONE))


def grafie_sbagliate(testo):
    return [f"«{a}» si scrive «{b}»" for a, b in GRAFIE.items() if re.search(rf"\b{a}\b", str(testo or ""))]


NOME = r"((?:[A-ZÀ-ÝŠČŽĆ][\w'’-]+)(?:\s+(?:de|di|del|della|van|von|der|al|el|bin|ben|la|le|da|dos|du))?(?:\s+[A-ZÀ-ÝŠČŽĆ][\w'’-]+){1,2})"
CARICA = re.compile(r"\b(primo ministro|prima ministra|premier|presidente|cancelliere|governator[ei]|governatrice|sindac[oa]|segretari[oa] (?:di Stato|al Tesoro|alla Difesa|generale)|"
                    r"ministr[oa] (?:della |dell'|degli |dei |del |delle |di )[A-ZÀ-Ý]?[a-zà-ÿ]+|portavoce del Cremlino|re|procuratore capo)"
                    r"((?:\s(?!dell)[a-zà-ÿ]{5,})?(?:\s(?:della regione di|del|della|dell'|di|degli)\s?[A-ZÀ-Ý][\w'’-]+|\sdella regione)?),?\s+" + NOME)


def cariche(testi):
    """chi ricopre ogni carica secondo le storie: {carica: {nome: [giorno, id]}}. Due nomi per la stessa carica possono essere
    un cambio vero o un nome scritto a memoria. testi: {id: (giorno, testo)}"""
    out = {}
    for sid, (giorno, testo) in sorted(testi.items(), key=lambda kv: kv[1][0]):
        for m in CARICA.finditer(str(testo or "")):
            dove = " ".join(m.group(2).replace(" regionale", "").replace(" della regione di ", " di ").split())
            dove = [dove] if re.search(r" [A-ZÀ-Ý]|(?:ese|ano|ana|eno|ino|ina|ico|ica|ita|olo|ense|asco|sco|sca|tico|tica)$", " " + dove) else []
            if not dove and re.match(r"governat|sindac", m.group(1)):  # «A Zaporizhzhia [...] il governatore della regione, X»
                prima = testo[testo.rfind("\n", 0, m.start()) + 1:m.start()]
                dove = list(dict.fromkeys("di " + x for x in re.findall(r"\b[Aa]d? ([A-ZÀ-Ý][\w'’-]{4,})", prima)))[-1:]
            for luogo in dove:  # senza il paese o il luogo non si sa di quale carica si parla
                out.setdefault(m.group(1).replace("premier", "primo ministro") + " " + luogo, {})[m.group(3)] = [giorno, sid]
    return out


def cmd_cariche(giorni=30):
    """le cariche con più di un nome nelle storie pubblicate negli ultimi giorni, dalle pagine del sito"""
    dal = (now_rome() - timedelta(days=giorni)).date().isoformat()
    testi = {}
    for f in sorted(os.listdir(os.path.join(SITE, "s"))):
        if f.endswith(".html") and f[:10] >= dal:
            m = re.search(r'<div class="s-testo">(.*?)</div>', open(os.path.join(SITE, "s", f), encoding="utf-8").read(), re.S)
            testi[f[:-5]] = (f[:10], html.unescape(re.sub(r"<[^>]+>", "", m.group(1).replace("</p>", "\n"))) if m else "")
    n = 0
    for carica, nomi in sorted(cariche(testi).items()):
        if len({x.split()[-1] for x in nomi}) > 1:
            n += 1
            print(f"{carica}: " + "; ".join(f"{nome} (fino al {g[8:]}/{g[5:7]}, {sid})" for nome, (g, sid) in sorted(nomi.items(), key=lambda kv: kv[1][0])))
    print(f"{len(testi)} storie lette, {n} cariche con più di un nome: controlla nelle fonti quale è giusto, o se la persona è cambiata")


def cmd_controlla(db=DB, quiet=False):
    problems = []
    today = now_rome().date().isoformat()
    live = []
    # i titoli già usati: le storie del database e quelle dell'archivio del sito
    titoli_altri = {x.get("id"): x.get("t") for x in (load(os.path.join(SITE, "data", "archivio.json"), {}) or {}).get("storie") or [] if isinstance(x, dict)}
    titoli_altri.update({sid: s.get("title") for sid, s in stories(db)})
    for sid, s in stories(db):
        where = f"stories/{sid}"
        if s.get("status") not in ("live", "archived"):
            problems.append(f"{where}: status «{s.get('status')}» (va «live» o «archived»)")
        for k in ("firstSeen", "updated"):
            check_time(s.get(k), f"{where}.{k}", problems)
        if s.get("status") != "live":
            continue
        live.append((sid, s))
        if not isinstance(s.get("rank"), int) or isinstance(s.get("rank"), bool):
            problems.append(f"{where}: rank «{s.get('rank')}» non è un numero intero")
        title = s.get("title") or ""
        if not title:
            problems.append(f"{where}: titolo vuoto")
        nata = parse_time(s.get("firstSeen"))
        nuova = bool(nata and nata >= REGOLE_NUOVE_DAL)
        massimo = TITOLO_CORTO if nuova else 80
        if len(title) > massimo:
            problems.append(f"{where}: titolo di {len(title)} caratteri (al massimo {massimo})")
        if nuova and formule_parere(s.get("view")):
            problems.append(f"{where}.view: {', '.join(formule_parere(s.get('view')))}: il parere non segue uno schema (IL PARERE in STILE DI GERICO)")
        if ";" in title:
            problems.append(f"{where}: titolo con il punto e virgola")
        giorno = re.search(r"\b(oggi|ieri|domani|stamattina|stasera|stanotte)\b", title, re.I)
        if giorno:
            problems.append(f"{where}: «{giorno.group(1).lower()}» nel titolo: la pagina si legge anche fra mesi, scrivi il giorno («il 22 dicembre») o toglilo")
        for k in ("title", "summary", "article", "view"):
            for r in parole_ripetute(s.get(k)):
                problems.append(f"{where}.{k}: parola ripetuta «{r}»")
            for g in grafie_sbagliate(s.get(k)):
                problems.append(f"{where}.{k}: {g} (NOMI E GRAFIE in STILE DI GERICO)")
        if len(s.get("summary") or "") > 300:
            problems.append(f"{where}: sintesi oltre 300 caratteri")
        # formato del 9 novembre: ogni storia è un articolo di GERICO scritto su tutte le fonti
        article = s.get("article") or ""
        if str(s.get("updated") or "")[:10] == today and not article.strip():
            problems.append(f"{where}: aggiornata oggi ma senza article, l'articolo di GERICO")
        if re.search(r"(testate|fonti|giornali)[^.]{0,40}\bconcord", article, re.I):
            problems.append(f"{where}: l'articolo parla di cosa concordano le testate (le testate sono le fonti, non l'argomento)")
        if not article.strip():
            problems.append(f"{where}: storia live senza article (ogni storia live è un articolo)")
        for k in ("title", "summary", "article", "view"):
            if re.search("[—–]", str(s.get(k) or "")):
                problems.append(f"{where}.{k}: c'è una lineetta («—» o «–»): virgola, punto, due punti o parentesi")
        # le testate non si nominano nel testo: stanno nel piè di pagina «Fonti» (redazione/stile.md)
        nomi = TESTATE + [str(x.get("name") or "").strip() for x in s.get("sources") or [] if isinstance(x, dict)]
        for k in ("title", "summary", "article", "view"):
            tt = testate_nel_testo(str(s.get(k) or ""), nomi)
            if tt:
                problems.append(f"{where}.{k}: nomina come fonte {', '.join(tt)} (le testate stanno solo nel piè di pagina: "
                                "attribuisci alla fonte primaria, vedi STILE DI GERICO)")
        for k in ("title", "summary", "article", "view"):
            ff = frasi_fatte(s.get(k))
            if ff:
                problems.append(f"{where}.{k}: frase fatta {', '.join(ff)}: scrivi il fatto direttamente (LINGUA in STILE DI GERICO)")
        doppio = titolo_gia_usato(sid, title, titoli_altri)
        if doppio:
            problems.append(f"{where}: lo stesso titolo di {doppio}: aggiungi quello che è cambiato (due storie non hanno mai lo stesso titolo)")
        # le formule da schema che si notano subito (redazione/stile.md, LINGUA)
        formule = re.findall(r"(?:^|\n\n|\. )(Conta perch[eé]|[ÈE] importante perch[eé]|La notizia è rilevante perch[eé]|Questo significa che)", str(s.get("article") or ""))
        if formule:
            problems.append(f"{where}.article: comincia una frase con «{formule[0]}»: la portata si dice con i fatti, senza annunciarla (STILE DI GERICO)")
        # gli sviluppi di un giorno nuovo sono storie nuove con prev (SVILUPPI DI UN GIORNO NUOVO)
        fs, up = parse_time(s.get("firstSeen")), parse_time(s.get("updated"))
        h0 = (s.get("history") or [{}])[0] if isinstance((s.get("history") or [{}])[0], dict) else {}
        h0t = parse_time(h0.get("at"))
        if fs and up and h0t and fs.astimezone(ROME).date().isoformat() < today == up.astimezone(ROME).date().isoformat() \
                and h0t.astimezone(ROME).date().isoformat() == today and not str(h0.get("text") or "").startswith("Correzione"):
            problems.append(f"{where}: nata il {fs.astimezone(ROME):%d/%m} e riscritta oggi con una novità: lo sviluppo di oggi "
                            "è una storia nuova con prev, e questa va archiviata (SVILUPPI DI UN GIORNO NUOVO)")
        if s.get("prev") is not None and not (isinstance(s.get("prev"), str) and (os.path.exists(os.path.join(db, "stories", s["prev"] + ".json"))
                                                                              or os.path.exists(os.path.join(SITE, "s", s["prev"] + ".html")))):
            problems.append(f"{where}: prev «{s.get('prev')}» non è l'id di una storia che esiste")
        # la foto di una storia nata oggi non ripete una voce usata da un'altra storia nei giorni scorsi
        ph = s.get("photo") if isinstance(s.get("photo"), dict) else {}
        fs_ = parse_time(s.get("firstSeen"))
        if ph.get("title") and fs_ and fs_.astimezone(ROME).date().isoformat() == today:
            altri = [u for u in foto_recenti(7).get(str(ph["title"]).strip().lower(), []) if u[1] != sid]
            if altri:
                problems.append(f"{where}: la foto «{ph['title']}» è già uscita {len(altri)} volte negli ultimi 7 giorni: scegli la cosa "
                                "precisa di questa notizia (vedi `python3 scripts/redazione.py foto`), o togli photo e resta la mappa")
        for tag in s.get("tags") or []:
            if nuova and tag in TEMI_UGUALI:
                problems.append(f"{where}: il tema «{tag}» si chiama «{TEMI_UGUALI[tag]}» (tags)")
        if not isinstance(s.get("themes"), list):
            problems.append(f"{where}: manca themes (gli id dei temi caldi, anche [])")
        # i paesi e il luogo della mappa sopra l'articolo
        if not isinstance(s.get("places"), list):
            problems.append(f"{where}: manca places (le sigle ISO dei paesi della notizia, per la mappa)")
        else:
            cattive = [c for c in s["places"] if not (isinstance(c, str) and (c == "EU" or c in PAESI))]
            if cattive:
                problems.append(f"{where}: places con sigle che non sono paesi: {cattive} (due lettere ISO, es. \"UA\", o \"EU\")")
        city = s.get("city")
        if city is not None and not (isinstance(city, dict) and city.get("name") and isinstance(city.get("lat"), (int, float))
                                     and isinstance(city.get("lon"), (int, float)) and -90 <= city["lat"] <= 90 and -180 <= city["lon"] <= 180):
            problems.append(f"{where}: city deve essere {{name, lat, lon}} con le coordinate in numeri")
        if s.get("section") not in SECTIONS:
            problems.append(f"{where}: section «{s.get('section')}» non valida")
        names = []
        for src in s.get("sources") or []:
            name, url = (src.get("name") or "").strip(), src.get("url") or ""
            if name.lower() in names:
                problems.append(f"{where}: due voci per la stessa testata «{name}»")
            names.append(name.lower())
            if not re.match(r"^https?://", url) or front_page(url):
                problems.append(f"{where}: la fonte «{name}» non ha l'indirizzo di un articolo ({url or 'vuoto'})")
        # due o tre fonti bastano; con una sola la notizia resta una breve
        if nuova and len(set(names)) < 2:
            problems.append(f"{where}: {len(set(names))} fonti indipendenti (ne servono 2): cercane un'altra, o la notizia diventa una breve")
        hist = s.get("history") or []
        if len(hist) > 10:
            problems.append(f"{where}: history ha {len(hist)} voci (al massimo 10)")
        for i, h in enumerate(hist):
            check_time(h.get("at"), f"{where}.history[{i}].at", problems)
    # le storie dei paesi (scope "paese", giro dei paesi) hanno i loro rank, a blocchi per paese, e non contano nei
    # numeri della redazione principale
    principali = [(sid, s) for sid, s in live if s.get("scope") != "paese"]
    ranks = sorted(s.get("rank") for _sid, s in principali if isinstance(s.get("rank"), int))
    if ranks and ranks != list(range(1, len(ranks) + 1)):
        problems.append(f"rank delle storie live non vanno da 1 a {len(ranks)}: {ranks}")
    if len(principali) < LIVE_MINIME:
        problems.append(f"storie live: {len(principali)} (ne servono almeno {LIVE_MINIME})")
    per_paese = {}
    for sid, s in live:
        if s.get("scope") != "paese":
            continue
        where, c, r = f"stories/{sid}", s.get("country"), s.get("rank")
        if c not in BLOCCHI:
            problems.append(f"{where}: storia dei paesi con country «{c}» (US, GB, FR, DE o ES)")
            continue
        per_paese[c] = per_paese.get(c, 0) + 1
        if isinstance(r, int) and not BLOCCHI[c] < r < BLOCCHI[c] + 100:
            problems.append(f"{where}: rank {r} fuori dal blocco di {c} ({BLOCCHI[c] + 1}-{BLOCCHI[c] + 99})")
        if (s.get("places") or [None])[0] != c:
            problems.append(f"{where}: places deve cominciare con «{c}»")
        if s.get("section") != "mondo":
            problems.append(f"{where}: le storie dei paesi hanno section «mondo»")
    for c, n in per_paese.items():
        if n > 4:
            problems.append(f"{c}: {n} storie live dei paesi (al massimo 4)")
    # ogni storia nata oggi ha la sua immagine: il numero (figure) o la foto di un luogo (photo)
    if os.environ.get("GIRO") in ("notizie", "paesi"):
        oggi_ = now_rome().date()
        for sid, s in live:
            fs = parse_time(s.get("firstSeen"))
            if fs and fs.astimezone(ROME).date() == oggi_ and not isinstance(s.get("photo"), dict) and not isinstance(s.get("figure"), dict):
                if (s.get("scope") == "paese") == (os.environ.get("GIRO") == "paesi"):
                    problems.append(f"stories/{sid}: storia nuova senza immagine (photo con un luogo, oppure figure con il numero)")
    # poche storie nuove per giro. A metà giornata si contano solo quelle del giro: le storie del mattino sono già sul sito
    variante = os.environ.get("VARIANTE")
    if os.environ.get("GIRO") == "notizie" and variante in NUOVE_AL_MASSIMO:
        dalle = now_rome().replace(hour=12 if variante == "13:18" else 0, minute=0, second=0, microsecond=0)
        del_giro = sum(1 for _sid, s in principali if (parse_time(s.get("firstSeen")) or datetime(2000, 1, 1, tzinfo=timezone.utc)) >= dalle)
        if del_giro > NUOVE_AL_MASSIMO[variante]:
            problems.append(f"{del_giro} storie nuove in questo giro (al massimo {NUOVE_AL_MASSIMO[variante]}, vedi CONSUMO): se non è un giorno eccezionale, le meno importanti diventano brevi")
    # dopo il giro delle 7:18 ogni sezione ha le sue notizie del giorno (SEZIONI E CRONACA nel testo delle notizie)
    if os.environ.get("GIRO") == "notizie" and variante == "7:18":
        limite = now_rome() - timedelta(hours=24)
        conta = {}
        for _sid, s in principali:
            upd = parse_time(s.get("updated"))
            if upd and upd >= limite:
                conta[s.get("section")] = conta.get(s.get("section"), 0) + 1
        oggi = now_rome().date()
        nuove = sum(1 for _sid, s in principali if (parse_time(s.get("firstSeen")) or datetime(2000, 1, 1, tzinfo=timezone.utc)).astimezone(ROME).date() == oggi)
        if nuove < 3:
            problems.append(f"storie nuove di oggi: {nuove} (al giro delle 7:18 ne servono almeno 3, vedi CONSUMO)")
        for nome, sezioni in (("italia", ["italia"]), ("mondo", ["mondo"]), ("economia, mercati e tecnologia", ["economia", "mercati", "tecnologia"])):
            quante = sum(conta.get(k, 0) for k in sezioni)
            if quante < 2:
                problems.append(f"sezione {nome}: {quante} storie nuove o aggiornate nelle ultime 24 ore (ne servono 2, vedi SEZIONI E CRONACA)")
        for scheda in (("italia",), ("mondo",), ("economia", "mercati"), ("tecnologia",)):  # le schede del sito
            if not any(s.get("section") in scheda for _sid, s in principali):
                problems.append(f"sezione {' o '.join(scheda)}: nessuna storia live (l'ultima resta finché non ne arriva una nuova, vedi SEZIONI E CRONACA)")

    markets = load(os.path.join(db, "markets", "snapshot.json"))
    if markets is not None:
        keys = [c.get("key") for c in markets.get("classes") or []]
        if keys != CLASSES:
            problems.append(f"markets/snapshot: classi {keys} (servono {CLASSES}, in quest'ordine)")
        check_time(markets.get("asOf"), "markets/snapshot.asOf", problems)

    agenda = load(os.path.join(db, "agenda", "today.json"))
    if agenda is not None:
        for i, it in enumerate(agenda.get("items") or []):
            t = it.get("time") or ""
            if it.get("impact") == "alto" and not re.match(r"^\d{2}:\d{2}$", t):
                problems.append(f"agenda/today: «{it.get('event')}» è ad alto impatto e non ha l'orario HH:MM")
            elif t and not re.match(r"^\d{2}:\d{2}$", t):
                problems.append(f"agenda/today: orario «{t}» di «{it.get('event')}» non è HH:MM")
            for campo in ("expected", "previous", "actual"):
                v = str(it.get(campo) or "").strip()
                if v and not re.search(r"\d", v):
                    problems.append(f"agenda/today: {campo} «{v}» di «{it.get('event')}» non è un numero "
                                    "(solo il numero con la sua unità, oppure vuoto)")
            if len(str(it.get("event") or "")) > 65:
                problems.append(f"agenda/today: il nome «{str(it.get('event'))[:50]}…» è troppo lungo "
                                "(solo il nome del dato, senza commenti)")
        # gli eventi ad alto impatto del calendario di Forex Factory devono esserci (stessa valuta, orario entro 5 minuti)
        oggi_iso = now_rome().date().isoformat()
        cal = load(os.path.join(SITE, "data", "calendario.json"), {}) or {}
        if str(agenda.get("date") or "")[:10] == oggi_iso and isinstance(cal.get("items"), list):
            def minuti(t):
                m = re.match(r"^(\d{1,2}):(\d{2})$", str(t or ""))
                return int(m.group(1)) * 60 + int(m.group(2)) if m else None
            mie = [(str(it.get("currency") or "").upper(), minuti(it.get("time"))) for it in agenda.get("items") or []
                   if it.get("impact") == "alto"]
            for x in cal["items"]:
                if not isinstance(x, dict) or x.get("date") != oggi_iso or x.get("impact") != "alto":
                    continue
                m = minuti(x.get("time"))
                if m is not None and not any(c == x.get("currency") and mm is not None and abs(mm - m) <= 5 for c, mm in mie):
                    problems.append(f"agenda/today: manca «{x.get('title')}» ({x.get('currency')}, {x.get('time')}), "
                                    "ad alto impatto nel calendario di Forex Factory (site/data/calendario.json): "
                                    "aggiungilo, o segna impact \"alto\" se c'è già")
        check_time(agenda.get("asOf"), "agenda/today.asOf", problems)

    brevi = load(os.path.join(db, "brevi", "today.json"))
    if brevi is not None:
        items = brevi.get("items") or []
        if len(items) > 15:
            problems.append(f"brevi/today: {len(items)} brevi (al massimo 15)")
        story_urls = {src.get("url") for _sid, s in live for src in s.get("sources") or []}
        for b in items:
            url = b.get("url") or ""
            if not re.match(r"^https?://", url) or front_page(url):
                problems.append(f"brevi/today: «{b.get('title')}» non ha l'indirizzo di un articolo")
            elif url in story_urls:
                problems.append(f"brevi/today: «{b.get('title')}» ripete una fonte di una storia live")
            check_time(b.get("at"), f"brevi/today «{b.get('title')}».at", problems)

    riepilogo = load(os.path.join(db, "riepilogo", "today.json"))
    if riepilogo is not None:
        # la voce di Gemini legge in una volta sola solo i testi corti: oltre le 1700 lettere circa li spezza e cambia voce
        lettere = len((riepilogo.get("text") or "").strip())
        if riepilogo.get("date") == today and not 1300 <= lettere <= 1550:
            problems.append(f"riepilogo/today: {lettere} caratteri (servono 1300-1550, spazi compresi: oltre, la voce cambia a metà)")

    temi = (load(os.path.join(db, "meta", "temi.json"), {}) or {}).get("temi") or []
    if len(temi) != 3:
        problems.append(f"meta/temi: {len(temi)} temi (ne servono 3)")
    for t in temi:
        if not any(t.get("id") in (s.get("themes") or []) for _sid, s in live):
            problems.append(f"meta/temi: il tema «{t.get('label')}» non ha storie live")

    meta = load(os.path.join(db, "meta", "status.json"), {}) or {}
    check_time(meta.get("lastRun"), "meta/status.lastRun", problems)

    if not quiet:
        for p in problems:
            print("- " + p)
        print("Tutto a posto." if not problems else f"Da sistemare: {len(problems)}.")
    return problems


# ---------- pubblica ----------

def run(cmd, check=False):
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip()
    if check and p.returncode:
        raise RuntimeError(f"{' '.join(cmd)}: {out[-400:]}")
    return p.returncode == 0, out


def delete_old(db):
    """Cancella le storie archiviate da più di 7 giorni (prima lo faceva il giro delle notizie)."""
    limit = datetime.now(timezone.utc) - timedelta(days=ARCHIVE_DAYS)
    gone = []
    for sid, s in stories(db):
        upd = parse_time(s.get("updated"))
        if s.get("status") != "live" and upd and upd < limit:
            os.remove(os.path.join(db, "stories", sid + ".json"))
            gone.append(sid)
    return gone


def esito_line(giro, outputs, gone, warnings, meta):
    parts = []
    joined = "\n".join(outputs.values())
    m = re.search(r"Dump controllato: \d+ documenti, (\d+) correzioni", joined)
    if m:
        parts.append(f"check_dump.py: {m.group(1)} correzioni")
    m = re.search(r"brevi\.json: (\d+) brevi", joined)
    if m:
        parts.append(f"brevi.py: {m.group(1)} brevi copiate")
    m = re.search(r"riepilogo\.json: (\d+) parole", joined)
    if m:
        parts.append(f"riepilogo.py: riepilogo copiato ({m.group(1)} parole)")
    if "titoli.json: nessun" in joined:
        parts.append("titoli.py: nessun titolo nel database")
    else:
        m = re.search(r"titoli\.json: (\d+)", joined)
        if m:
            parts.append(f"titoli.py: {m.group(1)} titoli copiati")
    if gone:
        parts.append(f"cancellate {len(gone)} storie archiviate da più di {ARCHIVE_DAYS} giorni")
    if warnings:
        parts.append(f"controlla: {len(warnings)} cose da sistemare")
    if giro == "notizie" and (meta.get("quality") or {}).get("factsChecked") == 0:
        parts.append("controllo dei fatti non fatto")
    return f"Giro {giro} su GitHub; " + "; ".join(parts) + "."


def git_push():
    for i in range(4):
        ok, out = run(["git", "pull", "-q", "--rebase", "origin", "main"])
        if not ok:
            # le stesse righe cambiate da due parti (le pagine, rifatte anche da una versione nuova del sito): valgono quelle
            # di questo giro, le altre si rifanno alla pubblicazione dopo. Così l'edizione non si perde
            run(["git", "rebase", "--abort"])
            ok, out = run(["git", "pull", "-q", "--rebase", "-X", "theirs", "origin", "main"])
        if ok:
            ok, out = run(["git", "push", "-q", "origin", "HEAD:main"])
            if ok:
                return True, ""
        run(["git", "rebase", "--abort"])
        time.sleep((i + 1) * 15)
    return False, out


def github_output(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")


def cmd_pubblica(giro):
    # chi pubblica è GERICO, anche nei commit che il rebase rifà quando main è andato avanti durante il giro
    for k, v in (("GIT_AUTHOR_NAME", "GERICO"), ("GIT_AUTHOR_EMAIL", "gerico@users.noreply.github.com"),
                 ("GIT_COMMITTER_NAME", "GERICO"), ("GIT_COMMITTER_EMAIL", "gerico@users.noreply.github.com")):
        os.environ.setdefault(k, v)
    prova = giro == "prova"
    db, site = DB, SITE
    if prova:
        tmp = tempfile.mkdtemp(prefix="gerico-prova-")
        shutil.copytree(DB, os.path.join(tmp, "db"))
        shutil.copytree(SITE, os.path.join(tmp, "site"))
        db, site = os.path.join(tmp, "db"), os.path.join(tmp, "site")
    gone = delete_old(db)
    py = sys.executable
    steps = [("check_dump.py", [db]), ("foto.py", [db, site]), ("export.py", [db, f"{site}/data"]), ("brevi.py", [db, f"{site}/data"]),
             ("riepilogo.py", [db, f"{site}/data"]), ("titoli.py", [db, f"{site}/data"]), ("pensiero.py", [db, site]),
             ("share_pages.py", [site]), ("social.py", [site]), ("check_site.py", [site])]
    outputs, error = {}, None
    for name, args in steps:
        if not os.path.exists(os.path.join("scripts", name)):
            continue
        ok, out = run([py, os.path.join("scripts", name), *args])
        outputs[name] = out
        print(f"== {name}\n{out}")
        if not ok:
            tail = " | ".join(out.splitlines()[-3:])
            error = f"Passo {name} fallito: {tail}"
            break
    warnings = cmd_controlla(db, quiet=True)
    for w in warnings:
        print("controlla: " + w)

    status_path = os.path.join(db, "meta", "status.json")
    meta = load(status_path, {}) or {}
    at = now_rome().isoformat()
    if error:
        if not prova:
            run(["git", "checkout", "--", SITE])
            run(["git", "clean", "-fdq", SITE])
        meta["publishError"] = {"at": at, "message": error}
        print("ERRORE: " + error)
    else:
        meta["lastPublish"] = {"at": at, "esito": esito_line(giro, outputs, gone, warnings, meta)}
        meta.pop("publishError", None)
        print("Esito: " + meta["lastPublish"]["esito"])
    save(status_path, meta)
    if prova:
        shutil.rmtree(os.path.dirname(db), ignore_errors=True)
        return 1 if error else 0

    run(["git", "add", "-A", DB, SITE], check=True)
    ok, staged = run(["git", "diff", "--cached", "--name-only"])
    files = [f for f in staged.splitlines() if f]
    # le pagine rifatte senza novità cambiano solo l'ora nello stato: per quella non si pubblica il sito
    if not files or (giro == "pubblica" and not error and files == [status_path]):
        print("Niente di nuovo.")
        return 1 if error else 0
    t = now_rome()
    on_site = any(f.startswith(SITE + "/") for f in files)
    msg = ((f"Notizie dei paesi del {t.day} {MESI[t.month - 1]} alle {t:%H:%M}" if giro == "paesi"
            else f"Risultati dell'agenda del {t.day} {MESI[t.month - 1]} alle {t:%H:%M}" if giro == "agenda"
            else f"Pagine del {t.day} {MESI[t.month - 1]} alle {t:%H:%M}" if giro == "pubblica"
            else f"Edizione del {t.day} {MESI[t.month - 1]} alle {t:%H:%M}") if on_site
           else f"Database della redazione del {t.day}/{t.month} alle {t:%H:%M}")
    run(["git", "-c", "user.name=GERICO", "-c", "user.email=gerico@users.noreply.github.com",
         "commit", "-q", "-m", msg], check=True)
    pushed, out = git_push()
    if not pushed:
        print(f"::error::Push non riuscito dopo 4 tentativi: {out[-300:]}")
        return 1
    print(f"Pubblicato: {msg}")
    audio = any(f in (f"{SITE}/data/edition.json", f"{SITE}/data/riepilogo.json") for f in files)
    github_output(terminal="si" if audio else "no")
    return 1 if error else 0


# ---------- esito ----------

def cmd_esito(path):
    """La risposta finale di Claude Code, nel log e nel riepilogo del job su GitHub. Per il workflow scrive anche
    risposta=si (giro finito), interrotta (ha usato i suoi strumenti ma non ha finito: tempo, turni, limite
    dell'abbonamento; si pubblica quello che ha scritto) oppure no (non ha lavorato: accesso non riuscito, limite
    dell'abbonamento o errore prima di cominciare; non si pubblica niente)."""
    result, strumenti = None, 0
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("type") == "result":
                    result = obj
                elif obj.get("type") == "assistant":
                    content = (obj.get("message") or {}).get("content") or []
                    strumenti += sum(1 for c in content if isinstance(c, dict) and c.get("type") == "tool_use")
    except OSError:
        pass
    finito = bool(result) and not result.get("is_error") and result.get("subtype") == "success"
    risposta = "si" if finito else ("interrotta" if strumenti else "no")
    # gli strumenti che il workflow non permette (scritture fuori da redazione/db, comandi non in elenco)
    negati = []
    for d in (result or {}).get("permission_denials") or []:
        if not isinstance(d, dict):
            continue
        inp = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
        cosa = inp.get("file_path") or inp.get("command") or inp.get("url") or inp.get("pattern") or ""
        cosa = re.sub(r"\s+", " ", str(cosa)).strip()
        negati.append(f"{d.get('tool_name', '?')} {cosa[:140]}".strip())
    if not result:
        text = (f"Claude Code non ha dato una risposta finale (accesso non riuscito o giro interrotto). "
                f"Strumenti usati: {strumenti}.")
    else:
        mins = round((result.get("duration_ms") or 0) / 60000, 1)
        text = (f"{(result.get('result') or '').strip() or result.get('subtype')}\n\n"
                f"Turni: {result.get('num_turns')}, strumenti usati: {strumenti}, durata: {mins} minuti.")
    if negati:
        text += f"\n\nPermessi negati ({len(negati)}):\n" + "\n".join(f"- {n}" for n in negati[:20])
    print(text)
    print(f"Esito per il workflow: {risposta}")
    if negati:
        print(f"::warning::Claude Code si è visto negare {len(negati)} azioni: l'elenco è nel passo Giro.")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Risposta del giro\n\n" + text + "\n")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"risposta={risposta}\n")
    return 0 if finito else 1


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "giro":
        return cmd_giro()
    if cmd == "live":
        return cmd_live()
    if cmd == "foto":
        return cmd_foto()
    if cmd == "cariche":
        return cmd_cariche()
    if cmd == "controlla":
        return 1 if cmd_controlla() else 0
    if cmd == "pubblica" and len(argv) == 3:
        return cmd_pubblica(argv[2])
    if cmd == "esito" and len(argv) == 3:
        return cmd_esito(argv[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
