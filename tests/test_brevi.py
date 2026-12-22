"""Le brevi (scripts/brevi.py): quelle senza ora prendono il giorno dall'indirizzo dell'articolo.

Uso: python3 -m pytest -q tests/test_brevi.py -p no:cacheprovider"""
import json
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "scripts"))

import brevi  # noqa: E402


def test_il_giorno_dall_indirizzo():
    g = brevi.giorno_url
    assert g("https://www.ilpost.it/2026/12/22/campo-largo-accordo-programma/", "2026-12-22") == "2026-12-22"
    assert g("https://www.aljazeera.com/news/2026/12/21/poland-detains-four", "2026-12-22") == "2026-12-21"
    assert g("https://www.esempio.it/2026-12-20-titolo-lungo", "2026-12-22") == "2026-12-20"
    # una data vecchia, futura o che non esiste non dice quando è uscita la notizia
    for u in ("https://www.esempio.it/2024/05/01/dossier-lungo", "https://www.esempio.it/2026/12/30/evento-futuro", "https://www.esempio.it/2026/13/45/x-y-z",
              "https://www.esempio.it/articolo-senza-data"):
        assert g(u, "2026-12-22") == "", u


def test_le_brevi_senza_ora_stanno_dopo_quelle_del_loro_giorno(tmp_path):
    (tmp_path / "db" / "brevi").mkdir(parents=True)
    (tmp_path / "site").mkdir()
    voci = [("Uno", "https://a.it/2026/12/21/uno-due-tre", "2026-12-21T18:00:00+01:00"), ("Due", "https://a.it/2026/12/22/quattro-cinque-sei", ""),
            ("Tre", "https://a.it/2026/12/22/sette-otto-nove", "2026-12-22T06:00:00+01:00"), ("Quattro", "https://a.it/dieci-undici-dodici-99", "")]
    (tmp_path / "db" / "brevi" / "today.json").write_text(json.dumps({"date": "2026-12-22", "asOf": "2026-12-22T07:20:00+01:00",
        "items": [{"title": t, "url": u, "at": a, "section": "mondo", "source": "A"} for t, u, a in voci]}), encoding="utf-8")
    brevi.main(str(tmp_path / "db"), str(tmp_path / "site"))
    items = json.loads((tmp_path / "site" / "brevi.json").read_text(encoding="utf-8"))["items"]
    assert [x["title"] for x in items] == ["Tre", "Due", "Uno", "Quattro"]
    assert items[1]["giorno"] == "2026-12-22" and "giorno" not in items[0] and "giorno" not in items[3]
