"""Regole che spiegano una mossa. Nessuna AI: solo python-chess e le varianti di Stockfish.

Ogni regola restituisce un Motivo. "certo" = si vede nella variante o è un fatto della
posizione che la variante sfrutta; "probabile" = il fatto è vero, ma che sia LUI la causa
dell'errore è un'ipotesi.
Per aggiungere una regola: scrivi una funzione che prende un Contesto e restituisce una
lista di Motivo, poi mettila in REGOLE.
"""
import math
from dataclasses import dataclass, field

import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NOME = {chess.PAWN: "pedone", chess.KNIGHT: "cavallo", chess.BISHOP: "alfiere",
        chess.ROOK: "torre", chess.QUEEN: "donna", chess.KING: "re"}
ARTIC = {chess.PAWN: "il pedone", chess.KNIGHT: "il cavallo", chess.BISHOP: "l'alfiere",
         chess.ROOK: "la torre", chess.QUEEN: "la donna", chess.KING: "il re"}
FEMM = {chess.ROOK, chess.QUEEN}
SAN_IT = str.maketrans("KQRBN", "RDTAC")


@dataclass
class Motivo:
    tag: str
    testo: str
    certo: bool
    peso: float


@dataclass
class Contesto:
    prima: chess.Board          # posizione prima della mossa
    mossa: chess.Move
    dopo: chess.Board           # posizione dopo la mossa
    linee_prima: list           # [{"cp","mate","pv":[Move]}] dal punto di vista di chi muove
    linee_dopo: list            # idem, dal punto di vista dell'avversario
    io: bool = field(init=False)
    def __post_init__(self):
        self.io = self.prima.turn

    @property
    def migliore(self): return self.linee_prima[0]["pv"]
    @property
    def risposta(self): return self.linee_dopo[0]["pv"] if self.linee_dopo else []


# ---------- utilità ----------
def san(board, mossa): return board.san(mossa).translate(SAN_IT)

def segna(board, mosse, testo):
    """Mosse cliccabili nella pagina: [[chi muove|mosse uci|testo, una parola per mossa]]."""
    return f"[[{'b' if board.turn else 'n'}|{' '.join(m.uci() for m in mosse)}|{testo}]]" if mosse else ""

def rif(board, mossa): return segna(board, [mossa], san(board, mossa))

def linea_san(board, pv, n=6):
    b, out = board.copy(stack=False), []
    for i, m in enumerate(pv[:n]):
        if b.turn == chess.WHITE: out.append(f"{b.fullmove_number}.{san(b, m)}")
        elif i == 0: out.append(f"{b.fullmove_number}...{san(b, m)}")
        else: out.append(san(b, m))
        b.push(m)
    return segna(board, pv[:n], " ".join(out))

def colore(c): return "Bianco" if c == chess.WHITE else "Nero"
def pezzo(p, casa): return f"{ARTIC[p]} in {chess.square_name(casa)}"
def maiusc(s): return s[0].upper() + s[1:]

def chance(linea):
    """Probabilità stile Lichess, da -1 a 1."""
    if linea.get("mate") is not None:
        return 1.0 if linea["mate"] > 0 else -1.0
    cp = max(-1000, min(1000, linea["cp"]))
    return 2 / (1 + math.exp(-0.00368208 * cp)) - 1

def giudizio(prima, dopo):
    """prima: linea migliore di chi muove; dopo: linea migliore dell'avversario."""
    calo = chance(prima) + chance(dopo)
    if calo >= 0.3: return "blunder", calo
    if calo >= 0.2: return "errore", calo
    if calo >= 0.1: return "imprecisione", calo
    return "ok", calo

def materiale(b, c):
    return sum(VAL[p.piece_type] * (1 if p.color == c else -1) for p in b.piece_map().values())

def catturato(b, m):
    if b.is_en_passant(m): return chess.PAWN
    return b.piece_type_at(m.to_square) if b.is_capture(m) else None

def bilancio(board, mosse, c, limite=8):
    """(materiale guadagnato da c, catture, semimosse) all'ultimo punto "fermo" della variante."""
    b = board.copy(stack=False)
    base, ris, catture = materiale(b, c), (0, [], 0), []
    for i, m in enumerate(mosse[:limite]):
        preso = catturato(b, m)
        if preso: catture.append((b.turn, preso, m))
        b.push(m)
        succ = mosse[i + 1] if i + 1 < len(mosse) else None
        # ferma se la mossa dopo non cattura; a fine variante solo se nessuna cattura conviene
        if succ is not None: fermo = not b.is_capture(succ) and not b.is_check()
        else: fermo = not preso and not b.is_check()
        if fermo: ris = (materiale(b, c) - base, list(catture), i + 1)
    return ris

