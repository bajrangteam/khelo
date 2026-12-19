# ---------------------------------------------------------------------------
# Khelo Chess - rules, a computer opponent, and everything drawn on a canvas
#
# The board is a list of 64 characters. Uppercase is White, lowercase is
# Black, and "." is an empty square. Index 0 is a8 and index 63 is h1, so
# rank and file come straight out of divmod().
# ---------------------------------------------------------------------------

import math
import time
import json
import random

try:
    from js import window
    JS = True
except Exception:
    JS = False

FONT = "system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
SERIF = "Georgia, 'Times New Roman', serif"

WHITE, BLACK = "w", "b"
START = "rnbqkbnr" + "pppppppp" + "." * 32 + "PPPPPPPP" + "RNBQKBNR"

PIECE_VALUE = {"p": 100, "n": 320, "b": 330, "r": 500, "q": 900, "k": 0}

# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------
board = list(START)
turn = "w"
castle = {"K": True, "Q": True, "k": True, "q": True}   # short/long, both sides
ep_square = -1                  # en passant target, -1 for none
halfmove = 0                    # for the fifty move rule
fullmove = 1
history = []                    # for undo: (board, turn, castle, ep, halfmove, fullmove)
move_log = []                   # san-ish text for the strip
captured_by_white = []
captured_by_black = []
last_move = None                # (from, to)
selected = -1
legal_for_selected = []
hint_move = None
result = ""                     # "", "1-0", "0-1", "1/2-1/2"
seen = {}                       # position -> how many times it has happened
ply = 0                         # half-moves played, so a late message can be spotted
result_text = ""

mode = "menu"                   # menu | settings | play
players_mode = "ai"             # ai | two | online
level = 1                       # 1..10, only 1..3 unlocked
player_side = "w"               # w | b | alt
helper_on = True
sounds_on = True
view = "horiz"                  # horiz | vert
theme = 0                       # index into BOARDS
piece_style = 0                 # index into PIECE_SETS
coords_on = True
view_2d = False                 # flat board instead of the 3D one
look_open = False               # the quick look panel, over the board
captured_on = True              # the trays beside the board
material_on = True              # the +N badge
LOOK_ROWS = []                  # (kind, index, x, y, w, h)
look_bpage = 0                  # which page of board colours
look_ppage = 0                  # which page of piece sets
LOOK_PER_PAGE = 6
highlight_last = True
show_moves = True
set_tab = "boards"              # boards | pieces | game
dpr = 1.0
W, H = 900.0, 560.0
t = 0.0

ai_thinking = 0.0
ai_depth = 2
pending_promotion = None        # (from, to) waiting for the player to choose

# clocks (seconds, counted down while it is your turn)
clock = {"w": 600.0, "b": 600.0}
clock_on = False

# ---------------------------------------------------------------------------
# the rules
# ---------------------------------------------------------------------------

def _side(p):
    if p == ".":
        return ""
    return "w" if p.isupper() else "b"


def _owner(p):
    return _side(p)


def _sq(file, rank):
    """file 0-7 is a-h, rank 0-7 is the 8th down to the 1st."""
    return rank * 8 + file


def _filerank(i):
    return i % 8, i // 8


def _disp_rc(sq):
    """
    Row and column as they appear on THIS player's screen.

    The 3D board turns the camera round for the player who has Black. The flat
    board had no such thing, so a guest on the 2D view saw the host's board and
    had to play from the far side.
    """
    f, r = _filerank(sq)
    if _net_on and _net_side == "b":
        return 7 - f, 7 - r
    return f, r


def _on(i):
    return 0 <= i < 64


KNIGHT_STEPS = (-17, -15, -10, -6, 6, 10, 15, 17)
KING_STEPS = (-9, -8, -7, -1, 1, 7, 8, 9)
BISHOP_DIRS = (-9, -7, 7, 9)
ROOK_DIRS = (-8, -1, 1, 8)


# every step, and the file/rank change it is supposed to make. Comparing the
# actual change is the only reliable way to stop a knight wrapping round the
# edge of the board (b1 to h3 is a "knight step" by arithmetic alone).
STEP_DF = {
    -17: (-1, -2), -15: (1, -2), -10: (-2, -1), -6: (2, -1),
    -9: (-1, -1), -8: (0, -1), -7: (1, -1), -1: (-1, 0),
    1: (1, 0), 7: (-1, 1), 8: (0, 1), 9: (1, 1),
    6: (-2, 1), 10: (2, 1), 15: (-1, 2), 17: (1, 2),
}


def _step_ok(i, d):
    """Guard against a step wrapping round the edge of the board."""
    j = i + d
    if not (0 <= j < 64):
        return False
    want = STEP_DF.get(d)
    if want is None:
        return False
    f, r = _filerank(i)
    nf, nr = _filerank(j)
    return (nf - f, nr - r) == want


def _ray(bd, i, dirs, side, out):
    for d in dirs:
        j = i
        while True:
            if not _step_ok(j, d):
                break
            j += d
            if not _on(j):
                break
            p = bd[j]
            if p == ".":
                out.append((i, j, ""))
                continue
            if _side(p) != side:
                out.append((i, j, ""))
            break


def gen_pseudo(bd, side, ep, cast):
    """Every move that follows the movement rules, ignoring check."""
    out = []
    for i, p in enumerate(bd):
        if _side(p) != side:
            continue
        up = -1 if side == "w" else 1        # index grows downward the board
        kind = p.lower()
        f, r = _filerank(i)

        if kind == "p":
            # one forward, two from the start, captures diagonally
            one = i + up * 8
            if _on(one) and bd[one] == ".":
                if r + up == 0 or r + up == 7:
                    for pr in "qrbn":
                        out.append((i, one, pr))
                else:
                    out.append((i, one, ""))
                two = i + up * 16
                if (side == "w" and r == 6) or (side == "b" and r == 1):
                    if _on(two) and bd[two] == ".":
                        out.append((i, two, ""))
            for df in (-1, 1):
                nf = f + df
                if not (0 <= nf < 8):
                    continue
                j = one + df
                if not _on(j):
                    continue
                if bd[j] != "." and _side(bd[j]) != side:
                    if r + up == 0 or r + up == 7:
                        for pr in "qrbn":
                            out.append((i, j, pr))
                    else:
                        out.append((i, j, ""))
                elif j == ep:
                    out.append((i, j, ""))

        elif kind == "n":
            for d in KNIGHT_STEPS:
                if not _step_ok(i, d):
                    continue
                j = i + d
                if _on(j) and _side(bd[j]) != side:
                    out.append((i, j, ""))

        elif kind == "b":
            _ray(bd, i, BISHOP_DIRS, side, out)

        elif kind == "r":
            _ray(bd, i, ROOK_DIRS, side, out)

        elif kind == "q":
            _ray(bd, i, BISHOP_DIRS + ROOK_DIRS, side, out)

        elif kind == "k":
            for d in KING_STEPS:
                if not _step_ok(i, d):
                    continue
                j = i + d
                if _on(j) and _side(bd[j]) != side:
                    out.append((i, j, ""))
            # castling: the king slides two squares, the rook hops over
            if side == "w" and i == 60:
                if cast.get("K") and bd[61] == "." and bd[62] == "." \
                        and bd[63] == "R" and not _attacked(bd, 60, "b") \
                        and not _attacked(bd, 61, "b") and not _attacked(bd, 62, "b"):
                    out.append((60, 62, ""))
                if cast.get("Q") and bd[59] == "." and bd[58] == "." and bd[57] == "." \
                        and bd[56] == "R" and not _attacked(bd, 60, "b") \
                        and not _attacked(bd, 59, "b") and not _attacked(bd, 58, "b"):
                    out.append((60, 58, ""))
            if side == "b" and i == 4:
                if cast.get("k") and bd[5] == "." and bd[6] == "." \
                        and bd[7] == "r" and not _attacked(bd, 4, "w") \
                        and not _attacked(bd, 5, "w") and not _attacked(bd, 6, "w"):
                    out.append((4, 6, ""))
                if cast.get("q") and bd[3] == "." and bd[2] == "." and bd[1] == "." \
                        and bd[0] == "r" and not _attacked(bd, 4, "w") \
                        and not _attacked(bd, 3, "w") and not _attacked(bd, 2, "w"):
                    out.append((4, 2, ""))
    return out


def _attacked(bd, sq, by):
    """Is `sq` attacked by side `by`? Used for check and castling."""
    f, r = _filerank(sq)
    # pawns
    up = 1 if by == "w" else -1        # a white pawn attacks upward
    for df in (-1, 1):
        nf, nr = f + df, r + up
        if 0 <= nf < 8 and 0 <= nr < 8:
            p = bd[_sq(nf, nr)]
            if p != "." and _side(p) == by and p.lower() == "p":
                return True
    # knights
    for d in KNIGHT_STEPS:
        if not _step_ok(sq, d):
            continue
        j = sq + d
        if _on(j):
            p = bd[j]
            if p != "." and _side(p) == by and p.lower() == "n":
                return True
    # king
    for d in KING_STEPS:
        if not _step_ok(sq, d):
            continue
        j = sq + d
        if _on(j):
            p = bd[j]
            if p != "." and _side(p) == by and p.lower() == "k":
                return True
    # sliding pieces
    for dirs, kinds in ((BISHOP_DIRS, "bq"), (ROOK_DIRS, "rq")):
        for d in dirs:
            j = sq
            while True:
                if not _step_ok(j, d):
                    break
                j += d
                if not _on(j):
                    break
                p = bd[j]
                if p == ".":
                    continue
                if _side(p) == by and p.lower() in kinds:
                    return True
                break
    return False


def king_square(bd, side):
    want = "K" if side == "w" else "k"
    for i, p in enumerate(bd):
        if p == want:
            return i
    return -1


def in_check(bd, side):
    k = king_square(bd, side)
    if k < 0:
        return False
    return _attacked(bd, k, "b" if side == "w" else "w")


def make(bd, mv, ep, cast):
    """Return (new board, new ep, new castling rights) without touching state."""
    frm, to, promo = mv
    b = list(bd)
    p = b[frm]
    side = _side(p)
    kind = p.lower()

    b[frm] = "."
    new_ep = -1

    # en passant capture
    if kind == "p" and to == ep and b[to] == ".":
        cap_sq = to + (8 if side == "w" else -8)
        b[cap_sq] = "."

    # castling moves the rook too
    if kind == "k" and abs(to - frm) == 2:
        if to > frm:
            b[to - 1] = b[to + 1]
            b[to + 1] = "."
        else:
            b[to + 1] = b[to - 2]
            b[to - 2] = "."

    # a pawn that moves two squares offers en passant next move
    if kind == "p" and abs(to - frm) == 16:
        new_ep = (frm + to) // 2

    b[to] = (p.upper() if side == "w" else p.lower()) if promo else p
    if promo:
        b[to] = promo.upper() if side == "w" else promo.lower()

    nc = dict(cast)
    if kind == "k":
        if side == "w":
            nc["K"] = nc["Q"] = False
        else:
            nc["k"] = nc["q"] = False
    if frm == 63 or to == 63:
        nc["K"] = False
    if frm == 56 or to == 56:
        nc["Q"] = False
    if frm == 7 or to == 7:
        nc["k"] = False
    if frm == 0 or to == 0:
        nc["q"] = False
    return b, new_ep, nc


def legal_moves(bd, side, ep, cast):
    out = []
    for mv in gen_pseudo(bd, side, ep, cast):
        nb, _, _ = make(bd, mv, ep, cast)
        if not in_check(nb, side):
            out.append(mv)
    return out


# ---------------------------------------------------------------------------
# playing a move
# ---------------------------------------------------------------------------

def _notate(bd, mv, side, ep, cast):
    """A short human note for the move strip: Nf3, exd5, O-O, e8=Q."""
    frm, to, promo = mv
    p = bd[frm]
    kind = p.lower()
    cap = bd[to] != "." or (kind == "p" and to == ep)
    if kind == "k" and abs(to - frm) == 2:
        return "O-O" if to > frm else "O-O-O"
    files = "abcdefgh"
    ff, fr = _filerank(frm)
    tf, tr = _filerank(to)
    dst = files[tf] + str(8 - tr)
    if kind == "p":
        s = (files[ff] + "x" if cap else "") + dst
        if promo:
            s += "=" + promo.upper()
        return s
    return kind.upper() + ("x" if cap else "") + dst


def apply_move(mv):
    """Play a move on the live board and record everything for undo."""
    global board, turn, castle, ep_square, halfmove, fullmove, result, result_text
    global last_move, captured_by_white, captured_by_black, selected, legal_for_selected
    global hint_move, ply

    ply += 1
    frm, to, promo = mv
    p = board[frm]
    side = _side(p)
    kind = p.lower()

    note = _notate(board, mv, side, ep_square, castle)

    # a capture, including en passant
    taken = board[to]
    if kind == "p" and to == ep_square and board[to] == ".":
        taken = board[to + (8 if side == "w" else -8)]
    history.append((list(board), turn, dict(castle), ep_square, halfmove, fullmove,
                    list(move_log), list(captured_by_white), list(captured_by_black),
                    last_move, result, result_text))

    # recorded AFTER the snapshot, or undo would restore the list with the
    # capture still in it
    if taken != ".":
        if side == "w":
            captured_by_white.append(taken.lower())
        else:
            captured_by_black.append(taken.upper())

    nb, nep, ncast = make(board, mv, ep_square, castle)
    board = nb
    ep_square = nep
    castle = ncast

    if kind == "p" or taken != ".":
        halfmove = 0
    else:
        halfmove += 1
    if side == "b":
        fullmove += 1

    last_move = (frm, to)
    move_log.append(note)
    selected = -1
    legal_for_selected = []
    hint_move = None

    turn = "b" if turn == "w" else "w"
    _check_result()
    return note


def _check_result():
    global result, result_text, seen
    if result:
        return
    side = turn
    moves = legal_moves(board, side, ep_square, castle)
    if not moves:
        if in_check(board, side):
            result = "0-1" if side == "w" else "1-0"
            result_text = ("Checkmate - White wins" if result == "1-0"
                           else "Checkmate - Black wins")
        else:
            result = "1/2-1/2"
            result_text = "Stalemate - a draw"
        return
    if halfmove >= 100:
        result = "1/2-1/2"
        result_text = "Draw - fifty moves without a capture"
        return
    # not enough material to force a mate
    if insufficient(board):
        result = "1/2-1/2"
        result_text = "Draw - not enough pieces left"
        return
    # the same position three times is a draw
    key = _position_key()
    seen[key] = seen.get(key, 0) + 1
    if seen[key] >= 3:
        result = "1/2-1/2"
        result_text = "Draw - the same position three times"


