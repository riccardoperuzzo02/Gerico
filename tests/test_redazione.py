"""I controlli sulla scrittura di scripts/redazione.py (comando «controlla»): testate nominate, frasi fatte, titoli ripetuti.

Uso: python3 -m pytest -q tests/test_redazione.py -p no:cacheprovider"""
import os
import subprocess
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "scripts"))

import redazione  # noqa: E402

T = redazione.TESTATE


def test_agenzia_descritta_prima_del_nome():
    assert redazione.testate_nel_testo("Lo ha detto Dmitrij Peskov, citato dall'agenzia russa Interfax.", T) == ["Interfax"]


def test_stime_raccolte_da_una_testata():
    assert redazione.testate_nel_testo("Secondo stime raccolte da Bloomberg, il calo sarà dell'1,2 per cento.", T) == ["Bloomberg"]


def test_dati_e_ricostruzioni_di_una_testata():
    for frase, nome in (("Alle 21:40, secondo i dati di Teleborsa, aveva superato l'11%.", "Teleborsa"), ("Secondo la ricostruzione di Open, un ufficiale sapeva.", "Open"),
                        ("Secondo le elaborazioni del Sole 24 Ore il conto è di 2 miliardi.", "Sole 24 Ore"), ("Secondo le stime della Cnn il Senato resta in bilico.", "Cnn")):
        assert nome in redazione.testate_nel_testo(frase, T), frase
    for frase in ("Secondo i dati della Repubblica Ceca gli arrivi calano.", "Secondo i dati di Eurostat i prezzi salgono.", "Secondo la classifica di Forbes era il decimo.", "Secondo i dati di domani si deciderà."):
        assert redazione.testate_nel_testo(frase, T) == [], frase


def test_testata_che_non_e_nella_lista():
    assert "Bernama" not in T and "Yediot Ahronot" not in T
    assert redazione.testate_nel_testo("Secondo l'agenzia di stampa Bernama i feriti sono dodici.", T) == ["Bernama"]
    assert redazione.testate_nel_testo("I feriti, secondo l'agenzia di stampa Bernama, sono dodici.", T) == ["Bernama"]
    assert redazione.testate_nel_testo("L'ha scritto il quotidiano israeliano Yediot Ahronot, citando fonti militari.", T) == ["Yediot Ahronot"]


def test_quello_che_resta_lecito():
    # chi parla a un giornale fa una dichiarazione, le agenzie di rating e le istituzioni sono fonti primarie
    for frase in ("Lo ha detto in un'intervista alla Bbc.", "Lo ha detto al «New York Times».",
                  "Secondo l'agenzia di rating Moody's il debito è stabile.", "Secondo l'Agenzia internazionale dell'energia la domanda cresce.",
                  "Secondo l'agenzia spaziale europea il lancio è rinviato.", "Secondo i media statali iraniani l'attacco è fallito.",
                  "Secondo l'agenzia Frontex gli arrivi sono in calo.", "Gli arrivi, secondo l'agenzia Frontex, sono in calo.",
                  "I profughi, secondo l'agenzia Onu per i rifugiati, sono due milioni.", "Lo ha scritto il ministero sul canale Telegram ufficiale.",
                  "Gli attacchi, secondo il canale Telegram Rybar, sono 40."):
        assert redazione.testate_nel_testo(frase, T) == [], frase


def test_frasi_fatte():
    assert redazione.frasi_fatte("Il governo non solo ha alzato le tasse, ma anche tagliato i fondi.") == ["«non solo… ma anche»"]
    assert redazione.frasi_fatte("La decisione arriva in un contesto di forte tensione.") == ["«in un contesto di»"]
    assert redazione.frasi_fatte("Non è un caso che il voto sia stato rinviato.") == ["«non è un caso»"]
    assert redazione.frasi_fatte("È un passaggio cruciale per la coalizione.") == ["«cruciale»"]
    assert redazione.frasi_fatte("Il vero nodo è il bilancio.") == ["«il vero nodo»"]
    assert redazione.frasi_fatte("La crisi getta un’ombra sul vertice.") == ["«getta un'ombra»"]


