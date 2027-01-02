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

def r_materiale(x):
    """Perdita di materiale nella variante, con la causa."""
    gioc, catture, n = bilancio(x.prima, [x.mossa] + x.risposta, x.io)
    best, cat_best, nb = bilancio(x.prima, x.migliore, x.io)
    if best - gioc < 1 or not x.risposta: return []
    # Il materiale nella variante conta solo se la valutazione lo conferma: spesso e' un
    # sacrificio con compenso, o un regalo che l'avversario non e' obbligato a fare.
    lp, ld = x.linee_prima[0], x.linee_dopo[0]
    if lp["cp"] is not None and ld["cp"] is not None and lp["cp"] + ld["cp"] < 70 * (best - gioc): return []
    if gioc >= 0 or best >= 1 and gioc > -2:
        if best < 1: return []
        persi, presi = scambio(cat_best, x.io)
        # dal punto di vista di chi guadagna
        if not presi: return []
        testo = f"Potevi guadagnare {nomi_pezzi(presi)}" + (f" per {nomi_pezzi(persi)}" if persi else "")
        return [Motivo("occasione mancata", f"{testo}: {linea_san(x.prima, x.migliore, nb)}.", True, 70 + best)]
    persi, presi = scambio(catture, x.io)
    if not persi: return []
    fine = f"{frase_scambio(persi, presi)}: {linea_san(x.dopo, x.risposta, max(1, n - 1))}."
    causa, tag = causa_tattica(x, catture, persi)
    return [Motivo(tag, (causa + " " if causa else "") + fine, True, 80 + (best - gioc))]

def causa_tattica(x, catture, persi):
    a, r0 = x.dopo, x.risposta[0]
    nemico = not x.io
    dopo_r0 = a.copy(stack=False); dopo_r0.push(r0)
    prese = [m.to_square for lato, _, m in catture if lato == nemico]
    # forchetta: la risposta attacca due bersagli e poi ne prende uno
    attaccante = dopo_r0.piece_at(r0.to_square)
    bersagli = []
    for s in dopo_r0.attacks(r0.to_square):
        p = dopo_r0.piece_at(s)
        if p and p.color == x.io and (p.piece_type == chess.KING or VAL[p.piece_type] > VAL[attaccante.piece_type]
                                      or (VAL[p.piece_type] >= 3 and not dopo_r0.attackers(x.io, s))):
            bersagli.append((s, p.piece_type))
    poi = [m.to_square for m in x.risposta[2:5:2] if m.from_square == r0.to_square]
    if len(bersagli) >= 2 and any(s in poi for s, _ in bersagli):
        el = " e ".join(pezzo(t, s) for s, t in sorted(bersagli, key=lambda k: -(VAL[k[1]] or 99))[:2])
        return f"{rif(a, r0)} è un attacco doppio: colpisce {el}.", "forchetta"
    if a.is_capture(r0) and not a.is_en_passant(r0):
        s, p = r0.to_square, a.piece_type_at(r0.to_square)
        # la causa deve coincidere con cio' che si perde davvero nella variante
        if VAL[p] not in {VAL[t] for t in persi}: return "", "tattica"
        if s == x.mossa.to_square:
            if x.prima.is_capture(x.mossa) and VAL[p] > VAL[catturato(x.prima, x.mossa)]:
                return f"La cattura in {chess.square_name(s)} non funziona: il pezzo viene ripreso.", "scambio sbagliato"
            if not a.attackers(x.io, s): return f"{maiusc(pezzo(p, s))} finisce in presa e nessuno lo difende.".replace("lo difende", "la difende" if p in FEMM else "lo difende"), "pezzo in presa"
            return f"{maiusc(pezzo(p, s))} finisce sotto attacco.", "pezzo in presa"
        if x.mossa.from_square in x.prima.attackers(x.io, s) and x.mossa.to_square not in a.attackers(x.io, s):
            return f"Muovendo {ARTIC[x.prima.piece_type_at(x.mossa.from_square)]} togli una difesa a{articola(p)} in {chess.square_name(s)}.", "difesa tolta"
        if x.prima.attackers(nemico, s):
            if a.is_pinned(x.io, s): return f"{maiusc(pezzo(p, s))} è inchiodat{'a' if p in FEMM else 'o'} al re.", "inchiodatura"
            return f"{maiusc(pezzo(p, s))} era già sotto attacco e la mossa non risolve il problema.", "minaccia ignorata"
        return f"La mossa apre una linea verso {pezzo(p, s)}.", "linea aperta"
    for s in prese:
        p = a.piece_at(s)
        if p and p.color == x.io and VAL[p.piece_type] in {VAL[t] for t in persi}:
            if dopo_r0.is_pinned(x.io, s) : return f"Dopo {rif(a, r0)} {pezzo(p.piece_type, s)} è inchiodat{'a' if p.piece_type in FEMM else 'o'} al re.", "inchiodatura"
            if p.piece_type != chess.PAWN or s in dopo_r0.attacks(r0.to_square):
                return f"Dopo {rif(a, r0)} {pezzo(p.piece_type, s)} è in pericolo.", "minaccia non vista"
    return "", "tattica"

def articola(p): return {"il": "l ", "la": "lla ", "l'": "ll'"}[ARTIC[p][:2]] + NOME[p]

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
                   x.migliore[0] in altre, 42 if x.migliore[0] in altre else 30)]

def r_tempo(x):
    """La risposta attacca con un pezzo di minor valore il pezzo appena mosso."""
    if not x.risposta: return []
    r0, s = x.risposta[0], x.mossa.to_square
    p = x.dopo.piece_type_at(s)
    att = x.dopo.piece_type_at(r0.from_square)
    if p in (chess.PAWN, chess.KING) or x.dopo.is_capture(r0) or VAL[att] >= VAL[p]: return []
    b = x.dopo.copy(stack=False); b.push(r0)
    if s not in b.attacks(r0.to_square): return []
    return [Motivo("tempo perso", f"{rif(x.dopo, r0)} attacca subito {pezzo(p, s)}, che deve muoversi di nuovo.", True, 44)]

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
            return [Motivo("promozione", f"Il pedone avversario arriva a promozione: {linea_san(x.dopo, x.risposta, 10)}.", True, 75)]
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

REGOLE = [r_matto, r_materiale, r_promozione, r_pedone_indebolito, r_tempo, r_re_inseguito, r_sviluppo, r_arrocco_perso,
          r_scudo_re, r_struttura, r_scambi_sotto]


def spiega(x):
    """I motivi più importanti, al massimo tre. Con matto o materiale in gioco il resto è rumore."""
    motivi = sorted((m for r in REGOLE for m in r(x)), key=lambda m: -m.peso)
    if motivi and motivi[0].peso >= 70: motivi = [m for m in motivi if m.peso >= 70][:2]
    if not motivi:
        seguito = f" La risposta più forte è {linea_san(x.dopo, x.risposta)}." if x.risposta else ""
        motivi = [Motivo("non chiaro", "Le regole non trovano un motivo chiaro." + seguito, False, 0)]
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