def nomi_pezzi(tipi):
    if not tipi: return ""
    conta = {}
    for t in sorted(tipi, key=lambda t: -VAL[t]): conta[t] = conta.get(t, 0) + 1
    plur = {chess.PAWN: "pedoni", chess.KNIGHT: "cavalli", chess.BISHOP: "alfieri", chess.ROOK: "torri", chess.QUEEN: "donne"}
    out = [(f"{'una' if t in FEMM else 'un'} {NOME[t]}" if n == 1 else f"{n} {plur[t]}") for t, n in conta.items()]
    return " e ".join([", ".join(out[:-1]), out[-1]] if len(out) > 1 else out)

def scambio(catture, c):
    """(persi, presi) da c, tolti i pezzi di pari valore."""
    persi = [t for lato, t, _ in catture if lato != c]
    presi = [t for lato, t, _ in catture if lato == c]
    for t in list(persi):
        uguale = next((q for q in presi if VAL[q] == VAL[t]), None)
        if uguale: persi.remove(t); presi.remove(uguale)
    return persi, presi

def frase_scambio(persi, presi, verbo="Perdi"):
    if not persi: return ""
    return f"{verbo} {nomi_pezzi(persi)}" + (f" in cambio di {nomi_pezzi(presi)}" if presi else "")

def sviluppo(b, c):
    r = chess.BB_RANK_1 if c else chess.BB_RANK_8
    casa = {chess.KNIGHT: chess.BB_FILE_B | chess.BB_FILE_G, chess.BISHOP: chess.BB_FILE_C | chess.BB_FILE_F}
    return sum(chess.popcount(int(b.pieces(t, c)) & r & f) for t, f in casa.items())

def sviluppa(b, m):
    p = b.piece_at(m.from_square)
    if b.is_castling(m): return True
    if p.piece_type not in (chess.KNIGHT, chess.BISHOP): return False
    b2 = b.copy(stack=False); b2.push(m)
    return sviluppo(b2, p.color) < sviluppo(b, p.color)

def difeso_da_pedone(b, casa, c):
    return bool(b.attackers(c, casa) & b.pieces(chess.PAWN, c))

def isolati(b, c):
    col = {chess.square_file(s) for s in b.pieces(chess.PAWN, c)}
    return {s for s in b.pieces(chess.PAWN, c) if not ({chess.square_file(s) - 1, chess.square_file(s) + 1} & col)}

def doppiati(b, c):
    col = [chess.square_file(s) for s in b.pieces(chess.PAWN, c)]
    return {f for f in col if col.count(f) > 1}

def passati(b, c):
    out = set()
    for s in b.pieces(chess.PAWN, c):
        f, r = chess.square_file(s), chess.square_rank(s)
        if not any(abs(chess.square_file(q) - f) <= 1 and (chess.square_rank(q) > r if c else chess.square_rank(q) < r)
                   for q in b.pieces(chess.PAWN, not c)):
            out.add(s)
    return out


# ---------- regole ----------
def r_matto(x):
    out = []
    md = x.linee_dopo[0].get("mate") if x.linee_dopo else None
    mp = x.linee_prima[0].get("mate")
    if md is not None and md > 0 and not (mp is not None and mp < 0):
        out.append(Motivo("matto subito", f"Permetti il matto in {md}: {linea_san(x.dopo, x.risposta, 2 * md - 1 if md < 5 else 7)}.", True, 100))
    if mp is not None and mp > 0 and not (md is not None and md < 0):
        out.append(Motivo("matto mancato", f"C'era matto in {mp}: {linea_san(x.prima, x.migliore, 2 * mp - 1 if mp < 5 else 7)}.", True, 95))
    return out

def see(b, s):
    """Quanto guadagna chi muove catturando in s, se poi tutti riprendono finche' conviene.
    Usa solo mosse legali, quindi tiene conto delle inchiodature e dei pezzi in batteria."""
    prese = list(b.generate_legal_captures(chess.BB_ALL, chess.BB_SQUARES[s]))
    if not prese: return 0
    m = min(prese, key=lambda m: (VAL[b.piece_type_at(m.from_square)] or 99, -(m.promotion or 0)))
    preso = VAL[b.piece_type_at(s)] if b.piece_at(s) else 1
    b.push(m)
    g = preso + (VAL[m.promotion] - 1 if m.promotion else 0) - see(b, s)
    b.pop()
    return max(0, g)

def passa(b):
    """La stessa posizione con il tratto all'altro; None se chi muove e' sotto scacco."""
    if b.is_check(): return None
    d = b.copy(stack=False); d.push(chess.Move.null())
    return d