def insufficient(bd):
    """
    True when neither side can force a mate. Covers the cases the rules name:
    bare kings, a single minor piece, two knights, and bishops that all stand
    on one colour (they can never cover both).
    """
    # judge each side on its own. Pooling both sides made K+N vs K+N an
    # instant draw, and the same for two bishops on one colour split across
    # the board.
    def side_cannot_mate(white):
        minor = []
        for i, p in enumerate(bd):
            if p == "." or p.lower() == "k":
                continue
            if p.isupper() != white:
                continue
            if p.lower() in ("r", "q", "p"):
                return False      # a rook, a queen or a pawn can mate
            minor.append((p.lower(), i))
        if not minor:
            return True           # a bare king
        if len(minor) == 1:
            return True           # K + one minor
        if all(m == "n" for m, _ in minor) and len(minor) == 2:
            return True           # two knights cannot force a mate
        if all(m == "b" for m, _ in minor):
            colours = set(((i % 8) + (i // 8)) % 2 for _, i in minor)
            return len(colours) == 1
        return False
    return side_cannot_mate(True) and side_cannot_mate(False)


def _position_key():
    """The board, the side to move, the rights and the en passant square."""
    return "".join(board) + turn + "".join(
        k for k in "KQkq" if castle.get(k)) + str(ep_square)


def undo():
    global board, turn, castle, ep_square, halfmove, fullmove, result, result_text
    global last_move, move_log, captured_by_white, captured_by_black, selected
    global legal_for_selected, hint_move
    if not history:
        return False
    (board, turn, castle, ep_square, halfmove, fullmove,
     move_log, captured_by_white, captured_by_black, last_move, result,
     result_text) = history.pop()
    globals()["ply"] = max(0, ply - 1)
    selected = -1
    legal_for_selected = []
    hint_move = None
    return True


def reset(side="w", lvl=1, vs="ai"):
    global board, turn, castle, ep_square, halfmove, fullmove, history, move_log
    global captured_by_white, captured_by_black, last_move, result, result_text
    global selected, legal_for_selected, hint_move, level, players_mode, player_side
    global clock, pending_promotion, ai_thinking

    board = list(START)
    turn = "w"
    castle = {"K": True, "Q": True, "k": True, "q": True}
    ep_square = -1
    halfmove = 0
    fullmove = 1
    history = []
    move_log = []
    captured_by_white = []
    captured_by_black = []
    last_move = None
    result = ""
    result_text = ""
    seen.clear()
    seen[_position_key()] = 1
    globals()["ply"] = 0
    selected = -1
    legal_for_selected = []
    hint_move = None
    pending_promotion = None
    ai_thinking = 0.0
    level = max(1, min(10, int(lvl)))
    players_mode = vs
    player_side = side
    clock = {"w": 600.0, "b": 600.0}


# ---------------------------------------------------------------------------
# the opponent
# ---------------------------------------------------------------------------

PST_PAWN = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
]
PST_KNIGHT = [
   -50,-40,-30,-30,-30,-30,-40,-50,
   -40,-20,  0,  0,  0,  0,-20,-40,
   -30,  0, 10, 15, 15, 10,  0,-30,
   -30,  5, 15, 20, 20, 15,  5,-30,
   -30,  0, 15, 20, 20, 15,  0,-30,
   -30,  5, 10, 15, 15, 10,  5,-30,
   -40,-20,  0,  5,  5,  0,-20,-40,
   -50,-40,-30,-30,-30,-30,-40,-50,
]
PST_BISHOP = [
   -20,-10,-10,-10,-10,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5, 10, 10,  5,  0,-10,
   -10,  5,  5, 10, 10,  5,  5,-10,
   -10,  0, 10, 10, 10, 10,  0,-10,
   -10, 10, 10, 10, 10, 10, 10,-10,
   -10,  5,  0,  0,  0,  0,  5,-10,
   -20,-10,-10,-10,-10,-10,-10,-20,
]
PST_ROOK = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0,
]
PST_QUEEN = [
   -20,-10,-10, -5, -5,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5,  5,  5,  5,  0,-10,
    -5,  0,  5,  5,  5,  5,  0, -5,
     0,  0,  5,  5,  5,  5,  0, -5,
   -10,  5,  5,  5,  5,  5,  0,-10,
   -10,  0,  5,  0,  0,  0,  0,-10,
   -20,-10,-10, -5, -5,-10,-10,-20,
]
PST_KING = [
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -20,-30,-30,-40,-40,-30,-30,-20,
   -10,-20,-20,-20,-20,-20,-20,-10,
    20, 20,  0,  0,  0,  0, 20, 20,
    20, 30, 10,  0,  0, 10, 30, 20,
]
PST = {"p": PST_PAWN, "n": PST_KNIGHT, "b": PST_BISHOP,
       "r": PST_ROOK, "q": PST_QUEEN, "k": PST_KING}


def evaluate(bd):
    """Positive is good for White."""
    score = 0
    for i, p in enumerate(bd):
        if p == ".":
            continue
        kind = p.lower()
        v = PIECE_VALUE[kind]
        # the tables are written from White's side; Black reads them mirrored
        idx = i if p.isupper() else 63 - i
        v += PST[kind][idx]
        score += v if p.isupper() else -v
    return score


_nodes = [0]


_search_deadline = [0.0]


def _search(bd, side, ep, cast, depth, alpha, beta):
    _nodes[0] += 1
    # a node cap cannot keep the page responsive here: depth 3 only needs about
    # 5,800 nodes, so 120,000 never fired and the search ran to the end. What
    # actually bounds the wait is a clock.
    if _nodes[0] % 64 == 0 and _search_deadline[0] and time.time() > _search_deadline[0]:
        return evaluate(bd)
    if depth <= 0:
        return evaluate(bd)

    moves = legal_moves(bd, side, ep, cast)
    if not moves:
        if in_check(bd, side):
            return -30000 + (10 - depth) if side == "w" else 30000 - (10 - depth)
        return 0

    # try captures first - it makes the pruning far more effective
    moves.sort(key=lambda m: (bd[m[1]] != ".") or (bd[m[0]].lower() == "p" and m[1] == ep),
               reverse=True)

    if side == "w":
        best = -99999
        for mv in moves:
            nb, nep, nc = make(bd, mv, ep, cast)
            best = max(best, _search(nb, "b", nep, nc, depth - 1, alpha, beta))
            alpha = max(alpha, best)
            if beta <= alpha:
                break
        return best
    best = 99999
    for mv in moves:
        nb, nep, nc = make(bd, mv, ep, cast)
        best = min(best, _search(nb, "w", nep, nc, depth - 1, alpha, beta))
        beta = min(beta, best)
        if beta <= alpha:
            break
    return best


def best_move(side, depth):
    """Pick a move. Level 1 is deliberately weak so a beginner can win."""
    global _nodes
    moves = legal_moves(board, side, ep_square, castle)
    if not moves:
        return None

    if depth <= 1:
        # beginner: mostly sensible, sometimes careless
        scored = []
        for mv in moves:
            nb, nep, nc = make(board, mv, ep_square, castle)
            s = evaluate(nb)
            scored.append((s if side == "w" else -s, mv))
        scored.sort(reverse=True)
        top = scored[:max(1, len(scored) // 3)]
        return random.choice(top)[1]

    _nodes[0] = 0
    # 220 ms of thinking is invisible on a phone and keeps the page alive;
    # Pyodide is 3-10x slower than CPython, so this is the only safe bound
    _search_deadline[0] = time.time() + 0.22
    best, best_mv = (99999 if side == "b" else -99999), None
    ordered = sorted(moves, key=lambda m: (board[m[1]] != "."), reverse=True)
    for mv in ordered:
        nb, nep, nc = make(board, mv, ep_square, castle)
        s = _search(nb, "b" if side == "w" else "w", nep, nc, depth - 1, -99999, 99999)
        if side == "w":
            if s > best:
                best, best_mv = s, mv
        else:
            if s < best:
                best, best_mv = s, mv
    return best_mv or moves[0]


def depth_for(lvl):
    return {1: 1, 2: 2, 3: 3}.get(lvl, 3)


# ---------------------------------------------------------------------------
# layout - everything is measured from these, so the board fits any screen
# ---------------------------------------------------------------------------
# Board designs, the way a chess site offers a shelf of them.
BOARDS = [
    # name, the two square colours, the frame, and the material it is made of
    {"name": "Classic",  "light": "#f7f5ea", "dark": "#3f6340", "frame": "#4a3524", "mat": "wood"},
    {"name": "Walnut",   "light": "#f6efe1", "dark": "#7d5230", "frame": "#5d3f22", "mat": "wood"},
    {"name": "Green",    "light": "#f6f4e8", "dark": "#456f45", "frame": "#35562f", "mat": "felt"},
    {"name": "Blue",     "light": "#dee3e6", "dark": "#8ca2ad", "frame": "#4a5c66", "mat": "marble"},
    {"name": "Marble",   "light": "#eef0f2", "dark": "#8b949e", "frame": "#5c646c", "mat": "marble"},
    {"name": "Night",    "light": "#4a4f57", "dark": "#2b2f35", "frame": "#1a1d21", "mat": "slate"},
    {"name": "Ice",      "light": "#eaf4ff", "dark": "#7fa8c9", "frame": "#4f7590", "mat": "glass"},
    {"name": "Coffee",   "light": "#f7f2e7", "dark": "#6d5236", "frame": "#4a3626", "mat": "wood"},
    {"name": "Coral",    "light": "#f6e7e0", "dark": "#c98b7a", "frame": "#7a4a3e", "mat": "leather"},
    {"name": "Olive",    "light": "#f7f5e9", "dark": "#7d7d42", "frame": "#5a5a2a", "mat": "wood"},
    {"name": "Lilac",    "light": "#e8e4f0", "dark": "#8a7aa8", "frame": "#554a6a", "mat": "marble"},
    {"name": "Sand",     "light": "#fbf7ef", "dark": "#a8905f", "frame": "#6b5a3e", "mat": "wood"},
]

# Piece sets. The 3D ones are material recipes for the real models; the 2D
# ones are drawn flat. The order must match PIECE_SETS in board3d.js.
PIECE_SETS = [
    # --- three dimensional ---
    {"name": "Wood",     "kind": "3d", "w": "#d7b985", "b": "#3d2a1c"},
    {"name": "Staunton", "kind": "3d", "w": "#efe6d2", "b": "#2a2119"},
    {"name": "Marble",   "kind": "3d", "w": "#e8e9ec", "b": "#2b2f36"},
    {"name": "Plastic",  "kind": "3d", "w": "#f6f7f4", "b": "#1b1e22"},
    {"name": "Gold",     "kind": "3d", "w": "#d9b44a", "b": "#4a3a22"},
    {"name": "Slate",    "kind": "3d", "w": "#b9c2cc", "b": "#30363d"},
    {"name": "Ivory",    "kind": "3d", "w": "#f3e9d2", "b": "#6b3f2a"},
    {"name": "Rosewood", "kind": "3d", "w": "#e6c9a8", "b": "#5a2320"},
    # --- flat ---
    {"name": "Solid",    "kind": "2d", "w": "#f4e3c0", "b": "#1a1c20"},
    {"name": "Outline",  "kind": "2d", "w": "#f7ead0", "b": "#20242a"},
    {"name": "Bold",     "kind": "2d", "w": "#f2ddb4", "b": "#141619"},
    {"name": "Mono",     "kind": "2d", "w": "#e4d8c2", "b": "#33363b"},
    {"name": "Shadow",   "kind": "2d", "w": "#f6e7c8", "b": "#181b1f"},
    {"name": "Pixel",    "kind": "2d", "w": "#f0e2c2", "b": "#23262b"},
    {"name": "Letter",   "kind": "2d", "w": "#f2e4c4", "b": "#1d2024"},
    {"name": "Shapes",   "kind": "2d", "w": "#efe0bd", "b": "#22252a"},
    {"name": "Papercut", "kind": "2d", "w": "#f6e9cc", "b": "#26292e"},
    {"name": "Neon",     "kind": "2d", "w": "#eafff4", "b": "#0f1620"},
]

PIECE_SWATCH = [(x["w"], x["b"]) for x in PIECE_SETS]

# kept so older code that asks for a theme still works
THEMES = [{"name": b["name"], "light": b["light"], "dark": b["dark"],
           "edge": b["frame"], "board": b["frame"],
           "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"} for b in BOARDS]

CELL = 60.0
BX, BY = 40.0, 40.0
BOARD = 480.0
BH = 480.0              # how tall the board looks once it is tipped away
PORTRAIT = False
UI = 1.0
canvas = None
ctx = None
_board_cache = None
_board_key = None

BTN_UNDO = (0, 0, 0, 0)
BTN_HINT = (0, 0, 0, 0)
BTN_MENU = (0, 0, 0, 0)
BTN_RESTART = (0, 0, 0, 0)
BTN_BACK = (0, 0, 0, 0)
MENU_SLOTS = []          # (x, y, w, h, level)
BTN_PLAY = (0, 0, 0, 0)
BTN_SETTINGS = (0, 0, 0, 0)
BTN_TWO = (0, 0, 0, 0)
BTN_ROOM = (0, 0, 0, 0)
BTN_EXIT = (0, 0, 0, 0)
BTN_LOOK = (0, 0, 0, 0)
SET_ROWS = []            # (key, x, y, w, h, value)
PROMO_RECTS = []         # (piece, x, y, w, h)


def set_size(w, h):
    global W, H, CELL, BX, BY, BOARD, PORTRAIT, UI
    W, H = float(w), float(h)
    PORTRAIT = H > W * 1.05
    if PORTRAIT:
        # board across the top, controls underneath
        BOARD = min(W - 18.0, H * 0.68)
        CELL = BOARD / 8.0
        BX = (W - BOARD) / 2.0
        # centre it in the space above the buttons, so the empty table is
        # shared between the top and the bottom instead of all at one end
        _bh = BOARD * 1.34
        BY = max(34.0, (H - 76.0 - _bh) * 0.46)
    else:
        # room above and below for the captured pieces and the status line
        BOARD = min(H - 132.0, W * 0.60)
        CELL = BOARD / 8.0
        BX = (W - BOARD) / 2.0 - 10.0 * (W / 1000.0)
        BY = (H - BOARD) / 2.0 + 4.0
    UI = max(0.75, min(1.5, min(W, H) / 560.0))
    _build_projection()


def set_dpr(d):
    global dpr
    dpr = float(d)


def set_theme(i):
    global theme
    theme = max(0, min(len(THEMES) - 1, int(i)))


def set_view(v):
    global view
    view = "vert" if v == "vert" else "horiz"


def set_sounds(b):
    global sounds_on
    sounds_on = bool(b)


def set_helper(b):
    global helper_on
    helper_on = bool(b)


def set_side(s):
    global player_side
    player_side = s if s in ("w", "b", "alt") else "w"


# ---------------------------------------------------------------------------
# small drawing helpers
# ---------------------------------------------------------------------------

def _rr(x, y, w, h, r, fill=None, stroke=None, lw=1.0):
    ctx.beginPath()
    r = min(r, w / 2, h / 2)
    ctx.moveTo(x + r, y)
    ctx.arcTo(x + w, y, x + w, y + h, r)
    ctx.arcTo(x + w, y + h, x, y + h, r)
    ctx.arcTo(x, y + h, x, y, r)
    ctx.arcTo(x, y, x + w, y, r)
    ctx.closePath()
    if fill:
        ctx.fillStyle = fill
        ctx.fill()
    if stroke:
        ctx.strokeStyle = stroke
        ctx.lineWidth = lw
        ctx.stroke()


def _txt(s, x, y, size, colour, align="center", weight="600", font=FONT, baseline=None):
    ctx.font = "%s %dpx %s" % (weight, max(7, int(size)), font)
    ctx.fillStyle = colour
    ctx.textAlign = align
    ctx.textBaseline = baseline or "middle"
    ctx.fillText(s, x, y)


def _theme():
    return THEMES[max(0, min(len(THEMES) - 1, theme))]


# The board is not looked at from straight above: it is tipped away, so the
# far edge is smaller and higher, the way a real board looks on a table.
PERSP = 0.26            # how much the far edge shrinks
_FAR = 1.0 / (1.0 + PERSP)


def _vscale(v):
    """How wide the board is at depth v (0 = far edge, 1 = near edge)."""
    return 1.0 / (1.0 + PERSP * (1.0 - v))


_BAND_Y = []            # y of the 9 rank boundaries, far to near
_BAND_W = []            # half width at each boundary


def _build_projection():
    global _BAND_Y, _BAND_W, BH
    _BAND_Y = []
    _BAND_W = []
    steps = 24
    # integrate the scale down the board, so the rows get taller as they
    # come closer, which is what makes it read as a tilted surface
    total = 0.0
    samples = []
    for i in range(9):
        v = i / 8.0
        samples.append(_vscale(v))
    for i in range(9):
        _BAND_W.append(BOARD * 0.5 * samples[i])
    VERT = 1.34 if PORTRAIT else 0.80
    BH = BOARD * VERT
    acc = 0.0
    _BAND_Y.append(BY)
    for r in range(8):
        v0, v1 = r / 8.0, (r + 1) / 8.0
        h = 0.0
        for k in range(steps):
            v = v0 + (v1 - v0) * (k + 0.5) / steps
            h += _vscale(v) * (v1 - v0) / steps
        acc += h
        _BAND_Y.append(BY + acc * BH)
    # normalise so the board ends exactly at BY + BH
    span = _BAND_Y[-1] - BY
    if span > 0:
        k = BH / span
        _BAND_Y = [BY + (y - BY) * k for y in _BAND_Y]


def _band(r):
    """y range and half width of rank r (0 = the far rank)."""
    return _BAND_Y[r], _BAND_Y[r + 1], _BAND_W[r], _BAND_W[r + 1]


def _b3():
    """The 3D board module, when the page has one."""
    if not JS:
        return None
    try:
        return getattr(window, "kheloBoard3D", None)
    except Exception:
        return None


def _hex(c):
    """'#ebecd0' -> 0xebecd0."""
    try:
        return int(str(c).lstrip("#"), 16)
    except Exception:
        return 0xebecd0


def _apply_flip():
    """
    Whose pieces are at the bottom.

    White sits at the bottom unless you are playing Black in a room - then the
    board turns round so your own pieces are nearest you, which is how a board
    is meant to look from your side of the table.
    """
    b3 = _b3()
    if b3 is None:
        return
    try:
        b3.setFlipped(bool(_net_on and _net_side == "b"))
    except Exception:
        pass


def _apply_look():
    """Tell the 3D board which colours and which piece set to use."""
    _apply_flip()
    b3 = _b3()
    if b3 is None:
        return
    try:
        b = BOARDS[max(0, min(len(BOARDS) - 1, theme))]
        b3.setLook(_hex(b["light"]), _hex(b["dark"]), _hex(b["frame"]),
                   piece_style, coords_on, b.get("mat", "wood"))
    except Exception:
        pass


def _board_image():
    """The rendered board for the current position, or None."""
    b3 = _b3()
    if b3 is None:
        return None
    try:
        key = "".join(board) + "|%d|%d|%d" % (theme, piece_style, int(coords_on))
        return b3.render("".join(board), key)
    except Exception:
        return None


def _quad(sq):
    """The four screen corners of a square."""
    b3 = _b3()
    if b3 is not None:
        try:
            q = b3.quad(sq)
            if q is not None:
                return [(float(p[0]), float(p[1])) for p in q.to_py()]
        except Exception:
            pass
    return []


def _piece_pos(sq):
    """Kept for the tests: where a piece sits, from the projected square."""
    pts = _quad(sq)
    if not pts:
        # the same geometry the hit test uses, or a tap lands on the wrong
        # square the moment the 3D board is not there
        f, r = _filerank(sq)
        x0, y0, size, cell = _flat_geometry()
        return x0 + (f + 0.5) * cell, y0 + (r + 0.5) * cell, cell
    cx = sum(p[0] for p in pts) / 4.0
    cy = sum(p[1] for p in pts) / 4.0
    h = max(p[1] for p in pts) - min(p[1] for p in pts)
    return cx, cy, h


def _flat_geometry():
    """Where the flat board sits, for the 2D view and as a fallback."""
    size = min(W - 40, H - 150)
    cell = size / 8.0
    x0 = (W - size) / 2.0
    y0 = max(30.0, (H - size) / 2.0 - 20.0)
    return x0, y0, size, cell


def _sq_at(x, y):
    """Which square is under a finger."""
    if view_2d or _b3() is None:
        x0, y0, size, cell = _flat_geometry()
        f = int((x - x0) // cell)
        r = int((y - y0) // cell)
        if 0 <= f < 8 and 0 <= r < 8:
            if _net_on and _net_side == "b":
                f, r = 7 - f, 7 - r
            return r * 8 + f
        return -1
    b3 = _b3()
    if b3 is not None:
        try:
            return int(b3.squareAt(x, y))
        except Exception:
            pass
    return -1


def _hit(rect, x, y):
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


# ---------------------------------------------------------------------------
# the pieces, drawn as shapes so they stay sharp at any size
# ---------------------------------------------------------------------------

def _piece_colours(p):
    """(face, face_dark, outline) for a piece."""
    if p.isupper():
        return ("#fdfaf3", "#d6c9ae", "#3a2f18")
    return ("#4e535c", "#1d2126", "#08090b")


def _shadow(cx, cy, r, ry):
    """A soft shadow under a piece, so it sits on the board."""
    ctx.save()
    grd = ctx.createRadialGradient(cx, cy, r * 0.1, cx, cy, r)
    grd.addColorStop(0, "rgba(0,0,0,0.42)")
    grd.addColorStop(0.65, "rgba(0,0,0,0.22)")
    grd.addColorStop(1, "rgba(0,0,0,0)")
    ctx.fillStyle = grd
    ctx.beginPath()
    ctx.ellipse(cx, cy, r, ry, 0, 0, 6.2832)
    ctx.fill()
    ctx.restore()


# How big the piece picture is drawn, and where the piece's foot sits inside
# it. Both come from the camera in pieces3d.js.
PIECE_IMG = 1.30
PIECE_BASE = 0.888


def _piece_image(p):
    """The rendered 3D piece for this character, or None."""
    if not JS:
        return None
    try:
        fn = getattr(window, "kheloPieceImage", None)
        if fn is None:
            return None
        return fn("w" if p.isupper() else "b", p.lower())
    except Exception:
        return None


def _draw_piece(p, cx, cy, s):
    """
    Draw one piece. `s` is the square size; the piece is drawn to about
    three quarters of it, sitting on a small base, the way a real set does.
    """
    img = _piece_image(p)
    if img is not None:
        # Every piece is rendered at the same world scale, so they are all
        # drawn at the same picture size and lined up by their BASE. That is
        # what makes a pawn half the height of a king, as it should be.
        sz = s * PIECE_IMG
        top = cy + s * 0.40 - PIECE_BASE * sz
        _shadow(cx, cy + s * 0.40, s * 0.40, s * 0.10)
        try:
            ctx.save()
            ctx.shadowColor = "rgba(24,14,5,0.50)"
            ctx.shadowBlur = s * 0.055
            ctx.shadowOffsetY = s * 0.010
            ctx.drawImage(img, cx - sz * 0.5, top, sz, sz)
            ctx.restore()
            return
        except Exception:
            ctx.restore()
            pass

    face, face_dark, line = _piece_colours(p)
    k = p.lower()
    u = s * 0.80

    _shadow(cx, cy + u * 0.52, u * 0.50, u * 0.13)

    ctx.save()
    ctx.translate(cx, cy + u * 0.04)
    ctx.lineJoin = "round"
    ctx.lineCap = "round"
    ctx.lineWidth = max(1.3, s * 0.032)
    ctx.strokeStyle = line

    # a gentle top-left to bottom-right gradient gives the body some depth
    grd = ctx.createLinearGradient(-u * 0.5, -u * 0.6, u * 0.5, u * 0.6)
    grd.addColorStop(0, face)
    grd.addColorStop(1, face_dark)
    ctx.fillStyle = grd

    def shape(fn, fill=True):
        ctx.beginPath()
        fn()
        ctx.closePath()
        if fill:
            ctx.fillStyle = grd
            ctx.fill()
        ctx.stroke()

    if k == "p":
        _pawn(shape, u, grd)
    elif k == "r":
        _rook(shape, u)
    elif k == "n":
        _knight(shape, u)
    elif k == "b":
        _bishop(shape, u)
    elif k == "q":
        _queen(shape, u, line)
    else:
        _king(shape, u, line)

    ctx.restore()


def _base(shape, u, w=0.40):
    """The little plinth every piece stands on."""
    shape(lambda: (
        ctx.moveTo(-u * w, u * 0.52),
        ctx.lineTo(u * w, u * 0.52),
        ctx.lineTo(u * (w + 0.04), u * 0.62),
        ctx.lineTo(-u * (w + 0.04), u * 0.62),
    ))


def _pawn(shape, u, grd):
    # body: a bell that narrows into a collar
    shape(lambda: (
        ctx.moveTo(-u * 0.34, u * 0.46),
        ctx.quadraticCurveTo(-u * 0.20, u * 0.30, -u * 0.16, u * 0.10),
        ctx.lineTo(-u * 0.24, u * 0.02),
        ctx.quadraticCurveTo(-u * 0.10, -u * 0.06, -u * 0.11, -u * 0.14),
        ctx.quadraticCurveTo(-u * 0.11, -u * 0.26, 0, -u * 0.26),
        ctx.quadraticCurveTo(u * 0.11, -u * 0.26, u * 0.11, -u * 0.14),
        ctx.quadraticCurveTo(u * 0.10, -u * 0.06, u * 0.24, u * 0.02),
        ctx.lineTo(u * 0.16, u * 0.10),
        ctx.quadraticCurveTo(u * 0.20, u * 0.30, u * 0.34, u * 0.46),
    ))
    _base(shape, u, 0.36)
    # the head sits above the collar
    ctx.beginPath()
    ctx.arc(0, -u * 0.30, u * 0.155, 0, 6.2832)
    ctx.fillStyle = grd
    ctx.fill()
    ctx.stroke()


def _rook(shape, u):
    shape(lambda: (
        # body
        ctx.moveTo(-u * 0.30, u * 0.46),
        ctx.lineTo(-u * 0.24, u * 0.06),
        ctx.lineTo(-u * 0.27, -u * 0.06),
        # top with three merlons
        ctx.lineTo(-u * 0.32, -u * 0.06),
        ctx.lineTo(-u * 0.32, -u * 0.30),
        ctx.lineTo(-u * 0.18, -u * 0.30),
        ctx.lineTo(-u * 0.18, -u * 0.18),
        ctx.lineTo(-u * 0.06, -u * 0.18),
        ctx.lineTo(-u * 0.06, -u * 0.30),
        ctx.lineTo(u * 0.06, -u * 0.30),
        ctx.lineTo(u * 0.06, -u * 0.18),
        ctx.lineTo(u * 0.18, -u * 0.18),
        ctx.lineTo(u * 0.18, -u * 0.30),
        ctx.lineTo(u * 0.32, -u * 0.30),
        ctx.lineTo(u * 0.32, -u * 0.06),
        ctx.lineTo(u * 0.27, -u * 0.06),
        ctx.lineTo(u * 0.24, u * 0.06),
        ctx.lineTo(u * 0.30, u * 0.46),
    ))
    _base(shape, u, 0.38)


def _knight(shape, u):
    # a horse head facing left: muzzle, chin, forehead, ear, then the mane
    # running down the back of the neck
    shape(lambda: (
        ctx.moveTo(-u * 0.28, u * 0.46),
        ctx.bezierCurveTo(-u * 0.33, u * 0.22, -u * 0.31, u * 0.08, -u * 0.28, -u * 0.02),
        # muzzle juts out to the left
        ctx.lineTo(-u * 0.44, -u * 0.08),
        ctx.bezierCurveTo(-u * 0.48, -u * 0.13, -u * 0.42, -u * 0.21, -u * 0.34, -u * 0.20),
        # cheek, then the forehead rises
        ctx.bezierCurveTo(-u * 0.27, -u * 0.20, -u * 0.24, -u * 0.26, -u * 0.25, -u * 0.32),
        # the ear
        ctx.lineTo(-u * 0.19, -u * 0.46),
        ctx.lineTo(-u * 0.08, -u * 0.36),
        # mane sweeping back and down
        ctx.bezierCurveTo(u * 0.02, -u * 0.42, u * 0.10, -u * 0.34, u * 0.16, -u * 0.24),
        ctx.bezierCurveTo(u * 0.28, -u * 0.08, u * 0.32, u * 0.14, u * 0.30, u * 0.30),
        ctx.lineTo(u * 0.28, u * 0.46),
    ))
    _base(shape, u, 0.36)
    # the eye
    ctx.beginPath()
    ctx.arc(-u * 0.30, -u * 0.20, u * 0.032, 0, 6.2832)
    ctx.fillStyle = "#0a0c0f"
    ctx.fill()
    # a nostril
    ctx.beginPath()
    ctx.arc(-u * 0.40, -u * 0.14, u * 0.018, 0, 6.2832)
    ctx.fill()


def _bishop(shape, u):
    # mitre with the classic slit
    shape(lambda: (
        ctx.moveTo(-u * 0.30, u * 0.46),
        ctx.quadraticCurveTo(-u * 0.18, u * 0.30, -u * 0.14, u * 0.10),
        ctx.lineTo(-u * 0.20, u * 0.02),
        ctx.quadraticCurveTo(-u * 0.06, -u * 0.02, -u * 0.14, -u * 0.14),
        ctx.quadraticCurveTo(-u * 0.18, -u * 0.30, 0, -u * 0.42),
        ctx.quadraticCurveTo(u * 0.18, -u * 0.30, u * 0.14, -u * 0.14),
        ctx.quadraticCurveTo(u * 0.06, -u * 0.02, u * 0.20, u * 0.02),
        ctx.lineTo(u * 0.14, u * 0.10),
        ctx.quadraticCurveTo(u * 0.18, u * 0.30, u * 0.30, u * 0.46),
    ))
    _base(shape, u, 0.36)
    # the ball on the point
    ctx.beginPath()
    ctx.arc(0, -u * 0.46, u * 0.07, 0, 6.2832)
    ctx.fillStyle = ctx.fillStyle
    ctx.fill()
    ctx.stroke()


def _queen(shape, u, line):
    # crown with five points, each tipped with a ball
    shape(lambda: (
        ctx.moveTo(-u * 0.34, u * 0.46),
        ctx.quadraticCurveTo(-u * 0.20, u * 0.28, -u * 0.22, u * 0.08),
        ctx.lineTo(-u * 0.34, -u * 0.16),
        ctx.lineTo(-u * 0.22, -u * 0.04),
        ctx.lineTo(-u * 0.18, -u * 0.28),
        ctx.lineTo(-u * 0.06, -u * 0.08),
        ctx.lineTo(0, -u * 0.32),
        ctx.lineTo(u * 0.06, -u * 0.08),
        ctx.lineTo(u * 0.18, -u * 0.28),
        ctx.lineTo(u * 0.22, -u * 0.04),
        ctx.lineTo(u * 0.34, -u * 0.16),
        ctx.lineTo(u * 0.22, u * 0.08),
        ctx.quadraticCurveTo(u * 0.20, u * 0.28, u * 0.34, u * 0.46),
    ))
    _base(shape, u, 0.38)
    for dx, dy in ((-0.34, -0.16), (-0.18, -0.28), (0, -0.32), (0.18, -0.28), (0.34, -0.16)):
        ctx.beginPath()
        ctx.arc(u * dx, u * dy, u * 0.045, 0, 6.2832)
        ctx.fillStyle = ctx.fillStyle
        ctx.fill()
        ctx.stroke()


def _king(shape, u, line):
    shape(lambda: (
        ctx.moveTo(-u * 0.32, u * 0.46),
        ctx.quadraticCurveTo(-u * 0.18, u * 0.28, -u * 0.20, u * 0.08),
        ctx.lineTo(-u * 0.26, -u * 0.02),
        ctx.quadraticCurveTo(-u * 0.12, -u * 0.10, -u * 0.12, -u * 0.20),
        ctx.lineTo(-u * 0.12, -u * 0.28),
        ctx.lineTo(-u * 0.04, -u * 0.28),
        ctx.lineTo(-u * 0.04, -u * 0.38),
        ctx.lineTo(-u * 0.12, -u * 0.38),
        ctx.lineTo(-u * 0.12, -u * 0.46),
        ctx.lineTo(u * 0.12, -u * 0.46),
        ctx.lineTo(u * 0.12, -u * 0.38),
        ctx.lineTo(u * 0.04, -u * 0.38),
        ctx.lineTo(u * 0.04, -u * 0.28),
        ctx.lineTo(u * 0.12, -u * 0.28),
        ctx.lineTo(u * 0.12, -u * 0.20),
        ctx.quadraticCurveTo(u * 0.12, -u * 0.10, u * 0.26, -u * 0.02),
        ctx.lineTo(u * 0.20, u * 0.08),
        ctx.quadraticCurveTo(u * 0.18, u * 0.28, u * 0.32, u * 0.46),
    ))
    _base(shape, u, 0.38)


# ---------------------------------------------------------------------------
# the pieces, drawn as shapes so they stay sharp at any size
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------

def _paint_board():
    global _board_cache, _board_key
    key = (int(W), int(H), round(BOARD, 2), round(BX, 2), round(BY, 2),
           theme, dpr, PORTRAIT, PERSP)
    if _board_cache is not None and _board_key == key:
        return _board_cache

    from js import document
    c = document.createElement("canvas")
    c.width = max(1, int(W * dpr))
    c.height = max(1, int(H * dpr))
    g = c.getContext("2d")
    g.setTransform(dpr, 0, 0, dpr, 0, 0)

    th = _theme()
    # the table
    grd = g.createLinearGradient(0, 0, W, H)
    grd.addColorStop(0, th["board"])
    grd.addColorStop(1, "#2a1b10")
    g.fillStyle = grd
    g.fillRect(0, 0, W, H)

    # wood grain
    g.globalAlpha = 0.06
    g.strokeStyle = "#000000"
    for i in range(0, int(W + H), 26):
        g.beginPath()
        g.moveTo(i, 0)
        g.lineTo(i - H * 0.3, H)
        g.lineWidth = 1
        g.stroke()
    g.globalAlpha = 1.0

    # the frame, drawn as the same tilted slab
    pad = BOARD * 0.030
    y0, y1 = _BAND_Y[0], _BAND_Y[-1]
    w0, w1 = _BAND_W[0] + pad, _BAND_W[-1] + pad
    cx = BX + BOARD / 2.0
    g.beginPath()
    g.moveTo(cx - w0, y0 - pad * 0.8)
    g.lineTo(cx + w0, y0 - pad * 0.8)
    g.lineTo(cx + w1, y1 + pad)
    g.lineTo(cx - w1, y1 + pad)
    g.closePath()
    g.fillStyle = th["edge"]
    g.fill()
    g.strokeStyle = "rgba(255,240,215,0.20)"
    g.lineWidth = 1.2
    g.stroke()

    # the squares, each one a quad so they follow the tilt
    for r in range(8):
        for f in range(8):
            sq = r * 8 + f
            pts = _quad(sq)
            g.beginPath()
            g.moveTo(pts[0][0], pts[0][1])
            for pt in pts[1:]:
                g.lineTo(pt[0], pt[1])
            g.closePath()
            g.fillStyle = th["light"] if (r + f) % 2 == 0 else th["dark"]
            g.fill()

    # a soft sheen across the surface, as if light falls from the front left
    sh = g.createLinearGradient(cx - w1, y0, cx + w1, y1)
    sh.addColorStop(0, "rgba(255,255,255,0.10)")
    sh.addColorStop(0.45, "rgba(255,255,255,0.02)")
    sh.addColorStop(1, "rgba(0,0,0,0.16)")
    g.beginPath()
    g.moveTo(cx - w0, y0)
    g.lineTo(cx + w0, y0)
    g.lineTo(cx + w1, y1)
    g.lineTo(cx - w1, y1)
    g.closePath()
    g.fillStyle = sh
    g.fill()

    # file letters and rank numbers, on the tilted frame
    g.fillStyle = "#f0e6d6"
    g.textAlign = "center"
    g.textBaseline = "middle"
    for f in range(8):
        sq = 7 * 8 + f
        pts = _quad(sq)
        g.font = "%dpx %s" % (max(8, int((pts[3][1] - pts[0][1]) * 0.26)), FONT)
        g.fillText("abcdefgh"[f].upper(), (pts[3][0] + pts[2][0]) / 2,
                   pts[3][1] + pad * 0.55)
    for r in range(8):
        sq = r * 8
        pts = _quad(sq)
        g.font = "%dpx %s" % (max(8, int((pts[3][1] - pts[0][1]) * 0.30)), FONT)
        g.fillText(str(8 - r), pts[0][0] - pad * 0.5, (pts[0][1] + pts[3][1]) / 2)

    # a vignette
    vg = g.createRadialGradient(W / 2, H / 2, min(W, H) * 0.25,
                                W / 2, H / 2, max(W, H) * 0.72)
    vg.addColorStop(0, "rgba(0,0,0,0)")
    vg.addColorStop(1, "rgba(0,0,0,0.55)")
    g.fillStyle = vg
    g.fillRect(0, 0, W, H)

    _board_cache = c
    _board_key = key
    return c


# ---------------------------------------------------------------------------
# the playing screen
# ---------------------------------------------------------------------------

def _board_bounds():
    """Where the board actually is on screen."""
    if view_2d or _b3() is None:
        x0, y0, size, _c = _flat_geometry()
        return x0, y0, x0 + size, y0 + size
    xs = []
    ys = []
    for sq in (0, 7, 56, 63):
        for (px, py) in _quad(sq):
            xs.append(px)
            ys.append(py)
    if not xs:
        return BX, BY, BX + BOARD, BY + BOARD
    return min(xs), min(ys), max(xs), max(ys)


def _side_buttons():
    """Undo, hint, restart and menu, placed clear of the board."""
    global BTN_UNDO, BTN_HINT, BTN_MENU, BTN_RESTART, BTN_LOOK
    s = 40.0 * UI
    left, top, right, bottom = _board_bounds()

    if PORTRAIT:
        # a row along the bottom of the screen, out of the way of the board
        y = H - s - 10.0 * UI
        BTN_MENU = (left, y, s, s)
        BTN_RESTART = (left + s + 8 * UI, y, s, s)
        BTN_LOOK = (left + (s + 8 * UI) * 2, y, s, s)
        BTN_UNDO = (right - s, y, s, s)
        BTN_HINT = (right - s * 2 - 8 * UI, y, s, s)
        return

    # landscape: a column down the right-hand side
    x = min(right + 16 * UI, W - s - 8 * UI)
    BTN_MENU = (x, max(top, 8 * UI), s, s)
    BTN_RESTART = (x, max(top, 8 * UI) + s + 8 * UI, s, s)
    BTN_LOOK = (x, max(top, 8 * UI) + (s + 8 * UI) * 2, s, s)
    BTN_UNDO = (x, min(bottom, H - 8 * UI) - s, s, s)
    BTN_HINT = (x, min(bottom, H - 8 * UI) - s * 2 - 8 * UI, s, s)


def _btn(rect, icon, on, dim=False):
    """A round icon button. `dim` says it is not available in this mode."""
    x, y, w, h = rect
    _rr(x, y, w, h, w * 0.24,
        fill="rgba(22,14,8,0.72)" if not on else "rgba(47,168,79,0.85)",
        stroke="rgba(255,240,220,0.18)", lw=1)
    ctx.save()
    if dim:
        ctx.globalAlpha = 0.32
    icon(x + w / 2, y + h / 2, w * 0.52)
    ctx.restore()


def _level_name():
    return {1: "BEGINNER LEVEL", 2: "EASY LEVEL", 3: "MEDIUM LEVEL",
            4: "HARD LEVEL", 5: "EXPERT LEVEL"}.get(level, "MASTER LEVEL")


def _fill_quad(pts, colour, alpha=1.0):
    ctx.globalAlpha = alpha
    ctx.beginPath()
    ctx.moveTo(pts[0][0], pts[0][1])
    for pt in pts[1:]:
        ctx.lineTo(pt[0], pt[1])
    ctx.closePath()
    ctx.fillStyle = colour
    ctx.fill()
    ctx.globalAlpha = 1.0


def _stroke_quad(pts, colour, width):
    ctx.beginPath()
    ctx.moveTo(pts[0][0], pts[0][1])
    for pt in pts[1:]:
        ctx.lineTo(pt[0], pt[1])
    ctx.closePath()
    ctx.strokeStyle = colour
    ctx.lineWidth = width
    ctx.stroke()


GLYPH = {"K": "\u265a", "Q": "\u265b", "R": "\u265c", "B": "\u265d",
         "N": "\u265e", "P": "\u265f", "k": "\u265a", "q": "\u265b",
         "r": "\u265c", "b": "\u265d", "n": "\u265e", "p": "\u265f"}


def _draw_2d_board():
    """A flat board, the way a chess site shows it when you turn 3D off."""
    th = BOARDS[max(0, min(len(BOARDS) - 1, theme))]
    ctx.fillStyle = th["frame"]
    ctx.fillRect(0, 0, W, H)

    x0, y0, size, cell = _flat_geometry()

    for r in range(8):
        for f in range(8):
            ctx.fillStyle = th["light"] if (r + f) % 2 == 0 else th["dark"]
            ctx.fillRect(x0 + f * cell, y0 + r * cell, cell + 0.5, cell + 0.5)

    if highlight_last and last_move:
        for sq in last_move:
            f, r = _disp_rc(sq)
            ctx.globalAlpha = 0.35
            ctx.fillStyle = "#3fa9e0"
            ctx.fillRect(x0 + f * cell, y0 + r * cell, cell, cell)
            ctx.globalAlpha = 1.0

    if selected >= 0:
        f, r = _disp_rc(selected)
        ctx.strokeStyle = "#d9534f" if not legal_for_selected else "#2fa84f"
        ctx.lineWidth = max(2.5, cell * 0.08)
        ctx.strokeRect(x0 + f * cell + 2, y0 + r * cell + 2, cell - 4, cell - 4)

    if not result and in_check(board, turn):
        k = king_square(board, turn)
        if k >= 0:
            f, r = _disp_rc(k)
            ctx.fillStyle = "rgba(232,69,60,0.45)"
            ctx.fillRect(x0 + f * cell, y0 + r * cell, cell, cell)

    if show_moves:
        for mv in legal_for_selected:
            f, r = _disp_rc(mv[1])
            cx = x0 + (f + 0.5) * cell
            cy = y0 + (r + 0.5) * cell
            ctx.beginPath()
            ctx.arc(cx, cy, cell * 0.16, 0, 6.2832)
            ctx.fillStyle = "rgba(40,170,80,0.85)"
            ctx.fill()

    st = PIECE_SETS[max(0, min(len(PIECE_SETS) - 1, piece_style))]
    for i, p in enumerate(board):
        if p == ".":
            continue
        f, r = _disp_rc(i)
        cx = x0 + (f + 0.5) * cell
        cy = y0 + (r + 0.5) * cell
        _flat_piece(p, cx, cy, cell, st)

    if coords_on:
        ctx.font = "600 %dpx %s" % (max(9, int(cell * 0.22)), FONT)
        ctx.fillStyle = "rgba(240,230,215,0.85)"
        ctx.textAlign = "center"
        flipped = _net_on and _net_side == "b"
        for f in range(8):
            name = "ABCDEFGH"[7 - f] if flipped else "ABCDEFGH"[f]
            ctx.fillText(name, x0 + (f + 0.5) * cell, y0 + size + cell * 0.28)
        ctx.textAlign = "right"
        for r in range(8):
            rank = (r + 1) if flipped else (8 - r)
            ctx.fillText(str(rank), x0 - cell * 0.16, y0 + (r + 0.5) * cell)

    return x0, y0, x0 + size, y0 + size


def _shape_piece(p, cx, cy, r, fill, edge):
    """The Shapes set: a plain geometric mark per piece, no silhouette."""
    ctx.save()
    ctx.fillStyle = fill
    ctx.strokeStyle = edge
    ctx.lineWidth = max(1.8, r * 0.22)
    k = p.upper()
    ctx.beginPath()
    if k == "P":
        ctx.arc(cx, cy, r * 0.62, 0, 6.2832)
    elif k == "R":
        ctx.rect(cx - r * 0.68, cy - r * 0.68, r * 1.36, r * 1.36)
    elif k == "N":
        ctx.moveTo(cx - r * 0.75, cy + r * 0.62)
        ctx.lineTo(cx + r * 0.75, cy + r * 0.62)
        ctx.lineTo(cx, cy - r * 0.82)
        ctx.closePath()
    elif k == "B":
        ctx.moveTo(cx, cy - r * 0.88)
        ctx.lineTo(cx + r * 0.66, cy)
        ctx.lineTo(cx, cy + r * 0.88)
        ctx.lineTo(cx - r * 0.66, cy)
        ctx.closePath()
    elif k == "Q":
        for i in range(5):
            a = -1.5708 + i * 2.5133
            ax = cx + math.cos(a) * r * 0.86
            ay = cy + math.sin(a) * r * 0.86
            if i == 0:
                ctx.moveTo(ax, ay)
            else:
                ctx.lineTo(ax, ay)
        for i in range(5):
            a = -1.5708 + 0.6283 + i * 2.5133
            ax = cx + math.cos(a) * r * 0.36
            ay = cy + math.sin(a) * r * 0.36
            ctx.lineTo(ax, ay)
        ctx.closePath()
    else:  # king
        ctx.rect(cx - r * 0.20, cy - r * 0.88, r * 0.40, r * 1.76)
        ctx.rect(cx - r * 0.80, cy - r * 0.30, r * 1.60, r * 0.40)
    ctx.fill()
    ctx.stroke()
    ctx.restore()


def _flat_piece(p, cx, cy, cell, st):
    """One flat piece, drawn in the style of the chosen set."""
    white = p.isupper()
    g = GLYPH.get(p, "?")
    fill = st["w"] if white else st["b"]
    # White needs a dark edge to sit on a pale square; Black needs a light one
    # to sit on a dark square. Without both, one side vanishes.
    edge = "#3a2a18" if white else "#9aa3ad"
    ctx.font = "%dpx serif" % int(cell * 0.82)
    ctx.textAlign = "center"
    ctx.textBaseline = "middle"
    name = st["name"]

    if name == "Outline":
        ctx.lineWidth = max(2.2, cell * 0.06)
        ctx.strokeStyle = fill
        ctx.strokeText(g, cx, cy)
        return
    if name == "Mono":
        ctx.lineWidth = max(1.6, cell * 0.04)
        ctx.strokeStyle = "#ffffff" if white else "#000000"
        ctx.strokeText(g, cx, cy)
        ctx.fillStyle = fill
        ctx.fillText(g, cx, cy)
        return
    if name == "Shadow":
        ctx.save()
        ctx.shadowColor = "rgba(0,0,0,0.45)"
        ctx.shadowBlur = cell * 0.14
        ctx.shadowOffsetY = cell * 0.05
        ctx.fillStyle = fill
        ctx.fillText(g, cx, cy)
        ctx.restore()
        ctx.lineWidth = max(1.6, cell * 0.04)
        ctx.strokeStyle = edge
        ctx.strokeText(g, cx, cy)
        return
    if name == "Pixel":
        # chunky and square, the way the pixel set on a chess site looks
        ctx.lineJoin = "miter"
        ctx.miterLimit = 2
        ctx.lineWidth = max(3.0, cell * 0.11)
        ctx.strokeStyle = edge
        ctx.strokeText(g, cx, cy)
        ctx.fillStyle = fill
        ctx.fillText(g, cx, cy)
        return
    if name == "Letter":
        letter = p.upper()
        ctx.font = "800 %dpx %s" % (int(cell * 0.62), FONT)
        ctx.lineWidth = max(2.0, cell * 0.05)
        ctx.strokeStyle = edge
        ctx.strokeText(letter, cx, cy)
        ctx.fillStyle = fill
        ctx.fillText(letter, cx, cy)
        return
    if name == "Shapes":
        _shape_piece(p, cx, cy, cell * 0.34, fill, edge)
        return
    if name == "Papercut":
        # a darker copy set behind, so it reads as cut paper
        ctx.save()
        ctx.globalAlpha = 0.55
        ctx.fillStyle = "#000000"
        ctx.fillText(g, cx + cell * 0.035, cy + cell * 0.035)
        ctx.restore()
        ctx.lineWidth = max(1.8, cell * 0.04)
        ctx.strokeStyle = edge
        ctx.strokeText(g, cx, cy)
        ctx.fillStyle = fill
        ctx.fillText(g, cx, cy)
        return
    if name == "Neon":
        ctx.save()
        ctx.shadowColor = "#5cf2b0" if white else "#5cb8f2"
        ctx.shadowBlur = cell * 0.22
        ctx.lineWidth = max(2.2, cell * 0.05)
        ctx.strokeStyle = "#5cf2b0" if white else "#5cb8f2"
        ctx.strokeText(g, cx, cy)
        ctx.shadowBlur = 0
        ctx.fillStyle = fill
        ctx.fillText(g, cx, cy)
        ctx.restore()
        return

    # Solid and Bold: an edge first, then the colour
    ctx.lineWidth = max(2.0, cell * (0.075 if name == "Bold" else 0.05))
    ctx.strokeStyle = edge
    ctx.strokeText(g, cx, cy)
    ctx.fillStyle = fill
    ctx.fillText(g, cx, cy)


VALUE = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9, "K": 0}


def _material():
    """White's material minus Black's, in pawns."""
    w = sum(VALUE.get(c.upper(), 0) for c in board if c != "." and c.isupper())
    b = sum(VALUE.get(c.upper(), 0) for c in board if c != "." and c.islower())
    return w - b


def _draw_trays(x0, y0, size, cell):
    """
    What each side has taken, in a row on that side's own edge of the board.

    Above  = the white pieces Black has taken, and Black's material lead
    Below  = the black pieces White has taken, and White's material lead

    This is where every serious chess board puts them: on the player's own
    side, so the tray reads as "my pile" and "their pile".
    """
    st = PIECE_SETS[max(0, min(len(PIECE_SETS) - 1, piece_style))]
    gsize = cell * 0.52
    step = gsize * 0.78
    lead = _material() if material_on else 0

    def row(taken, y, badge):
        if not taken and not badge:
            return
        x = x0 + gsize * 0.4
        for pc in taken[-12:]:
            if x > x0 + size - gsize:
                break
            _flat_piece(pc, x, y, gsize, st)
            x += step
        if badge:
            _txt(badge, x + gsize * 0.5, y, max(8, gsize * 0.62),
                 "#8fbf8f" if lead > 0 else "#c99a9a", align="left", weight="800")

    # the badge sits beside the side that is ahead, and says +N
    row([p.upper() for p in captured_by_black], y0 - cell * 0.46,
        ("+%d" % -lead) if lead < 0 else "")
    row([p.lower() for p in captured_by_white], y0 + size + cell * 0.46,
        ("+%d" % lead) if lead > 0 else "")


def draw_play():
    if ctx is None:
        return
    _side_buttons()
    th = _theme()
    # no 3D module means no quad() to build the flat board from either, so the
    # old fallback threw IndexError every frame and the page stayed blank
    flat = view_2d or _b3() is None
    img = None if flat else _board_image()
    if flat:
        _draw_2d_board()
    else:
        ctx.drawImage(img if img is not None else _paint_board(), 0, 0, W, H)

    # the last move: a soft blue wash
    if last_move and highlight_last and not view_2d:
        for sq_i in last_move:
            _fill_quad(_quad(sq_i), th["last"], 0.28)

    # the piece you picked: a green ring, so the piece stays readable
    stuck = False
    if selected >= 0 and not view_2d:
        pts = _quad(selected)
        stuck = not legal_for_selected
        ring = "#d9534f" if stuck else th["sel"]
        _fill_quad(pts, ring, 0.16 if stuck else 0.20)
        _stroke_quad(pts, ring, max(2.5, CELL * 0.075))

    # king in check
    if not result and not view_2d and in_check(board, turn):
        k = king_square(board, turn)
        if k >= 0:
            _fill_quad(_quad(k), "#e8453c", 0.45)

    # where the selected piece may go
    for mv in (legal_for_selected if (show_moves and not view_2d) else []):
        pts = _quad(mv[1])
        cx = (pts[0][0] + pts[2][0]) / 2.0
        cy = (pts[0][1] + pts[2][1]) / 2.0
        rad = (pts[3][1] - pts[0][1]) * 0.5
        capture = board[mv[1]] != "." or (board[selected].lower() == "p"
                                          and mv[1] == ep_square)
        if capture:
            ctx.strokeStyle = "rgba(40,170,80,0.95)"
            ctx.lineWidth = max(2.0, rad * 0.16)
            ctx.beginPath()
            ctx.arc(cx, cy, rad * 0.82, 0, 6.2832)
            ctx.stroke()
        else:
            ctx.fillStyle = "rgba(40,170,80,0.85)"
            ctx.beginPath()
            ctx.arc(cx, cy, rad * 0.28, 0, 6.2832)
            ctx.fill()

    # the hint
    if hint_move:
        for sq_i in hint_move:
            _stroke_quad(_quad(sq_i), "rgba(90,200,255,0.95)", max(2.0, CELL * 0.07))

    # the pieces come with the 3D render; the flat ones are only a fallback
    if img is None and not view_2d:
        for i, p in enumerate(board):
            if p == ".":
                continue
            px, py, size = _piece_pos(i)
            _draw_piece(p, px, py, size)
        _draw_captures()

    # the strip under the board
    _l, _t, _r, _b = _board_bounds()
    if captured_on:
        _draw_trays(_l, _t, _r - _l, (_b - _t) / 8.0)
    # the frame reaches below the squares, so clear it before writing
    strip_y = min(_b + max(24.0, CELL * 0.78), H - 9 * UI)
    text_y = min(strip_y, H - max(12.0, 11 * UI))
    _txt(_level_name(), _l, text_y, max(9, 12 * UI), "#efe4d4",
         align="left", weight="700")
    turn_no = max(1, (len(move_log) // 2) + 1)
    who = "White" if turn == "w" else "Black"
    if _net_on:
        # in a room the useful thing to know is whether it is your move, not
        # which colour is to play
        who = "YOUR MOVE" if _my_turn() else "waiting for the other player"
    if notice_t > 0 and notice:
        _txt(notice, (_l + _r) / 2, text_y,
             max(9, 12 * UI), "#ffd23f", align="center", weight="700")
    elif net_error:
        # a move that could not be sent must never look like it was
        _txt(net_error, (_l + _r) / 2, text_y,
             max(8, 11 * UI), "#ff9d99", align="center", weight="700")
    elif stuck:
        _txt("That piece cannot move", (_l + _r) / 2, text_y,
             max(9, 12 * UI), "#ff9d99", align="center", weight="700")
    else:
        label = "%d. %s" % (turn_no, who) if _net_on else "%d. %s's move" % (turn_no, who)
        _txt(label, _r, text_y,
             max(9, 12 * UI),
             "#8fe0a8" if (_net_on and _my_turn()) else "#e8dcc8",
             align="right", weight="700")

    _btn(BTN_MENU, _icon_menu, False)
    _btn(BTN_RESTART, _icon_restart, False, dim=_net_on)
    _btn(BTN_LOOK, _icon_palette, look_open)
    if players_mode != "online":
        _btn(BTN_HINT, _icon_bulb, hint_move is not None)
    _btn(BTN_UNDO, _icon_undo, False, dim=_net_on)

    if result:
        cx, cy = (_l + _r) / 2, (_t + _b) / 2
        _rr(cx - BOARD * 0.36, cy - BOARD * 0.15, BOARD * 0.72, BOARD * 0.30,
            BOARD * 0.03, fill="rgba(10,8,6,0.90)",
            stroke="rgba(255,235,210,0.35)", lw=1.5)
        _txt(result_text.split(" - ")[0], cx, cy - BOARD * 0.045,
             max(13, BOARD * 0.050), "#ffffff", weight="800")
        _txt(result_text.split(" - ")[-1], cx, cy + BOARD * 0.030,
             max(10, BOARD * 0.034), "#cbbba6")
        _txt("Tap to play again", cx, cy + BOARD * 0.095,
             max(9, BOARD * 0.028), "#8fa3c0")

    if look_open:
        _draw_look_panel(_l, _t, _r, _b)

    if pending_promotion:
        _draw_promotion()


def _draw_captures():
    """
    Small pieces along the edge. What White has taken are Black's pieces, so
    they are drawn dark; what Black has taken are White's, so they are drawn
    pale. The strip sits outside the frame so it never covers a square.
    """
    s = CELL * 0.34
    gap = s * 0.82
    if captured_by_white:
        for i, p in enumerate(captured_by_white[-8:]):
            _draw_piece(p.lower(), BX + s * 0.5 + i * gap, _BAND_Y[0] - s * 0.55, s)
    if captured_by_black:
        for i, p in enumerate(captured_by_black[-8:]):
            _draw_piece(p.upper(), BX + s * 0.5 + i * gap, _BAND_Y[-1] + s * 0.55, s)


def _draw_promotion():
    global PROMO_RECTS
    PROMO_RECTS = []
    l, t, r, b = _board_bounds()
    cell = (r - l) / 8.0
    w = cell * 1.05
    total = w * 4
    x0 = l + ((r - l) - total) / 2
    y0 = t + ((b - t) - w) / 2
    _rr(x0 - 10, y0 - 10, total + 20, w + 20, 12, fill="rgba(12,9,6,0.94)",
        stroke="rgba(255,235,210,0.4)", lw=1.5)
    for i, kind in enumerate("qrbn"):
        x = x0 + i * w
        PROMO_RECTS.append((kind, x, y0, w, w))
        _rr(x + 3, y0 + 3, w - 6, w - 6, 8, fill="rgba(255,255,255,0.06)")
        # upper case is White. This was the other way round, so a White pawn
        # promoting was offered four black pieces.
        _draw_piece(kind.upper() if turn == "w" else kind.lower(),
                    x + w / 2, y0 + w / 2, w * 0.92)


# ---------------------------------------------------------------------------
# the menu screen
# ---------------------------------------------------------------------------
def _backdrop():
    th = _theme()
    grd = ctx.createLinearGradient(0, 0, W * 0.4, H)
    grd.addColorStop(0, "#241610")
    grd.addColorStop(0.5, th["board"])
    grd.addColorStop(1, "#180f0a")
    ctx.fillStyle = grd
    ctx.fillRect(0, 0, W, H)
    ctx.globalAlpha = 0.07
    ctx.strokeStyle = "#000"
    for i in range(0, int(W + H), 30):
        ctx.beginPath()
        ctx.moveTo(i, 0)
        ctx.lineTo(i - H * 0.35, H)
        ctx.lineWidth = 1
        ctx.stroke()
    ctx.globalAlpha = 1.0


def _slot(x, y, w, h, label, locked, selected_slot, sub=""):
    _rr(x, y, w, h, 6, fill="rgba(40,28,20,0.86)" if not locked else "rgba(120,118,116,0.55)",
        stroke="rgba(255,235,210,0.22)", lw=1)
    if locked:
        _icon_lock(x + w / 2, y + h * 0.46, h * 0.34)
        _txt(label, x + w * 0.16, y + h * 0.3, h * 0.2, "#efece7", align="left")
    else:
        _txt(label, x + w / 2, y + h * 0.44, h * 0.34, "#fdf6ea", weight="800")
        if sub:
            _txt(sub, x + w / 2, y + h * 0.74, h * 0.16, "#c8b7a1")


def draw_menu():
    if ctx is None:
        return
    global MENU_SLOTS, BTN_PLAY, BTN_SETTINGS, BTN_TWO, BTN_ROOM, BTN_EXIT
    _backdrop()
    MENU_SLOTS = []

    pad = W * 0.06
    cx = W / 2

    # --- the way out, and the title ---------------------------------------
    ex = max(30.0, H * 0.055)
    _rr(pad, H * 0.035, ex * 2.6, ex, ex * 0.36,
        fill="rgba(20,14,9,0.80)", stroke="rgba(255,235,210,0.18)")
    _txt("\u2190 GAMES", pad + ex * 1.3, H * 0.035 + ex / 2,
         max(8, ex * 0.28), "#d9cbb6", weight="700")
    BTN_EXIT = (pad, H * 0.035, ex * 2.6, ex)

    # on a phone the back button and the title would collide, so the title
    # drops to its own line
    narrow = W < 560
    if narrow:
        title_y = H * 0.035 + ex * 1.55
        sub_y = title_y + ex * 0.55
    else:
        title_y = H * 0.035 + ex * 0.42
        sub_y = H * 0.035 + ex * 1.02
    _txt("CHESS", cx, title_y, min(ex * 0.78, W * 0.085),
         "#fdf7ec", weight="600", font=SERIF)
    _txt("a proper game, on a proper board", cx, sub_y,
         max(8, ex * 0.24), "#b6a48d")

    # --- the levels, as one clean row -------------------------------------
    levels = [(1, "BEGINNER"), (2, "EASY"), (3, "MEDIUM"), (4, "HARD"), (5, "EXPERT")]
    top = H * (0.255 if W < 560 else 0.215)
    row_h = min(H * 0.135, W * 0.14)
    gap = W * 0.014
    cw = (W - pad * 2 - gap * (len(levels) - 1)) / len(levels)

    _txt("PLAY THE COMPUTER", pad + W * 0.008, top - max(12.0, H * 0.024),
         max(8, H * 0.018), "#9d8d78", align="left", weight="800")

    for i, (lvl, label) in enumerate(levels):
        x = pad + i * (cw + gap)
        picked = (lvl == level)
        _rr(x, top, cw, row_h, 8,
            fill="rgba(48,33,21,0.94)" if picked else "rgba(30,21,14,0.92)",
            stroke="#2fa84f" if picked else "rgba(255,235,210,0.18)",
            lw=2.5 if picked else 1)
        _txt(str(lvl), x + cw / 2, top + row_h * 0.40,
             min(row_h * 0.40, cw * 0.44),
             "#fdf6ea" if picked else "#d8c9b4", weight="800")
        _txt(label, x + cw / 2, top + row_h * 0.76,
             min(row_h * 0.155, cw * 0.20), "#9d8d78")
        MENU_SLOTS.append((x, top, cw, row_h, lvl))

    # --- two players, on its own line -------------------------------------
    ty = top + row_h + gap
    th = max(38.0, H * 0.075)
    _rr(pad, ty, W - pad * 2, th, 8, fill="rgba(26,18,12,0.92)",
        stroke="rgba(255,235,210,0.18)")
    _icon_people(pad + th * 0.62, ty + th / 2, th * 0.30)
    _txt("TWO PLAYERS", cx, ty + th / 2, min(th * 0.34, W * 0.030),
         "#efe7db", weight="700")
    BTN_TWO = (pad, ty, W - pad * 2, th)

    # --- the record, quietly ----------------------------------------------
    ry = ty + th + gap
    cells = [("GAMES", str(stats.get("games", 0))), ("WON", str(stats.get("wins", 0))),
             ("DRAWN", str(stats.get("draws", 0))), ("BEST", str(stats.get("best_level", 1)))]
    cwid = (W - pad * 2) / len(cells)
    for i, (label, val) in enumerate(cells):
        ccx = pad + cwid * i + cwid / 2
        _txt(val, ccx, ry + max(10.0, H * 0.022), min(H * 0.034, cwid * 0.20),
             "#e8dcc8", weight="800")
        _txt(label, ccx, ry + max(24.0, H * 0.050), max(7, H * 0.016),
             "#8d7d68", weight="700")

    # --- the buttons -------------------------------------------------------
    by = H * 0.695
    bh = max(46.0, H * 0.105)
    half = (W - pad * 2 - gap) * 0.5

    _rr(pad, by, W - pad * 2, bh, 8, fill="#2fa84f")
    _txt("PLAY", cx, by + bh / 2, min(bh * 0.44, W * 0.045), "#ffffff", weight="800")
    BTN_PLAY = (pad, by, W - pad * 2, bh)

    sy = by + bh + gap
    sh = max(36.0, H * 0.078)
    _rr(pad, sy, half, sh, 7, fill="rgba(44,30,19,0.94)",
        stroke="rgba(255,235,210,0.16)")
    _txt("ROOM", pad + half / 2, sy + sh / 2, min(sh * 0.34, half * 0.14),
         "#efe4d6", weight="700")
    BTN_ROOM = (pad, sy, half, sh)

    _rr(pad + half + gap, sy, half, sh, 7, fill="rgba(30,21,14,0.94)",
        stroke="rgba(255,235,210,0.16)")
    _txt("SETTINGS", pad + half + gap + half / 2, sy + sh / 2,
         min(sh * 0.30, half * 0.13), "#efe4d6", weight="700")
    BTN_SETTINGS = (pad + half + gap, sy, half, sh)


# ---------------------------------------------------------------------------
# the settings screen
# ---------------------------------------------------------------------------
def draw_settings():
    if ctx is None:
        return
    global SET_ROWS, BTN_BACK
    _backdrop()
    SET_ROWS = []

    pad = W * 0.05
    # title
    _txt("BOARD & PIECES", W / 2, H * 0.055, max(13, H * 0.040),
         "#fdf7ec", weight="700", font=SERIF)

    # the three tabs
    tabs = [("boards", "BOARDS"), ("pieces", "PIECES"), ("game", "GAME")]
    tab_y = H * 0.105
    tab_h = max(30.0, H * 0.055)
    tw = (W - pad * 2) / len(tabs)
    for i, (key, label) in enumerate(tabs):
        tx = pad + i * tw
        on = (set_tab == key)
        _txt(label, tx + tw / 2, tab_y + tab_h / 2, max(10, tab_h * 0.42),
             "#fdf7ec" if on else "#9d8d78", weight="800")
        if on:
            ctx.fillStyle = "#2fa84f"
            ctx.fillRect(tx + tw * 0.22, tab_y + tab_h - 2, tw * 0.56, 3)
        SET_ROWS.append(("tab:" + key, tx, tab_y, tw, tab_h, None))

    grid_y = tab_y + tab_h + max(14.0, H * 0.035)

    if set_tab == "boards":
        cols = 4
        gap = W * 0.016
        cw = (W - pad * 2 - gap * (cols - 1)) / cols
        ch = min(cw * 0.86, (H * 0.60) / 3.2)
        for i, b in enumerate(BOARDS):
            r, c = divmod(i, cols)
            x = pad + c * (cw + gap)
            y = grid_y + r * (ch + gap)
            if y + ch > H - max(60.0, H * 0.13):
                break
            # a tiny 2x2 board, with the frame colour round it
            _rr(x, y, cw, ch, 4, fill=b["frame"])
            inner = ch * 0.72
            ix = x + (cw - inner) / 2
            iy = y + (ch - inner) / 2
            h2 = inner / 2
            for dr in range(2):
                for dc in range(2):
                    ctx.fillStyle = b["light"] if (dr + dc) % 2 == 0 else b["dark"]
                    ctx.fillRect(ix + dc * h2, iy + dr * h2, h2 + 0.5, h2 + 0.5)
            if i == theme:
                ctx.strokeStyle = "#2fa84f"
                ctx.lineWidth = 3
                ctx.strokeRect(x + 1.5, y + 1.5, cw - 3, ch - 3)
            SET_ROWS.append(("board:%d" % i, x, y, cw, ch, i))

    elif set_tab == "pieces":
        # every set shows all six pieces, so you can see what you are picking
        cols = 2
        gap = W * 0.018
        cw = (W - pad * 2 - gap * (cols - 1)) / cols
        rows = (len(PIECE_SETS) + cols - 1) // cols
        # size the cards so every set fits between the tabs and BACK
        avail = (H - max(56.0, H * 0.13)) - grid_y - max(8.0, H * 0.02)
        ch = min(cw * 0.30, (avail - gap * 0.7 * (rows - 1)) / rows)
        order = "rnbqkp"
        for i, st in enumerate(PIECE_SETS):
            r, c = divmod(i, cols)
            x = pad + c * (cw + gap)
            y = grid_y + r * (ch + gap * 0.7)
            if y + ch > H - max(56.0, H * 0.12):
                break
            _rr(x, y, cw, ch, 5, fill="rgba(26,19,13,0.86)",
                stroke="rgba(255,235,210,0.16)")
            # the six pieces in a row
            gw = cw / 7.2
            gx = x + gw * 0.55
            for j, k in enumerate(order):
                code = k.upper() if j < 3 else k.lower()
                _flat_piece(code, gx + gw * (j + 0.5), y + ch * 0.42,
                            ch * 0.86, st)
            _txt(st["name"], x + cw * 0.03, y + ch * 0.82,
                 max(8, ch * 0.24), "#e8ddcc", align="left", weight="700")
            _txt("3D" if st["kind"] == "3d" else "2D",
                 x + cw * 0.97, y + ch * 0.82, max(7, ch * 0.20),
                 "#7f9a7f" if st["kind"] == "3d" else "#c9a06a",
                 align="right", weight="800")
            if i == piece_style:
                ctx.strokeStyle = "#2fa84f"
                ctx.lineWidth = 2.5
                ctx.strokeRect(x + 1.5, y + 1.5, cw - 3, ch - 3)
            SET_ROWS.append(("piece:%d" % i, x, y, cw, ch, i))

    else:
        # the switches that actually change how the game reads
        rows = [("view3d", "3D board", not view_2d),
                ("coords", "Coordinates on the board", coords_on),
                ("last", "Highlight the last move", highlight_last),
                ("moves", "Show the moves of a piece", show_moves),
                ("captured", "Show captured pieces", captured_on),
                ("material", "Show the material lead", material_on),
                ("sound", "Sound", sounds_on)]
        ry = grid_y + max(6.0, H * 0.012)
        rh = max(30.0, H * 0.058)
        for key, label, on in rows:
            _txt(label, pad + W * 0.02, ry + rh / 2, max(10, rh * 0.28),
                 "#f3ead9", align="left", weight="600")
            bw = min(W * 0.11, 64.0)
            bh = bw * 0.46
            bx = W - pad - bw
            byy = ry + (rh - bh) / 2
            _rr(bx, byy, bw, bh, bh / 2,
                fill="#2fa84f" if on else "rgba(60,48,36,0.95)")
            ctx.beginPath()
            ctx.arc(bx + (bw - bh * 0.82) if on else bx + bh * 0.82,
                    byy + bh / 2, bh * 0.38, 0, 6.2832)
            ctx.fillStyle = "#ffffff"
            ctx.fill()
            SET_ROWS.append((key, bx, byy - 8, bw, bh + 16, on))
            ctx.strokeStyle = "rgba(255,255,255,0.10)"
            ctx.lineWidth = 1
            ctx.beginPath()
            ctx.moveTo(pad, ry + rh)
            ctx.lineTo(W - pad, ry + rh)
            ctx.stroke()
            ry += rh

    # the way back
    by = H - max(56.0, H * 0.13)
    bh2 = max(42.0, H * 0.085)
    _rr(pad, by, W - pad * 2, bh2, 6, fill="rgba(20,13,8,0.94)",
        stroke="rgba(255,235,210,0.18)")
    _txt("BACK", W / 2, by + bh2 / 2, bh2 * 0.36, "#f3ead9")
    BTN_BACK = (pad, by, W - pad * 2, bh2)


# ---------------------------------------------------------------------------
# the playing screen
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# starting a game
# ---------------------------------------------------------------------------
def start_game(vs="ai", lvl=1, side=None):
    global mode, players_mode, level, player_side
    global clock_on, ai_thinking
    players_mode = vs
    level = max(1, min(10, int(lvl)))
    if side is None:
        side = player_side
    reset(side=side, lvl=level, vs=vs)
    mode = "play"
    clock_on = False
    _apply_look()
    # if the player took Black, the computer opens
    if vs == "ai" and side == "b":
        ai_thinking = 0.35
    _save_prefs()


def to_menu():
    global mode
    mode = "menu"


def to_settings():
    global mode
    mode = "settings"


def _save_prefs():
    if not JS:
        return
    try:
        window.localStorage.setItem("khelo_chess_prefs", json.dumps({
            "theme": theme, "view": view, "sounds": sounds_on,
            "side": player_side, "helper": helper_on, "level": level,
            "pieces": piece_style, "coords": coords_on,
            "last": highlight_last, "moves": show_moves, "flat": view_2d,
            "captured": captured_on, "material": material_on}))
    except Exception:
        pass


def _load_prefs():
    global theme, view, sounds_on, player_side, helper_on, level
    global piece_style, coords_on, highlight_last, show_moves, view_2d
    global captured_on, material_on
    if not JS:
        return
    try:
        raw = window.localStorage.getItem("khelo_chess_prefs")
        if not raw:
            return
        d = json.loads(raw)
        theme = int(d.get("theme", 0))
        view = d.get("view", "horiz")
        sounds_on = bool(d.get("sounds", True))
        player_side = d.get("side", "w")
        helper_on = bool(d.get("helper", True))
        level = int(d.get("level", 1))
        piece_style = int(d.get("pieces", 0))
        coords_on = bool(d.get("coords", True))
        highlight_last = bool(d.get("last", True))
        show_moves = bool(d.get("moves", True))
        view_2d = bool(d.get("flat", False))
        captured_on = bool(d.get("captured", True))
        material_on = bool(d.get("material", True))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# a tap
# ---------------------------------------------------------------------------
def tap(x, y):
    global selected, legal_for_selected, hint_move, pending_promotion
    global mode, player_side, theme, view, sounds_on, helper_on

    if mode == "menu":
        for (sx, sy, sw, sh, lvl) in MENU_SLOTS:
            if sx <= x <= sx + sw and sy <= y <= sy + sh:
                start_game("ai", lvl)
                return
        if _hit(BTN_TWO, x, y):
            start_game("two", 1, "w")
            return
        if _hit(BTN_PLAY, x, y):
            start_game("ai", level, player_side if player_side != "alt" else "w")
            return
        if _hit(BTN_EXIT, x, y):
            try:
                window.location.href = "../../"
            except Exception:
                pass
            return
        if _hit(BTN_SETTINGS, x, y):
            mode = "settings"
            return
        if _hit(BTN_ROOM, x, y):
            try:
                window.__chessOpenRoom()
            except Exception:
                pass
            return
        return

    if mode == "settings":
        for (key, rx, ry, rw, rh, val) in SET_ROWS:
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                if key.startswith("tab:"):
                    globals()["set_tab"] = key[4:]
                elif key.startswith("board:"):
                    globals()["theme"] = int(key[6:])
                elif key.startswith("piece:"):
                    idx = int(key[6:])
                    globals()["piece_style"] = idx
                    globals()["view_2d"] = (PIECE_SETS[idx]["kind"] == "2d")
                elif key == "view3d":
                    globals()["view_2d"] = not view_2d
                elif key == "coords":
                    globals()["coords_on"] = not coords_on
                elif key == "last":
                    globals()["highlight_last"] = not highlight_last
                elif key == "moves":
                    globals()["show_moves"] = not show_moves
                elif key == "captured":
                    globals()["captured_on"] = not captured_on
                elif key == "material":
                    globals()["material_on"] = not material_on
                elif key == "sound":
                    globals()["sounds_on"] = not sounds_on
                _apply_look()
                _save_prefs()
                return
        if _hit(BTN_BACK, x, y):
            mode = "menu"
        return

    # --- the quick look panel, when it is open ---
    if look_open:
        for (kind, idx, rx, ry, rw, rh) in LOOK_ROWS:
            if not (rx <= x <= rx + rw and ry <= y <= ry + rh):
                continue
            if kind == "close":
                globals()["look_open"] = False
                return
            if kind == "board":
                globals()["theme"] = idx
            elif kind == "piece":
                globals()["piece_style"] = idx
                globals()["view_2d"] = (PIECE_SETS[idx]["kind"] == "2d")
            elif kind == "all":
                globals()["look_open"] = False
                mode = "settings"
                globals()["set_tab"] = "boards"
                return
            elif kind == "close":
                globals()["look_open"] = False
                return
            elif kind == "bprev":
                globals()["look_bpage"] = max(0, look_bpage - 1)
                return
            elif kind == "bnext":
                globals()["look_bpage"] = min(
                    (len(BOARDS) - 1) // LOOK_PER_PAGE, look_bpage + 1)
                return
            elif kind == "pprev":
                globals()["look_ppage"] = max(0, look_ppage - 1)
                return
            elif kind == "pnext":
                globals()["look_ppage"] = min(
                    (len(PIECE_SETS) - 1) // LOOK_PER_PAGE, look_ppage + 1)
                return
            _apply_look()
            _save_prefs()
            return
        # a tap outside the panel closes it
        globals()["look_open"] = False
        return

    # --- playing ---
    if pending_promotion:
        for (kind, rx, ry, rw, rh) in PROMO_RECTS:
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                frm, to = pending_promotion
                pending_promotion = None
                _play_local(frm, to, kind)
                return
        return

    if _hit(BTN_MENU, x, y):
        mode = "menu"
        return
    if _hit(BTN_RESTART, x, y):
        if _net_on:
            # a new game has to be agreed by both sides; doing it here would
            # leave the other device on the old position
            return
        start_game(players_mode, level, player_side if player_side != "alt" else "w")
        return
    if _hit(BTN_LOOK, x, y):
        globals()["look_open"] = not look_open
        return
    if _hit(BTN_UNDO, x, y):
        if _net_on:
            return          # undo is local; in a room it would desync the game
        _undo_pair()
        return
    if _hit(BTN_HINT, x, y):
        _ask_hint()
        return

    if result:
        # tapping the result starts a fresh game
        cx, cy = BX + BOARD / 2, BY + BH / 2
        if abs(x - cx) < BOARD * 0.4 and abs(y - cy) < BOARD * 0.2:
            start_game(players_mode, level, player_side if player_side != "alt" else "w")
        return

    sq_i = _sq_at(x, y)
    if sq_i < 0:
        return

    # a move to a square already offered
    for mv in legal_for_selected:
        if mv[1] == sq_i:
            if mv[2]:
                pending_promotion = (mv[0], mv[1])
                return
            _play_local(mv[0], mv[1], "")
            return

    p = board[sq_i]
    my_turn = _my_turn()
    if p != "." and _side(p) == turn and not my_turn:
        # say why the tap did nothing, instead of looking broken
        globals()["notice"] = "It is %s's move." % (
            "White" if turn == "w" else "Black")
        globals()["notice_t"] = 2.2
    if p != "." and _side(p) == turn and my_turn:
        if selected == sq_i:
            selected = -1
            legal_for_selected = []
        else:
            selected = sq_i
            legal_for_selected = [m for m in
                                  legal_moves(board, turn, ep_square, castle)
                                  if m[0] == sq_i]
    else:
        selected = -1
        legal_for_selected = []


def _my_turn():
    """Whose move it is, from this device's point of view."""
    if players_mode == "two":
        return True
    if players_mode == "online":
        return _online_my_turn()
    if player_side == "alt":
        return True
    return turn == player_side


notice = ""              # a short line explaining the last tap
notice_t = 0.0

_net_on = False
_net_host = True
_net_side = "w"


def set_net(on, host, side):
    global _net_on, _net_host, _net_side
    _net_on = bool(on)
    _net_host = bool(host)
    _net_side = side if side in ("w", "b") else "w"


def _online_my_turn():
    if not _net_on:
        return True
    return turn == _net_side


def _play_local(frm, to, promo):
    """A move made on this device."""
    # Match on the two squares only: legal_moves always reports the promotion
    # as "", so comparing the whole triple rejected every promotion.
    legal = [(m[0], m[1]) for m in legal_moves(board, turn, ep_square, castle)]
    if (frm, to) not in legal:
        return False
    mv = (frm, to, promo)
    apply_move(mv)
    if _net_on:
        _send(mv)
    if players_mode == "ai" and not result:
        if player_side == "alt" or turn != player_side:
            pass
    _after_move()
    return True


def _tick_notice(dt):
    global notice_t, notice
    if notice_t > 0:
        notice_t = max(0.0, notice_t - dt)
        if notice_t == 0:
            notice = ""


def _after_move():
    global ai_thinking
    if result:
        _sound("end")
        _bump_stats(result, players_mode)
        return
    _sound("move")
    if players_mode == "ai" and not result:
        ai_thinking = 0.25
    if _net_on and not _net_host:
        return
    if _net_on and _net_host:
        _push_state()


def _undo_pair():
    # Guarded here as well as at the button: undo is local, and in a room it
    # would take this board back while the other one stayed put.
    if _net_on:
        return False
    """Take back one move, or two when playing the computer."""
    if not history:
        return
    undo()
    if players_mode == "ai" and history and turn != player_side and player_side != "alt":
        undo()
    selected_reset()


def selected_reset():
    global selected, legal_for_selected
    selected = -1
    legal_for_selected = []


def _ask_hint():
    global hint_move
    if players_mode == "online":
        return                     # no hints in a room, on either side
    if result or not _my_turn():
        return
    mv = best_move(turn, 3)
    hint_move = (mv[0], mv[1]) if mv else None
    if hint_move:
        _sound("hint")


def _sound(what):
    if not sounds_on or not JS:
        return
    try:
        window.kheloChessSound(what)
    except Exception:
        pass


STATS_KEY = "khelo_chess_stats"
stats = {"games": 0, "wins": 0, "losses": 0, "draws": 0, "best_level": 1}


def _bump_stats(res, vs):
    global stats
    if not res:
        return
    stats["games"] = stats.get("games", 0) + 1
    mine = "1-0" if player_side == "w" else "0-1"
    if res == "1/2-1/2":
        stats["draws"] = stats.get("draws", 0) + 1
    elif res == mine:
        # `or vs != "ai"` made this true for every online and two-player game,
        # so a loss was recorded as a win on the device and on the profile
        stats["wins"] = stats.get("wins", 0) + 1
        stats["best_level"] = max(stats.get("best_level", 1), level)
    else:
        stats["losses"] = stats.get("losses", 0) + 1
    try:
        if JS:
            window.localStorage.setItem(STATS_KEY, json.dumps(stats))
    except Exception:
        pass
    try:
        if JS:
            window.recordGame("chess", res == mine or vs != "ai")
    except Exception:
        pass


def _load_stats():
    global stats
    if not JS:
        return
    try:
        raw = window.localStorage.getItem(STATS_KEY)
        if raw:
            stats.update(json.loads(raw))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# the frame
# ---------------------------------------------------------------------------
def update(dt):
    global t, ai_thinking, clock
    t += dt
    _tick_notice(dt)

    if mode != "play":
        return

    if ai_thinking > 0:
        ai_thinking -= dt
        if ai_thinking <= 0:
            ai_thinking = 0.0
            if not result and players_mode == "ai":
                if player_side == "alt" or turn != player_side:
                    mv = best_move(turn, depth_for(level))
                    if mv:
                        apply_move(mv)
                        _after_move()

    if clock_on and not result:
        clock[turn] = max(0.0, clock[turn] - dt)
        if clock[turn] <= 0:
            _time_out()


def _time_out():
    global result, result_text
    if result:
        return
    result = "0-1" if turn == "w" else "1-0"
    result_text = ("Time - Black wins" if result == "0-1" else "Time - White wins")
    _sound("end")


def draw():
    global canvas, ctx
    if canvas is None:
        return
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, W, H)
    if mode == "menu":
        draw_menu()
    elif mode == "settings":
        draw_settings()
    else:
        draw_play()


def set_canvas(c, cx):
    global canvas, ctx
    canvas = c
    ctx = cx


# ---------------------------------------------------------------------------
# what the online room sends and receives
# ---------------------------------------------------------------------------
def snapshot():
    return json.dumps({
        "b": "".join(board),
        "t": turn,
        "c": "".join(k for k in ("K", "Q", "k", "q") if castle.get(k)),
        "e": ep_square,
        "h": halfmove,
        "f": fullmove,
        "l": list(last_move) if last_move else None,
        "m": move_log[-40:],
        "cw": captured_by_white[-8:],
        "cb": captured_by_black[-8:],
        "r": result,
        "rt": result_text,
        "ply": ply,          # how many half-moves this position has seen
    })


def apply_net(raw):
    """A guest receives the host's position and simply shows it."""
    global board, turn, castle, ep_square, halfmove, fullmove, last_move
    global move_log, captured_by_white, captured_by_black, result, result_text
    global selected, legal_for_selected, hint_move, ply, pending_promotion
    try:
        d = json.loads(raw)
    except Exception:
        return False
    if not isinstance(d, dict) or len(d.get("b", "")) != 64:
        return False

    # A heartbeat sent before the guest's own move can land after it. Applying
    # it would wipe the move off the guest's board and leave both players
    # waiting. The check has to happen BEFORE anything is written: it used to
    # sit further down, so the board was already overwritten by the time it
    # returned False.
    incoming = int(d.get("ply", -1))
    if incoming >= 0 and incoming < ply:
        return False

    board = list(d["b"])
    turn = "b" if d.get("t") == "b" else "w"
    cset = d.get("c", "")
    castle = {"K": "K" in cset, "Q": "Q" in cset, "k": "k" in cset, "q": "q" in cset}
    ep_square = int(d.get("e", -1))
    halfmove = int(d.get("h", 0))
    fullmove = int(d.get("f", 1))
    lm = d.get("l")
    last_move = tuple(lm) if isinstance(lm, list) and len(lm) == 2 else None
    move_log = list(d.get("m", []))
    captured_by_white = list(d.get("cw", []))
    captured_by_black = list(d.get("cb", []))
    result = d.get("r", "")
    result_text = d.get("rt", "")
    if incoming >= 0:
        ply = incoming
    selected = -1
    legal_for_selected = []
    hint_move = None
    pending_promotion = None      # a picker left open would promote a stale move
    return True


# the host applies a move a guest asked for
def net_action(raw):
    try:
        d = json.loads(raw)
    except Exception:
        return
    if not isinstance(d, dict):
        return
    if d.get("a") != "move":
        return
    try:
        frm, to = int(d.get("f", -1)), int(d.get("t", -1))
    except Exception:
        return
    promo = str(d.get("p", "") or "")
    legal = legal_moves(board, turn, ep_square, castle)
    if not any(m[0] == frm and m[1] == to for m in legal):
        _push_state()
        return
    # the promotion has to be one the rules actually offer. Anything else -
    # "" or "k" - used to be written straight onto the board.
    allowed = {m[2] for m in legal if m[0] == frm and m[1] == to and m[2]}
    if allowed:
        promo = promo if promo in allowed else "q"
    else:
        promo = ""
    apply_move((frm, to, promo))
    _after_move()


_push_state = lambda: None
net_error = ""                  # why a move could not be sent, if it could not


def set_pusher(fn):
    global _push_state
    _push_state = fn


def _send(mv):
    """
    Hand the guest's move to the page, which pushes it to the host.

    A missing netAction used to be swallowed here, so a guest could play all
    game while the host never saw a single move. If the page has not wired it
    up, say so rather than pretending the move went out.
    """
    global net_error
    if not JS or _net_host:
        return
    try:
        fn = getattr(window, "netAction", None)
        if fn is None:
            net_error = "This device cannot send moves. Reload the page."
            return
        who = ""
        try:
            who = window.netUid()
        except Exception:
            who = ""
        fn(json.dumps({"a": "move", "f": mv[0], "t": mv[1],
                       "p": mv[2], "from": who}))
        net_error = ""
    except Exception as e:
        net_error = "Could not send the move: %s" % e


# ---------------------------------------------------------------------------
# a few small helpers the page asks for
# ---------------------------------------------------------------------------
def get_mode():
    return mode


def get_level():
    return level


def get_result():
    return result


def get_stats():
    return json.dumps(stats)


def get_prefs():
    return json.dumps({"theme": theme, "view": view, "sounds": sounds_on,
                       "side": player_side, "helper": helper_on})


def new_game():
    start_game(players_mode, level, player_side if player_side != "alt" else "w")


def boot():
    global mode
    _load_prefs()
    _load_stats()
    _apply_look()
    mode = "menu"


def start_online(side):
    """
    A room has started: play from this seat.

    set_net has to be called here. Without it the game never knew it was
    online, _net_on stayed false, and the player whose turn it was not could
    still pick up the other side's pieces and move them.
    """
    global players_mode, mode, player_side, clock_on
    players_mode = "online"
    player_side = side if side in ("w", "b") else "w"
    reset(side=player_side, lvl=level, vs="online")
    set_net(True, player_side == "w", player_side)
    _apply_flip()          # Black at the bottom, for the player who has Black
    mode = "play"
    clock_on = False


def tap_xy(x, y):
    tap(x, y)

def _icon_lock(x, y, s, colour="#f2efe9"):
    ctx.strokeStyle = colour
    ctx.fillStyle = colour
    ctx.lineWidth = max(1.5, s * 0.13)
    ctx.beginPath()
    ctx.arc(x, y - s * 0.18, s * 0.26, math.pi, 0)
    ctx.stroke()
    _rr(x - s * 0.34, y - s * 0.16, s * 0.68, s * 0.54, s * 0.10, fill=colour)


def _icon_people(x, y, s, colour="#f0e8dc"):
    ctx.fillStyle = colour
    ctx.beginPath()
    ctx.arc(x - s * 0.20, y - s * 0.18, s * 0.16, 0, 6.2832)
    ctx.fill()
    ctx.beginPath()
    ctx.arc(x + s * 0.20, y - s * 0.10, s * 0.13, 0, 6.2832)
    ctx.fill()
    ctx.beginPath()
    ctx.ellipse(x - s * 0.20, y + s * 0.26, s * 0.26, s * 0.20, 0, 0, 6.2832)
    ctx.fill()
    ctx.beginPath()
    ctx.ellipse(x + s * 0.20, y + s * 0.30, s * 0.20, s * 0.16, 0, 0, 6.2832)
    ctx.fill()


def _icon_crown(x, y, s, colour="#f5c518"):
    ctx.fillStyle = colour
    ctx.beginPath()
    ctx.moveTo(x - s * 0.44, y + s * 0.22)
    ctx.lineTo(x - s * 0.34, y - s * 0.24)
    ctx.lineTo(x - s * 0.12, y + s * 0.02)
    ctx.lineTo(x, y - s * 0.30)
    ctx.lineTo(x + s * 0.12, y + s * 0.02)
    ctx.lineTo(x + s * 0.34, y - s * 0.24)
    ctx.lineTo(x + s * 0.44, y + s * 0.22)
    ctx.closePath()
    ctx.fill()


def _icon_share(x, y, s, colour="#ffffff"):
    ctx.strokeStyle = colour
    ctx.lineWidth = max(1.6, s * 0.12)
    ctx.lineCap = "round"
    ctx.beginPath()
    ctx.moveTo(x - s * 0.24, y + s * 0.24)
    ctx.lineTo(x + s * 0.24, y - s * 0.24)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(x - s * 0.02, y - s * 0.24)
    ctx.lineTo(x + s * 0.24, y - s * 0.24)
    ctx.lineTo(x + s * 0.24, y + s * 0.02)
    ctx.stroke()


def _icon_bulb(x, y, s, colour="#f3e9da"):
    ctx.strokeStyle = colour
    ctx.fillStyle = colour
    ctx.lineWidth = max(1.4, s * 0.10)
    ctx.beginPath()
    ctx.arc(x, y - s * 0.10, s * 0.26, math.pi * 0.85, math.pi * 0.15)
    ctx.stroke()
    _rr(x - s * 0.13, y + s * 0.16, s * 0.26, s * 0.20, s * 0.05, fill=colour)


def _icon_palette(x, y, s, colour="#f3e9da"):
    """A palette, for the quick look panel."""
    ctx.save()
    ctx.strokeStyle = colour
    ctx.lineWidth = max(1.6, s * 0.16)
    ctx.beginPath()
    ctx.arc(x, y, s * 0.78, 0.5, 6.0)
    ctx.stroke()
    for i, a in enumerate((-0.5, 0.5, 1.6, 2.7)):
        ctx.beginPath()
        ctx.arc(x + math.cos(a) * s * 0.40, y + math.sin(a) * s * 0.40, s * 0.14, 0, 6.2832)
        ctx.fillStyle = ("#e8b44a", "#7fd4a0", "#7fb8e8", "#e88a8a")[i]
        ctx.fill()
    ctx.restore()


def _draw_look_panel(l, t, r, b):
    """Every board colour and every piece set, in pages, right on the board."""
    global LOOK_ROWS
    LOOK_ROWS = []

    pw = min((r - l) * 0.92, 460.0 * UI)
    pad = pw * 0.05
    cols = 6
    gap = pw * 0.014
    cw = (pw - pad * 2 - gap * (cols - 1)) / cols
    lab = max(10.0, cw * 0.30)
    row_h = cw * 0.78
    ph = pad + lab * 1.5 + cw + lab * 2.8 + row_h * 2 + gap + lab * 3.0 + pad

    px = (l + r) / 2 - pw / 2
    py = (t + b) / 2 - ph / 2

    ctx.fillStyle = "rgba(8,6,4,0.55)"
    ctx.fillRect(l, t, r - l, b - t)
    _rr(px, py, pw, ph, 10, fill="rgba(24,17,11,0.98)",
        stroke="rgba(255,235,210,0.28)", lw=1.5)

    y = py + pad

    # ---- boards, in pages ----
    bpages = (len(BOARDS) + LOOK_PER_PAGE - 1) // LOOK_PER_PAGE
    _txt("BOARD  %d/%d" % (look_bpage + 1, bpages), px + pad, y + lab * 0.5,
         lab, "#9d8d78", align="left", weight="800")
    if bpages > 1:
        _txt("\u2039", px + pw - pad - lab * 2.2, y + lab * 0.5, lab * 1.6,
             "#c9b79f", align="right")
        _txt("\u203a", px + pw - pad, y + lab * 0.5, lab * 1.6,
             "#c9b79f", align="right")
        LOOK_ROWS.append(("bprev", 0, px + pw - pad - lab * 2.6, y - lab * 0.4,
                          lab * 1.5, lab * 1.8))
        LOOK_ROWS.append(("bnext", 0, px + pw - pad - lab * 0.6, y - lab * 0.4,
                          lab * 1.5, lab * 1.8))
    y += lab * 1.5
    start_i = look_bpage * LOOK_PER_PAGE
    for slot in range(LOOK_PER_PAGE):
        i = start_i + slot
        if i >= len(BOARDS):
            break
        x = px + pad + slot * (cw + gap)
        bd = BOARDS[i]
        _rr(x, y, cw, cw, 3, fill=bd["frame"])
        h2 = cw * 0.34
        for dr in range(2):
            for dc in range(2):
                ctx.fillStyle = bd["light"] if (dr + dc) % 2 == 0 else bd["dark"]
                ctx.fillRect(x + cw * 0.13 + dc * h2, y + cw * 0.13 + dr * h2,
                             h2 + 0.4, h2 + 0.4)
        if i == theme:
            ctx.strokeStyle = "#2fa84f"
            ctx.lineWidth = 2.5
            ctx.strokeRect(x + 1, y + 1, cw - 2, cw - 2)
        LOOK_ROWS.append(("board", i, x, y, cw, cw))
    y += cw + lab * 2.8

    # ---- pieces, in pages ----
    ppages = (len(PIECE_SETS) + LOOK_PER_PAGE - 1) // LOOK_PER_PAGE
    _txt("PIECES  %d/%d" % (look_ppage + 1, ppages), px + pad, y - lab * 1.15,
         lab, "#9d8d78", align="left", weight="800")
    if ppages > 1:
        _txt("\u2039", px + pw - pad - lab * 2.2, y - lab * 1.15, lab * 1.6,
             "#c9b79f", align="right")
        _txt("\u203a", px + pw - pad, y - lab * 1.15, lab * 1.6,
             "#c9b79f", align="right")
        LOOK_ROWS.append(("pprev", 0, px + pw - pad - lab * 2.6, y - lab * 2.0,
                          lab * 1.5, lab * 1.8))
        LOOK_ROWS.append(("pnext", 0, px + pw - pad - lab * 0.6, y - lab * 2.0,
                          lab * 1.5, lab * 1.8))
    pstart = look_ppage * LOOK_PER_PAGE
    for slot in range(LOOK_PER_PAGE):
        i = pstart + slot
        if i >= len(PIECE_SETS):
            break
        st = PIECE_SETS[i]
        r2, c2 = divmod(slot, 3)
        x = px + pad + c2 * (cw + gap) * 2
        yy = y + r2 * (row_h + gap * 0.6)
        w2 = cw * 2 + gap
        _rr(x, yy, w2, row_h, 4, fill="rgba(38,27,18,0.95)",
            stroke="rgba(255,235,210,0.16)")
        _flat_piece("k", x + row_h * 0.42, yy + row_h / 2, row_h * 0.74, st)
        _flat_piece("K", x + row_h * 0.95, yy + row_h / 2, row_h * 0.74, st)
        _txt(st["name"], x + w2 * 0.60, yy + row_h * 0.38, max(7, row_h * 0.24),
             "#e8ddcc", align="left", weight="700")
        _txt("3D" if st["kind"] == "3d" else "2D",
             x + w2 * 0.60, yy + row_h * 0.76, max(8, row_h * 0.24),
             "#7f9a7f" if st["kind"] == "3d" else "#c9a06a",
             align="left", weight="800")
        if i == piece_style:
            ctx.strokeStyle = "#2fa84f"
            ctx.lineWidth = 2
            ctx.strokeRect(x + 1, yy + 1, w2 - 2, row_h - 2)
        LOOK_ROWS.append(("piece", i, x, yy, w2, row_h))
    y += row_h * 2 + gap * 0.6 + lab * 1.6

    bh = max(30.0, lab * 2.4)
    _rr(px + pad, y, pw - pad * 2, bh, 6,
        fill="rgba(48,33,21,0.95)", stroke="rgba(255,235,210,0.18)")
    _txt("ALL SETTINGS", px + pw / 2, y + bh / 2, lab * 0.92,
         "#efe4d6", weight="700")
    LOOK_ROWS.append(("all", 0, px + pad, y, pw - pad * 2, bh))

    LOOK_ROWS.append(("close", 0, px, py, pw, lab * 2.2))
    _txt("\u00d7", px + pw - pad * 0.5, py + lab * 0.9, lab * 1.5,
         "#c9b79f", align="right")


def _icon_undo(x, y, s, colour="#f3e9da"):
    """A curved arrow pointing back, drawn as an arc with a proper head."""
    ctx.save()
    ctx.strokeStyle = colour
    ctx.lineWidth = max(1.8, s * 0.17)
    ctx.lineCap = "round"
    ctx.beginPath()
    ctx.arc(x, y + s * 0.06, s * 0.52, 3.6, 6.05)
    ctx.stroke()
    # the arrow head, sitting on the end of the arc
    hx = x - s * 0.50
    hy = y - s * 0.16
    ctx.beginPath()
    ctx.moveTo(hx + s * 0.05, hy - s * 0.30)
    ctx.lineTo(hx - s * 0.16, hy + s * 0.02)
    ctx.lineTo(hx + s * 0.20, hy + s * 0.06)
    ctx.closePath()
    ctx.fillStyle = colour
    ctx.fill()
    ctx.restore()


def _icon_restart(x, y, s, colour="#f3e9da"):
    """
    A new game: a flag on a pole. It used to be a second circular arrow, which
    read as a duplicate of undo.
    """
    ctx.save()
    ctx.strokeStyle = colour
    ctx.fillStyle = colour
    ctx.lineWidth = max(1.8, s * 0.15)
    ctx.lineCap = "round"
    ctx.beginPath()
    ctx.moveTo(x - s * 0.42, y - s * 0.72)
    ctx.lineTo(x - s * 0.42, y + s * 0.74)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(x - s * 0.42, y - s * 0.68)
    ctx.lineTo(x + s * 0.62, y - s * 0.46)
    ctx.lineTo(x + s * 0.30, y - s * 0.26)
    ctx.lineTo(x + s * 0.62, y - s * 0.06)
    ctx.lineTo(x - s * 0.42, y + s * 0.16)
    ctx.closePath()
    ctx.fill()
    ctx.restore()


def _icon_menu(x, y, s, colour="#f3e9da"):
    ctx.strokeStyle = colour
    ctx.lineWidth = max(1.8, s * 0.14)
    ctx.lineCap = "round"
    for i in (-1, 0, 1):
        ctx.beginPath()
        ctx.moveTo(x - s * 0.30, y + i * s * 0.22)
        ctx.lineTo(x + s * 0.30, y + i * s * 0.22)
        ctx.stroke()


def get_log():
    return json.dumps(move_log)
