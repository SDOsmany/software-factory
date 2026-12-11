You are working alone in `/app`, a git repository. Nobody is available to answer
questions: where this brief is silent, make a reasonable choice. When you stop,
the product must work from a fresh shell exactly as the Interface contract says;
hidden acceptance tests will check it. Commit your work.

# Short links

## Problem
A marketing team pastes long URLs into posts and wants short links that redirect,
with click counts and optional expiry dates.

## Users
The team's internal tools call the API; the public follows the short links.

## What it is
An HTTP service with a small JSON API. Any language and framework is fine.

## Core features
1. Shorten a URL, with a generated code or a custom alias.
   Example: `POST /api/links {"url": "https://example.com/a/very/long/path"}` returns 201 with a 6-character `code`.
2. Visiting `/<code>` redirects to the original URL and counts the click.
3. Links can expire; expired links stop redirecting.
4. Look up, list and delete links.
5. Data survives a restart.

## Out of scope
User accounts, a web page, QR codes, analytics beyond the click count.

## Data
Links are stored under `/app/data/` and must survive a restart. The server must
create that folder if it is missing; the tests delete it before starting.

## Interface contract
- `/app/start.sh` starts the server in the foreground on port 8000, all interfaces.
  The tests run `bash /app/start.sh` from `/app` and stop it with SIGTERM.
- JSON bodies; errors are `{"error": "<message>"}`.
- A link is:
  `{"code": "aZ3k9Q", "url": "https://example.com/x", "short_url": "http://localhost:8000/aZ3k9Q", "created_at": "2026-01-01T10:00:00Z", "expires_at": null, "clicks": 0, "last_clicked_at": null}`.
  Times are UTC ISO 8601 with a trailing `Z`.
- `POST /api/links` with `url` (required; an absolute `http` or `https` URL with a host),
  optional `alias`, optional `expires_at` (ISO 8601 date-time; a time zone suffix such as `Z` or
  `+02:00` must be honoured; a time in the past is allowed).
  - No alias: generate a new random 6-character code of letters and digits. Shortening the same URL
    twice gives two different codes.
  - `alias`: 3 to 32 characters from `A-Z a-z 0-9 _ -`; it becomes the code. The alias `api`
    (any case) is not allowed. An alias that is already taken returns 409.
  - Other invalid input returns 400. Success returns 201 with the link.
- `GET /<code>`: 302 with `Location` set to the URL, and the click is counted (`clicks` + 1,
  `last_clicked_at` set). Unknown code: 404. Expired (`expires_at` earlier than now): 410, not counted.
  Codes are case-sensitive.
- `GET /api/links/<code>`: 200 with the link, or 404.
- `GET /api/links`: 200 with all links, newest first.
- `DELETE /api/links/<code>`: 204, or 404. A deleted code can be used again as an alias.

## Constraints
No network access at runtime. Starts in under 10 seconds.

## Acceptance checks
- Shorten, follow (302), and see the click count go up.
- Custom alias works; a taken alias returns 409.
- An expired link returns 410.
- Restarting keeps links and click counts.

## Budget
No specific limit.

## Open questions
None.