def in_presa(b):
    """{casa: guadagno} dei pezzi che chi muove puo' vincere subito con gli scambi."""
    return {s: g for s, p in b.piece_map().items() if p.color != b.turn and p.piece_type != chess.KING
            and b.is_attacked_by(b.turn, s) and (g := see(b, s)) >= 1}

def perdita(x):
    """Centipawn persi; None quando c'e' di mezzo un matto."""
    if not x.linee_dopo: return None
    a, d = x.linee_prima[0]["cp"], x.linee_dopo[0]["cp"]
    return None if a is None or d is None else a + d

def bersagli(q, da):
    """Pezzi che il pezzo in `da` attacca davvero: re, pezzi di maggior valore, pezzi che si vincono."""
    io, forza = q.color_at(da), VAL[q.piece_type_at(da)]
    libero, out = passa(q), []
    for s in q.attacks(da):
        p = q.piece_at(s)
        if not p or p.color == io: continue
        t = p.piece_type
        if t == chess.KING or VAL[t] > forza or (libero and see(libero, s) >= 1) or (not libero and not q.attackers(not io, s)): out.append((s, t))
    return sorted(out, key=lambda k: -(VAL[k[1]] or 99))

def elenca(v): return " e ".join([", ".join(v[:-1]), v[-1]] if len(v) > 1 else v)
def su(t, s): return {'il': 'sul ', 'la': 'sulla ', "l'": "sull'"}[ARTIC[t][:2]] + NOME[t] + ' in ' + chess.square_name(s)
def o(t): return "a" if t in FEMM else "o"

def dietro(q, da, s):
    """La casa del primo pezzo dietro s, sulla linea che parte da `da`."""
    if q.piece_type_at(da) not in (chess.BISHOP, chess.ROOK, chess.QUEEN): return None
    senza = q.copy(stack=False); senza.remove_piece_at(s)
    return next((t for t in senza.attacks(da) if t not in q.attacks(da) and senza.piece_at(t) and chess.ray(da, s) & chess.BB_SQUARES[t]), None)

def intrappolato(q, s):
    """Tocca a chi possiede il pezzo in s: ogni sua casa lo perde comunque?"""
    t = VAL[q.piece_type_at(s)]
    if t < 3: return False
    for m in q.generate_legal_moves(chess.BB_SQUARES[s]):
        d = q.copy(stack=False); preso = catturato(d, m); d.push(m)
        if see(d, m.to_square) - (VAL[preso] if preso else 0) < min(2, t - 1): return False
    return True

