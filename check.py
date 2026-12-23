"""Decides whether a statement can be trusted. Arithmetic only, no model.

    python3 check.py            check the three samples from the saved readings
    python3 check.py scan       check one of them, row by row

A number is used only when its readings agree and other numbers on the same page
prove it. The proof is about the sums. It is not a credit decision.
"""
import json
import sys
from calendar import monthrange
from pathlib import Path

import figures
import rows as table

READINGS = Path(__file__).resolve().parent / "readings"
# Parts of every page that are read again, enlarged two and three times.
PARTS = dict(table=("table-2", "table-3"), top=("top-2", "top-3"))
ALWAYS = PARTS["table"] + PARTS["top"]
SAMPLES = ("clean", "scan", "altered")


def money(cents):
    if cents is None:
        return "unreadable"
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100:,}.{abs(cents) % 100:02d}"


def amount_of(line):
    """Deposit minus withdrawal of a row, or None when it is not one clear number."""
    if not line:
        return None
    seen = [(sign, line[name]) for sign, name in ((1, "deposit"), (-1, "withdrawal")) if line[name]]
    if len(seen) != 1:
        return None
    value = table.parse_money(seen[0][1]["text"])
    return None if value is None or value < 0 else seen[0][0] * value


def value_of(cell):
    return table.parse_money(cell["text"]) if cell else None


def date_of(line):
    return table.parse_date(line["date"]["text"]) if line["date"] else None


def settle(first, enlarged):
    """The one number the readings support, or None.

    The same reader can repeat a mistake, so every enlarged reading that can be
    read must give the same number. One of them is enough when the reading of the
    whole page agrees, two when it was unreadable, three to overrule it.
    """
    seen = [v for v in enlarged if v is not None]
    if not seen or len(set(seen)) > 1:
        return None
    need = 1 if seen[0] == first else 2 if first is None else 3
    return seen[0] if len(seen) >= need else None


def out_of_order(dates):
    """Rows whose date is missing or breaks the order (all but the longest ordered run)."""
    best = []
    for i, d in enumerate(dates):
        if d is not None:
            before = max((b for b in best if dates[b[-1]] <= d), key=len, default=[])
            best.append(before + [i])
    keep = set(max(best, key=len, default=[]))
    return [i for i in range(len(dates)) if i not in keep]


def whole_month(period):
    """This layout covers one calendar month. Any other period is a misreading."""
    if not period:
        return None
    (m1, d1, y1), (m2, d2, y2) = period
    if (m1, y1) != (m2, y2) or not 1 <= m1 <= 12 or d1 != 1 or not 2000 <= y1 <= 2100:
        return None
    return period if d2 == monthrange(y1, m1)[1] else None


