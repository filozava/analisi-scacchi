# Analisi scacchi

Scarica le mie partite da Lichess, le analizza con Stockfish e spiega gli errori con regole scritte a mano. Nessuna AI. Tutto in [Blood](https://github.com/anomalyco/blood) 0.0.30.

- **Pagina:** https://filozava.github.io/analisi-scacchi/
- **Automatico:** GitHub Actions parte ogni 3 ore. A mano: Actions → Analizza partite → Run workflow.
- **Impostazioni:** `config.json` (utente, profondità del motore, tipi di partita).
- **Altre partite:** metti un file `.pgn` nella cartella `pgn/`.

## I file in `blood/`

| File | Cosa fa |
|---|---|
| `scacchiera.blood` | mosse legali, FEN, notazione |
| `regole.blood` | le regole che spiegano gli errori: si ritoccano qui |
| `motore.blood` | dialogo con Stockfish |
| `partite.blood` | Lichess (tramite `curl`) e PGN |
| `racconto.blood` | i JSON per la pagina |
| `main.blood` | i comandi |
| `pagina.blood` | la pagina, compilata in WebAssembly |

`docs/index.html` contiene lo stile e il poco JavaScript che il browser richiede per caricare il WebAssembly.

Dopo una modifica alle regole le spiegazioni di tutte le partite si rigenerano senza rifare il lavoro di Stockfish. Il bordo colorato indica un motivo che si vede nella variante del motore; "Motivo probabile" è un fatto vero, ma non è detto che sia la causa.

## In locale

Serve Blood 0.0.30, con Clang 16 o più recente e `wasm-ld`.

```
cd blood && blood test
blood build scacchi.main -o ../analizza
blood build scacchi.pagina_radice --target wasm32-unknown-unknown --emit cdylib -o ../docs/pagina.wasm
cd .. && ./analizza --solo-regole
python3 -m http.server -d docs
```

Blood è in fase pre-alpha: la versione è fissata, e passare a una più nuova può richiedere modifiche al codice. La versione Python di prima è nella cronologia di git.

Pezzi di Colin M.L. Burnett, dal pacchetto python-chess.
