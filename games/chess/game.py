# ---------------------------------------------------------------------------
# Khelo Chess - rules, a computer opponent, and everything drawn on a canvas
#
# The board is a list of 64 characters. Uppercase is White, lowercase is
# Black, and "." is an empty square. Index 0 is a8 and index 63 is h1, so
# rank and file come straight out of divmod().
# ---------------------------------------------------------------------------

import math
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
result_text = ""

mode = "menu"                   # menu | settings | play
players_mode = "ai"             # ai | two | online
level = 1                       # 1..10, only 1..3 unlocked
player_side = "w"               # w | b | alt
helper_on = True
sounds_on = True
view = "horiz"                  # horiz | vert
theme = 0                       # index into THEMES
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
    global hint_move

    frm, to, promo = mv
    p = board[frm]
    side = _side(p)
    kind = p.lower()

    note = _notate(board, mv, side, ep_square, castle)

    # a capture, including en passant
    taken = board[to]
    if kind == "p" and to == ep_square and board[to] == ".":
        taken = board[to + (8 if side == "w" else -8)]
    if taken != ".":
        if side == "w":
            captured_by_white.append(taken.lower())
        else:
            captured_by_black.append(taken.upper())

    history.append((list(board), turn, dict(castle), ep_square, halfmove, fullmove,
                    list(move_log), list(captured_by_white), list(captured_by_black),
                    last_move, result))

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
    global result, result_text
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
    # not enough material to mate
    pieces = [p.lower() for p in board if p != "."]
    if all(p in ("k", "b", "n") for p in pieces) and len(pieces) <= 3:
        result = "1/2-1/2"
        result_text = "Draw - not enough pieces left"


def undo():
    global board, turn, castle, ep_square, halfmove, fullmove, result, result_text
    global last_move, move_log, captured_by_white, captured_by_black, selected
    global legal_for_selected, hint_move
    if not history:
        return False
    (board, turn, castle, ep_square, halfmove, fullmove,
     move_log, captured_by_white, captured_by_black, last_move, result) = history.pop()
    result_text = ""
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


def _search(bd, side, ep, cast, depth, alpha, beta):
    _nodes[0] += 1
    if _nodes[0] > 120000:          # keep the page responsive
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
THEMES = [
    {"name": "Classic", "light": "#e8d3ae", "dark": "#9a6b3f", "edge": "#6b4526",
     "board": "#7a5230", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Walnut",  "light": "#dcc09a", "dark": "#8a5a34", "edge": "#5d3a1f",
     "board": "#6d4726", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Green",   "light": "#e6e2cf", "dark": "#4e7a4e", "edge": "#35562f",
     "board": "#3d6139", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Marble",  "light": "#eef0f2", "dark": "#8b949e", "edge": "#5c646c",
     "board": "#6f777f", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Ice",     "light": "#eaf4ff", "dark": "#7fa8c9", "edge": "#4f7590",
     "board": "#5d84a0", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Night",   "light": "#4a4f57", "dark": "#2b2f35", "edge": "#1a1d21",
     "board": "#23262b", "hi": "#35d07f", "sel": "#35d07f", "last": "#3fa9e0"},
]

CELL = 60.0
BX, BY = 40.0, 40.0
BOARD = 480.0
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
SET_ROWS = []            # (key, x, y, w, h, value)
PROMO_RECTS = []         # (piece, x, y, w, h)


def set_size(w, h):
    global W, H, CELL, BX, BY, BOARD, PORTRAIT, UI
    W, H = float(w), float(h)
    PORTRAIT = H > W * 1.05
    if PORTRAIT:
        # board across the top, controls underneath
        BOARD = min(W - 24.0, H * 0.56)
        CELL = BOARD / 8.0
        BX = (W - BOARD) / 2.0
        BY = max(56.0, H * 0.075)
    else:
        BOARD = min(H - 96.0, W * 0.62)
        CELL = BOARD / 8.0
        BX = (W - BOARD) / 2.0
        BY = (H - BOARD) / 2.0 - 8.0
    UI = max(0.75, min(1.5, min(W, H) / 560.0))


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


def _xy(sq):
    """Board square index to canvas x, y of its top-left corner."""
    f, r = _filerank(sq)
    return BX + f * CELL, BY + r * CELL


