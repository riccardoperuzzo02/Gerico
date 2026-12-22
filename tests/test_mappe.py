"""Le mappe delle storie (scripts/mappe.py): il ritaglio per le miniature.

Uso: python3 -m pytest -q tests/test_mappe.py -p no:cacheprovider"""
import os
import subprocess
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "scripts"))

import mappe  # noqa: E402


def test_la_miniatura_di_una_mappa_del_mondo_mostra_i_dintorni_del_luogo(tmp_path):
    # Israele, Stati Uniti e Iran: sulla mappa del mondo Israele è un puntino, e nella miniatura quadrata si vedeva l'Africa
    im = mappe.immagine({"id": "a", "places": ["IL", "US", "IR"]}, str(tmp_path), "img/storie")
    x, y, lato = im["mini"]
    assert 0 <= x <= mappe.W - lato and 0 <= y <= mappe.H - lato and lato < mappe.H / 2
    assert x < im["fx"] / 100 * mappe.W < x + lato and y < im["fy"] / 100 * mappe.H < y + lato


def test_un_paese_solo_si_vede_intero(tmp_path):
    assert "mini" not in mappe.immagine({"id": "b", "places": ["IT"]}, str(tmp_path), "img/storie")
    assert "mini" not in mappe.immagine({"id": "c", "places": ["UA", "RU"]}, str(tmp_path), "img/storie")


def test_la_stessa_storia_disegna_sempre_la_stessa_mappa():
    """con più paesi l'ordine cambiava da un giro all'altro: la mappa prendeva un indirizzo nuovo a ogni pubblicazione e chi
    l'aveva già la scaricava di nuovo"""
    prova = "import mappe; print(hash(tuple(mappe.disegna(['KW', 'IR', 'IQ', 'US'])[0].encode())), hash(tuple(mappe.disegna(['EU'])[0].encode())))"
    esiti = {subprocess.run([sys.executable, "-c", prova], cwd=os.path.join(QUI, "..", "scripts"), capture_output=True, text=True, check=True,
                            env=dict(os.environ, PYTHONHASHSEED=seme, PYTHONDONTWRITEBYTECODE="1")).stdout for seme in ("1", "2", "3")}
    assert len(esiti) == 1
