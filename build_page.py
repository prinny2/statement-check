"""Writes index.html from the saved readings: python3 build_page.py

Everything the page shows about a statement comes out of check.py. The three
pictures go inside the file, so the page asks nothing from the network.
"""
import base64
import json
from html import escape
from pathlib import Path

import check
import figures
import rows as table
from check import money
from figures import dollars

ROOT = Path(__file__).resolve().parent
# name, label, picture, and the row to show first when no row needs attention
SHEETS = (("altered", "Altered deposit", "altered.png", None), ("scan", "Poor scan", "scan.jpg", None),
          ("clean", "Clean print", "clean.png", 17))


def tape_line(date, amount, balance):
    sign = " " if amount is None else "+" if amount > 0 else "-"
    shown = "not read" if amount is None else money(abs(amount))
    return f"{date or '':5} {shown:>11} {sign} {'not read' if balance is None else money(balance):>11}"


def note(label, value=""):
    return f"      {label:<14}{value:>11}"


def tape(result):
    """The tape as (text, row, class). It stops at the first row that stays open."""
    out = [(note("opening", money(result["opening"])), None, "")]
    proofs = {}
    for p in result["proofs"]:
        proofs.setdefault(p["row"], []).append(p)
    for r in result["rows"]:
        i = r["row"]
        if not r["ties"]:
            gives = r["before"] + r["amount"] if None not in (r["before"], r["amount"]) else None
            out.append((tape_line(r["date"], r["first_amount"], r["first_balance"]), i, "red"))
            out.append((note("sum gives", money(gives)), i, "red"))
            out.append((note("page prints", money(r["balance"])), i, "red"))
            if None not in (gives, r["balance"]):
                out.append((note("off by", money(abs(gives - r["balance"]))), i, "red"))
            out += [("", None, ""), (f"STOP. Row {i} needs review.", None, "red stop")]
            return out
        if i in proofs:
            out.append((tape_line(r["date"], r["first_amount"], r["first_balance"]), i, "red"))
            out.append(("      does not tie, read again", i, "red"))
        out.append((tape_line(r["date"], r["amount"], r["balance"]), i, ""))
        for p in proofs.get(i, []):
            out.append((f"      {p['text'].removeprefix('the ')}", i, ""))
    out.append(("", None, ""))
    for name, label in (("total_deposits", "deposits"), ("total_withdrawals", "withdrawals")):
        bad = result["totals"][name] != result["sums"][name]
        out.append((note(label, money(result["sums"][name])), None, "red" if bad else ""))
        out.append((note("page prints", money(result["totals"][name])), None, "red" if bad else ""))
    out.append((note("closing", money(result["closing"])), None, ""))
    out += [("", None, ""), ("The page ties out." if result["verdict"] != "review" else "STOP. Needs review.", None, "stop")]
    return out


def headline(result):
    n, fixes = len(result["rows"]), len(result["proofs"]) + len(result["date_notes"])
    if result["verdict"] == "ties":
        return "The numbers tie out", f"All {n} rows and the totals reconcile. This is not a credit decision."
    if result["verdict"] == "fixed":
        return (f"The numbers tie out, after {fixes} misread{'s were' if fixes > 1 else ' was'} fixed",
                ("Each amount fixed is proved by a balance on the page. A date only has to read the same in every enlarged reading. "
                 if result["date_notes"] else "Each fix is proved by a balance on the page. ") + "This is not a credit decision.")
    q = next((q for q in result["questions"] if q["needed"] and q["read"]), None)
    if not q:
        return "Manual review", escape(result["reasons"][0])
    word = "deposit" if q["read"] > 0 else "withdrawal"
    return (f"Manual review: one {word} does not match the balance",
            f"The page says {dollars(abs(q['read']))}. The balance only went {'up' if q['needed'] > 0 else 'down'} "
            f"by {dollars(abs(q['needed']))}.")


