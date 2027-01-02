"""Scarica le partite da Lichess, le analizza con Stockfish e scrive i JSON per la pagina.

  python analizza.py                 scarica le nuove, analizza, rigenera le spiegazioni
  python analizza.py --solo-regole   rigenera solo le spiegazioni (niente rete ne' motore)
  python analizza.py --pgn file.pgn  analizza partite da un PGN
"""
import argparse, hashlib, json, os, shutil, sys, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

import chess, chess.engine, chess.pgn

from spiega import Contesto, chance, descrivi, giudizio, linea_san, san, spiega

QUI = Path(__file__).parent
GREZZI, USCITA = QUI / "motore", QUI / "docs" / "data"
CFG = json.loads((QUI / "config.json").read_text())


def scarica(n):
    q = urllib.parse.urlencode({"max": n, "perfType": CFG["tipi"], "opening": "true"})
    url = f"https://lichess.org/api/games/user/{urllib.parse.quote(CFG['username'])}?{q}"
    req = urllib.request.Request(url, headers={"Accept": "application/x-ndjson", "User-Agent": "analisi-scacchi (GitHub Actions)"})
    with urllib.request.urlopen(req, timeout=60) as r: yield from da_lichess(r)


def da_lichess(righe):
    for riga in righe:
        if not riga.strip(): continue
        g = json.loads(riga)
        if g.get("variant", "standard") != "standard" or len(g.get("moves", "").split()) < 6: continue
        def lato(c):
            p = g["players"][c]; u = p.get("user", {})
            return {"nome": u.get("name") or (f"Stockfish {p['aiLevel']}" if "aiLevel" in p else "Anonimo"), "elo": p.get("rating"), "diff": p.get("ratingDiff")}
        b, uci = chess.Board(), []
        for s in g["moves"].split(): uci.append(b.push_san(s).uci())
        w = g.get("winner")
        yield {"id": g["id"], "data": g["createdAt"], "velocita": g.get("speed", ""), "bianco": lato("white"), "nero": lato("black"),
               "risultato": "1-0" if w == "white" else "0-1" if w == "black" else "½-½",
               "apertura": g.get("opening", {}).get("name", ""), "fen": chess.STARTING_FEN, "mosse": uci, "url": f"https://lichess.org/{g['id']}"}


def da_pgn(percorso):
    with open(percorso, encoding="utf-8") as f:
        while (g := chess.pgn.read_game(f)) is not None:
            h, uci = g.headers, [m.uci() for m in g.mainline_moves()]
            if not uci: continue
            elo = lambda k: int(h[k]) if h.get(k, "").isdigit() else None
            sito = h.get("Site", "")
            gid = sito.rstrip("/").split("/")[-1][:8] if sito.startswith("https://lichess.org/") else "p" + hashlib.sha1((g.board().fen() + " ".join(uci)).encode()).hexdigest()[:9]
            yield {"id": gid, "data": None, "velocita": h.get("Event", ""), "bianco": {"nome": h.get("White", "?"), "elo": elo("WhiteElo")},
                   "nero": {"nome": h.get("Black", "?"), "elo": elo("BlackElo")}, "risultato": h.get("Result", "*").replace("1/2-1/2", "½-½"),
                   "apertura": h.get("Opening", ""), "fen": g.board().fen(), "mosse": uci, "url": sito if sito.startswith("https://") else ""}


def valuta(partita, motore):
    """Per ogni posizione le varianti migliori, dal punto di vista di chi deve muovere."""
    b, pos = chess.Board(partita["fen"]), []
    for i in range(len(partita["mosse"]) + 1):
        if b.is_game_over(): pos.append([])
        else:
            info = motore.analyse(b, chess.engine.Limit(depth=CFG["profondita"]), multipv=CFG["varianti"], game=partita["id"])
            pos.append([{"cp": l["score"].relative.score(), "mate": l["score"].relative.mate(), "pv": [m.uci() for m in l.get("pv", [])[:12]]} for l in info if l.get("pv")])
        if i < len(partita["mosse"]): b.push_uci(partita["mosse"][i])
    return pos


def fase(b):
    pezzi = sum(1 for p in b.piece_map().values() if p.piece_type not in (chess.PAWN, chess.KING))
    return "finale" if pezzi <= 6 else "apertura" if b.fullmove_number <= 10 else "mediogioco"