def tattica(b, pv, n, chi_perde):
    """Il primo motivo tattico della variante: (frase, etichetta, semimossa) oppure None.
    Chi muove in b e' chi guadagna; si guardano solo le mosse fino al punto fermo n."""
    p, mosse = b.copy(stack=False), list(pv[:max(n, 1)])
    lui, riserva = chi_perde == "lui", None
    for i, m in enumerate(mosse):
        if i % 2: p.push(m); continue
        q = p.copy(stack=False); q.push(m)
        nome = rif(b, m) if i == 0 else linea_san(b, pv, i + 1)
        apre = f"{nome} " if i == 0 else f"Dopo {nome}, l'ultima mossa "
        io = b.turn
        ber = bersagli(q, m.to_square)
        # pezzi davvero persi piu' avanti nella variante, seguendo chi si sposta
        r = q.copy(stack=False); persi = []
        orig = {s: s for s in chess.SQUARES}
        for j, k in enumerate(mosse[i + 1:], i + 1):
            if j % 2 == 0 and r.is_capture(k) and not r.is_en_passant(k): persi.append((orig.get(k.to_square), r.piece_type_at(k.to_square)))
            orig[k.to_square] = orig.get(k.from_square, k.from_square); r.push(k)
        cadono = [s for s, _ in persi]
        # conta come bersaglio anche cio' che questo pezzo cattura davvero alla mossa dopo
        if i + 2 < len(mosse) and mosse[i + 2].from_square == m.to_square:
            z = mosse[i + 2].to_square
            if q.piece_at(z) and q.color_at(z) != io and z in q.attacks(m.to_square) and z not in [s for s, _ in ber]: ber.append((z, q.piece_type_at(z)))
        subito = VAL[catturato(p, m)] if catturato(p, m) and not p.is_en_passant(m) and see(p, m.to_square) >= 1 else 0
        solo_presa = subito and subito >= max([VAL[t] for _, t in persi], default=0)
        grossi = [(s, t) for s, t in ber if t == chess.KING or VAL[t] >= 3]
        stesso = {orig_s for orig_s, _ in ber if orig_s in cadono and any(k.from_square == m.to_square and k.to_square == orig_s for k in mosse[i + 2::2])}
        doppio = len(grossi) >= 2 and any(s in cadono for s, _ in grossi) or len(ber) >= 2 and grossi and stesso
        # 1. forchetta: due bersagli, e uno cade (o per salvarli si da' un pezzo in cambio dell'attaccante)
        if doppio and not solo_presa:
            if len(grossi) >= 2: ber = grossi
            cade = next(((s, t) for s, t in ber if s in cadono), None)
            testo = f"{apre}è un attacco doppio: colpisce insieme {elenca([pezzo(t, s) for s, t in ber[:3]])}."
            primo = ber[0]
            if cade and cade != primo:
                testo += f" {'Il re deve muoversi' if primo[1] == chess.KING else f'Si salva {ARTIC[primo[1]]}'} e cade {ARTIC[cade[1]]}."
            return testo, "forchetta", i
        # 2. scacco o attacco di scoperta
        for s, v in q.piece_map().items():
            if solo_presa or v.color == io or v.piece_type == chess.PAWN: continue
            nuovi = [a for a in q.attackers(io, s) if a != m.to_square and a not in p.attackers(io, s)]
            if nuovi and (v.piece_type == chess.KING or s in cadono):
                cosa = "dà scacco di scoperta" if v.piece_type == chess.KING else f"scopre l'attacco {su(v.piece_type, s)}"
                return f"{apre}{cosa}, con {pezzo(q.piece_type_at(nuovi[0]), nuovi[0])}.", "attacco di scoperta", i
        # 3. infilata: il pezzo davanti si sposta e cade quello dietro
        for s, t in ber if not solo_presa else []:
            d = dietro(q, m.to_square, s)
            if d is not None and q.color_at(d) != io and d in cadono and (t == chess.KING or VAL[t] >= VAL[q.piece_type_at(d)]):
                return f"{apre}è un'infilata: {ARTIC[t]} in {chess.square_name(s)} deve spostarsi e dietro cade {pezzo(q.piece_type_at(d), d)}.", "infilata", i
        # 4. toglie di mezzo un difensore
        if p.is_capture(m) and not p.is_en_passant(m) and not solo_presa:
            difesi = p.attacks(m.to_square)
            for s, t in persi:
                if s is not None and s in difesi and s != m.to_square and q.piece_at(s) and q.color_at(s) != io and VAL[t] >= 1 and not q.attackers(not io, s):
                    return f"{apre}elimina il pezzo che difendeva {pezzo(t, s)}.", "difensore eliminato", i
        # 5. pezzo che si vince subito con gli scambi
        if p.is_capture(m) and not p.is_en_passant(m):
            s, t = m.to_square, p.piece_type_at(m.to_square)
            if see(p, s) >= 1 and VAL[t] >= 1:
                att, dif = len(p.attackers(io, s)), len(p.attackers(not io, s))
                legali = [k for k in q.generate_legal_captures(chess.BB_ALL, chess.BB_SQUARES[s])]
                fermo = next((a for a in p.attackers(not io, s) if p.is_pinned(not io, a)), None)
                if not dif: perche = f"non {'la' if t in FEMM else 'lo'} difende nessuno"
                elif fermo is not None and not legali: perche = f"{pezzo(p.piece_type_at(fermo), fermo)} che {'la' if t in FEMM else 'lo'} difende è inchiodat{o(p.piece_type_at(fermo))} al re"
                elif VAL[t] > VAL[p.piece_type_at(m.from_square)]: perche = f"vale più {'del' if p.piece_type_at(m.from_square) not in FEMM | {chess.BISHOP} else 'dell' + chr(39) if p.piece_type_at(m.from_square) == chess.BISHOP else 'della '}{' ' if p.piece_type_at(m.from_square) not in FEMM | {chess.BISHOP} else ''}{NOME[p.piece_type_at(m.from_square)]} che {'la' if t in FEMM else 'lo'} attacca"
                elif att <= dif: perche = "a forza di scambi in quella casa si vince materiale"
                else: perche = f"è attaccat{o(t)} {att} volte e difes{o(t)} {dif}"
                if i == 0: dire = (f"{maiusc(ARTIC[t])}{' avversari' + o(t) if lui else ''} in {chess.square_name(s)} {'era' if lui else 'è'} in presa: {perche}.", "pezzo in presa", i)
                else: dire = (f"Dopo {linea_san(b, pv, i)} resta in presa {pezzo(t, s)}: {perche}.", "pezzo in presa", i)
                # se piu' avanti cade qualcosa di piu' grosso, il motivo vero e' quello
                if solo_presa: return dire
                riserva = riserva or dire
        # 6. pezzo inchiodato o senza case
        for s, t in ber:
            if t not in (chess.KING, chess.PAWN) and s in cadono and q.is_pinned(not io, s):
                return f"{apre}attacca {pezzo(t, s)}, che è inchiodat{o(t)} al re e non può scappare.", "inchiodatura", i
        for s, t in ber:
            if t != chess.KING and s in cadono and (not passa(q) or see(passa(q), s) >= 1) and intrappolato(q, s):
                return f"{apre}intrappola {pezzo(t, s)}: non ha più case sicure.", "pezzo intrappolato", i
        # 7. scacco che costa un pezzo
        if q.is_check() and persi and VAL[persi[0][1]] >= 3 and i + 3 > len(mosse) - 3:
            return f"{apre}dà scacco, e per pararlo cade {ARTIC[persi[0][1]]}.", "scacco intermedio", i
        # 8. minaccia semplice che poi si realizza
        for s, t in ber:
            if t != chess.KING and s in cadono: return f"{apre}attacca {pezzo(t, s)}, che non si salva.", "minaccia non vista", i
        p.push(m)
    return riserva

