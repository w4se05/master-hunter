# Fullride

Reads your CV and finds funded, English-taught master's programmes that fit you and that you can really enter. Every search
reads the live web from scratch, and every rule it shows comes with the exact words from an official page.

## Setup

1. Install [Python 3.11 or newer](https://www.python.org/downloads/).
2. Install [Claude Code](https://claude.com/claude-code), then run `claude` once and log in.
3. In this folder, run `python run.py`. The first start sets up its own environment and opens your browser.
4. Choose your CV and press **Analyse my CV**. Check what it says about you, then press **Find my scholarships**.
   For a newer CV, open **Upload a newer CV** on the same page.

Searches use your Claude plan. No API key is needed. All caps are in `fullride/config.py`.

## What the results mean

**Personal fit** says how well the content suits your skills, projects and interests: Strong, Good, Weak, You pick the
programme, or Unclear. It is the AI's opinion, shown with quotes. When a scholarship lets you pick, its page suggests programmes
that suit you. The verdict says whether you can apply:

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
year, work hours and background text are sent to Claude. Your birth date and university are not.

When you read in a CV, its text is sent to Claude once, including your university. Fullride first removes email, phone, links,
birth date and a name on the first line, and shows you the text so that you can delete more. The CV itself is not kept.