def _sq_at(x, y):
    f = int((x - BX) // CELL)
    r = int((y - BY) // CELL)
    if 0 <= f < 8 and 0 <= r < 8:
        return r * 8 + f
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
        # a soft shadow under it, so it does not float
        _shadow(cx, cy + s * 0.40, s * 0.34, s * 0.085)
        try:
            # a soft dark edge, so a pale piece still separates from a pale square
            ctx.save()
            ctx.shadowColor = "rgba(20,12,4,0.55)"
            ctx.shadowBlur = s * 0.075
            ctx.shadowOffsetY = s * 0.012
            ctx.drawImage(img, cx - s * 0.63, cy - s * 0.68, s * 1.26, s * 1.26)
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
# layout - everything is measured from these, so the board fits any screen
# ---------------------------------------------------------------------------
THEMES = [
    {"name": "Classic", "light": "#e8d3ae", "dark": "#9a6b3f", "edge": "#6b4526",
     "board": "#7a5230", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Walnut",  "light": "#dcc09a", "dark": "#8a5a34", "edge": "#5d3a1f",
     "board": "#6d4726", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Green",   "light": "#e6e2cf", "dark": "#4e7a4e", "edge": "#35562f",
     "board": "#3d6139", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Marble",  "light": "#eef0f2", "dark": "#8b949e", "edge": "#5c646c",
     "board": "#6f777f", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Ice",     "light": "#eaf4ff", "dark": "#7fa8c9", "edge": "#4f7590",
     "board": "#5d84a0", "hi": "#2fa84f", "sel": "#2fa84f", "last": "#3fa9e0"},
    {"name": "Night",   "light": "#4a4f57", "dark": "#2b2f35", "edge": "#1a1d21",
     "board": "#23262b", "hi": "#35d07f", "sel": "#35d07f", "last": "#3fa9e0"},
]

CELL = 60.0
BX, BY = 40.0, 40.0
BOARD = 480.0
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
SET_ROWS = []            # (key, x, y, w, h, value)
PROMO_RECTS = []         # (piece, x, y, w, h)


def set_size(w, h):
    global W, H, CELL, BX, BY, BOARD, PORTRAIT, UI
    W, H = float(w), float(h)
    PORTRAIT = H > W * 1.05
    if PORTRAIT:
        # board across the top, controls underneath
        BOARD = min(W - 24.0, H * 0.56)
        CELL = BOARD / 8.0
        BX = (W - BOARD) / 2.0
        BY = max(56.0, H * 0.075)
    else:
        BOARD = min(H - 96.0, W * 0.62)
        CELL = BOARD / 8.0
        BX = (W - BOARD) / 2.0
        BY = (H - BOARD) / 2.0 - 8.0
    UI = max(0.75, min(1.5, min(W, H) / 560.0))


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


def _xy(sq):
    """Board square index to canvas x, y of its top-left corner."""
    f, r = _filerank(sq)
    return BX + f * CELL, BY + r * CELL


def _sq_at(x, y):
    f = int((x - BX) // CELL)
    r = int((y - BY) // CELL)
    if 0 <= f < 8 and 0 <= r < 8:
        return r * 8 + f
    return -1


def _hit(rect, x, y):
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


# ---------------------------------------------------------------------------
# the pieces, drawn as shapes so they stay sharp at any size
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------

def _paint_board():
    global _board_cache, _board_key
    key = (int(W), int(H), round(CELL, 2), round(BX, 2), round(BY, 2),
           theme, dpr, PORTRAIT)
    if _board_cache is not None and _board_key == key:
        return _board_cache

    from js import document
    c = document.createElement("canvas")
    c.width = max(1, int(W * dpr))
    c.height = max(1, int(H * dpr))
    g = c.getContext("2d")
    g.setTransform(dpr, 0, 0, dpr, 0, 0)

    th = _theme()
    # the table the board sits on
    grd = g.createLinearGradient(0, 0, W, H)
    grd.addColorStop(0, th["board"])
    grd.addColorStop(1, "#2a1b10")
    g.fillStyle = grd
    g.fillRect(0, 0, W, H)

    # wood grain, faint
    g.globalAlpha = 0.06
    g.strokeStyle = "#000000"
    for i in range(0, int(W + H), 26):
        g.beginPath()
        g.moveTo(i, 0)
        g.lineTo(i - H * 0.3, H)
        g.lineWidth = 1
        g.stroke()
    g.globalAlpha = 1.0

    # a soft vignette, so the table feels lit from the middle
    vg = g.createRadialGradient(W / 2, H / 2, min(W, H) * 0.25,
                                W / 2, H / 2, max(W, H) * 0.72)
    vg.addColorStop(0, "rgba(0,0,0,0)")
    vg.addColorStop(1, "rgba(0,0,0,0.55)")
    g.fillStyle = vg
    g.fillRect(0, 0, W, H)

    # the frame around the squares
    pad = CELL * 0.22
    g.fillStyle = th["edge"]
    g.fillRect(BX - pad, BY - pad, BOARD + pad * 2, BOARD + pad * 2)

    g.strokeStyle = "rgba(255,240,215,0.18)"
    g.lineWidth = 1
    g.strokeRect(BX - pad + 0.5, BY - pad + 0.5, BOARD + pad * 2 - 1, BOARD + pad * 2 - 1)

    # squares
    for r in range(8):
        for f in range(8):
            g.fillStyle = th["light"] if (r + f) % 2 == 0 else th["dark"]
            g.fillRect(BX + f * CELL, BY + r * CELL, CELL + 0.5, CELL + 0.5)

    # file letters and rank numbers, inside the frame
    g.font = "%dpx %s" % (max(8, int(CELL * 0.22)), FONT)
    g.fillStyle = "#f0e6d6"
    g.textAlign = "center"
    g.textBaseline = "middle"
    for f in range(8):
        g.fillText("abcdefgh"[f].upper(), BX + f * CELL + CELL / 2, BY + BOARD + pad * 0.55)
    for r in range(8):
        g.fillText(str(8 - r), BX - pad * 0.5, BY + r * CELL + CELL / 2)

    _board_cache = c
    _board_key = key
    return c


# ---------------------------------------------------------------------------
# the playing screen
# ---------------------------------------------------------------------------

def _side_buttons():
    """Undo, hint and menu, laid out for the current shape of the screen."""
    global BTN_UNDO, BTN_HINT, BTN_MENU, BTN_RESTART
    s = 40.0 * UI
    if PORTRAIT:
        y = BY + BOARD + CELL * 0.55
        BTN_MENU = (BX, y, s, s)
        BTN_RESTART = (BX + s + 8 * UI, y, s, s)
        BTN_UNDO = (BX + BOARD - s, y, s, s)
        BTN_HINT = (BX + BOARD - s * 2 - 8 * UI, y, s, s)
    else:
        x = BX + BOARD + 14 * UI
        BTN_MENU = (x, BY, s, s)
        BTN_RESTART = (x, BY + s + 8 * UI, s, s)
        BTN_HINT = (x, BY + BOARD - s * 2 - 8 * UI, s, s)
        BTN_UNDO = (x, BY + BOARD - s, s, s)


def _btn(rect, icon, on):
    x, y, w, h = rect
    _rr(x, y, w, h, w * 0.24,
        fill="rgba(22,14,8,0.72)" if not on else "rgba(47,168,79,0.85)",
        stroke="rgba(255,240,220,0.18)", lw=1)
    icon(x + w / 2, y + h / 2, w * 0.52)


def _level_name():
    return {1: "BEGINNER LEVEL", 2: "EASY LEVEL", 3: "MEDIUM LEVEL",
            4: "HARD LEVEL", 5: "EXPERT LEVEL"}.get(level, "MASTER LEVEL")


def draw_play():
    _side_buttons()
    th = _theme()
    ctx.drawImage(_paint_board(), 0, 0, W, H)

    # the last move, and the square the player has picked
    if last_move:
        for sq_i in last_move:
            x, y = _xy(sq_i)
            ctx.globalAlpha = 0.35
            ctx.fillStyle = th["last"]
            ctx.fillRect(x, y, CELL, CELL)
            ctx.globalAlpha = 1.0

    if selected >= 0:
        x, y = _xy(selected)
        ctx.globalAlpha = 0.45
        ctx.fillStyle = th["sel"]
        ctx.fillRect(x, y, CELL, CELL)
        ctx.globalAlpha = 1.0
        ctx.strokeStyle = th["sel"]
        ctx.lineWidth = max(2.0, CELL * 0.06)
        ctx.strokeRect(x + 1, y + 1, CELL - 2, CELL - 2)

    # king in check gets a red wash
    if not result and in_check(board, turn):
        k = king_square(board, turn)
        if k >= 0:
            x, y = _xy(k)
            ctx.globalAlpha = 0.45
            ctx.fillStyle = "#e8453c"
            ctx.fillRect(x, y, CELL, CELL)
            ctx.globalAlpha = 1.0

    # where the selected piece may go
    for mv in legal_for_selected:
        x, y = _xy(mv[1])
        cx, cy = x + CELL / 2, y + CELL / 2
        if board[mv[1]] != "." or (board[selected].lower() == "p" and mv[1] == ep_square):
            ctx.strokeStyle = "rgba(40,170,80,0.95)"
            ctx.lineWidth = max(2.0, CELL * 0.07)
            ctx.beginPath()
            ctx.arc(cx, cy, CELL * 0.42, 0, 6.2832)
            ctx.stroke()
        else:
            ctx.fillStyle = "rgba(40,170,80,0.85)"
            ctx.beginPath()
            ctx.arc(cx, cy, CELL * 0.14, 0, 6.2832)
            ctx.fill()

    # the hint, when one was asked for
    if hint_move:
        for sq_i in hint_move:
            x, y = _xy(sq_i)
            ctx.strokeStyle = "rgba(90,200,255,0.95)"
            ctx.lineWidth = max(2.0, CELL * 0.08)
            ctx.strokeRect(x + 2, y + 2, CELL - 4, CELL - 4)

    # the pieces
    for i, p in enumerate(board):
        if p == ".":
            continue
        x, y = _xy(i)
        _draw_piece(p, x + CELL / 2, y + CELL / 2, CELL)

    # captured pieces, along the top and bottom edge of the board
    _draw_captures()

    # the strip under the board
    strip_y = BY + BOARD + CELL * 0.55 if PORTRAIT else BY + BOARD + CELL * 0.30
    _txt(_level_name(), BX + (CELL * 4 if PORTRAIT else 0),
         strip_y + (20 * UI if PORTRAIT else 18 * UI),
         max(9, 12 * UI), "#efe4d4", align="center", weight="600")
    turn_no = max(1, (len(move_log) // 2) + 1)
    who = "White" if turn == "w" else "Black"
    _txt("%d. %s's move" % (turn_no, who),
         BX + BOARD if PORTRAIT else BX + BOARD,
         strip_y + (20 * UI if PORTRAIT else 18 * UI),
         max(9, 12 * UI), "#e8dcc8", align="right", weight="600")

    # the buttons
    _btn(BTN_MENU, _icon_menu, False)
    _btn(BTN_RESTART, _icon_restart, False)
    _btn(BTN_HINT, _icon_bulb, hint_move is not None)
    _btn(BTN_UNDO, _icon_undo, False)

    # a result, when the game is over
    if result:
        cx, cy = BX + BOARD / 2, BY + BOARD / 2
        _rr(cx - BOARD * 0.34, cy - BOARD * 0.16, BOARD * 0.68, BOARD * 0.32,
            BOARD * 0.03, fill="rgba(10,8,6,0.88)", stroke="rgba(255,235,210,0.35)", lw=1.5)
        _txt(result_text.split(" - ")[0], cx, cy - BOARD * 0.05,
             max(13, BOARD * 0.055), "#ffffff", weight="800")
        _txt(result_text.split(" - ")[-1], cx, cy + BOARD * 0.03,
             max(10, BOARD * 0.036), "#cbbba6")
        _txt("Tap to play again", cx, cy + BOARD * 0.11,
             max(9, BOARD * 0.030), "#8fa3c0")

    # the promotion picker
    if pending_promotion:
        _draw_promotion()


def _draw_captures():
    """Small pieces along the edge, the way the reference shows them."""
    s = CELL * 0.44
    if captured_by_white:
        for i, p in enumerate(captured_by_white[-8:]):
            _draw_piece(p.upper(), BX + s * 0.7 + i * s * 0.86, BY - CELL * 0.13, s)
    if captured_by_black:
        for i, p in enumerate(captured_by_black[-8:]):
            _draw_piece(p.lower(), BX + s * 0.7 + i * s * 0.86, BY + BOARD + CELL * 0.13, s)


def _draw_promotion():
    global PROMO_RECTS
    PROMO_RECTS = []
    w = CELL * 1.05
    total = w * 4
    x0 = BX + (BOARD - total) / 2
    y0 = BY + (BOARD - w) / 2
    _rr(x0 - 10, y0 - 10, total + 20, w + 20, 12, fill="rgba(12,9,6,0.94)",
        stroke="rgba(255,235,210,0.4)", lw=1.5)
    for i, kind in enumerate("qrbn"):
        x = x0 + i * w
        PROMO_RECTS.append((kind, x, y0, w, w))
        _rr(x + 3, y0 + 3, w - 6, w - 6, 8, fill="rgba(255,255,255,0.06)")
        _draw_piece(kind.upper() if turn == "b" else kind.lower(), x + w / 2, y0 + w / 2, w * 0.92)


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
    global MENU_SLOTS, BTN_PLAY, BTN_SETTINGS, BTN_TWO, BTN_BACK
    _backdrop()
    MENU_SLOTS = []

    pad = W * 0.05
    # header
    head_h = H * 0.10
    _rr(pad, H * 0.035, W - pad * 2, head_h, 6, fill="rgba(24,16,11,0.82)")
    _txt("CHESS", W / 2, H * 0.035 + head_h / 2, min(head_h * 0.52, W * 0.09),
         "#fdf7ec", weight="600", font=SERIF)

    # the coin count, top right
    cw = W * 0.16
    _rr(W - pad - cw, H * 0.035, cw, head_h * 0.62, 6, fill="rgba(24,16,11,0.9)")
    ctx.beginPath()
    ctx.arc(W - pad - cw + cw * 0.22, H * 0.035 + head_h * 0.31, cw * 0.13, 0, 6.2832)
    ctx.fillStyle = "#f5c518"
    ctx.fill()
    _txt("0 GP", W - pad - cw * 0.38, H * 0.035 + head_h * 0.31,
         min(head_h * 0.34, cw * 0.22), "#ffffff", weight="700")

    # a label over the level row
    row_y = H * 0.035 + head_h + H * 0.075
    _txt("CHOOSE A LEVEL", pad + W * 0.02, row_y - H * 0.028,
         max(9, H * 0.022), "#c9b79f", align="left", weight="700")
    row_h = H * 0.19
    cards = [("1", 1, "BEGINNER"), ("2", 2, "EASY"), ("3", 3, "MEDIUM")]
    locked = [("4", 4), ("5", 5), ("6", 6), ("7", 7)]
    n = len(cards) + len(locked) + 1
    gap = W * 0.012
    cw2 = (W - pad * 2 - gap * (n - 1)) / n
    x = pad
    for label, lvl, sub in cards:
        _slot(x, row_y, cw2, row_h, label, False, lvl, sub)
        MENU_SLOTS.append((x, row_y, cw2, row_h, lvl))
        x += cw2 + gap
    for label, lvl in locked:
        _slot(x, row_y, cw2, row_h, label, True, lvl)
        x += cw2 + gap
    # the two player card
    _rr(x, row_y, cw2, row_h, 6, fill="rgba(24,16,11,0.9)", stroke="rgba(255,235,210,0.22)")
    _icon_people(x + cw2 / 2, row_y + row_h * 0.36, row_h * 0.34)
    _txt("TWO", x + cw2 / 2, row_y + row_h * 0.66, row_h * 0.15, "#efe7db")
    _txt("PLAYERS", x + cw2 / 2, row_y + row_h * 0.84, row_h * 0.15, "#efe7db")
    BTN_TWO = (x, row_y, cw2, row_h)

    # the player's record, in the space between the cards and the strip
    mid_y = row_y + row_h + H * 0.075
    if mid_y + H * 0.13 < H - H * 0.34:
        _rr(pad, mid_y, W - pad * 2, H * 0.115, 6,
            fill="rgba(20,13,8,0.72)", stroke="rgba(255,235,210,0.12)")
        cells = [("GAMES", str(stats.get("games", 0))),
                 ("WON", str(stats.get("wins", 0))),
                 ("DRAWN", str(stats.get("draws", 0))),
                 ("BEST LEVEL", str(stats.get("best_level", 1)))]
        cwid = (W - pad * 2) / len(cells)
        for i, (label, val) in enumerate(cells):
            cx = pad + cwid * i + cwid / 2
            _txt(val, cx, mid_y + H * 0.045, min(H * 0.042, cwid * 0.22),
                 "#f7eddd", weight="800")
            _txt(label, cx, mid_y + H * 0.086, max(8, H * 0.019), "#9d8d78", weight="700")

    # premium strip, tucked just above the bottom bar
    by_pre = H - H * 0.16
    py = by_pre - H * 0.10 - H * 0.085
    _rr(pad, py, W - pad * 2, H * 0.085, 6, fill="rgba(26,17,11,0.88)")
    _icon_crown(pad + W * 0.035, py + H * 0.0425, H * 0.048)
    _txt("Chess", pad + W * 0.075, py + H * 0.0425, H * 0.035, "#bdb3a6",
         align="left", weight="600", font=SERIF)
    _txt("PREMIUM", pad + W * 0.145, py + H * 0.0425, H * 0.035, "#f5c518",
         align="left", weight="800", font=SERIF)
    _txt("Unlock All Features", W * 0.55, py + H * 0.0425, H * 0.03, "#ded4c6")

    # the bottom bar: share, PLAY, SETTINGS
    by = H - H * 0.16
    bh = H * 0.095
    share_w = W * 0.10
    _rr(pad, by, share_w, bh, 6, fill="#a01b12")
    _icon_share(pad + share_w / 2, by + bh / 2, bh * 0.46)
    pw = W * 0.52
    _rr(pad + share_w + gap, by, pw, bh, 6, fill="rgba(22,14,9,0.92)",
        stroke="rgba(255,235,210,0.18)")
    _txt("PLAY", pad + share_w + gap + pw / 2, by + bh / 2, bh * 0.46, "#fdf7ec", weight="600")
    BTN_PLAY = (pad + share_w + gap, by, pw, bh)
    sw = W - pad * 2 - share_w - gap - pw - gap
    _rr(pad + share_w + gap + pw + gap, by, sw, bh, 6, fill="rgba(58,40,24,0.92)",
        stroke="rgba(255,235,210,0.16)")
    _txt("SETTINGS", pad + share_w + gap + pw + gap + sw / 2, by + bh / 2,
         min(bh * 0.30, sw * 0.16), "#efe4d6")
    BTN_SETTINGS = (pad + share_w + gap + pw + gap, by, sw, bh)

    # the wild chess badge, above the bar on the right
    bw2, bh2 = W * 0.26, H * 0.075
    bx2, by2 = W - pad - bw2, by - H * 0.10
    _rr(bx2, by2, bw2, bh2, 6, fill="#f5c518")
    _icon_lock(bx2 + bw2 * 0.16, by2 + bh2 / 2, bh2 * 0.44, "#1a1206")
    _txt("WILD CHESS", bx2 + bw2 * 0.58, by2 + bh2 / 2, bh2 * 0.28, "#1a1206", weight="800")


# ---------------------------------------------------------------------------
# the settings screen
# ---------------------------------------------------------------------------
def draw_settings():
    global SET_ROWS, BTN_BACK, BTN_PLAY
    _backdrop()
    SET_ROWS = []

    pad = W * 0.05
    # the row of board designs
    thumb_h = H * 0.13
    n = 6
    gap = W * 0.012
    tw = (W - pad * 2 - gap * (n - 1)) / n
    for i in range(n):
        x = pad + i * (tw + gap)
        _rr(x, H * 0.03, tw, thumb_h, 4, fill=THEMES[i]["light"])
        # a tiny board
        for r in range(8):
            for f in range(8):
                if (r + f) % 2:
                    ctx.fillStyle = THEMES[i]["dark"]
                    ctx.fillRect(x + f * tw / 8, H * 0.03 + r * thumb_h / 8,
                                 tw / 8 + 0.5, thumb_h / 8 + 0.5)
        ctx.strokeStyle = "#2fa84f" if i == theme else "rgba(0,0,0,0.35)"
        ctx.lineWidth = 3 if i == theme else 1
        ctx.strokeRect(x + 1, H * 0.03 + 1, tw - 2, thumb_h - 2)
        SET_ROWS.append(("theme:%d" % i, x, H * 0.03, tw, thumb_h, i))

    rows = [
        ("upgrade", "UPGRADE:", "Chess PREMIUM", None),
        ("view", "VIEW:", "HORIZ.", "VERT."),
        ("sounds", "SOUNDS:", "ON", "OFF"),
        ("side", "PLAY AS:", "WHITE", "BLACK"),
        ("helper", "HELPER:", "ON", "OFF"),
        ("support", "SUPPORT:", "CONTACT US", None),
    ]
    y = H * 0.03 + thumb_h + H * 0.05
    rh = (H * 0.60) / len(rows)
    label_x = pad + W * 0.02
    col_x = W * 0.42
    col_w = (W - pad - col_x - gap) / 2

    for key, label, a, b in rows:
        _txt(label, label_x, y + rh / 2, min(rh * 0.30, W * 0.026), "#241a12",
             align="left", weight="600")
        if key == "upgrade":
            _rr(col_x, y + rh * 0.12, W - pad - col_x, rh * 0.76, 3, fill="rgba(30,22,16,0.9)")
            _txt("Chess", col_x + (W - pad - col_x) * 0.35, y + rh / 2, rh * 0.26, "#b9b0a4",
                 align="right", weight="600", font=SERIF)
            _txt("PREMIUM", col_x + (W - pad - col_x) * 0.37, y + rh / 2, rh * 0.26, "#f5c518",
                 align="left", weight="800", font=SERIF)
            SET_ROWS.append(("upgrade", col_x, y + rh * 0.12, W - pad - col_x, rh * 0.76, None))
        elif key == "support":
            _rr(col_x, y + rh * 0.12, W - pad - col_x, rh * 0.76, 3, fill="rgba(30,22,16,0.9)")
            _txt("CONTACT US", col_x + (W - pad - col_x) / 2, y + rh / 2, rh * 0.24, "#efe6d8")
            SET_ROWS.append(("support", col_x, y + rh * 0.12, W - pad - col_x, rh * 0.76, None))
        elif key == "side":
            # three choices, one row, none of them tucked underneath
            total = W - pad - col_x
            cw3 = (total - gap * 2) / 3
            for i, (label3, val, on) in enumerate((("WHITE", "w", player_side == "w"),
                                                   ("BLACK", "b", player_side == "b"),
                                                   ("ALTERNATELY", "alt", player_side == "alt"))):
                bx3 = col_x + i * (cw3 + gap)
                _rr(bx3, y + rh * 0.12, cw3, rh * 0.76, 3,
                    fill="#1f9d2f" if on else "rgba(30,22,16,0.9)")
                _txt(label3, bx3 + cw3 / 2, y + rh / 2, min(rh * 0.24, cw3 * 0.13), "#ffffff")
                SET_ROWS.append(("side:" + val, bx3, y + rh * 0.12, cw3, rh * 0.76, val))
        else:
            on_a = {"view": view == "horiz", "sounds": sounds_on,
                    "helper": helper_on}[key]
            _rr(col_x, y + rh * 0.12, col_w, rh * 0.76, 3,
                fill="#1f9d2f" if on_a else "rgba(30,22,16,0.9)")
            _txt(a, col_x + col_w / 2, y + rh / 2, rh * 0.24, "#ffffff")
            SET_ROWS.append((key + ":a", col_x, y + rh * 0.12, col_w, rh * 0.76, a))
            _rr(col_x + col_w + gap, y + rh * 0.12, col_w, rh * 0.76, 3,
                fill="rgba(30,22,16,0.9)" if on_a else "#1f9d2f")
            _txt(b, col_x + col_w + gap + col_w / 2, y + rh / 2, rh * 0.24, "#ffffff")
            SET_ROWS.append((key + ":b", col_x + col_w + gap, y + rh * 0.12, col_w, rh * 0.76, b))

        # a thin rule between the rows
        ctx.strokeStyle = "rgba(255,255,255,0.10)"
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(pad, y + rh)
        ctx.lineTo(W - pad, y + rh)
        ctx.stroke()
        y += rh

    # back and rate
    by = H - H * 0.115
    bh = H * 0.075
    half = (W - pad * 2 - gap) / 2
    _rr(pad, by, half, bh, 4, fill="rgba(20,13,8,0.94)")
    _txt("BACK", pad + half / 2, by + bh / 2, bh * 0.36, "#f3ead9")
    BTN_BACK = (pad, by, half, bh)
    _rr(pad + half + gap, by, half, bh, 4, fill="rgba(74,52,26,0.94)")
    _txt("RATE", pad + half + gap + half / 2, by + bh / 2, bh * 0.36, "#f3ead9")


# ---------------------------------------------------------------------------
# starting a game
# ---------------------------------------------------------------------------
def start_game(vs="ai", lvl=1, side=None):
    global mode, players_mode, level, player_side
    global clock_on
    players_mode = vs
    level = max(1, min(10, int(lvl)))
    if side is None:
        side = player_side
    reset(side=side, lvl=level, vs=vs)
    mode = "play"
    clock_on = False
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
            "side": player_side, "helper": helper_on, "level": level}))
    except Exception:
        pass


def _load_prefs():
    global theme, view, sounds_on, player_side, helper_on, level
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
        if _hit(BTN_SETTINGS, x, y):
            mode = "settings"
            return
        return

    if mode == "settings":
        for (key, rx, ry, rw, rh, val) in SET_ROWS:
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                if key.startswith("theme:"):
                    theme = int(key.split(":")[1])
                elif key == "view:a":
                    view = "horiz"
                elif key == "view:b":
                    view = "vert"
                elif key == "sounds:a":
                    sounds_on = True
                elif key == "sounds:b":
                    sounds_on = False
                elif key in ("side:a", "side:w"):
                    player_side = "w"
                elif key in ("side:b", "side:b "):
                    player_side = "b"
                elif key in ("side:alt", "side:alt"):
                    player_side = "alt"
                elif key == "helper:a":
                    helper_on = True
                elif key == "helper:b":
                    helper_on = False
                _save_prefs()
                return
        if _hit(BTN_BACK, x, y):
            mode = "menu"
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
        start_game(players_mode, level, player_side if player_side != "alt" else "w")
        return
    if _hit(BTN_UNDO, x, y):
        _undo_pair()
        return
    if _hit(BTN_HINT, x, y):
        _ask_hint()
        return

    if result:
        # tapping the result starts a fresh game
        cx, cy = BX + BOARD / 2, BY + BOARD / 2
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
    mv = (frm, to, promo)
    if mv not in legal_moves(board, turn, ep_square, castle):
        return False
    apply_move(mv)
    if _net_on:
        _send(mv)
    if players_mode == "ai" and not result:
        if player_side == "alt" or turn != player_side:
            pass
    _after_move()
    return True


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
    elif (vs == "ai" and res == mine) or vs != "ai":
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
    })


def apply_net(raw):
    """A guest receives the host's position and simply shows it."""
    global board, turn, castle, ep_square, halfmove, fullmove, last_move
    global move_log, captured_by_white, captured_by_black, result, result_text
    global selected, legal_for_selected, hint_move
    try:
        d = json.loads(raw)
    except Exception:
        return False
    if not isinstance(d, dict) or len(d.get("b", "")) != 64:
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
    selected = -1
    legal_for_selected = []
    hint_move = None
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
    frm, to = int(d.get("f", -1)), int(d.get("t", -1))
    promo = d.get("p", "")
    mv = (frm, to, promo)
    if mv in legal_moves(board, turn, ep_square, castle):
        apply_move(mv)
        _after_move()
        _push_state()


def _push():
    pass


_push_state = lambda: None


def set_pusher(fn):
    global _push_state
    _push_state = fn


def _send(mv):
    if not JS or _net_host:
        return
    try:
        window.netAction(json.dumps({"a": "move", "f": mv[0], "t": mv[1],
                                     "p": mv[2], "from": window.netUid()}))
    except Exception:
        pass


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
    _load_prefs()
    _load_stats()
    mode = "menu"


def start_online(side):
    """A room has started: play from this seat."""
    global players_mode, mode, player_side, clock_on
    players_mode = "online"
    player_side = side if side in ("w", "b") else "w"
    reset(side=player_side, lvl=level, vs="online")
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


def _icon_undo(x, y, s, colour="#f3e9da"):
    ctx.strokeStyle = colour
    ctx.lineWidth = max(1.6, s * 0.12)
    ctx.lineCap = "round"
    ctx.beginPath()
    ctx.arc(x, y + s * 0.04, s * 0.26, math.pi * 0.15, math.pi * 1.55)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(x - s * 0.30, y - s * 0.16)
    ctx.lineTo(x - s * 0.26, y + s * 0.10)
    ctx.lineTo(x - s * 0.02, y + s * 0.02)
    ctx.stroke()


def _icon_restart(x, y, s, colour="#f3e9da"):
    ctx.strokeStyle = colour
    ctx.lineWidth = max(1.6, s * 0.12)
    ctx.lineCap = "round"
    ctx.beginPath()
    ctx.arc(x, y, s * 0.26, math.pi * 0.6, math.pi * 2.35)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(x + s * 0.26, y - s * 0.26)
    ctx.lineTo(x + s * 0.28, y + s * 0.02)
    ctx.lineTo(x + s * 0.02, y - s * 0.06)
    ctx.stroke()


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