def decisions(result):
    """One short paragraph for each problem, and one line for everything that checked out."""
    rows, out = {r["row"]: r for r in result["rows"]}, []
    for p in result["proofs"] if result["verdict"] == "fixed" else []:
        r, taken = rows.get(p["row"]), dollars(p["taken"])
        if r is None:
            out.append(f"The {p['field']} was read again, enlarged. Now {p['text']}.")
            continue
        seen = (f"The {p['field']} could not be read on the whole page. Every enlarged reading that could be read gave {taken}."
                if p["first"] is None else
                f"On the whole page the {p['field']} was read as {dollars(p['first'])}. All three enlarged readings gave {taken}.")
        if p["field"] == "balance":
            after = rows.get(p["row"] + 1)
            proof = (f" The next row takes it, {'plus' if after['amount'] > 0 else 'minus'} {dollars(abs(after['amount']))}, to "
                     f"{dollars(after['balance'])}, which the page prints." if after else "")
        else:
            proof = (f" {dollars(r['before'])} {'plus' if r['amount'] > 0 else 'minus'} {taken} gives "
                     f"{dollars(r['balance'])}, the balance the page prints.")
        out.append(f"Row {p['row']}, {r['date']}. {seen}{proof}")
    for d in result["date_notes"]:
        out.append(f"Row {d['row']}. The date could not be read right on the whole page. Every enlarged reading gave {d['taken']}.")
    for q in result["questions"]:
        r = rows[q["row"]]
        if None in (q["before"], q["read"], q["balance"]):
            continue
        out.append(f"Row {q['row']}, {r['date']}. {dollars(q['before'])} {'plus' if q['read'] > 0 else 'minus'} "
                   f"{dollars(abs(q['read']))} should give {dollars(q['before'] + q['read'])}, but the page prints "
                   f"{dollars(q['balance'])}.")
        out.append("Every reading gave the same number, but the same reader can make the same mistake twice. "
                   "This does not prove that the page was changed. A person has to look at it.")
    for name, added in result["sums"].items():
        if None not in (added, result["totals"][name]) and result["totals"][name] != added:
            gap = abs(added - result["totals"][name])
            same = ", the same gap as in the row" if any(
                q["read"] and q["needed"] and abs(q["read"] - q["needed"]) == gap for q in result["questions"]) else ""
            out.append(f"The {name.split('_')[1]} add up to {dollars(added)}. The page prints {dollars(result['totals'][name])}. "
                       f"That is {dollars(gap)} apart{same}.")
    n, tied = len(rows), sum(r["ties"] for r in result["rows"])
    if result["verdict"] != "review":
        out.append(f"All {n} rows, the four printed totals and the dates check out.")
    elif not any("date" in reason for reason in result["reasons"]):
        out.append(f"The other {tied} rows and the dates check out.")
    return out


def numbers(result):
    """The underwriter's table, or what the reviewer gets when the page does not tie out."""
    if "figures" in result:
        body = "".join(f"<tr><td>{escape(a)}<small>{escape(b)}</small></td><td>{escape(c)}</td></tr>"
                       for a, b, c in figures.table(result["figures"]))
        return (f"<h2>What an underwriter asks for</h2><table>{body}</table><p class=\"small\">The amounts are proved by the "
                "balances. What each one is comes from its description, which is not proved.</p>")
    rows = "".join(f"<tr><td>{a}<small>{b}</small></td><td>{c}</td></tr>" for q in result["questions"] if q["read"] and q["needed"]
                   for a, b, c in (("Read on the page", "the same in every reading", dollars(abs(q["read"]))),
                                   ("Supported by the balances", "the change from one balance to the next", dollars(abs(q["needed"])))))
    return (f"<h2>What the reviewer gets</h2>{f'<table>{rows}</table>' if rows else ''}<p class=\"small\">The tool shows both and does not pick one. "
            "True revenue, average balance and the rest are given only for a page that ties out.</p>")


def lift(box):
    """Vision leaves room under the letters, so a row looks centred a little higher than its box."""
    return [box[0], round(box[1] - 0.1 * box[3], 1), box[2], box[3]]