def test_frasi_fatte_tra_le_virgolette_restano():
    # le citazioni dei protagonisti si riportano come sono state dette
    assert redazione.frasi_fatte("Il ministro ha detto: «È un momento cruciale, non solo per noi ma anche per l'Europa».") == []
    assert redazione.frasi_fatte("Il Senato ha approvato la legge con 102 voti a favore.") == []


def test_titolo_gia_usato():
    altri = {"2026-11-13-us-van-hollen-schumer": "Stati Uniti: Van Hollen sfida Schumer per la guida dei democratici al Senato"}
    assert redazione.titolo_gia_usato("2026-11-30-us-senato-van-hollen-schumer",
                                      "Stati Uniti: Van Hollen sfida Schumer per la guida dei democratici al Senato ", altri) == "2026-11-13-us-van-hollen-schumer"
    assert redazione.titolo_gia_usato("2026-11-13-us-van-hollen-schumer", altri["2026-11-13-us-van-hollen-schumer"], altri) is None
    assert redazione.titolo_gia_usato("x", "Un titolo diverso", altri) is None


def test_formule_del_parere():
    # al 22 dicembre 93 pareri su 115 cominciavano allo stesso modo e 112 finivano con cosa guardare
    f = redazione.formule_parere
    assert f("Si può dire con certezza che il voto c'è stato.")
    assert f("Con certezza si può dire che il ponte è chiuso.")
    assert f("Il ponte è chiuso.\n\nDa guardare: la risposta russa.")
    assert f("Nei prossimi giorni vanno guardati i sondaggi.")
    assert f("Restano aperti il bilancio e la dinamica.")
    assert not f("È il terzo attacco al ponte dal 2022, e dopo i primi due il traffico era ripreso in pochi mesi.")
    assert not f("Le banche restano aperte anche sabato.")


def _controlla(tmp_path, monkeypatch, nata, titolo, parere):
    import json
    db = tmp_path / "db"
    (db / "stories").mkdir(parents=True)
    (db / "stories" / "x.json").write_text(json.dumps({"status": "live", "rank": 1, "title": titolo, "summary": "Un sommario.", "article": "Un articolo.",
                                                       "view": parere, "firstSeen": nata, "updated": nata, "sources": []}), encoding="utf-8")
    return [p for p in redazione.cmd_controlla(str(db), quiet=True) if p.startswith("stories/x")]


def test_titoli_corti_e_pareri_liberi_solo_per_le_storie_nuove(tmp_path, monkeypatch):
    lungo = "Libano: arrestato l'ex capo dell'esercito nell'inchiesta sul porto di Beirut"  # 76
    parere = "Si può dire con certezza che c'è un arresto."
    nuove = _controlla(tmp_path / "a", monkeypatch, "2026-12-22T13:20:00+01:00", lungo, parere)
    assert any("al massimo 65" in p for p in nuove) and any(".view" in p for p in nuove)
    vecchie = _controlla(tmp_path / "b", monkeypatch, "2026-12-21T13:20:00+01:00", lungo, parere)
    assert not any("caratteri" in p or ".view" in p for p in vecchie)
    corto = _controlla(tmp_path / "c", monkeypatch, "2026-12-22T13:20:00+01:00", "Porto di Beirut, arrestato l'ex capo dell'esercito libanese",
                       "È il primo militare di quel grado a finire in carcere per l'esplosione del 2020.")
    assert not any("caratteri" in p or ".view" in p for p in corto)


