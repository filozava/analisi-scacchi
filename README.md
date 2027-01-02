# Analisi scacchi

Scarica le mie partite da Lichess, le analizza con Stockfish e spiega gli errori con regole scritte in Python. Nessuna AI.

- **Automatico:** GitHub Actions parte ogni 5 minuti. A mano: Actions → Analizza partite → Run workflow.
- **Pagina:** https://filozava.github.io/analisi-scacchi/ (serve Settings → Pages → Source: GitHub Actions)
- **Impostazioni:** `config.json` (utente, profondità del motore, tipi di partita).
- **Regole:** `spiega.py`. Dopo una modifica le spiegazioni di tutte le partite si rigenerano senza rifare il lavoro di Stockfish.
- **Altre partite:** metti un file `.pgn` nella cartella `pgn/`.

Il bordo colorato indica un motivo che si vede nella variante del motore; "Motivo probabile" è un fatto vero, ma non è detto che sia la causa. Se nessuna regola si applica, la pagina lo dice.

## In locale

```
pip install -r requirements.txt
STOCKFISH=/percorso/stockfish python analizza.py --pgn test/esempi.pgn
python analizza.py --solo-regole
python -m http.server -d docs
```

Pezzi di Colin M.L. Burnett, dal pacchetto python-chess.

## Prova mosse

Nella pagina di una partita puoi muovere i pezzi da qualsiasi posizione (`docs/prova.js`). Stockfish 17.1 lite gira nel browser, senza server. In `docs/motore/` ci sono [stockfish.js](https://github.com/nmrugg/stockfish.js) (GPL-3.0) e [chess.js](https://github.com/jhlywa/chess.js) (BSD-2-Clause), con le loro licenze.

## Carica partite nuove

Il bottone nell'elenco scarica le partite da Lichess e le analizza sul telefono, a profondità 16 come il server (`docs/carica.js`). Le spiegazioni vengono dagli stessi file Python, eseguiti nel browser con [Pyodide](https://pyodide.org) (MPL-2.0) e [python-chess](https://github.com/niklasf/python-chess) (GPL-3.0). `analizza.py` copia le regole in `docs/python/`. Quando il server pubblica la stessa partita, sostituisce quella provvisoria.

## Roadmap

La scheda Roadmap (`docs/roadmap.js`) raggruppa gli errori per tema e li ordina per punti di probabilità di vittoria persi, non per numero.