def racconta(p):
    b, mosse = chess.Board(p["fen"]), []
    def linee(i): return [{**l, "pv": [chess.Move.from_uci(u) for u in l["pv"]]} for l in p["posizioni"][i]]
    for i, u in enumerate(p["mosse"]):
        m, prima = chess.Move.from_uci(u), b.copy(stack=False)
        lp, ld = linee(i), linee(i + 1)
        b.push(m)
        segno = 1 if b.turn == chess.WHITE else -1      # lato che muove DOPO la mossa
        if ld: v = {"cp": None if ld[0]["cp"] is None else segno * ld[0]["cp"], "mate": None if ld[0]["mate"] is None else segno * ld[0]["mate"]}
        elif b.is_checkmate(): v = {"cp": None, "mate": 0, "vince": "b" if prima.turn else "n"}
        else: v = {"cp": 0, "mate": None}
        finale = ld[0] if ld else ({"mate": -1} if b.is_checkmate() else {"cp": 0})
        g, calo = giudizio(lp[0], finale)
        if m == lp[0]["pv"][0]: g = "migliore"
        r = {"n": prima.fullmove_number, "lato": "b" if prima.turn else "n", "san": san(prima, m), "uci": u, "fen": b.fen(), "v": v,
             "w": round(chance(finale) * segno, 3),
             "g": g, "fase": fase(prima), "desc": descrivi(prima, m)}
        if g in ("imprecisione", "errore", "blunder"):
            x = Contesto(prima, m, b.copy(stack=False), lp, ld)
            best = lp[0]["pv"]
            r["calo"] = round(calo * 50, 1)     # punti di probabilita' di vittoria persi
            r["motivi"] = [{"tag": k.tag, "testo": k.testo, "certo": k.certo} for k in spiega(x)]
            r["meglio"] = {"san": san(prima, best[0]), "desc": descrivi(prima, best[0]), "pv": [k.uci() for k in best[:10]], "testo": linea_san(prima, best)}
            if ld: r["punizione"] = {"pv": [k.uci() for k in ld[0]["pv"][:10]], "testo": linea_san(b, ld[0]["pv"])}
        mosse.append(r)
    return mosse


def pagina(p):
    """La partita come la legge la pagina web. La usa anche il browser (docs/carica.js)."""
    mosse, utente = racconta(p), CFG["username"].lower()
    mio = "n" if p["nero"]["nome"].lower() == utente else "b"
    testa = {k: p[k] for k in ("id", "data", "velocita", "bianco", "nero", "risultato", "apertura", "url")} | {"mio": mio}
    mie = [m for m in mosse if m["lato"] == mio]
    testa["conta"] = {g: sum(m["g"] == g for m in mie) for g in ("imprecisione", "errore", "blunder")}
    # gli errori in breve, per la roadmap: la pagina non deve aprire ogni partita
    testa["errori"] = []
    for i, m in enumerate(mosse):
        if "motivi" in m and m["lato"] == mio:
            prima = (mosse[i - 1]["fen"] if i else p["fen"]).split()[:4]
            testa["errori"].append([i + 1, m["motivi"][0]["tag"], m["calo"], f"{m['n']}{'.' if mio == 'b' else '...'}{m['san']}", m["meglio"]["san"],
                                    " ".join(prima) if m["n"] <= 10 else ""])
    return testa, testa | {"fen": p["fen"], "mosse": mosse}


def rigenera():
    USCITA.mkdir(parents=True, exist_ok=True)
    for f in USCITA.glob("*.json"): f.unlink()
    elenco, tag, fasi, utente = [], Counter(), Counter(), CFG["username"].lower()
    for f in GREZZI.glob("*.json"):
        p = json.loads(f.read_text())
        testa, tutto = pagina(p)
        if utente in (p["nero"]["nome"].lower(), p["bianco"]["nome"].lower()):
            for m in tutto["mosse"]:
                if "motivi" in m and m["lato"] == testa["mio"]:
                    tag[m["motivi"][0]["tag"]] += 1; fasi[m["fase"]] += 1
        (USCITA / f"{p['id']}.json").write_text(json.dumps(tutto, ensure_ascii=False, separators=(",", ":")))
        elenco.append(testa)
    elenco.sort(key=lambda t: -(t["data"] or 0))
    (USCITA / "index.json").write_text(json.dumps({"utente": CFG["username"], "partite": elenco, "tag": tag.most_common(), "fasi": dict(fasi)}, ensure_ascii=False))
    # le stesse regole girano anche nel browser, per le partite caricate con il bottone
    for f in ("analizza.py", "spiega.py", "config.json"): shutil.copy(QUI / f, QUI / "docs" / "python" / f)
    print(f"{len(elenco)} partite nella pagina")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--solo-regole", action="store_true"); a.add_argument("--pgn"); a.add_argument("--max", type=int, default=CFG["max_partite"])
    a = a.parse_args()
    if not a.solo_regole:
        GREZZI.mkdir(exist_ok=True)
        fonte = list(da_pgn(a.pgn)) if a.pgn else list(scarica(a.max))
        if not a.pgn:
            for f in sorted((QUI / "pgn").glob("*.pgn")): fonte += da_pgn(f)
        nuove = [p for p in fonte if not (GREZZI / f"{p['id']}.json").exists()]
        print(f"{len(nuove)} partite nuove")
        if nuove:
            exe = os.environ.get("STOCKFISH") or shutil.which("stockfish") or sys.exit("Stockfish non trovato")
            with chess.engine.SimpleEngine.popen_uci(exe) as mot:
                mot.configure({"Threads": os.cpu_count() or 1, "Hash": 256})
                for p in nuove:
                    p["posizioni"] = valuta(p, mot)
                    (GREZZI / f"{p['id']}.json").write_text(json.dumps(p, ensure_ascii=False, separators=(",", ":")))
                    print("  ", p["id"], p["bianco"]["nome"], "-", p["nero"]["nome"], flush=True)
    rigenera()


if __name__ == "__main__": main()
