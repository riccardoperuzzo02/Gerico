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
