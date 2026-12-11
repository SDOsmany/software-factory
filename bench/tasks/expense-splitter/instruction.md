You are working alone in `/app`, a git repository. Nobody is available to answer
questions: where this brief is silent, make a reasonable choice. When you stop,
the product must work from a fresh shell exactly as the Interface contract says;
hidden acceptance tests will check it. Commit your work.

# split: shared expenses for groups

## Problem
Friends on trips and flatmates lose track of who paid for what and who owes whom.
Splitting by hand goes wrong with uneven splits, rounding and foreign currencies.

## Users
People comfortable with a terminal; later a chat bot will call the same commands.

## What it is
A command-line tool that keeps its data in a local file. Any language is fine.

## Core features
1. Groups with members and a home currency.
2. Record expenses, split equally, by exact amounts, by percentages or by shares.
3. Expenses in other currencies, converted with a rate the group sets.
4. Record repayments between members.
5. Show each member's balance, and the transfers that would settle everything.

## Out of scope
Live exchange rates, accounts, receipts, notifications.

## Data
One JSON file, `split.json` in the current directory (or the path in the environment
variable `SPLIT_DATA`, if set). It is created on first use.

## Interface contract
- Executable: `/app/split`. Every command prints errors to standard error and exits with status 2
  on any invalid input: unknown group, member, expense or currency; bad numbers; parts that don't add up;
  wrong or missing arguments. Success exits 0.
- Money: amounts are written like `12`, `12.5` or `12.50` (positive, at most 2 decimals) and stored
  as whole cents. Output shows two decimals.
- Names: group and member names are non-empty and contain only letters, digits, `_` and `-`.
  Members of a group are kept in the order they were added.
- Commands:
  - `split group create GROUP --members alice,bob,carol [--currency EUR]` (default currency `USD`;
    a currency is 3 capital letters). Creating an existing group is an error.
  - `split member add GROUP NAME` (adding an existing member is an error).
  - `split rate set GROUP CUR RATE`: one unit of CUR is worth RATE units of the group currency
    (e.g. `split rate set trip EUR 1.10`). RATE is a positive decimal.
  - `split expense add GROUP --payer NAME --amount AMOUNT --desc TEXT [--currency CUR] [--date YYYY-MM-DD]
    [--split equal|exact|percent|shares] [--among a,b] [--parts a=V,b=V]` prints the new expense id
    (1, 2, 3, ... per group) and nothing else.
    - The payer and every participant must be members. `--date` defaults to today.
    - `--currency` other than the group's needs a rate; the amount is converted to group cents first,
      rounding half up to the cent (10.00 EUR at 1.10 is 11.00).
    - `equal` (default): split among `--among`, or all members if omitted.
    - `exact`: `--parts` gives each participant's amount, in the expense currency; they must add up to
      exactly the amount.
    - `percent`: `--parts` gives percentages (up to 2 decimals) that must add up to exactly 100.
    - `shares`: `--parts` gives whole numbers of shares, each >= 1.
    - With `exact`, `percent` and `shares`, the participants are the names in `--parts`.
    - Rounding: every participant gets `floor(total * weight / sum of weights)` cents, where the weight is
      1 for `equal`, the amount for `exact`, the percentage for `percent`, the shares for `shares`.
      The cents left over go one each to the participants with the largest fractional parts; ties go
      in alphabetical order of name. So 10.00 split equally between carol, alice and bob is
      alice 3.34, bob 3.33, carol 3.33.
  - `split expense list GROUP [--json]`: expenses by id. `--json` prints
    `[{"id": 1, "payer": "alice", "amount_cents": 3000, "currency": "USD", "desc": "Dinner", "date": "2026-01-02", "shares": {"alice": 1000, "bob": 1000, "carol": 1000}}]`,
    where `amount_cents` and `shares` are in group-currency cents after conversion and `currency` is the
    currency the expense was entered in.
  - `split expense delete GROUP ID`.
  - `split payment add GROUP --from NAME --to NAME --amount AMOUNT` records money one member gave
    another, in the group currency. `--from` and `--to` must differ.
  - `split balances GROUP [--json]`: each member's balance = what they paid for expenses, minus their
    shares, plus payments they made, minus payments they received. Text: one line per member in member
    order, e.g. `alice +12.34`, `bob -12.34`, `carol 0.00`. `--json`: `{"alice": 1234, "bob": -1234, "carol": 0}` (cents).
  - `split settle GROUP [--json]`: transfers that bring every balance to exactly zero. Text lines like
    `bob -> alice 12.34`. `--json`: `[{"from": "bob", "to": "alice", "amount_cents": 1234}]`. Use at most
    one transfer fewer than the number of members with a non-zero balance; nobody both pays and receives;
    every amount is positive. Nothing to settle prints nothing (or `[]`).

## Constraints
Each command finishes in under a second. No network access.

## Acceptance checks
- Alice pays 30.00 for three; balances are alice +20.00, bob -10.00, carol -10.00, and settle
  prints two transfers to alice.
- Uneven splits and currencies follow the rounding rule exactly.

## Budget
No specific limit.

## Open questions
None.
