"""Quali modelli Gemini prova la traduzione (scripts/traduci.py). gemini-2.5-flash-lite compare ancora nell'elenco dei
modelli ma a ogni richiesta risponde 404 (dicembre 2026): non va mai provato, né tra i preferiti né tra gli altri."""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
traduci = importlib.import_module("traduci")


def test_il_modello_che_risponde_404_non_si_prova(monkeypatch):
    elenco = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash"]
    monkeypatch.setattr(traduci, "chiedi", lambda url, *a, **k: {"models": [
        {"name": "models/" + n, "supportedGenerationMethods": ["generateContent"]} for n in elenco]})
    monkeypatch.delenv("GERICO_GEMINI_TESTO", raising=False)
    scelti = traduci.modelli()
    assert "gemini-2.5-flash-lite" not in scelti
    assert scelti[0] == "gemini-2.5-flash"
    assert "gemini-2.5-flash-lite" not in traduci.PREFERITI
