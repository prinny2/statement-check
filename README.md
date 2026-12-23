# Statement check

Software misreads digits, and an edited deposit looks perfect. This checks every deposit and withdrawal on a bank
statement against the running balance, and stops at the one that does not fit. Open `index.html` to see it.
The bank, the bakery and every amount are invented.

| Sample | What happens |
| --- | --- |
| `altered.png` | A deposit was changed from 1,380.00 to 7,380.00. The balance only went up by 1,380.00. Manual review. |
| `scan.jpg` | Apple Vision read a 640.00 deposit as 840.00, fully confident. The enlarged readings and the next balance give 640.00. The numbers tie out. |
| `clean.png` | All 34 rows and the totals reconcile. The numbers tie out. |

## How it decides

1. Every number is read on the whole page, then again enlarged at two sizes. A row in doubt is also read alone.
2. All enlarged readings that can be read must agree. It takes one to confirm the page reading, two if that was unreadable, three to overrule it.
3. Every row must take the balance before it to its own. The printed totals and the closing balance must match the rows.
4. No sum proves a date. It must pass rule 2, be inside the month and be in order. The period passes rule 2 too.
5. A line without a number, a row without a description or a sum that fails means manual review. No number is chosen.

Only a page that ties out gets the underwriter's numbers, such as true revenue, negative days and a possible existing position.
"Ties out" is about the sums. It is not a credit decision.

## Run it

    python3 check.py          # the three samples, from the saved readings (add a name to see every row)
    python3 tests/run.py      # the tests, no packages needed
    python3 build_page.py     # writes index.html again
    python3 read/read.py      # reads the pictures again: needs a Mac with Swift

Apple Vision runs on the Mac: no key, and nothing leaves the computer. Raw readings are in `readings/`. Another macOS may read differently.

## What it does not do

- It knows one statement layout, with made-up data. No lender uses it.
- It is not a fraud detector. If every balance and total is rewritten to match a changed deposit, the page passes.
- A changed digit that every reading mistakes for the old one can still pass. In a test made to provoke this, 1 of 600 altered scans passed. Equal readings do not prove that a page was changed, either.
- Misreadings that repeat in every reading and agree with each other would pass too.
- Descriptions are read once and not proved. Revenue, fees and positions depend on them.
- It is strict. Of 600 poor scans of the honest page, 524 went to manual review. The other 76 tied out, with every amount and date right. A clean print can go to review too.
- The scan, the layout and a few of the invented amounts were chosen by trying. The readings were not edited.

The trial counts come from `samples/trials.py` and are in `samples/trials.txt`.
Built by [Vinícius Freire](https://prinny2.github.io) with Claude Code, Python, Swift, Apple Vision and Pillow, in one day, 23 December 2026. MIT licence.
