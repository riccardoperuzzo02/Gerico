"""Le introduzioni dei temi (redazione/temi/<tema>.md): ogni link porta a una storia che esiste, la data è vera, il testo segue lo
stile della redazione. Uso: python3 -m pytest -q tests/test_temi.py -p no:cacheprovider"""
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "scripts"))

import redazione  # noqa: E402
import share_pages  # noqa: E402

FILE = sorted((RADICE / "redazione" / "temi").glob("*.md"))
ARCHIVIO = json.loads((RADICE / "site" / "data" / "archivio.json").read_text(encoding="utf-8"))
STORIE = {x["id"] for x in ARCHIVIO["storie"]}
TEMI = share_pages.temi_pagine(ARCHIVIO)


def test_ci_sono():
    assert len(FILE) >= 20


@pytest.mark.parametrize("f", FILE, ids=lambda f: f.stem)
def test_introduzione(f):
    testa, _, testo = f.read_text(encoding="utf-8").partition("\n\n")
    m = re.fullmatch(r"aggiornato: (\d{4}-\d{2}-\d{2})", testa.strip())
    assert m and date.fromisoformat(m.group(1)) <= date.today(), "la prima riga è «aggiornato: AAAA-MM-GG», mai nel futuro"
    assert f.stem in TEMI, "il tema non ha una pagina"
    for dove in re.findall(r"\]\(([^)]+)\)", testo):
        assert dove in STORIE or (dove.startswith("tema:") and dove[5:] in TEMI), f"link a una pagina che non c'è: {dove}"
    nudo = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", testo)
    assert 60 <= len(nudo.split()) <= 200, len(nudo.split())
    assert not re.search("[—–]", nudo)
    assert not redazione.frasi_fatte(nudo) and not redazione.testate_nel_testo(nudo, redazione.TESTATE)
    assert share_pages.introduzione(f.stem, STORIE, TEMI).count("<p>") == len([p for p in testo.split("\n\n") if p.strip()])
