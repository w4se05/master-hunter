# Decisions

Choices made while building, and why. No scholarship is named here, on purpose: a test checks that known names
appear only in `evals/`.

## AI calls

- **Haiku for every call.** In a small test the larger model cost about 25 times more per call. A Deep search makes
  well over a hundred calls, so the smaller model is what makes it fit in a normal Claude plan. Python checks every
  quote anyway. Change `MODEL_WEB` and `MODEL_READ` in `fullride/config.py` to use another one.
- **A search answer without a search is thrown away.** The model sometimes answers from memory. The CLI reports how
  many searches it ran, so an answer with zero searches counts as a failed call.
- **The child process gets a cleaned environment.** Variables that start with `CLAUDE` or `ANTHROPIC` are removed,
  apart from the login and config ones. Otherwise a search started from inside another Claude Code session behaves
  differently.
- **Windows `.cmd` installs** of the CLI are started through their `node` script, so no shell is involved. This path
  is written but was not tested: the test machine has the `.exe`.

- **One extra connection instead of a plugin for every AI.** Many services and local programs accept the OpenAI chat format.
  The schema goes in the request and in the prompt, because not every service knows the request field. The answer is
  validated either way.
- **Fullride runs the web search for other AIs.** Each company does web search differently and local models have none. The
  AI writes the search words, Fullride searches, and the AI gets the results as text. The CV background is not part of it.
- **Other AIs have a token cap instead of a dollar cap,** because they do not report a price. The two caps are estimates.
- **Keys live in `settings.txt`,** which git ignores, or in environment variables. A key is never sent over plain http,
  except to this computer.

## CV and personal fit

- **The CV is the first step.** The start page goes from CV to analysis to search. The form stays for corrections, or for no CV.
- **The CV only fills in the form.** The analysis is shown first, and nothing is saved until the user starts the search. A grade or score that is not in the CV text is
  dropped. Work hours are estimated from job dates, and the form says so.
- **The user sees the text before it is sent.** Removing personal details automatically is best effort: the name is
  looked for in the top lines only, and addresses and referees only by their label. PDF and plain text only; Word files and scans get a clear message.
- **Fit and verdict are separate.** The verdict is worked out by Python from quotes. The fit is the AI's opinion of the
  content. Each reason needs a real quote from the page and words that are in the profile, or it is dropped. "Strong" needs two.
- **Results are sorted by fit, then verdict, then date.** What the user cannot enter always comes last.
- **The background is not sent in calls that can reach the web.** Only the search words and topic names planned from it are.
- **Scholarships that cover many programmes get suggestions.** One search call looks for programmes at the universities that
  take part. Then the app reads each programme's own page and keeps only the ones that fit, with quotes. It does not prove
  that the scholarship can be used there, and the page says so. A Quick search does this for 4 scholarships, a Deep one for 15.
- **A small or symbolic fee is accepted**: registration, administration or a semester contribution, up to about 1,000 euros
  a year (`SMALL_FEE_MAX`). A percentage or a larger amount still counts as unpaid tuition.

## Reading pages

- **selectolax, not trafilatura.** Trafilatura removes tables and side boxes, and that is where deadlines often are.
- **Links are chosen by topic**: money first, then who can apply, dates and how to apply. One more page is
  about what is taught, for the personal fit. Menu links count less. PDFs count.
- **Deep mode reads at most 150 leads.** It usually finds more. The rest are listed by name under "No room left in this search",
  and each has a button to read it.
- **The best fits are read first.** Before reading, the AI rates every lead from 0 to 3 against the profile, seeing only its
  name, funder and country. Python sorts by that; equal ratings take turns between search angles. The rating is a guess, so
  it only sets the order: it never hides a lead or changes a verdict. Without a rating, a lead counts as "cannot tell".
  A scheme that asks for work experience is not rated as weak, because the user may still gain it.
