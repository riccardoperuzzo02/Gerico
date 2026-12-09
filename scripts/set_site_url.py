#!/usr/bin/env python3
"""Scrive l'indirizzo pubblico del sito nelle pagine, per le anteprime di condivisione e per i motori di ricerca.

Uso: python3 scripts/set_site_url.py https://gerico.financialnews.workers.dev [cartella del sito, di solito site]
Rende assoluto og:image e aggiunge og:url e il link canonico a ogni pagina HTML di site/.
Si può rilanciare quando cambia l'indirizzo (per esempio con un dominio personale): allora l'indirizzo vecchio diventa quello
nuovo anche nelle pagine scritte dalla pipeline (storie in italiano e in inglese, temi, archivio, pensieri), nella sitemap,
nel feed, in robots.txt e in llms.txt, così nessuna pagina vecchia indica ancora come canonico l'indirizzo di prima."""
import glob
import os
import re
import sys

if len(sys.argv) not in (2, 3) or not sys.argv[1].startswith("https://"):
    sys.exit(__doc__)
base = sys.argv[1].rstrip("/")
root = sys.argv[2] if len(sys.argv) == 3 else os.path.join(os.path.dirname(__file__), "..", "site")
if not os.path.exists(os.path.join(root, "index.html")):
    sys.exit(f"{root}: non è la cartella del sito (manca index.html)")

# l'indirizzo di prima, da og:url della prima pagina
prima = re.search(r'<meta property="og:url" content="(https://[^"]+)"', open(os.path.join(root, "index.html"), encoding="utf-8").read())
prima = prima.group(1).rstrip("/") if prima else ""

for path in sorted(glob.glob(os.path.join(root, "*.html"))):
    name = os.path.basename(path)
    # Cloudflare serve le pagine senza ".html" (terminal.html risponde come /terminal):
    # il canonico punta all'indirizzo finale.
    page = "" if name == "index.html" else name[:-5]
    html = open(path, encoding="utf-8").read()
    html = re.sub(r'<meta property="og:image" content="[^"]*">',
                  f'<meta property="og:image" content="{base}/assets/img/og-gerico.png">', html)
    html = re.sub(r'\n<meta property="og:url" content="[^"]*">', "", html)
    html = re.sub(r'\n<link rel="canonical" href="[^"]*">', "", html)
    # storia.html cambia contenuto con ?id=: un indirizzo fisso farebbe sembrare tutte le storie la stessa
    # pagina e, condividendo una storia, i social aprirebbero la pagina senza id.
    if name not in ("404.html", "storia.html"):
        html = html.replace('<meta property="og:image"',
                            f'<meta property="og:url" content="{base}/{page}">\n<link rel="canonical" href="{base}/{page}">\n<meta property="og:image"', 1)
    open(path, "w", encoding="utf-8").write(html)
    print("ok", name)

# con un indirizzo nuovo: lo stesso cambio in tutto quello che la pipeline ha scritto con l'indirizzo vecchio
if prima and prima != base:
    n = 0
    for path in glob.glob(os.path.join(root, "**", "*"), recursive=True):
        rel = os.path.relpath(path, root)
        if not os.path.isfile(path) or rel.split(os.sep)[0] in ("data", "assets", "img", "audio") or not path.endswith((".html", ".xml", ".txt")):
            continue
        testo = open(path, encoding="utf-8").read()
        if prima in testo:
            open(path, "w", encoding="utf-8").write(testo.replace(prima, base))
            n += 1
    print(f"indirizzo cambiato da {prima} a {base} in {n} file")