def origine(x, s):
    """Perche' il mio pezzo in s e' in presa adesso: cosa c'entra la mossa giocata."""
    a, m, nemico = x.dopo, x.mossa, not x.io
    t = a.piece_type_at(s)
    if s == m.to_square: return "L'hai appena portat%s lì." % o(t), "pezzo in presa"
    if m.from_square in x.prima.attackers(x.io, s) and m.to_square not in a.attackers(x.io, s):
        return f"Lo difendeva {ARTIC[x.prima.piece_type_at(m.from_square)]} che hai mosso.".replace("Lo", "La" if t in FEMM else "Lo"), "difesa tolta"
    fermo = passa(x.prima)
    if fermo and x.prima.piece_at(s) and see(fermo, s) >= 1: return f"Era già attaccat{o(t)} prima e andava salvat{o(t)}.", "minaccia ignorata"
    if set(a.attackers(nemico, s)) - set(x.prima.attackers(nemico, s)): return "La tua mossa ha aperto la linea.", "linea aperta"
    return "", "pezzo in presa"

def r_materiale(x):
    """Materiale perso o mancato, con il motivo tattico che lo spiega."""
    if not x.risposta: return []
    gioc, catture, n = bilancio(x.prima, [x.mossa] + x.risposta, x.io)
    best, cat_best, nb = bilancio(x.prima, x.migliore, x.io)
    scarto, cp = best - gioc, perdita(x)
    # Il materiale conta solo se la valutazione lo conferma: spesso e' un sacrificio con compenso,
    # o un regalo che l'avversario non e' obbligato a fare.
    conferma = lambda k: cp is None or cp >= min(250, 50 * k)
    out, r0, a = [], x.risposta[0], x.dopo
    if scarto >= 1 and conferma(scarto) and gioc <= -1:
        persi, presi = scambio(catture, x.io)
        if persi:
            t = tattica(a, x.risposta, n - 1, "io")
            causa, tag = (t[0], t[1]) if t else ("", "tattica")
            if not t and r0.to_square == x.mossa.to_square and x.prima.is_capture(x.mossa): causa, tag = "Chi cattura viene ripreso, e quello che ottieni non basta.", "scambio sbagliato"
            if t and t[1] == "pezzo in presa" and t[2] == 0:
                extra, tag = origine(x, r0.to_square); causa += " " + extra if extra else ""
            # un pedone perso in fondo alla variante non spiega davvero l'errore
            lontano = max(VAL[k] for k in persi) == 1 and (t[2] > 2 if t else n > 4) and (cp or 0) < 250
            out.append(Motivo(tag, (causa + " " if causa else "") + f"{frase_scambio(persi, presi)}: {linea_san(a, x.risposta, max(1, n - 1))}.", not lontano, 36 if lontano else 80 + scarto))
    # un pezzo che la risposta prende subito, anche se la variante poi si complica
    if not any(k.peso >= 70 for k in out) and a.is_capture(r0) and not a.is_en_passant(r0) and conferma(1):
        s, g = r0.to_square, see(a, r0.to_square)
        mio = catturato(x.prima, x.mossa)
        if g - (VAL[mio] if mio else 0) >= 1 or g >= 1 and scarto >= 1:
            t = tattica(a, x.risposta, 1, "io")
            if t:
                extra, tag = origine(x, s)
                out.append(Motivo(tag, f"{t[0]} {extra} {maiusc(rif(a, r0))} {'lo' if a.piece_type_at(s) not in FEMM else 'la'} vince.".replace("  ", " "), True, 72 + g))
    if scarto >= 1 and best >= 1 and conferma(scarto) and (gioc > -2 or not out) and (max(VAL[k] for k in (scambio(cat_best, x.io)[1] or [chess.PAWN])) > 1 or nb <= 5):
        persi, presi = scambio(cat_best, x.io)
        t = tattica(x.prima, x.migliore, nb, "lui")
        if presi and (t and t[2] <= 2 or x.prima.is_capture(x.migliore[0])):
            guad = f"Potevi guadagnare {nomi_pezzi(presi)}" + (f" in cambio di {nomi_pezzi(persi)}" if persi else "")
            out.append(Motivo("occasione mancata", (t[0] + " " if t else "") + f"{guad}: {linea_san(x.prima, x.migliore, nb)}.", True, (90 if best >= 2 and gioc > -2 else 71) + best))
    return out