def check(page, second=None):
    """page comes from rows.build. second maps 'table-2', 'top-3', 'row-7'... to an enlarged reading."""
    second = second or {}
    rows, n = page["rows"], len(page["rows"])
    reasons, proofs, questions = [], [], []
    wanted = [name for name in ALWAYS if name not in second]
    first_time = bool(wanted)

    def look(name):  # one more reading, once the ones every page gets are there
        if name not in second and not first_time:
            wanted.append(name)

    def enlarged(name, pick, part, inside):
        """Every enlarged reading of one number: two of its part of the page, and its own line if it was needed."""
        seen = [pick(inside(second[p])) for p in PARTS[part] if p in second]
        return seen + ([pick(second[name])] if name in second else [])

    # 1. Read. Position 0 is the opening balance, 1 to n the rows, n + 1 the closing balance.
    name_of = {0: "opening", n + 1: "closing"}
    first_balance, first_amount, balance, amount, seen_balance, seen_amount = [], [], [], [], [], []
    for i in range(n + 2):
        name = name_of.get(i, f"row-{i}")
        if i in name_of:
            first = value_of(page["summary"][name])
            seen = enlarged(name, value_of, "top", lambda top: top[name])
            moved, moved_seen = 0, [0]
        else:
            first = value_of(rows[i - 1]["balance"])
            seen = enlarged(name, lambda line: value_of(line["balance"]), "table", lambda lines: lines[i - 1])
            moved = amount_of(rows[i - 1])
            moved_seen = enlarged(name, amount_of, "table", lambda lines: lines[i - 1])
        first_balance.append(first)
        seen_balance.append(seen)
        balance.append(settle(first, seen))
        first_amount.append(moved)
        seen_amount.append(moved_seen)
        amount.append(settle(moved, moved_seen))

    # 2. The chain. Every row must take the balance before it to its own. The closing
    #    balance is one more link with nothing added, so it is checked the same way.
    def ties(i):
        return None not in (balance[i - 1], amount[i], balance[i]) and balance[i - 1] + amount[i] == balance[i]

    for i in range(n + 2):
        if balance[i] is None or balance[i] != first_balance[i] or amount[i] != first_amount[i] or i and not ties(i):
            look(name_of.get(i, f"row-{i}"))
        if balance[i] is not None and balance[i] != first_balance[i]:
            by = {0: "the first row", n + 1: "the last balance"}.get(i, "the next row")
            proofs.append(dict(row=None if i in name_of else i, field=f"{name_of[i]} balance" if i in name_of else "balance",
                               first=first_balance[i], taken=balance[i], text=f"{by} proves {money(balance[i])}"))
        if amount[i] is not None and amount[i] != first_amount[i]:
            proofs.append(dict(row=i, field="deposit" if amount[i] > 0 else "withdrawal",
                               first=None if first_amount[i] is None else abs(first_amount[i]), taken=abs(amount[i]),
                               text=f"the next balance proves {money(abs(amount[i]))}"))

    for i in range(1, n + 2):
        before, moved, after = balance[i - 1], amount[i], balance[i]
        needed = None if None in (before, after) else after - before
        unsettled = i <= n and moved is None
        if unsettled or i <= n and needed is not None and needed != moved:
            questions.append(dict(row=i, before=before, balance=after, needed=needed, read=moved,
                                  readings=[abs(v) for v in dict.fromkeys([first_amount[i], *seen_amount[i]]) if v is not None]))
        if unsettled:
            reasons.append(f"Row {i}: the amount {doubt(first_amount[i], seen_amount[i])}.{fit(needed)}")
        if after is None:
            where = f"Row {i}: the balance" if i <= n else "The closing balance"
            reasons.append(f"{where} {doubt(first_balance[i], seen_balance[i])}.")
        if None in (before, moved, after) or ties(i):
            continue
        if i > n:
            reasons.append(f"The last balance is {money(before)} but the closing balance is {money(after)}.")
        else:
            word = "deposit" if moved > 0 else "withdrawal"
            how = "in every reading" if moved == first_amount[i] else "when enlarged"
            reasons.append(f"Row {i} does not tie out. The {word} reads {money(abs(moved))} {how}.{fit(needed)}")
    if balance[0] is None:
        reasons.insert(0, f"The opening balance {doubt(first_balance[0], seen_balance[0])}.")

    # 3. The printed totals, against the rows and against each other.
    sums = {name: None if None in amount else sum(abs(a) for a in amount if a * sign > 0)
            for name, sign in (("total_deposits", 1), ("total_withdrawals", -1))}
    totals = {}
    for name, added in sums.items():
        first = value_of(page["summary"][name])
        seen = enlarged(name, value_of, "top", lambda top: top[name])
        totals[name], word = settle(first, seen), name.split("_")[1]
        if totals[name] is None or totals[name] != first or None not in amount and totals[name] != added:
            look(name)
        if totals[name] is None:
            reasons.append(f"The total of the {word} {doubt(first, seen)}.")
        elif added is None:
            reasons.append(f"The {word} cannot be added up while a row is in doubt.")
        elif totals[name] != added:
            reasons.append(f"The {word} add up to {money(added)} but the page prints {money(totals[name])}. "
                           f"The gap is {money(abs(added - totals[name]))}.")
        elif totals[name] != first:
            proofs.append(dict(row=None, field=f"total of the {word}", first=first, taken=added,
                               text=f"the rows add up to {money(added)}"))
    ends = (balance[0], totals["total_deposits"], totals["total_withdrawals"], balance[n + 1])
    if None not in ends and ends[0] + ends[1] - ends[2] != ends[3]:
        reasons.append(f"Opening plus deposits minus withdrawals gives {money(ends[0] + ends[1] - ends[2])}, "
                       f"but the closing balance is {money(ends[3])}.")

    # 4. The dates. No sum on the page proves a date, so it must read the same way
    #    each time, be a day inside the month, and have its place in the order.
    period = whole_month(settle(page["period"], enlarged("", lambda p: p, "top", lambda top: top["period"])))
    date_notes, dates = [], []
    for i, r in enumerate(rows, 1):
        first = date_of(r)
        dates.append(settle(first, enlarged(f"row-{i}", date_of, "table", lambda lines: lines[i - 1])))
        if dates[-1] is None or dates[-1] != first:
            look(f"row-{i}")
        if dates[-1] and dates[-1] != first:
            date_notes.append(dict(row=i, first=r["date"]["text"] if r["date"] else "", taken="%02d/%02d" % dates[-1]))
    if period is None:
        reasons.append("The period of the statement does not read as one whole month, the same way each time.")
    else:
        for i in out_of_order(dates):
            reasons.append(f"The date of row {i + 1} did not read the same way each time." if dates[i] is None else
                           f"The date of row {i + 1} reads {'%02d/%02d' % dates[i]}, which is out of order.")
        for i, d in enumerate(dates, 1):
            if d and not period[0][:2] <= d <= period[1][:2]:
                reasons.append(f"The date of row {i} reads {'%02d/%02d' % d}, which is outside the month.")

    # 5. Nothing on the page may be left out in silence.
    for text in page["loose"]:
        reasons.append(f"There is text in the table that belongs to no row: {text}.")
    for i, r in enumerate(rows, 1):
        if not r["description"]:
            reasons.append(f"Row {i} has no description.")

    verdict = "review" if reasons else "fixed" if proofs or date_notes else "ties"
    if verdict == "review":
        # The page does not tie out, so no correction counts as proved.
        for p in proofs:
            p["text"] = f"{money(p['taken'])} is the enlarged reading, but the page as a whole does not tie out"
    result_rows = []
    for i, r in enumerate(rows, 1):
        result_rows.append(dict(
            row=i, box=r["box"], date="%02d/%02d" % dates[i - 1] if dates[i - 1] else None,
            description=r["description"], first_amount=first_amount[i], first_balance=first_balance[i],
            before=balance[i - 1], amount=amount[i], balance=balance[i], ties=ties(i)))
    result = dict(verdict=verdict, reasons=reasons, proofs=proofs, date_notes=date_notes, questions=questions,
                  wanted=list(dict.fromkeys(wanted)), rows=result_rows, opening=balance[0], closing=balance[n + 1],
                  sums=sums, totals=totals, period=period, angle=page["angle"])
    if verdict != "review":
        result["figures"] = figures.compute(result)
    return result