def sums(result, page):
    """For each row: where its three numbers are in the picture, and what they add up to."""
    columns, out = page["columns"], {}
    step = columns["balance"] - columns["withdrawal"]
    opening = page["summary"]["opening"]
    first = {p["row"]: p for p in result["proofs"]}

    def cut(cell, name, box):
        """The place of one number, without the thin line under its row."""
        right = cell["right"] if cell and "right" in cell else columns.get(name, box[0] + box[2])
        return [round(right - 0.7 * step, 1), round(box[1] + 0.1 * box[3], 1), round(0.74 * step, 1), round(0.8 * box[3], 1)]
    above = cut(opening, "", lift(opening["box"]))
    for r in result["rows"]:
        word = "Deposit" if (r["amount"] or r["first_amount"] or 0) > 0 else "Withdrawal"
        gives = None if None in (r["before"], r["amount"]) else r["before"] + r["amount"]
        p = first.get(r["row"])
        if not r["ties"]:
            said = "This row did not read clearly." if None in (gives, r["balance"]) else (
                f"The sum gives {dollars(gives)}. The page is off by {dollars(abs(gives - r['balance']))}.")
        elif p:
            was = "Not readable at first" if p["first"] is None else f"First read as {dollars(p['first'])}"
            said = f"{was}. {dollars(p['taken'])} ties out."
        else:
            said = "It ties out."
        cells, box = page["rows"][r["row"] - 1], lift(r["box"])
        here = cut(cells["balance"], "balance", box)
        out[r["row"]] = dict(title=f"Row {r['row']}, {r['date'] or 'date not read'}. {r['description']}", said=said, lines=[
            ["Balance before", "", above, money(r["before"])],
            [word, "+" if word == "Deposit" else "\u2212", cut(cells[word.lower()], word.lower(), box),
             money(None if r["amount"] is None else abs(r["amount"]))],
            ["Balance after", "=" if r["ties"] else "\u2260", here, money(r["balance"])]])
        above = here
    return out


def sheet(name, label, picture, start):
    result = check.load(name)
    page = table.build(json.loads((ROOT / "readings" / name / "page.json").read_text()))
    raw = (ROOT / "samples" / picture).read_bytes()
    kind = "png" if picture.endswith("png") else "jpeg"
    title, why = headline(result)
    lines = []
    for n, (text, row, style) in enumerate(tape(result)):
        attrs = f'class="{style}" style="--n:{n}"'
        lines.append(f'<button type="button" data-row="{row}" aria-pressed="false" {attrs}>{escape(text)}</button>'
                     if row else f"<div {attrs}>{escape(text)}</div>")
    red = " red" if result["verdict"] == "review" else ""
    html = f"""<section class="statement" id="sheet-{name}" data-id="{name}" role="tabpanel" aria-label="{label}" hidden>
<div class="work">
<div class="left">
<div class="stack"><div class="sheet"><div class="picture">
<img alt="{label}: a one-page invented bank statement with {len(result['rows'])} rows" width="{page['width']}" height="{page['height']}" src="data:image/{kind};base64,{base64.b64encode(raw).decode()}">
<div class="straight" style="transform:rotate({page['angle']}deg)"><div class="band" hidden></div></div>
</div></div></div>
<div class="numbers">{numbers(result)}</div>
</div>
<div class="right">
<div class="head">
<p class="verdict{red}">{title}</p>
<p class="why">{why}</p>
<div class="sum" data-place="head"></div>
</div>
<div class="side">
<div class="sum" data-place="side"></div>
<p class="hint">Tap a line of the tape to see its row.</p>
<div class="tape">{''.join(lines)}</div>
</div>
<div class="reasons"><h2>Why</h2>{''.join(f'<p>{escape(d)}</p>' for d in decisions(result))}</div>
</div>
</div>
</section>"""
    wrong = [p["row"] for p in result["proofs"] if p["first"] is not None]
    bad = [r["row"] for r in result["rows"] if not r["ties"]]
    data = dict(angle=page["angle"], width=page["width"], height=page["height"], bad=bad, first=(bad or wrong or [start])[0],
                boxes={r["row"]: lift(r["box"]) for r in result["rows"]}, sums=sums(result, page))
    tab = f'<button type="button" role="tab" data-id="{name}" aria-controls="sheet-{name}" aria-selected="false">{label}</button>'
    return tab, html, data


def main():
    tabs, sheets, data = zip(*(sheet(*s) for s in SHEETS))
    page = (ROOT / "page.html").read_text()
    for mark, value in (("<!--TABS-->", "".join(tabs)), ("<!--SHEETS-->", "\n".join(sheets)),
                        ("/*ROWS*/{}", json.dumps({s[0]: d for s, d in zip(SHEETS, data)}))):
        assert page.count(mark) == 1, mark
        page = page.replace(mark, value)
    (ROOT / "index.html").write_text(page)
    print(f"index.html, {len(page) // 1024} KB")


if __name__ == "__main__":
    main()
