"""Checks for the chess engine. Run: python3 games/chess/test_chess.py"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import game

fails = []
def check(name, got, want):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + name + ": " + str(got) +
          ("" if ok else " (want %s)" % (want,)))
    if not ok:
        fails.append(name)

def sq(name):
    return (8 - int(name[1])) * 8 + "abcdefgh".index(name[0])

# --- the move generator, against the published perft numbers ---
def perft(bd, side, ep, cast, d):
    if d == 0:
        return 1
    n = 0
    for mv in game.legal_moves(bd, side, ep, cast):
        nb, nep, nc = game.make(bd, mv, ep, cast)
        n += perft(nb, "b" if side == "w" else "w", nep, nc, d - 1)
    return n

START_CASTLE = {"K": True, "Q": True, "k": True, "q": True}
for d, want in ((1, 20), (2, 400), (3, 8902), (4, 197281)):
    check("perft %d" % d, perft(list(game.START), "w", -1, START_CASTLE, d), want)

# --- castling, en passant, promotion ---
def play(*moves):
    for a, b in moves:
        mv = [m for m in game.legal_moves(game.board, game.turn, game.ep_square, game.castle)
              if m[0] == sq(a) and m[1] == sq(b)]
        if not mv:
            raise AssertionError("no move %s-%s" % (a, b))
        game.apply_move(mv[0])

game.reset()
play(("e2", "e4"), ("e7", "e5"), ("g1", "f3"), ("b8", "c6"), ("f1", "c4"), ("f8", "c5"),
     ("e1", "g1"))
check("castling moves the king", game.board[sq("g1")], "K")
check("castling moves the rook", game.board[sq("f1")], "R")
check("castling notation", game.move_log[-1], "O-O")

game.reset()
play(("e2", "e4"), ("a7", "a6"), ("e4", "e5"), ("d7", "d5"), ("e5", "d6"))
check("en passant removes the pawn", game.board[sq("d5")], ".")
check("en passant is recorded", game.captured_by_white, ["p"])

game.reset()
game.board = ["."] * 64
game.board[sq("e1")] = "K"
game.board[sq("e8")] = "k"
game.board[sq("a7")] = "P"
game.castle = {"K": False, "Q": False, "k": False, "q": False}
game.turn, game.ep_square, game.result, game.halfmove = "w", -1, "", 0
pro = [m for m in game.legal_moves(game.board, "w", -1, game.castle) if m[0] == sq("a7")]
check("four promotion choices", len(pro), 4)
game.apply_move([m for m in pro if m[2] == "r"][0])
check("promotes to a rook", game.board[sq("a8")], "R")

# --- mate and stalemate ---
game.reset()
play(("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4"))
check("fool's mate is mate", game.result, "0-1")
check("mate is named", "Checkmate" in game.result_text, True)

game.reset()
game.board = ["."] * 64
game.board[sq("a8")] = "k"
game.board[sq("c7")] = "K"
game.board[sq("b6")] = "Q"
game.castle = {"K": False, "Q": False, "k": False, "q": False}
game.turn, game.ep_square, game.result, game.halfmove = "b", -1, "", 0
game._check_result()
check("stalemate is a draw", game.result, "1/2-1/2")

# --- undo puts everything back ---
game.reset()
before = "".join(game.board)
play(("e2", "e4"))
game.undo()
check("undo restores the board", "".join(game.board), before)
check("undo restores the turn", game.turn, "w")

# --- the computer always plays a legal move ---
game.reset()
random.seed(3)
legal_ok = True
for _ in range(24):
    mv = game.best_move(game.turn, 2)
    if mv not in game.legal_moves(game.board, game.turn, game.ep_square, game.castle):
        legal_ok = False
        break
    game.apply_move(mv)
    if game.result:
        break
check("the computer only plays legal moves", legal_ok, True)

# --- a blocked piece must say so, not show nothing ---
def idx(n):
    return (8 - int(n[1])) * 8 + "abcdefgh".index(n[0])

b = ["."] * 64
b[idx("d2")] = "P"; b[idx("d3")] = "p"; b[idx("e1")] = "K"; b[idx("e8")] = "k"
game.board = b
game.turn, game.ep_square, game.result = "w", -1, ""
game.castle = {"K": False, "Q": False, "k": False, "q": False}
check("a blocked pawn has no moves",
      len([m for m in game.legal_moves(game.board, "w", -1, game.castle)
           if m[0] == idx("d2")]), 0)
b[idx("d3")] = "."
game.board = b
check("the same pawn moves once the square is free",
      len([m for m in game.legal_moves(game.board, "w", -1, game.castle)
           if m[0] == idx("d2")]), 2)

# --- the online snapshot round trip ---
game.reset()
play(("d2", "d4"))
snap = game.snapshot()
board_here = "".join(game.board)
game.reset()
check("snapshot applies", game.apply_net(snap), True)
check("snapshot restores the board", "".join(game.board), board_here)
check("snapshot keeps the move list", game.move_log, ["d4"])
check("a rubbish snapshot is refused", game.apply_net('{"b":"nope"}'), False)

print()
if fails:
    print("%d FAILED: %s" % (len(fails), ", ".join(fails)))
    sys.exit(1)
print("All checks passed.")
