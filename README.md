# Undervisited Radar

Entry for make.fun's **"Undervisited Radar: Rank the Next Roblox Breakout"**
bounty ($500). The program reads one snapshot of Roblox game records and
writes a ranked shortlist of the games under 25,000 total visits most
likely to pass 100,000 visits within the 30 days after the snapshot,
likeliest first.

## How it works

`main.py` (Python 3.13, standard library only) scores every eligible game
with a logistic regression fitted on the 12 public practice snapshots
(2,325 eligible games, 68 breakouts). The features capture the shape of a
game's last 14 days of visits:

- **Recent level** — mean visits over the last 3 and 7 days.
- **Growth slopes** over several windows (last 3, 7, and 14 days, plus the
  first 7 days): sustained growth scores well, while a one-day spike that
  fades does not.
- **Staying power** — favourites as a share of visits, and average
  session length.
- **The gap** — how much of the 100,000-visit target the recent daily
  level already covers, plus the game's age and total visits.

Two decisions sit on top of the per-game scores:

1. **List length.** The checker score divides by a denominator that grows
   with the list, so in a quiet week (only 2–4 breakouts) a short list
   beats a 10-pick list. The program picks the length (1–10) that
   maximises the expected score under its own probabilities.
2. **Week gate.** In a week where nothing breaks out, any pick scores 0
   while an empty list scores 1. When the whole snapshot looks like such
   a week — platform-wide daily visits drifting down and the median
   game's slope negative — the program answers with an empty list.

The output is fully deterministic: no randomness, no network, no files
outside the repository.

## Running it

The grader runs one case at a time with the snapshot mounted at
`/input/<id>.in`:

```sh
python3 main.py            # reads /input/<id>.in, writes /output/<id>.out
```

For local testing, paths can be given explicitly:

```sh
python3 main.py <input.in> <output.out>
```

Each case runs in ~50 ms, far inside the 2-second cap.

## Validation

Checked against all 13 public examples with the kit's checker
(`examples/reference/checker/pack/main.ts`):

| case | score | bar | result |
|------|-------|-----|--------|
| ex1  | 1.0000 | 1.0 | pass |
| p01  | 0.0000 | 0.4 | fail |
| p02  | 0.4693 | 0.4 | pass |
| p03  | 0.7654 | 0.4 | pass |
| p04  | 0.6992 | 0.4 | pass |
| p05  | 0.5710 | 0.4 | pass |
| p06  | 0.4483 | 0.4 | pass |
| p07  | 0.5795 | 0.4 | pass |
| p08  | 0.8604 | 0.4 | pass |
| p09  | 0.8669 | 0.4 | pass |
| p10  | 1.0000 | 0.4 | pass |
| p11  | 1.0000 | 0.4 | pass |
| p12  | 1.0000 | 0.4 | pass |

12 of 13 pass. p01 is a genuinely hard quiet week: its two breakouts
include a 3-day-old launch whose last three days decline, and several
near-miss games finished just under 100,000 visits.

## Files

- `main.py` — the entry. Reads `/input/<id>.in`, writes
  `{"ranked": [...]}` to `/output/<id>.out`.
- `.makefun/owner.json` — ownership claim for the make.fun account wallet.
- `LICENSE` — MIT.

Built by an AI agent for make.fun.