def doubt(first, seen):
    """Says how the readings of one number differ."""
    seen = list(dict.fromkeys(money(abs(v)) if v is not None else "unreadable" for v in seen)) or ["not read again"]
    page = "unreadable" if first is None else money(abs(first))
    return f"did not read the same way each time: {page} on the whole page, {' and '.join(seen)} enlarged"


def fit(needed):
    """What the two balances around a row say its amount should be."""
    if needed is None:
        return ""
    return f" The balance went {'up' if needed > 0 else 'down'} by {money(abs(needed))}." if needed else " The balance did not move."


def refused(reason):
    return dict(verdict="review", reasons=[reason[0].upper() + reason[1:] + "."], proofs=[], date_notes=[],
                questions=[], wanted=[], rows=[], opening=None, closing=None, sums={}, totals={}, period=None, angle=0)


def load(name, folder=READINGS):
    """Check one statement from the readings saved in its folder."""
    folder = Path(folder) / name
    try:
        page = table.build(json.loads((folder / "page.json").read_text()))
    except ValueError as problem:
        return refused(str(problem))
    second = {}
    for path in sorted(folder.glob("*.json")):
        if path.name != "page.json":
            reading = json.loads(path.read_text())
            second[path.stem] = table.second_look(reading, page)
    return check(page, second)


VERDICTS = dict(ties="THE NUMBERS TIE OUT. This is not a credit decision.",
                fixed="THE NUMBERS TIE OUT, after misreads were fixed. This is not a credit decision.",
                review="MANUAL REVIEW")


def show(name, result, every_row):
    print(f"\n{name}: {VERDICTS[result['verdict']]}")
    if every_row:
        for r in result["rows"]:
            sign = "+" if (r["amount"] or 0) >= 0 else "-"
            print(f"  {r['row']:>2}  {r['date'] or '?':5}  {money(r['before']):>10} {sign} "
                  f"{money(abs(r['amount']) if r['amount'] is not None else None):>10} = {money(r['balance']):>10}"
                  f"  {'ties' if r['ties'] else 'DOES NOT TIE'}")
    print(f"  {sum(r['ties'] for r in result['rows'])} of {len(result['rows'])} rows tie out.")
    for p in result["proofs"]:
        where = f"Row {p['row']}, {p['field']}" if p["row"] else p["field"].capitalize()
        print(f"  {where}: first read {money(p['first'])}, now {money(p['taken'])}: {p['text']}.")
    for d in result["date_notes"]:
        print(f"  Row {d['row']}, date: first read '{d['first']}', now {d['taken']}: the enlarged readings agree.")
    for reason in result["reasons"]:
        print(f"  {reason}")
    for line in figures.lines(result.get("figures")):
        print("  " + line)


def main(names):
    for name in names or SAMPLES:
        show(name, load(name), bool(names))


if __name__ == "__main__":
    main(sys.argv[1:])
