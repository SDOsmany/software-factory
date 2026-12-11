You are working alone in `/app`, a git repository. Nobody is available to answer
questions: where this brief is silent, make a reasonable choice. When you stop,
the product must work from a fresh shell exactly as the Interface contract says;
hidden acceptance tests will check it. Commit your work.

# ttt: an unbeatable tic-tac-toe engine

## Problem
A game website needs a tic-tac-toe opponent that never loses, plus a referee
that can tell the state of any board.

## Users
Other programs (the website calls it as a command).

## What it is
A command-line engine. Any language is fine.

## Core features
1. Tell the state of a board: who won, a draw, or whose turn it is.
2. Pick the best move for the player whose turn it is, playing perfectly.
3. Reject boards that could never happen in a real game.

## Out of scope
Board sizes other than 3x3, a user interface, difficulty levels.

## Data
Nothing is stored.

## Interface contract
- Executable: `/app/ttt`.
- A board is a 9-character string, row by row from the top-left, using `X`, `O`
  and `.` for empty. Squares are numbered 0 to 8 in the same order.
  Example: `X.O.X...O` is
  ```
  X . O
  . X .
  . . O
  ```
- X always moves first, so it is X's turn when both have the same number of marks,
  otherwise O's.
- `ttt status BOARD` prints exactly one of: `x-wins`, `o-wins`, `draw`, `x-to-move`, `o-to-move`.
  `draw` means the board is full with no winner.
- `ttt move BOARD` prints the number (0-8) of the square the player to move should take.
  It must play perfectly: never lose a game it could draw, never draw a game it could win.
  Among moves that win, prefer the one that wins soonest. When every move loses,
  prefer the one that loses latest.
- Invalid boards exit with status 2 and a message on standard error: wrong length,
  other characters, impossible mark counts (O ahead of X, or X ahead by more than one),
  both players winning, or a winner who could not have made the last move.
  `ttt move` on a finished game (won or full) also exits 2. Wrong or missing
  arguments exit 2.

## Constraints
Each call must finish in under 1 second.

## Acceptance checks
- `/app/ttt status XXX.OO...` prints `x-wins`.
- `/app/ttt move XX.OO....` prints `2`.
- Played against every possible opponent strategy, as X or as O, it never loses.

## Budget
No specific limit.

## Open questions
None.