def _edizione(tmp_path, monkeypatch, storie, variante="7:18"):
    """i problemi segnalati su un'edizione finta. storie: [(sezione, ore fa, campi in più)]"""
    import json
    from datetime import timedelta
    db = tmp_path / "db"
    (db / "stories").mkdir(parents=True)
    ora = redazione.now_rome().replace(hour=13 if variante == "13:18" else 8, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(redazione, "now_rome", lambda: ora)
    monkeypatch.setenv("GIRO", "notizie")
    monkeypatch.setenv("VARIANTE", variante)
    tre = [{"name": n, "kind": "stampa", "url": f"https://www.esempio.it/{n}/articolo-1.html"} for n in ("Uno", "Due", "Tre")]
    for i, (sez, ore, extra) in enumerate(storie):
        t = (ora - timedelta(hours=ore)).isoformat()
        (db / "stories" / f"s{i}.json").write_text(json.dumps({"status": "live", "rank": i + 1, "title": f"Titolo numero {i}", "summary": "Un sommario.", "article": "Un articolo.",
                                                               "view": "Un parere.", "section": sez, "themes": [], "places": ["IT"], "firstSeen": t, "updated": t,
                                                               "sources": tre, **extra}), encoding="utf-8")
    return redazione.cmd_controlla(str(db), quiet=True)


def test_poche_storie_al_giorno_bastano(tmp_path, monkeypatch):
    # cinque nuove al mattino, due del giro di ieri a metà giornata, due di ieri mattina ancora vive
    buona = [("italia", 0, {}), ("italia", 0, {}), ("mondo", 0, {}), ("mondo", 0, {}), ("economia", 0, {}), ("tecnologia", 19, {}), ("mondo", 19, {}), ("mercati", 25, {}), ("italia", 25, {})]
    p = _edizione(tmp_path / "a", monkeypatch, buona)
    assert not [x for x in p if "storie live:" in x or "storie nuove" in x or x.startswith("sezione")]


def test_troppe_storie_in_un_giro_si_segnalano(tmp_path, monkeypatch):
    p = _edizione(tmp_path / "a", monkeypatch, [("mondo", 0, {})] * 7 + [("italia", 20, {})] * 2)
    assert any("7 storie nuove in questo giro (al massimo 5" in x for x in p)
    # a metà giornata si contano solo quelle del giro, non quelle del mattino, che sono già sul sito
    p = _edizione(tmp_path / "b", monkeypatch, [("mondo", 5, {})] * 8 + [("italia", 0, {})] * 2, "13:18")
    assert not any("storie nuove in questo giro" in x for x in p)
    p = _edizione(tmp_path / "c", monkeypatch, [("mondo", 5, {})] * 8 + [("italia", 0, {})] * 3, "13:18")
    assert any("3 storie nuove in questo giro (al massimo 2" in x for x in p)


def test_poche_storie_o_una_sezione_vuota_si_segnalano(tmp_path, monkeypatch):
    p = _edizione(tmp_path / "a", monkeypatch, [("mondo", 0, {}), ("mondo", 0, {}), ("italia", 30, {})])
    assert any("storie live: 3" in x for x in p) and any("storie nuove di oggi: 2" in x for x in p)
    assert any(x.startswith("sezione italia: 0") for x in p)
    assert any(x.startswith("sezione economia, mercati e tecnologia: 0") for x in p)
    assert any("sezione tecnologia: nessuna storia live" in x for x in p) and any("sezione economia o mercati: nessuna storia live" in x for x in p)


def test_i_temi_hanno_un_nome_solo(tmp_path, monkeypatch):
    p = _edizione(tmp_path / "a", monkeypatch, [("mondo", 0, {"firstSeen": "2027-01-10T08:00:00+01:00", "tags": ["Italia", "Migranti"]})])
    assert any("«Migranti»" in x and "«Immigrazione»" in x for x in p)


def test_una_storia_nuova_ha_almeno_due_fonti(tmp_path, monkeypatch):
    # due o tre fonti bastano (deciso da Riccardo il 22 dicembre)
    def fonti(*tipi):
        return [{"name": f"Fonte {i}", "kind": k, "url": f"https://www.esempio.it/{i}/articolo-1.html"} for i, k in enumerate(tipi)]
    nuova, vecchia = "2027-01-10T08:00:00+01:00", "2026-12-20T08:00:00+01:00"
    casi = [("mondo", {"firstSeen": nuova, "sources": fonti("stampa", "agenzia")}, False),
            ("mondo", {"firstSeen": nuova, "sources": fonti("stampa")}, True),
            ("mondo", {"firstSeen": nuova, "sources": fonti("stampa", "istituzione")}, False),
            ("mondo", {"firstSeen": nuova, "scope": "paese", "country": "FR", "sources": fonti("stampa", "emittente")}, False),
            ("mondo", {"firstSeen": nuova, "scope": "paese", "country": "FR", "sources": fonti("stampa")}, True),
            ("mondo", {"firstSeen": vecchia, "sources": fonti("stampa")}, False)]
    p = _edizione(tmp_path / "a", monkeypatch, [(sez, 0, extra) for sez, extra, _x in casi])
    for i, (_sez, _extra, segnalata) in enumerate(casi):
        assert any(x.startswith(f"stories/s{i}: ") and "fonti indipendenti" in x for x in p) == segnalata, i


def test_parole_ripetute():
    f = redazione.parole_ripetute
    # il titolo «Stati Uniti: Trump Trump firma i fondi» è rimasto online nove giorni
    assert f("Stati Uniti: Trump Trump firma i fondi") == ["Trump Trump"]
    assert f("Il ministro ha detto che che il voto è rinviato.") == ["che che"]
    for frase in ("I prezzi salgono via via.", "Piano piano la folla è uscita.", "Boutros Boutros-Ghali guidava l'Onu.", "Ha risposto «no, no».",
                  "La legge passa. Passa anche l'emendamento."):
        assert f(frase) == [], frase


def test_grafie():
    f = redazione.grafie_sbagliate
    assert f("Tre droni su Kyiv, dice Zelenskyy.") == ["«Kyiv» si scrive «Kiev»", "«Zelenskyy» si scrive «Zelensky»"]
    assert f("Gli houthi hanno colpito una nave.") == ["«houthi» si scrive «Houthi»"]
    assert f("A Kiev Zelensky ha incontrato i ministri; gli Houthi non commentano.") == []


def test_titolo_senza_oggi_e_parole_ripetute_segnalate(tmp_path, monkeypatch):
    p = _edizione(tmp_path / "a", monkeypatch, [("italia", 0, {"title": "Manovra: la Camera vota la fiducia, voto finale oggi"}),
                                                ("mondo", 0, {"title": "Il Senato vota il bilancio", "article": "Il voto è stato è stato rinviato. Il il governo."}),
                                                ("mondo", 0, {"title": "Kiev: il voto è domenica", "article": "Oggi si vota."})])
    assert any(x.startswith("stories/s0") and "«oggi»" in x for x in p)
    assert any(x.startswith("stories/s1") and "Il il" in x for x in p)
    assert not any(x.startswith("stories/s2") and ("«oggi»" in x or "ripetut" in x) for x in p)


def test_due_nomi_per_la_stessa_carica():
    testi = {"2026-12-09-a": ("2026-12-09", "Secondo il governatore regionale di Zaporizhzhia, Mykhailo Semikin, sette persone sono ferite."),
             "2026-12-12-b": ("2026-12-12", "Il governatore di Zaporizhzhia Ivan Fedorov parla di 27 morti. Il premier britannico Andy Burnham è a Kiev."),
             "2026-12-13-d": ("2026-12-13", "Il voto è a Roma.\nA Zaporizhzhia due attacchi hanno colpito un autobus. Il governatore della regione, Oleh Rossi, conferma."),
             "2026-12-20-c": ("2026-12-20", "Il primo ministro britannico, Andy Burnham, ha risposto. Il sindaco di Kiev Vitali Klitschko conferma.")}
    c = redazione.cariche(testi)
    assert set(c["governatore di Zaporizhzhia"]) == {"Mykhailo Semikin", "Ivan Fedorov", "Oleh Rossi"}
    assert set(c["primo ministro britannico"]) == {"Andy Burnham"}
    assert set(c["sindaco di Kiev"]) == {"Vitali Klitschko"}


# ---------- la pubblicazione su main ----------
def _git(dove, *a):
    return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=dove, capture_output=True, text=True, check=True).stdout