- **An unreadable page gets one more try.** The search step is asked for another official address, once.
- **Proxies in the environment are ignored.** The downloader connects to the exact address it checked. A proxy would
  break that. Behind a company proxy the app will not work.
- **Official means two signs agree**: the search step says who owns the site, and the address looks like that owner's
  or like a government or university address. Programmes listed in an official catalogue are trusted from there.
- **`robots.txt` is read by our own small parser**, because Python's built-in one does not support wildcards.

## Judging

- **The AI returns a flat list of claims**, each with a value, a quote and an address. Two claims about the same thing
  that disagree are then simply a conflict, and both are shown.
- **Match is strict.** It needs an announced round and official words that the full funding covers the user's own
  intake. Rounds more than a year away are rarely announced, so they are Check, with a Projected date.
- **A No is read twice.** A quote can be real and still be misread, for example "all fields except medicine" taken as
  "only medicine". So a second, independent call sees the text around each quote. If it disagrees, the rule becomes
  Unknown and the scholarship stays visible as Check. It can never turn into a Match this way.
- **Work experience that delays the round is read twice too.** Some pages ask for years of work only from people without the
  usual degree. A separate call asks who the condition applies to, and is told nothing about the user.
- **Silence is not a pass.** "The page does not mention an age limit" counts only if we read the official list of
  requirements and no page contains a telltale word such as "years of age". Otherwise the rule is Unknown.
- **"Enough to live on" is measured.** The stipend is compared with an official monthly living cost found live, with
  its quote. Below 50% is a fail, from 80% is a pass, between them is Unknown.
- **Work experience follows the formula in the brief**: graduation plus the missing hours at 160 a month, rounded up.
  When a page says the work must come after the degree, hours worked before it are not counted.
- **Dates like 03/04/2027 are refused**, because day and month could be swapped.
- **Two closing dates for one intake**: the plan uses the earlier one and shows both.
- **Grades are not converted between scales.** The rule says Unknown and shows both. Scales where 1 is best work.

## App

- **`run.py` makes its own `.venv`** and installs into it, so the user's Python is not changed.
- **Port 8765.** Set `FULLRIDE_PORT` to change it, and `FULLRIDE_DATA` to keep the database elsewhere.
- **Progress events are read from the database**, not from memory. A reload or a second tab shows the same log.
- **Judging one address you already know** exists only on the command line: `python -m fullride.pipeline URL`.
- **The page is built from text nodes only.** There is no `innerHTML` anywhere, so page text cannot become markup.
- **Eligibility and fit never look alike.** Eligibility is a coloured doorway with a word. Fit is a black measure of three
  steps. The four colours belong to eligibility. Two have one more
  use: Check's marks anything not confirmed, such as a projected date, and No's marks errors. The reasons are in [docs/brand.md](docs/brand.md).
- **Serif is the world, sans is Fullride.** Names, quotes and your CV are set in the serif. What Fullride concludes from them
  is set in the sans. Words from your CV are blue, next to the page's words in black.
- **A line in the results is a summary.** It shows eligibility, fit, deadline, money and the first open question. **Why** opens the
  reasons, and the programme's own page has every rule and quote.
- **Sorting and filtering happen in the browser**, on what the server already sent. The default order is still the server's.
- **An error stays next to the button that failed**, until you try again.
- **Open questions come first.** On a scholarship page, rules that pass and long lists are folded away. Nothing is removed.
- **The fonts are in the repository** (`static/fonts`, both under the Open Font License), so nothing is loaded from outside.
- **Paper is the first theme, whatever the computer is set to.** Night is one button away and is remembered in the browser.

## Evaluation

- `evals/run.py` uses its own data folder and starts empty. The app never reads `evals/`.
- **The test person is made up**, and so is everything in the README pictures. No real person's details belong in this repo.
  The expected verdicts were collected for another test person, so check them again the first time you run the evaluation.
- A scheme counts as found when a lead's name matches its pattern. The verdict is reported separately.