def articola(p): return {"il": "l ", "la": "lla ", "l'": "ll'"}[ARTIC[p][:2]] + NOME[p]

def r_minaccia(x):
    """La risposta non vince materiale ma attacca qualcosa, e ti costringe a reagire."""
    if not x.risposta: return []
    a, r0 = x.dopo, x.risposta[0]
    q = a.copy(stack=False); q.push(r0)
    ber = [(s, t) for s, t in bersagli(q, r0.to_square) if t != chess.KING and VAL[t] >= (1 if q.is_check() else 3)]
    if not ber: return []
    s, t = ber[0]
    poi = x.risposta[1] if len(x.risposta) > 1 else None
    if a.is_capture(r0) and (poi is None or poi.to_square == r0.to_square or not any(poi.from_square == c for c, _ in ber)): return []
    reagisce = poi is not None and any(poi.from_square == c for c, _ in ber)
    if len(ber) > 1: testo = f"{rif(a, r0)} attacca insieme {elenca([pezzo(k, c) for c, k in ber[:3]])}."
    elif s == x.mossa.to_square: testo = f"{rif(a, r0)} attacca subito {pezzo(t, s)}, che hai appena mosso e devi spostare di nuovo."
    else: testo = f"{rif(a, r0)} attacca {pezzo(t, s)} e ti fa perdere tempo." if reagisce else f"{rif(a, r0)} attacca {pezzo(t, s)}."
    return [Motivo("tempo perso" if s == x.mossa.to_square else "minaccia non vista", testo, reagisce or len(ber) > 1, 47 if reagisce or len(ber) > 1 else 29)]

def r_donna_presto(x):
    b, m = x.prima, x.mossa
    if b.piece_type_at(m.from_square) != chess.QUEEN or b.fullmove_number > 8 or sviluppo(b, x.io) < 3 or b.is_capture(m): return []
    c = x.dopo.copy(stack=False); ancora = None
    dove = m.to_square
    for i, k in enumerate(x.risposta[:8]):
        if k.from_square == dove and i % 2: ancora = i; break
        c.push(k)
    testo = "Porti fuori la donna troppo presto: l'avversario sviluppa i suoi pezzi attaccandola."
    if ancora: testo += f" Infatti deve già muoversi di nuovo: {linea_san(x.dopo, x.risposta, ancora + 1)}."
    return [Motivo("donna fuori presto", testo, bool(ancora), 46)]

def r_centro(x):
    b, m = x.prima, x.migliore[0]
    if b.fullmove_number > 12 or b.piece_type_at(m.from_square) != chess.PAWN or b.is_capture(m): return []
    if m.to_square not in (chess.D4, chess.E4, chess.D5, chess.E5): return []
    d = b.copy(stack=False); d.push(m)
    sotto = [s for s in d.attacks(m.to_square) if d.piece_at(s) and d.color_at(s) != x.io]
    coda = f", attaccando {elenca([pezzo(d.piece_type_at(s), s) for s in sotto])}" if sotto else ""
    return [Motivo("centro", f"Era il momento di giocare al centro con {rif(b, m)}{coda}.", False, 31)]

def r_cambio(x):
    """La migliore era un cambio alla pari che rovina i pedoni avversari, o e' meglio cambiare subito."""
    b, m = x.prima, x.migliore[0]
    if not b.is_capture(m) or b.is_en_passant(m) or len(x.migliore) < 2 or x.migliore[1].to_square != m.to_square: return []
    if abs(VAL[b.piece_type_at(m.to_square)] - VAL[b.piece_type_at(m.from_square)]) > 0 or VAL[b.piece_type_at(m.from_square)] < 3: return []
    d = b.copy(stack=False); d.push(m); d.push(x.migliore[1])
    rotti = len(doppiati(d, not x.io) - doppiati(b, not x.io))
    testo = f"Era meglio cambiare i pezzi: {linea_san(b, x.migliore, 2)}" + (", lasciando all'avversario i pedoni doppiati." if rotti else ".")
    return [Motivo("cambio mancato", testo, bool(rotti), 41 if rotti else 27)]