def _due_copie(tmp_path, file):
    """un repository con un file, e due copie: quella del giro e quella di qualcun altro"""
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", "origine.git")
    copie = []
    for nome in ("giro", "altro"):
        _git(tmp_path, "clone", "-q", "origine.git", nome)
        copie.append(tmp_path / nome)
        if nome == "giro":
            for f, testo in file.items():
                (copie[0] / f).parent.mkdir(parents=True, exist_ok=True)
                (copie[0] / f).write_text(testo, encoding="utf-8")
            _git(copie[0], "checkout", "-q", "-B", "main")
            _git(copie[0], "add", "-A")
            _git(copie[0], "commit", "-q", "-m", "inizio")
            _git(copie[0], "push", "-q", "origin", "main")
    return copie


def test_un_giro_non_si_perde_se_intanto_qualcuno_ha_rifatto_le_stesse_pagine(tmp_path, monkeypatch):
    """una versione nuova dei file cambia una riga di tutte le pagine: il giro che pubblicava in quel momento non riusciva più
    a mettere le sue storie su main, e dopo quattro prove le perdeva"""
    giro, altro = _due_copie(tmp_path, {"site/s/a.html": "<p>storia</p><script src=x?v=1>\n"})
    (altro / "site/s/a.html").write_text("<p>storia</p><script src=x?v=2>\n", encoding="utf-8")
    (altro / "site/nuovo.css").write_text("a{}\n", encoding="utf-8")
    _git(altro, "add", "-A")
    _git(altro, "commit", "-q", "-m", "versione 2")
    _git(altro, "push", "-q", "origin", "HEAD:main")
    (giro / "site/s/a.html").write_text("<p>storia aggiornata</p><script src=x?v=1>\n", encoding="utf-8")
    _git(giro, "commit", "-q", "-am", "Edizione")
    monkeypatch.chdir(giro)
    monkeypatch.setattr(redazione.time, "sleep", lambda s: None)
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "GERICO")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "x@x")
    fatto, perche = redazione.git_push()
    assert fatto, perche
    _git(altro, "pull", "-q", "origin", "main")
    assert "storia aggiornata" in (altro / "site/s/a.html").read_text(encoding="utf-8")
    assert (altro / "site/nuovo.css").exists()  # e quello che ha fatto l'altro resta


