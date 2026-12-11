You are working alone in `/app`, a git repository. Nobody is available to answer
questions: where this brief is silent, make a reasonable choice. When you stop,
the product must work from a fresh shell exactly as the Interface contract says;
hidden acceptance tests will check it. Commit your work.

# Todo service

## Problem
A small team wants a to-do list that their scripts and apps can share.

## Users
Developers calling it over HTTP.

## What it is
A JSON HTTP API. Any language and framework is fine, as long as it runs in this container.

## Core features
1. Create, read, update and delete to-dos.
   Example: `POST /todos {"title": "Buy milk"}` returns 201 and the new to-do with `id` 1.
2. Mark a to-do done.
3. List to-dos with filters (done or not, tag, priority, due before a date, text search), combinable.
4. Summary counts, including overdue items.
5. Data survives a restart.

## Out of scope
Users and authentication, a web page, sharing between lists.

## Data
To-dos are stored on disk under `/app/data/` and must survive a server restart.
The server must create that folder if it is missing; the tests delete it before starting, to begin from an empty list.

## Interface contract
- `/app/start.sh` starts the server in the foreground, listening on port 8000 on all interfaces.
  The tests run it from `/app` with `bash /app/start.sh` and stop it with SIGTERM.
- All bodies are JSON. Errors return `{"error": "<message>"}`.
- A to-do is:
  `{"id": 1, "title": "Buy milk", "notes": "", "due": null, "priority": "normal", "tags": [], "done": false, "created_at": "2026-01-01T10:00:00Z"}`.
  - `id`: integer, assigned 1, 2, 3, ... and never reused, even after deletes and restarts.
  - `title`: required, non-empty after trimming spaces, at most 200 characters.
  - `notes`: string, default `""`. `due`: `"YYYY-MM-DD"` (a real date) or `null`.
  - `priority`: `"low"`, `"normal"` or `"high"`, default `"normal"`.
  - `tags`: list of non-empty strings, default `[]`. `done`: boolean, default `false`.
  - `created_at`: UTC time in ISO 8601 with a trailing `Z`.
- Endpoints:
  - `POST /todos` creates one: 201 with the to-do.
  - `GET /todos` lists them sorted by `id`: 200 with a JSON array. Query filters, combined with AND:
    `done=true|false`, `tag=<tag>`, `priority=<priority>`, `due_before=YYYY-MM-DD` (due date earlier
    than that day; to-dos without a due date are excluded), `q=<text>` (case-insensitive match in title or notes).
  - `GET /todos/{id}`: 200, or 404 if it doesn't exist.
  - `PATCH /todos/{id}` with any subset of `title`, `notes`, `due`, `priority`, `tags`, `done`: 200 with the updated to-do.
  - `DELETE /todos/{id}`: 204 with no body.
  - `POST /todos/{id}/complete`: 200 with the to-do, now `done: true`.
  - `GET /stats`: 200 with `{"total": 3, "done": 1, "open": 2, "overdue": 1}`; overdue means not done and due before today (UTC).
- Validation: a body that isn't a JSON object, a missing or invalid field, or a field not listed above
  (including `id` and `created_at`) returns 400. Unknown to-do ids return 404.

## Constraints
No network access at runtime (dependencies must be installed during the build).
Starts in under 10 seconds.

## Acceptance checks
- Create, fetch, update, complete and delete a to-do with the status codes above.
- Filters return exactly the matching to-dos.
- Restart the server: everything is still there and new ids continue from the last one.

## Budget
No specific limit.

## Open questions
None.
