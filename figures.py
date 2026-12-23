"""The numbers an underwriter asks for. Computed only for statements that tie out.

The amounts are proved by the balances. What each one is comes from its
description, which nothing on the page proves.
"""
import re
from collections import defaultdict
from datetime import date, timedelta
from difflib import SequenceMatcher
from statistics import median

# How this one layout names money that comes from selling something.
SALES = ("card deposits", "card deposits, weekend", "cash deposit", "catering, invoice")
RETURNED_FEE = ("returned payment fee",)
MOVES = {"credit", "debit", "deposit", "payment", "transfer", "advance"}  # words that do not name anybody
BUSINESS_DAYS = 21  # in a usual month, to turn a daily debit into a monthly one
WEEKS = 52 / 12


def same_words(a, b):
    """Scans misspell words, so each word must be close, not exact. No word may be missing or extra."""
    return len(a) == len(b) > 0 and all(SequenceMatcher(None, x, y).ratio() > 0.6 for x, y in zip(a, b))


def is_like(text, names):
    text = re.sub(r"\d+", " ", text.lower()).split()
    return any(same_words(text, name.split()) for name in names)


def who(text):
    """The name in 'Ostrelby Funding debit', without the word that says which way the money went."""
    return [w for w in text.lower().split() if w not in MOVES]


def day_of(row, period):
    month, day = map(int, row["date"].split("/"))
    return date(period[0][2], month, day)


def rhythm(days):
    """'daily', 'weekly' or None, from the usual step between the days of equal debits."""
    days = sorted(set(days))
    if len(days) < 3:
        return None
    steps = [(b - a).days for a, b in zip(days, days[1:])]
    if sum(5 <= s <= 9 for s in steps) >= 2 and 5 <= median(steps) <= 9:
        return "weekly"
    return "daily" if len(days) >= 4 and median(steps) <= 1.5 else None


def compute(result):
    rows, period = result["rows"], result["period"]
    first, last = (date(y, m, d) for m, d, y in period)
    deposits = [r for r in rows if r["amount"] > 0]
    sales = [r for r in deposits if is_like(r["description"], SALES)]
    other = [r for r in deposits if r not in sales]
    fees = [r for r in rows if r["amount"] < 0 and is_like(r["description"], RETURNED_FEE)]
    debits = [r for r in rows if r["amount"] < 0 and r not in fees]
    total_sales = sum(r["amount"] for r in sales)

    closing_of = {day_of(r, period): r["balance"] for r in rows}
    balance, daily, own, day = result["opening"], [], [], first
    while day <= last:  # a day without rows keeps the balance of the day before
        balance = closing_of.get(day, balance)
        daily.append(balance)
        own.append(balance - sum(r["amount"] for r in other if day_of(r, period) <= day))
        day += timedelta(1)

    same = defaultdict(list)
    for r in debits:
        same[-r["amount"]].append(r)
    repeating = []
    for amount, group in same.items():
        step = rhythm(day_of(r, period) for r in group)
        if step or len({r["date"] for r in group}) >= 4:
            names = [r["description"] for r in group]
            month = round(amount * (WEEKS if step == "weekly" else BUSINESS_DAYS)) if step else None
            repeating.append(dict(amount=amount, times=len(group), first=group[0]["date"], last=group[-1]["date"],
                                  total=amount * len(group), name=max(names, key=names.count), step=step, month=month,
                                  share=month / total_sales if month and total_sales else None,
                                  rows=[r["row"] for r in group]))

    # Money in that is not a sale, and what went back to the same name later, equal or not.
    others = []
    for r in other:
        back = [d for d in debits if d["row"] > r["row"] and same_words(who(d["description"]), who(r["description"]))]
        others.append(dict(row=r["row"], name=r["description"], amount=r["amount"], date=r["date"],
                           back=-sum(d["amount"] for d in back), back_times=len(back),
                           back_first=back[0]["date"] if back else None))

    low = min(rows, key=lambda r: r["balance"])
    touched = sorted({r["date"] for r in rows if r["balance"] < 0})
    said = [r for r in rows if r not in fees and any(same_words([w], ["returned"]) for w in re.findall("[a-z]+", r["description"].lower()))]
    return dict(
        sales=total_sales, sales_count=len(sales), other_deposits=others,
        average_daily=round(sum(daily) / len(daily)), average_own=round(sum(own) / len(own)), days=len(daily),
        lowest=min(low["balance"], result["opening"]), lowest_date=low["date"] if low["balance"] <= result["opening"] else None,
        days_below_zero=sum(b < 0 for b in daily), below_zero_dates=[d.strftime("%m/%d") for d, b in closing_of.items() if b < 0],
        touched_zero_dates=touched, returned_fees=len(fees), returned_fees_total=-sum(r["amount"] for r in fees),
        other_returned=[dict(row=r["row"], name=r["description"], amount=r["amount"]) for r in said], repeating=repeating)


