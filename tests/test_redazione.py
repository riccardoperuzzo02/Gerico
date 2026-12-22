"""I controlli sulla scrittura di scripts/redazione.py (comando «controlla»): testate nominate, frasi fatte, titoli ripetuti.

Uso: python3 -m pytest -q tests/test_redazione.py -p no:cacheprovider"""
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "scripts"))

import redazione  # noqa: E402

T = redazione.TESTATE


def test_agenzia_descritta_prima_del_nome():
    assert redazione.testate_nel_testo("Lo ha detto Dmitrij Peskov, citato dall'agenzia russa Interfax.", T) == ["Interfax"]


def test_stime_raccolte_da_una_testata():
    assert redazione.testate_nel_testo("Secondo stime raccolte da Bloomberg, il calo sarà dell'1,2 per cento.", T) == ["Bloomberg"]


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
