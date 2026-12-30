"""Il numero in grande delle storie, in inglese (scripts/traduci.py, cifra_inglese): i separatori, le valute e le parole.
La pagina inglese diceva «-2,9%», «1,1 mld A$» e «13 anni».

Uso: python3 -m pytest -q tests/test_cifre.py -p no:cacheprovider"""
import json
import re
import sys
from html import unescape
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "scripts"))
from traduci import cifra_inglese  # noqa: E402


@pytest.mark.parametrize("it, en", [
    ("-2,9%", "-2.9%"), ("50.336", "50,336"), ("117.226", "117,226"), ("700-1.000", "700-1,000"), ("4-4,25%", "4-4.25%"), ("331-0", "331-0"), ("2018", "2018"),
    ("1,1 mld A$", "A$1.1bn"), ("2.900 mld $", "$2,900bn"), ("220 mln €", "€220m"), ("91,88 $", "$91.88"), ("15-25 €", "€15-25"), ("650.000 euro", "€650,000"), ("£150", "£150"),
    ("14 milioni", "14 million"), ("4,2 mln", "4.2 million"), ("50 miliardi", "50 billion"), ("130mila", "130,000"), ("500 mila", "500,000"),
    ("13 anni", "13 years"), ("1 mese", "1 month"), ("oltre 12 ore", "over 12 hours"), ("Più di 1.000", "Over 1,000"), ("146 sì", "146 yes"), ("54 voti", "54 votes"),
    ("23 dic", "23 Dec"), ("8 dicembre", "8 December"), ("17-18 dic", "17-18 Dec"), ("17 e 18", "17 and 18"), ("260 a 175", "260 to 175"), ("11 su 21", "11 out of 21"),
    ("0,25 punti", "0.25 points"), ("7.000 t", "7,000 t"), ("22°", "22°"), ("6 morti", "6 dead"), ("3 navi", "3 ships"), ("7 porti", "7 ports"),
    # la virgola davanti a «mila»: usciva «23.8,000»
    ("23,8 mila", "23,800"), ("2,5 mila", "2,500"), ("1,25 mila", "1,250"), ("30 mila euro", "€30,000"),
    ("100 milioni di euro", "€100m"), ("1,5 miliardi di dollari", "$1.5bn"), ("12 mld di $", "$12bn"), ("15 mln di sterline", "£15m"),
    ("Gennaio", "January"), ("Metà gennaio", "Mid-January"), ("metà dicembre", "mid-December"), ("Un no", "One no"), ("almeno 40", "at least 40"), ("Quasi 200", "Almost 200"),
    ("fino a 5 anni", "up to 5 years"), ("meno di 10", "under 10")])
def test_un_numero_all_italiana_diventa_inglese(it, en):
    assert cifra_inglese(it) == en


def test_nei_numeri_gia_usciti_non_restano_parole_italiane():
    """tutte le forme usate finora dalla redazione: dopo la conversione restano solo parole inglesi"""
    visti = {unescape(v) for f in (RADICE / "site" / "s").glob("*.html") for v in re.findall(r'<b class="cf-v[^"]*">([^<]*)</b>', f.read_text(encoding="utf-8"))}
    ed = json.loads((RADICE / "site" / "data" / "edition.json").read_text(encoding="utf-8"))
    visti |= {s["figure"]["value"] for s in ed["stories"] + ed["archive"] if s.get("figure")}
    parole = {w for v in visti for w in re.findall(r"[a-zà-ú]{2,}", cifra_inglese(v).lower())}
    inglesi = set("years year months month weeks week days day hours hour dead injured ships ports seats votes points branches entities outposts missiles reactors appeals times yes no and to "
                  "out of over million billion bn km cm min jan feb mar apr may jun jul aug sep oct nov dec january february march april june july august september october november december".split())
    assert parole <= inglesi, parole - inglesi