def dollars(cents):
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100:,}.{abs(cents) % 100:02d}"


def table(f):
    """The figures as (name, small print, value). The page and the command line show the same."""
    out = [("True revenue", f"{f['sales_count']} deposits that are sales", dollars(f["sales"]))]
    out += [("Deposit not counted as revenue", f"{d['name']}, {d['date']}", dollars(d["amount"])) for d in f["other_deposits"]]

    if not f["repeating"]:
        out.append(("Possible existing position", "No repeating debit found on this page", "none seen"))
    for r in f["repeating"]:
        source = next((d for d in f["other_deposits"] if same_words(who(d["name"]), who(r["name"]))), None)
        came = "" if not source else f"{dollars(source['amount'])} in on {source['date']}" + (
            ", then " if source["date"] < r["first"] else ", and ")
        often = {"daily": f"on {r['times']} business days", "weekly": f"in {r['times']} different weeks"}.get(
            r["step"], f"{r['times']} times")
        out.append(("Possible existing position", f"{r['name']}: {came}{dollars(r['amount'])} {often} "
                    f"from {r['first']} to {r['last']}", f"{dollars(r['amount'])} {r['step'] or 'each'}"))
        if r["share"] is not None:
            times = f"{BUSINESS_DAYS} business days" if r["step"] == "daily" else "52 weeks / 12 months"
            out.append(("Its payments as a share of revenue", f"{dollars(r['amount'])} x {times} = {dollars(r['month'])} in a full month, "
                        f"against {dollars(f['sales'])}", f"about {r['share']:.0%}"))
    flagged = {tuple(who(r["name"])) for r in f["repeating"]}
    for d in f["other_deposits"]:
        if d["back"] and not any(same_words(who(d["name"]), list(n)) for n in flagged):
            out.append(("Paid back to the same name", f"{d['name']}: {d['back_times']} debit{'s' if d['back_times'] > 1 else ''} "
                        f"from {d['back_first']}, not equal or not regular", dollars(d["back"])))

    out.append(("Average daily balance", f"{f['days']} days", dollars(f["average_daily"])))
    outside = sum(d["amount"] for d in f["other_deposits"])
    if outside:
        out.append((f"Average daily balance without that {dollars(outside)}", "All withdrawals are still counted", dollars(f["average_own"])))
    out.append(("Lowest balance", f"On {f['lowest_date']}" if f["lowest_date"] else "The opening balance", dollars(f["lowest"])))
    ends, touched = f["below_zero_dates"], f["touched_zero_dates"]
    if not touched:
        note = "No balance on the page is below zero"
    else:
        note = (f"By closing balance ({', '.join(ends)})" if ends else "By closing balance") + (
            f". {len(touched)} if any time below zero counts ({', '.join(touched)})" if touched != ends else "")
    out.append(("Negative days", note, str(f["days_below_zero"])))
    out.append(("NSF / returned items", f"Returned-payment fees, {dollars(f['returned_fees_total'])} in all"
                if f["returned_fees"] else "No returned-payment fee found on this page", str(f["returned_fees"])))
    out += [("Another row that says returned", f"{d['name']}, row {d['row']}. Not counted as a fee", dollars(d["amount"]))
            for d in f["other_returned"]]
    return out


def lines(f):
    return [f"{name}: {value} ({note})" for name, note, value in table(f)] if f else []
