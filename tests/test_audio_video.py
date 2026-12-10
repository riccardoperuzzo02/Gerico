"""La voce per i video: un testo qualsiasi letto da Gemini con la voce di GERICO, in una richiesta sola, in un file wav.

    python3 -m pytest -q tests/test_audio_video.py -p no:cacheprovider
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "scripts"))
spec = importlib.util.spec_from_file_location("audio", RADICE / "scripts" / "audio.py")
audio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audio)


def test_un_testo_letto_con_la_voce_di_gerico_in_una_richiesta(tmp_path, monkeypatch):
    chiamate = []

    def finta(text, key, voice, np_, sf_, style=audio.STYLE):
        chiamate.append((text, voice, style))
        rate = 24000
        parole = len(text.split())
        t = np.arange(int(rate * parole / 2.8)) / rate
        return (0.3 * np.sin(2 * np.pi * 140 * t)).astype("float32"), rate

    monkeypatch.setattr(audio, "gemini_piece", finta)
    monkeypatch.setenv("GEMINI_API_KEY", "prova")
    monkeypatch.setenv("GERICO_TESTO", "Ogni giorno decine di giornali raccontano gli stessi fatti. Gratis, al 100%.")
    dest = tmp_path / "voce.wav"
    audio.video(str(dest))
    assert len(chiamate) == 1
    testo, voce, stile = chiamate[0]
    assert voce == audio.GEMINI_VOICE
    assert "per cento" in testo  # il testo passa dalle stesse regole di pronuncia del riepilogo
    y, rate = sf.read(dest)
    assert rate == 24000 and len(y) > rate


def test_senza_chiave_o_senza_testo_si_ferma(monkeypatch, tmp_path):
    import pytest
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GERICO_TESTO", "ciao")
    with pytest.raises(SystemExit):
        audio.video(str(tmp_path / "v.wav"))
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("GERICO_TESTO", "  ")
    with pytest.raises(SystemExit):
        audio.video(str(tmp_path / "v.wav"))