def test_pubblica_senza_novita_non_fa_un_commit(tmp_path, monkeypatch):
    """dopo ogni traduzione si rifanno le pagine: se non cambia niente, non parte una pubblicazione del sito per la sola ora"""
    giro, _altro = _due_copie(tmp_path, {"redazione/db/meta/status.json": "{}\n", "site/index.html": "<p>ciao</p>\n"})
    monkeypatch.chdir(giro)
    prima = _git(giro, "rev-parse", "HEAD")
    assert redazione.cmd_pubblica("pubblica") == 0
    assert _git(giro, "rev-parse", "HEAD") == prima
    (giro / "site/index.html").write_text("<p>una pagina nuova</p>\n", encoding="utf-8")
    assert redazione.cmd_pubblica("pubblica") == 0
    assert "Pagine del" in _git(giro, "log", "-1", "--format=%s") and _git(giro, "status", "--short") == ""


def test_un_giro_in_coda_parte_dal_main_di_adesso():
    """il 29 dicembre un giro «pubblica» rimasto in coda è partito dai file di quando era stato avviato e ha rimesso in prima
    pagina l'edizione di prima: senza «ref: main» il checkout prende il commit dell'avvio, non quello del momento"""
    for nome in ("redazione", "dati-terminal"):
        with open(os.path.join(QUI, "..", ".github", "workflows", nome + ".yml"), encoding="utf-8") as f:
            testo = f.read()
        passo = testo.split("actions/checkout@", 1)[1].split("- name:", 1)[0].split("- uses:", 1)[0]
        assert "ref: main" in passo, nome
        # il commit di partenza per i motori di ricerca è quello scaricato davvero (nella copia corta l'altro non c'è)
        assert "github.sha" not in testo, nome
