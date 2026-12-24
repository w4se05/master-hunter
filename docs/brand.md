# The Fullride brand

Fullride answers two questions about a funded master's: **can you enter it**, and **does it suit you**. Everything below
follows from keeping those two apart, and from showing whose words you are reading.

## Logo

The mark is an F built as two storeys. Each arm leaves the stem as a quarter of a vault and leaves an opening below it. Two
equal openings stand for the two questions. In the logo it is the large first letter of the name, the way a printed book opens
a chapter.

It is drawn on a grid: symbol 54 × 74, stem 18, arm 13, opening 24, curve radius 24. The rest of the name is Newsreader at
its display size, with the left serif of the *u* trimmed by hand so that it sits under the arm.

| File in `static/brand` | Use |
| --- | --- |
| `logo.svg`, `logo-on-dark.svg`, `logo-mono.svg` | The logo. On paper, on a dark ground, and in one colour |
| `symbol.svg`, `symbol-on-dark.svg`, `symbol-mono.svg` | The mark alone, where the name is already near |
| `wordmark.svg` | The name with an ordinary F, where a second mark would be too much |
| `favicon.svg`, `app-icon.svg` | The mark filling a square, with its openings running off the edge |

Leave free space around the logo of at least one stem (a third of the mark's width). Smallest size: 16 px high for the
symbol, 20 px for the logo. Below 24 px use `favicon.svg`, which is drawn on a 16 px grid. Never put the mark in a rounded
square, outline it, tilt it or fill it with a gradient.

### Three directions, one choice

The sketches are in `docs/brand`.

| | A. Portico | B. Vault F | C. Open R |
| --- | --- | --- | --- |
| Idea | A custom wordmark. One lintel runs over "Full" | A symbol that is also the first letter | A monogram: an R with its door open |
| Distinctive | High | High | Low, letter marks like it are common |
| Easy to remember | Medium | High: an F made of two doorways | Medium |
| Fits the product | Entrance only | Entrance, and two separate questions | Entrance only |
| Balance | Heavy on the left | Even | Leans to the right |
| Small sizes | Fails: at menu size it reads "Fuπride" | Holds at 16 px | Reads as K below 24 px |
| One colour | Good | Good | Good |

B was chosen. It is the only one that says something about how Fullride works, and the only one that stays readable at every
size.

## Pattern

The mark repeats into an arcade. It is used on the first page and on empty pages, always cut by an edge, never behind text.

The same doorway carries eligibility. Filled is **Match**, half filled is **Check**, dashed is **Later**, crossed is **No**. The
shape differs as well as the colour, so it also works in print and for colour-blind readers.

## Colour

| Name | Paper | Night | Means |
| --- | --- | --- | --- |
| Paper | `#f6f2e7` | `#0f1326` | The page |
| Sheet | `#fcfaf3` | `#141930` | Where you write |
| Ink | `#191b26` | `#ece6d6` | Text, main lines |
| Soft | `#575766` | `#a8a8ba` | Second-level text |
| Blue | `#2a36b8` | `#aab5ff` | You can act on it, or it comes from you |
| Match | `#1d6844` | `#82d1a5` | Eligibility only |
| Check | `#855400` | `#e3b65e` | Still open: Check, projected dates, unconfirmed money |
| Later | `#6b3f7d` | `#d0a6e2` | Eligibility only |
| No | `#96372e` | `#f29d91` | Eligibility, and errors |

Night is not paper turned around. It is the cover of the same book: a blue-black board with ivory print. All text colours
have a contrast of at least 5:1 on their ground, in both themes.

Fit has no colour. It is an opinion, so it is a plain measure of three steps in ink.

## Type

- **Newsreader** (serif) is for words from the world: names of programmes, quotes, headings, your CV.
- **Libre Franklin** (sans) is for what Fullride makes of them: verdicts, dates, money, labels, buttons.

A **projected** date has a dashed line under it. A published one has none.

Sizes, spaces and colours are variables at the top of `static/style.css`.

## Layout

- Pages are ruled like a ledger. Lines separate, boxes do not. Corners are 2 px and there are no shadows.
- On a record, the heading and its note stand in a left margin and the matter stands on the right.
- The most important line is the thickest: 4 px over the summary of a programme and under the open page.
- Below 1280 px the results fold, below 1088 px margin headings move on top, below 704 px the menu moves to the bottom.

## Motion

Colour changes take 120 ms. One thing moves on its own: the bar while your CV is being read. With reduced motion switched on,
nothing moves.

## Words

Say what happened and what to do next, in short sentences. No exclamation marks, no praise, no "Oops". Never say more than the
page proves: "No date found", not "No deadline".
