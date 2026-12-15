"""Le regole di sicurezza delle pagine (site/_headers) non devono bloccare quello che le pagine fanno: un modulo che
manda una richiesta ha bisogno di form-action 'self'. Le prove nel browser servono le pagine senza queste regole, che
valgono solo su Cloudflare: per questo si controllano qui, leggendo il file."""
import fnmatch
import re
from pathlib import Path

SITO = Path(__file__).resolve().parent.parent / "site"


def regole():
    out, percorso = {}, None
    for riga in (SITO / "_headers").read_text(encoding="utf-8").splitlines():
        if riga.startswith("/"):
            percorso = riga.strip()
        elif percorso and "Content-Security-Policy:" in riga:
            out[percorso] = riga.split(":", 1)[1]
    return out


def csp_di(indirizzo, r):
    # Cloudflare usa la prima regola che corrisponde, tranne /* che vale per tutto il resto
    for percorso, csp in r.items():
        if percorso != "/*" and fnmatch.fnmatch(indirizzo, percorso):
            return csp
    return r.get("/*", "")


def test_le_pagine_con_un_modulo_possono_mandarlo():
    r = regole()
    controllate = 0
    for f in sorted(SITO.rglob("*.html")):
        rel = f.relative_to(SITO).as_posix()
        if rel.startswith(("data/", "assets/")):
            continue
        if not re.search(r"<form\b[^>]*\baction=", f.read_text(encoding="utf-8")):
            continue
        indirizzo = "/" + rel[:-5]
        for i in {indirizzo, "/" + rel}:
            csp = csp_di(i, r)
            assert "form-action 'none'" not in csp, (i, "blocca il modulo della pagina")
        controllate += 1
    assert controllate > 0
