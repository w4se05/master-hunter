# Fullride

Finds fully funded, English-taught master's scholarships that you can really enter. Every search reads the live web from
scratch, and every rule it shows comes with the exact words from an official page.

## Setup

1. Install [Python 3.11 or newer](https://www.python.org/downloads/).
2. Install [Claude Code](https://claude.com/claude-code), then run `claude` once and log in.
3. In this folder, run `python run.py`. The first start sets up its own environment and opens your browser.
4. Fill in your profile and press **Search now**.

Searches use your Claude plan. No API key is needed. All caps are in `fullride/config.py`.

## What the verdicts mean

| Verdict | Meaning |
| --- | --- |
| Match | Every rule passes on official pages, including words about your own intake |
| Check | Nothing fails, but something is unknown, in conflict or not from an official page |
| Later | You qualify, but only in a later round than your first possible one |
| No | A rule fails; the reason and quote are shown |

**Projected** means a date was repeated from the last known round. It is not confirmed.

## For developers

- Tests, offline: `python -m pytest` with the packages in `requirements.txt`.
- Live evaluation, uses your plan: `python -m evals.run`.
- Judge one official page from the command line: `python -m fullride.pipeline <address>`.
- Why things are the way they are: `DECISIONS.md`.

Your profile, results and saved pages stay in `data/` on this computer. Delete that folder to start fresh; it does not
change what the next search can find. During a search, your nationality, fields, degree, country preferences, graduation
year and work hours are sent to Claude. Your birth date and university are not.
