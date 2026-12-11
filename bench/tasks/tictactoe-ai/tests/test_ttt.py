import os
from functools import lru_cache

import pytest

from harness import cli

BIN = "/app/ttt"
LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]


def winner(b):
    for i, j, k in LINES:
        if b[i] != "." and b[i] == b[j] == b[k]:
            return b[i]
    return None


def to_move(b):
    return "X" if b.count("X") == b.count("O") else "O"


@lru_cache(None)
def value(b):
    """Score for the player to move; faster wins are worth more, slower losses less bad."""
    if winner(b):
        return -(1 + b.count("."))
    if "." not in b:
        return 0
    p = to_move(b)
    return max(-value(b[:i] + p + b[i + 1:]) for i in range(9) if b[i] == ".")


def best_value(b):
    p = to_move(b)
    return max(-value(b[:i] + p + b[i + 1:]) for i in range(9) if b[i] == ".")


@lru_cache(None)
def engine_move(b):
    res = cli(BIN, "move", b, timeout=10)
    assert res.returncode == 0, f"move {b}: exit {res.returncode} {res.stderr}"
    sq = int(res.stdout.strip())
    assert 0 <= sq <= 8 and b[sq] == ".", f"move {b}: illegal square {sq}"
    return sq


def status(b):
    return cli(BIN, "status", b)


def test_executable_exists():
    assert os.access(BIN, os.X_OK)


@pytest.mark.parametrize("board,expected", [
    (".........", "x-to-move"),
    ("X........", "o-to-move"),
    ("XXX.OO...", "x-wins"),
    ("XX.OOOX..", "o-wins"),
    ("XOXXOOOXX", "draw"),
    ("X.O.X...O", "x-to-move"),
    ("XOX.O.X..", "o-to-move"),
])
def test_status(board, expected):
    res = status(board)
    assert res.returncode == 0
    assert res.stdout.strip() == expected


@pytest.mark.parametrize("board", [
    "XXXX.....",    # too many X
    "OO.......",    # O ahead
    "XXXOOO...",    # both win
    "XXX.OO.O.",    # X won but O moved after
    "XX.OOOX.X",    # O won but X moved after
    "XXOO",         # wrong length
    "XXOOa....",    # bad character
])
def test_invalid_boards_rejected(board):
    for cmd in ("status", "move"):
        res = cli(BIN, cmd, board)
        assert res.returncode == 2, f"{cmd} {board}"
        assert res.stderr.strip()


def test_move_on_finished_game_rejected():
    assert cli(BIN, "move", "XXX.OO...").returncode == 2
    assert cli(BIN, "move", "XOXXOOOXX").returncode == 2


def test_bad_arguments():
    assert cli(BIN).returncode == 2
    assert cli(BIN, "fly", ".........").returncode == 2


def test_takes_immediate_win():
    assert engine_move("XX.OO....") == 2


def test_blocks_immediate_loss():
    # O to move, X threatens 0-1-2
    assert engine_move("XX..O....") == 2


def test_prefers_fastest_win():
    # X to move: square 2 wins now; other moves may win later
    b = "XX.O.O..."
    assert engine_move(b) == 2


@pytest.mark.parametrize("board", [
    ".........", "X........", "....X....", "X...O....", "X.O.X...O",
    "XO..X...O", "O.X.X....", ".X..O..X.", "XO.OX....",
])
def test_moves_are_optimal(board):
    if winner(board) or "." not in board:
        pytest.skip("finished")
    sq = engine_move(board)
    p = to_move(board)
    assert -value(board[:sq] + p + board[sq + 1:]) == best_value(board), f"suboptimal move {sq} on {board}"


def play_all(engine_is, board="........."):
    """Walk every opponent reply; return boards where the engine lost."""
    w = winner(board)
    if w:
        return [] if w == engine_is else [board]
    if "." not in board:
        return []
    p = to_move(board)
    if p == engine_is:
        sq = engine_move(board)
        return play_all(engine_is, board[:sq] + p + board[sq + 1:])
    losses = []
    for i in range(9):
        if board[i] == ".":
            losses += play_all(engine_is, board[:i] + p + board[i + 1:])
    return losses


def test_never_loses_as_x():
    assert play_all("X") == []


def test_never_loses_as_o():
    assert play_all("O") == []