def r_pedone_indebolito(x):
    """Un pedone perde l'unico sostegno di pedone."""
    if x.prima.piece_type_at(x.mossa.from_square) != chess.PAWN: return []
    out, nemico = [], not x.io
    for s in x.prima.attacks(x.mossa.from_square) & x.prima.pieces(chess.PAWN, x.io):
        if x.dopo.piece_at(s) is None or difeso_da_pedone(x.dopo, s, x.io): continue
        nome = chess.square_name(s)
        testo = f"Il pedone {nome} non è più difeso dal pedone {chess.square_name(x.mossa.from_square)}."
        base = len(x.dopo.attackers(nemico, s))
        prova = None
        for l in x.linee_dopo:
            if chance(x.linee_dopo[0]) - chance(l) > 0.1: continue
            b = x.dopo.copy(stack=False)
            for i, m in enumerate(l["pv"][:7]):
                b.push(m)
                p = b.piece_at(s)
                if b.turn == x.io and (m.to_square == s or p and p.color == x.io and p.piece_type == chess.PAWN and len(b.attackers(nemico, s)) > base):
                    prova = l["pv"][:i + 1]; break
            if prova: break
        if prova: testo += f" {'Il ' + colore(nemico)} può attaccarlo: {linea_san(x.dopo, prova, 7)}."
        out.append(Motivo("pedone indebolito", testo, bool(prova), 45 if prova else 25))
    return out

def r_arrocco_perso(x):
    if x.prima.is_castling(x.mossa) or not x.prima.has_castling_rights(x.io) or x.dopo.has_castling_rights(x.io): return []
    if not x.dopo.pieces(chess.QUEEN, not x.io): return []
    return [Motivo("arrocco perso", "Con questa mossa non puoi più arroccare, e il re resta esposto.", False, 40)]

def r_scudo_re(x):
    p = x.prima.piece_type_at(x.mossa.from_square)
    re = x.prima.king(x.io)
    if p != chess.PAWN or not x.dopo.pieces(chess.QUEEN, not x.io): return []
    fr, rr = chess.square_file(re), chess.square_rank(re)
    if rr != (0 if x.io else 7) or fr in (3, 4): return []
    d = chess.square_rank(x.mossa.from_square) - rr
    if abs(chess.square_file(x.mossa.from_square) - fr) > 1 or abs(d) != 1: return []
    return [Motivo("scudo del re", f"Muovi un pedone che ripara il re in {chess.square_name(re)} e lasci case deboli lì intorno.", False, 38)]

def r_sviluppo(x):
    if x.prima.fullmove_number > 15 or sviluppa(x.prima, x.mossa): return []
    fermi = sviluppo(x.dopo, x.io)
    if fermi < 2: return []
    giocata = -chance(x.linee_dopo[0]) if x.linee_dopo else 0
    altre = [l["pv"][0] for l in x.linee_prima if sviluppa(x.prima, l["pv"][0]) and chance(l) > giocata + 0.05]
    if not altre: return []
    re = " e il re è ancora al centro" if x.dopo.king(x.io) == (chess.E1 if x.io else chess.E8) else ""
    return [Motivo("sviluppo", f"Hai ancora {fermi} pezzi leggeri fermi{re}: era meglio sviluppare, per esempio con {rif(x.prima, altre[0])}.",
                   x.migliore[0] in altre, 24 if x.migliore[0] in altre else 18)]

def r_struttura(x):
    out = []
    nuovi = isolati(x.dopo, x.io) - isolati(x.prima, x.io) - {x.mossa.to_square if x.mossa.from_square in isolati(x.prima, x.io) else -1}
    if nuovi:
        k = ", ".join(sorted(chess.square_name(s) for s in nuovi))
        out.append(Motivo("pedoni isolati", f"Resti con pedoni isolati ({k}), che nessun pedone potrà difendere.", False, 28))
    for f in doppiati(x.dopo, x.io) - doppiati(x.prima, x.io):
        out.append(Motivo("pedoni doppiati", f"Ti ritrovi pedoni doppiati sulla colonna {chess.FILE_NAMES[f]}.", False, 26))
    for s in passati(x.dopo, not x.io) - passati(x.prima, not x.io):
        out.append(Motivo("pedone passato", f"Il pedone avversario in {chess.square_name(s)} diventa passato: nessun tuo pedone può più fermarlo.", False, 36))
    return out

def r_promozione(x):
    b = x.dopo.copy(stack=False)
    for m in x.risposta[:10]:
        if m.promotion and b.turn != x.io:
            subito = m in x.risposta[:3]
            return [Motivo("promozione", f"Il pedone avversario arriva a promozione: {linea_san(x.dopo, x.risposta, 3 if subito else 10)}.", True, 90 if subito else 75)]
        b.push(m)
    return []

