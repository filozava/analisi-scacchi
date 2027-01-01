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
