"""I prezzi delle Borse (scripts/fin_data.py): quando una seduta è chiusa davvero.

Uso: python3 -m pytest -q tests/test_prezzi.py -p no:cacheprovider"""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
fin_data = pytest.importorskip("fin_data")

ORA = lambda hm: datetime(2026, 12, 22, *map(int, hm.split(":")), tzinfo=ZoneInfo("Europe/Rome")).timestamp()


@pytest.mark.parametrize("adesso, ultimo, stato", [
    ("8:38", "17:35", "chiusa"), ("11:08", "10:53", "aperta"),
    # i prezzi delle Borse europee arrivano con un quarto d'ora di ritardo: alle 17:38 l'ultimo è delle 17:23, non è la chiusura
    ("17:38", "17:23", "aperta"), ("17:53", "17:30", "chiusa"), ("18:08", "17:35", "chiusa"),
    # una seduta corta (la vigilia di Natale), se gli orari di Yahoo restano quelli soliti: il prezzo è fermo, la seduta non è «in corso»
    ("15:08", "14:05", ""), ("18:08", "14:05", "chiusa"), ("22:08", "17:35", "chiusa")])
def test_la_seduta_e_chiusa_quando_c_e_il_prezzo_di_chiusura(monkeypatch, adesso, ultimo, stato):
    monkeypatch.setattr(fin_data.time, "time", lambda: ORA(adesso))
    meta = {"currentTradingPeriod": {"regular": {"start": ORA("9:00"), "end": ORA("17:30")}}, "regularMarketTime": ORA(ultimo)}
    assert fin_data.market_state(meta) == stato


def test_senza_orari_non_si_dice_niente():
    assert fin_data.market_state({}) == "" and fin_data.market_state(None) == ""
