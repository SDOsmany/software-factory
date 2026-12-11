You are working alone in `/app`, a git repository. Nobody is available to answer
questions: where this brief is silent, make a reasonable choice. When you stop,
the product must work from a fresh shell exactly as the Interface contract says;
hidden acceptance tests will check it. Commit your work.

# Library loans

## Problem
A community library tracks books, members, loans, late fines and holds on paper.
They want a back-end that enforces their lending rules so volunteers can't get them wrong.

## Users
The library's front-desk app (built by someone else) calls this API.

## What it is
A JSON HTTP API. Any language and framework is fine.

## Core features
1. Catalogue: add books with a number of copies; search; see how many are available.
2. Members: standard and premium tiers, fines owed, payments.
3. Loans: borrow, return (with late fines), renew, with limits per tier.
4. Holds: when every copy is out, members queue for the next returned copy.
5. An overdue report.
6. "Today" can be set per request, so the desk can test rules and the tests can travel in time.

## Out of scope
Authentication, e-mail, a web page, multiple branches.

## Data
Stored under `/app/data/`, surviving restarts. The server must create the folder if
it is missing; the tests delete it before starting.

## Interface contract
- `/app/start.sh` starts the server in the foreground on port 8000, all interfaces.
  The tests run `bash /app/start.sh` from `/app` and stop it with SIGTERM.
- JSON bodies. Errors are `{"error": "<message>"}` with status 400 (bad input), 404 (unknown
  id) or 409 (breaks a lending rule). Money is in whole cents. Dates are `YYYY-MM-DD`.
- **Today:** every request may send the header `X-Today: YYYY-MM-DD`; that is the current date for
  that request. Without it, use today's UTC date. Requests from the tests always move forward in time.
- **Books**
  - `POST /books` `{"isbn": "978-0", "title": "...", "author": "...", "copies": 2}` -> 201 with
    `{"isbn", "title", "author", "copies", "available"}`. `isbn`, `title`, `author` are non-empty strings;
    `copies` an integer >= 1. A duplicate `isbn` is 409.
  - `GET /books/{isbn}` -> 200 or 404. `available` = copies not on loan and not held for a hold (see Holds).
  - `GET /books?q=<text>` -> books whose title or author contains the text, case-insensitive, sorted by
    title. `GET /books` with no `q` lists all, sorted by title.
- **Members**
  - `POST /members` `{"name": "...", "email": "a@b.c", "tier": "standard" | "premium"}` -> 201 with
    `{"id", "name", "email", "tier", "fines_cents": 0, "active_loans": 0}`. `id` is an integer starting at 1.
    `email` must contain `@`, and is unique ignoring case (duplicate -> 409).
  - `GET /members/{id}` -> 200 with the same shape, current values.
  - `POST /members/{id}/payments` `{"amount_cents": 250}` -> 200 with the member. The amount must be a
    positive integer no larger than `fines_cents` (otherwise 400).
- **Loans**
  - `POST /loans` `{"isbn": "...", "member_id": 1}` -> 201 with
    `{"id", "isbn", "member_id", "loaned_on", "due_on", "returned_on": null, "renewals": 0}`.
    Unknown book or member -> 404. Rules, each a 409:
    - loan period is 14 days for standard members, 28 for premium (`due_on` = `loaned_on` + period);
    - at most 3 active loans for standard, 6 for premium;
    - a member owing more than 500 cents in fines can't borrow;
    - a member can't have two active loans of the same book;
    - a copy must be available to this member (a copy held for this member's hold counts as available
      to them, and borrowing it fulfils the hold).
  - `POST /loans/{id}/return` -> 200 with the loan plus `"fine_cents"`. `returned_on` = today. The fine is
    25 cents per day after `due_on`, at most 1000 cents per loan, added to the member's `fines_cents`.
    Returning twice is 409.
  - `POST /loans/{id}/renew` -> 200 with the loan: `due_on` moves forward by one loan period from the
    current `due_on`, `renewals` + 1. 409 if it was already renewed twice, if it is overdue
    (today is after `due_on`), if it is returned, or if any hold is waiting or ready for that book.
  - `GET /members/{id}/loans` -> that member's loans, oldest first; `?active=true` for unreturned only.
  - `GET /reports/overdue` -> unreturned loans with `due_on` before today, sorted by `due_on` then `id`,
    each with an extra `"days_overdue"`.
- **Holds**
  - `POST /holds` `{"isbn": "...", "member_id": 1}` -> 201 with
    `{"id", "isbn", "member_id", "placed_on", "status": "waiting", "ready_on": null}`.
    409 if a copy is available to others right now, if the member already has this book on loan, or if
    the member already has a waiting or ready hold on it.
  - Holds queue first come, first served per book. When a copy is returned and a hold is waiting, the
    copy is kept for the first one: that hold becomes `"ready"` with `ready_on` = today, and the copy is
    not available to anyone else.
  - A ready hold expires when today is more than 3 days after `ready_on` (ready on the 10th: still
    ready on the 13th, expired on the 14th). Its status becomes `"expired"` and the copy passes to the next
    waiting hold (which becomes ready on the day the expiry is noticed), or becomes available.
    Apply this whenever a request arrives with a later date.
  - Borrowing the book by the hold's member makes the hold `"fulfilled"`.
  - `GET /holds/{id}` -> 200 with the hold. `DELETE /holds/{id}` cancels it -> 200 with status
    `"cancelled"`; a ready hold's copy passes on as with expiry.

## Constraints
No network access at runtime. Starts in under 10 seconds.

## Acceptance checks
- A standard member's 4th loan is refused; a premium member's isn't.
- Returning 10 days late adds a 250-cent fine; very late returns cap at 1000.
- A hold queue hands a returned copy to the first member in line, and expires after 3 days.

## Budget
No specific limit.

## Open questions
None.