def r_re_inseguito(x):
    """Almeno due scacchi nella risposta: il re e' il problema."""
    b, scacchi = x.dopo.copy(stack=False), 0
    for i, m in enumerate(x.risposta[:7]):
        b.push(m)
        if b.turn == x.io and b.is_check(): scacchi += 1
        if scacchi == 2:
            return [Motivo("re esposto", f"Il tuo re finisce sotto una serie di scacchi: {linea_san(x.dopo, x.risposta, i + 1)}.", True, 50)]
    return []

def r_scambi_sotto(x):
    if not x.prima.is_capture(x.mossa) or materiale(x.prima, x.io) > -2: return []
    if VAL[x.prima.piece_type_at(x.mossa.from_square)] < 3 or not x.risposta or x.risposta[0].to_square != x.mossa.to_square: return []
    return [Motivo("scambi in svantaggio", "Sei sotto di materiale: scambiare pezzi di solito aiuta chi è avanti.", False, 32)]

REGOLE = [r_matto, r_materiale, r_promozione, r_minaccia, r_donna_presto, r_pedone_indebolito, r_re_inseguito,
          r_cambio, r_arrocco_perso, r_scudo_re, r_struttura, r_scambi_sotto, r_centro, r_sviluppo]


def situazione(l):
    """La valutazione a parole, per chi muove."""
    if l.get("mate") is not None: return "vinta" if l["mate"] > 0 else "persa"
    c = l["cp"]
    for soglia, nome in ((500, "vinta"), (200, "molto migliore"), (80, "un po' migliore")):
        if c >= soglia: return nome
        if c <= -soglia: return {"vinta": "persa", "molto migliore": "molto peggiore", "un po' migliore": "un po' peggiore"}[nome]
    return "pari"

def conseguenza(x):
    """Cosa cambia in concreto: sempre vero, anche quando manca il perche'."""
    if not x.linee_dopo: return ""
    l = x.linee_dopo[0]
    prima = situazione(x.linee_prima[0])
    dopo = situazione({"cp": None if l["cp"] is None else -l["cp"], "mate": None if l.get("mate") is None else -l["mate"]})
    return f"La tua posizione passa da {prima} a {dopo}." if prima != dopo else f"La tua posizione resta {dopo}, ma perdi terreno."

def spiega(x):
    """I motivi piu' importanti, al massimo tre. Con matto o materiale in gioco il resto e' rumore."""
    motivi = sorted((m for r in REGOLE for m in r(x)), key=lambda m: -m.peso)
    if motivi and motivi[0].peso >= 70: motivi = [m for m in motivi if m.peso >= 70][:2]
    elif any(m.certo and m.peso >= 40 for m in motivi): motivi = [m for m in motivi if m.peso >= 26]
    if not motivi:
        seguito = f" La risposta più forte è {linea_san(x.dopo, x.risposta)}." if x.risposta else ""
        motivi = [Motivo("non chiaro", f"{conseguenza(x)} Non c'è un motivo tattico evidente.{seguito}".strip(), False, 0)]
    return motivi[:3]


def descrivi(b, m):
    """Una frase su cosa fa la mossa, per tutte le mosse."""
    p, io = b.piece_type_at(m.from_square), b.turn
    d = b.copy(stack=False); d.push(m)
    if d.is_checkmate(): return "Scacco matto."
    parti = []
    if b.is_castling(m): parti.append("mette il re al sicuro e attiva la torre")
    if m.promotion: parti.append(f"promuove a {NOME[m.promotion]}")
    preso = catturato(b, m)
    if preso: parti.append(f"cattura {ARTIC[preso]}")
    if d.is_check(): parti.append("dà scacco")
    if not b.is_castling(m) and sviluppa(b, m) and b.fullmove_number <= 20: parti.append("sviluppa un pezzo")
    if b.is_attacked_by(not io, m.from_square) and VAL[p] >= 3 and not preso and not d.is_attacked_by(not io, m.to_square):
        parti.append(f"toglie {ARTIC[p]} da una casa attaccata")
    for s in d.attacks(m.to_square):
        q = d.piece_at(s)
        if q and q.color != io and q.piece_type != chess.KING and (VAL[q.piece_type] > VAL[p] or not d.attackers(not io, s)) and p != chess.KING:
            parti.append(f"attacca {pezzo(q.piece_type, s)}"); break
    if p == chess.PAWN and not parti and m.to_square in (chess.E4, chess.D4, chess.E5, chess.D5): parti.append("occupa il centro")
    if not parti: return ""
    return maiusc((", ".join(parti[:-1]) + " e " if len(parti) > 1 else "") + parti[-1]) + "."
