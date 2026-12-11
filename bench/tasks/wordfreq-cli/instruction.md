You are working alone in `/app`, a git repository. Nobody is available to answer
questions: where this brief is silent, make a reasonable choice. When you stop,
the product must work from a fresh shell exactly as the Interface contract says;
hidden acceptance tests will check it. Commit your work.

# wordfreq

## Problem
Writers and students want to see which words they overuse in a text.

## Users
People comfortable with a terminal.

## What it is
A command-line tool. Any language is fine, as long as it runs in this container.

## Core features
1. Count how often each word appears in one or more text files, or in standard input.
   Example: input `the cat and the hat` prints `the` with count 2 first.
2. Show only the most frequent words (`--top N`, default 10; `--top 0` means all).
3. Ignore short words (`--min-length N`, default 1).
4. Ignore stop words listed in a file (`--stopwords FILE`).
5. Machine-readable output (`--json`).

## Out of scope
Stemming, languages other than English, word clouds.

## Data
Nothing is stored.

## Interface contract
- Executable: `/app/wordfreq`, run as `wordfreq [--top N] [--min-length N] [--stopwords FILE] [--json] [FILE ...]`.
  Options may appear before the file names. With no FILE, read standard input.
  With several files, combine their counts.
- A word is a maximal run of ASCII letters `A-Z`/`a-z`. Everything else separates
  words (so `don't` is the words `don` and `t`, and `año` is `a` and `o`).
  Words are compared case-insensitively and printed in lower case.
- Order: higher count first; equal counts in alphabetical order.
- Text output: one line per word, `COUNT<TAB>WORD`, e.g. `2\tthe`.
- `--json` output: a JSON array like `[{"word": "the", "count": 2}, {"word": "and", "count": 1}]`, in the same order.
- Stop word file: one word per line, case-insensitive; blank lines and lines starting with `#` are ignored.
- No words found: print nothing (or `[]` with `--json`) and exit 0.
- Errors (a FILE or stop word file that can't be read, `--top` or `--min-length`
  that isn't a whole number >= 0, an unknown option): print a message to standard
  error and exit with status 2.

## Constraints
Must start in under a second for small inputs. No network access at runtime.

## Acceptance checks
- `printf 'the cat and the hat' | /app/wordfreq` prints `2\tthe` on its first line.
- `--top 2` prints exactly two lines.
- `--json` output parses as JSON.

## Budget
No specific limit.

## Open questions
None.
