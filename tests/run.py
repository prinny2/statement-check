"""Tests for the check. No packages, no Mac: python3 tests/run.py"""
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check  # noqa: E402
import figures  # noqa: E402
import rows as table  # noqa: E402

PRINTED = json.loads((ROOT / "samples" / "printed.json").read_text())

# A small made-up month: (date, description, deposit, withdrawal, balance), as printed.
OPENING = "500.00"
MONTH = [
    ("11/02", "Card deposits", "1,200.00", "", "1,700.00"),
    ("11/03", "Rent", "", "900.00", "800.00"),
    ("11/04", "Payroll", "", "1,000.00", "-200.00"),
    ("11/05", "Returned payment fee", "", "35.00", "-235.00"),
    ("11/06", "Card deposits", "1,380.00", "", "1,145.00"),
    ("11/09", "Cash deposit", "300.00", "", "1,445.00"),
]
TOTALS = dict(opening=OPENING, total_deposits="2,880.00", total_withdrawals="1,935.00", closing="1,445.00")


def page(month=MONTH, period="11/01/2026 to 11/30/2026", turn=0.0, **summary):
    """What a reader would return for such a page: words with their places."""
    pieces = []

    def put(text, y, left=None, right=None):
        x, words = left if right is None else right - 11 * len(text), []
        for word in text.split(" "):
            w = 11 * len(word)
            words.append(dict(text=word, box=[x, y + turn * (x + w / 2), w, 20]))
            x += w + 11
        pieces.append(dict(text=text, confidence=1, box=words[0]["box"], words=words))

    put("Period " + period, 60, left=100)
    for i, (name, label) in enumerate(table.SUMMARY.items()):
        put(label, 100 + 40 * i, left=100)
        put({**TOTALS, **summary}[name], 100 + 40 * i, right=560)
    for text, left, right in (("Date", 100, None), ("Description", 220, None), ("Deposits", None, 900),
                              ("Withdrawals", None, 1100), ("Balance", None, 1300)):
        put(text, 300, left, right)
    for i, (day, text, deposit, withdrawal, balance) in enumerate(month):
        y = 350 + 40 * i
        if day:
            put(day, y, left=100)
        put(text, y, left=220)
        for value, right in ((deposit, 900), (withdrawal, 1100), (balance, 1300)):
            if value:
                put(value, y, right=right)
    return dict(width=1400, height=1000, pieces=pieces)


def line(day, text, deposit, withdrawal, balance):
    """One row, as an enlarged reading gives it."""
    def cell(value):
        return dict(text=value, confidence=1) if value else None
    return dict(date=cell(day), description=text, deposit=cell(deposit), withdrawal=cell(withdrawal),
                balance=cell(balance))


def run(printed=MONTH, first=None, two=None, three=None, second=None, first_period=None, tops=None,
        period="11/01/2026 to 11/30/2026", first_summary=None, turn=0.0, **summary):
    """Check a page that prints one month.

    first is what the reading of the whole page gave, two and three what the enlarged
    readings gave. Without them, every reading gives what is printed.
    """
    reading = page(first or printed, first_period or period, turn, **{**summary, **(first_summary or {})})
    top = {name: dict(text=text) for name, text in {**TOTALS, **summary}.items()}
    top["period"] = table.find_period(dict(pieces=[dict(text=period)]))
    readings = {"table-2": [line(*r) for r in two or printed], "table-3": [line(*r) for r in three or printed],
                "top-2": top, "top-3": {**top, **(tops or {})}}
    return check.check(table.build(reading), {**readings, **(second or {})})


def changed(row, **cells):
    """The month with some cells of one row (counted from 1) changed."""
    names = ("date", "description", "deposit", "withdrawal", "balance")
    month = list(MONTH)
    month[row - 1] = tuple(cells.get(n, v) for n, v in zip(names, month[row - 1]))
    return month


def refuses(result, *words):
    assert result["verdict"] == "review", result["verdict"]
    text = " ".join(result["reasons"])
    for word in words:
        assert word in text, f"'{word}' is not in: {text}"
    assert "figures" not in result, "no figures may be given for a page that did not pass"


# Pages that must pass

def test_a_good_page_passes():
    result = run()
    assert result["verdict"] == "ties", result["reasons"]


def test_a_turned_page_gives_the_same_rows():
    assert run(turn=0.015)["rows"][4]["amount"] == 138000
    assert run(turn=-0.015)["verdict"] == "ties"


def test_misread_deposit_is_corrected_with_its_proof():
    result = run(first=changed(5, deposit="1,880.00"), second={"row-5": line(*MONTH[4])})
    assert result["verdict"] == "fixed", result["reasons"]
    proof, = result["proofs"]
    assert (proof["first"], proof["taken"]) == (188000, 138000)
    assert proof["text"] == "the next balance proves 1,380.00"


def test_misread_balance_is_proved_by_the_next_row():
    result = run(first=changed(2, balance="300.00"), second={"row-2": line(*MONTH[1])})
    assert result["verdict"] == "fixed", result["reasons"]
    assert result["proofs"][0]["text"] == "the next row proves 800.00"


def test_misread_total_is_proved_by_the_rows():
    result = run(first_summary=dict(total_deposits="2,680.00"), second={"total_deposits": dict(text="2,880.00")})
    assert result["verdict"] == "fixed", result["reasons"]


def test_misread_opening_balance_is_proved_by_the_first_row():
    result = run(first_summary=dict(opening="600.00"), second={"opening": dict(text="500.00")})
    assert result["verdict"] == "fixed", result["reasons"]


def test_unreadable_number_needs_two_enlarged_readings():
    first, lost = changed(5, deposit="1,38O.0l"), changed(5, deposit="l,38O.OO")
    assert run(first=first)["verdict"] == "fixed"
    refuses(run(first=first, three=lost), "Row 5: the amount did not read the same way each time")
    assert run(first=first, three=lost, second={"row-5": line(*MONTH[4])})["verdict"] == "fixed"


# Wrong decisions that a review of this tool found. Each one passed once.

def test_altered_number_misread_back_to_the_old_one():
    # The page prints 1,880.00 over an old 1,380.00, and the whole-page reading gives the old one.
    altered = changed(5, deposit="1,880.00")
    result = run(altered, first=MONTH)
    assert "row-5" in result["wanted"], "a row that ties must still be read again when a reading differs"
    refuses(result, "Row 5: the amount did not read the same way each time: 1,380.00 on the whole page, 1,880.00 enlarged")
    refuses(run(altered, first=MONTH, second={"row-5": line(*altered[4])}), "Row 5 does not tie out", "reads 1,880.00")


def test_the_same_with_real_readings():
    # A real scan of a page altered from 840.00 to 640.00. Vision read 840.00 on the whole page.
    result = check.load("misread-back", ROOT / "tests" / "pages")
    assert result["rows"][10]["first_amount"] == 84000, "this page must hold the misreading"
    refuses(result, "Row 11")


def test_one_wrong_enlarged_reading_does_not_beat_the_page():
    altered = changed(5, deposit="1,880.00")
    refuses(run(altered, second={"row-5": line(*MONTH[4])}), "1,880.00 on the whole page, 1,880.00 and 1,380.00 enlarged")
    refuses(run(altered, three=MONTH), "Row 5: the amount did not read the same way each time")


def test_enlarged_readings_need_three_to_overrule_the_page():
    refuses(run(first=changed(5, deposit="1,880.00")), "Row 5: the amount did not read the same way each time")


def test_three_misreadings_that_agree_with_each_other():
    wrong = changed(5, deposit="1,440.00", balance="1,205.00")
    wrong[5] = ("11/09", "Cash deposit", "240.00", "", "1,445.00")
    refuses(run(first=wrong), "Row 5: the amount did not read", "Row 6: the amount did not read")


def test_line_with_a_date_and_no_number():
    for pending in (("11/10", "Returned payment, amount pending", "", "", ""), ("11/10", "Card fee", "", "lOO.OO", "")):
        refuses(run(first=MONTH + [pending]), "belongs to no row: 11/10 " + pending[1])
    refuses(run(first=MONTH[:3] + [("", "Payment returned", "", "", "")] + MONTH[3:]), "belongs to no row: Payment returned")


def test_row_without_a_description():
    reading = page()
    for piece in reading["pieces"]:
        if piece["text"] == "Returned payment fee":  # two lines read as one tall piece
            for word in piece["words"]:
                word["box"][3] = 45
    good = [line(*r) for r in MONTH]
    top = {**{k: dict(text=v) for k, v in TOTALS.items()}, "period": ((11, 1, 2026), (11, 30, 2026))}
    result = check.check(table.build(reading), {"table-2": good, "table-3": good, "top-2": top, "top-3": top})
    refuses(result, "Row 4 has no description", "belongs to no row: Returned")


def test_wrong_year_read_once():
    refuses(run(first_period="11/01/2025 to 11/30/2025"), "The period of the statement")


def test_description_that_says_withdrawal():
    month = changed(2, description="ATM withdrawal")
    assert run(month)["verdict"] == "ties"


# Pages that must not pass

def test_two_errors_that_cancel_in_the_total():
    month = changed(1, deposit="1,300.00")
    month[4] = ("11/06", "Card deposits", "1,280.00", "", "1,145.00")
    result = run(month)
    assert result["sums"]["total_deposits"] == 288000, "the totals must still agree in this test"
    refuses(result, "Row 1 does not tie out", "Row 5 does not tie out")


def test_wrong_opening_balance():
    refuses(run(opening="600.00"), "Row 1 does not tie out", "Opening plus deposits")


def test_missing_row():
    refuses(run(MONTH[:2] + MONTH[3:]), "Row 3 does not tie out", "withdrawals add up to")


def test_missing_last_row():
    refuses(run(MONTH[:5]), "closing balance is 1,445.00")


def test_sign_error_on_a_balance():
    refuses(run(changed(3, balance="200.00")), "Row 3 does not tie out", "Row 4 does not tie out")


def test_deposit_in_the_withdrawal_column():
    refuses(run(changed(6, deposit="", withdrawal="300.00")), "The balance went up by 300.00")


def test_altered_deposit_is_not_corrected():
    month = changed(5, deposit="7,380.00")
    result = run(month, second={"row-5": line(*month[4])})
    refuses(result, "reads 7,380.00 in every reading", "The balance went up by 1,380.00")
    assert result["rows"][4]["amount"] == 738000, "the number on the page must not be replaced"


def test_correction_does_not_save_a_page_with_wrong_totals():
    result = run(first=changed(5, deposit="1,880.00"), second={"row-5": line(*MONTH[4])}, total_deposits="9,880.00")
    refuses(result, "the page prints 9,880.00")
    assert "does not tie out" in result["proofs"][0]["text"]


def test_row_with_two_amounts():
    refuses(run(changed(2, deposit="10.00")), "Row 2: the amount did not read")


def test_date_out_of_order_and_outside_the_month():
    refuses(run(changed(5, date="11/03")), "The date of row 5")
    refuses(run(changed(6, date="12/06")), "The date of row 6 reads 12/06, which is outside the month")


def test_date_that_reads_differently():
    refuses(run(three=changed(5, date="11/05")), "The date of row 5 did not read the same way")


def test_period_that_is_not_one_month():
    for period in ("11/01/2028 to 11/30/2026", "11/01/2026 to 11/39/2026", "11/07/2026 to 11/30/2026"):
        refuses(run(period=period), "one whole month")


def test_page_without_its_enlarged_readings():
    result = check.check(table.build(page()))
    refuses(result)
    assert result["wanted"] == list(check.ALWAYS)


def test_unknown_layout():
    reading = page()
    reading["pieces"] = [p for p in reading["pieces"] if p["text"] != "Balance"]
    try:
        table.build(reading)
    except ValueError as problem:
        assert "Balance" in str(problem)
    else:
        raise AssertionError("a page without a balance column must be refused")


# Numbers

def test_thousands_separators():
    good = {"1,380.00": 138000, "1.380,00": 138000, "1 380.00": 138000, "1380.00": 138000, "12,345,678.90": 1234567890,
            "-1,380.00": -138000, "\u2212193.43": -19343, "0.05": 5}
    for text, cents in good.items():
        assert table.parse_money(text) == cents, text
    for text in ("13,80.00", "1,3800.00", "1,380", "1,380.0", "1,38O.00", "1,380.000", "", "1,380.0\u0142", "--5.00"):
        assert table.parse_money(text) is None, text


def test_separator_in_the_wrong_place_stops_the_page():
    refuses(run(changed(5, deposit="13,80.00")), "Row 5: the amount did not read")


def test_figures():
    f = run()["figures"]
    assert f["sales"] == 288000 and f["sales_count"] == 3
    assert (f["lowest"], f["lowest_date"]) == (-23500, "11/05")
    assert f["days_below_zero"] == 2 and f["touched_zero_dates"] == ["11/04", "11/05"]
    assert f["returned_fees"] == 1 and f["returned_fees_total"] == 3500
    # 1 day at 500, 1 at 1,700, 1 at 800, 1 at -200, 1 at -235, 3 at 1,145, 22 at 1,445
    assert f["average_daily"] == round((50000 + 170000 + 80000 - 20000 - 23500 + 3 * 114500 + 22 * 144500) / 30)
    assert f["repeating"] == []
    assert any("No repeating debit found" in text for text in figures.lines(f)), "the row must never disappear"


def month_of(*entries):
    """A page result with these (date, description, cents), for the figures only."""
    balance, rows = 1000000, []
    for i, (day, text, amount) in enumerate(entries, 1):
        balance += amount
        rows.append(dict(row=i, date=day, description=text, amount=amount, balance=balance))
    return figures.compute(dict(rows=rows, period=((11, 1, 2026), (11, 30, 2026)), opening=1000000))


def test_borrowed_money_is_not_revenue():
    names = ("Cash advance deposit", "Owner cash deposit", "Cash deposit, loan", "Card deposit refund", "Capital deposit",
             "Tax deposits", "Returned payment")
    f = month_of(*(("11/02", name, 50000) for name in names))
    assert f["sales_count"] == 0, "counted as sales"
    assert [d["name"] for d in f["other_deposits"]] == list(names)
    assert month_of(("11/02", "Card deposlts", 50000), ("11/02", "Catering, invoice 1047", 50000))["sales_count"] == 2


def test_returned_payment_is_not_a_fee():
    f = month_of(("11/02", "Returned payment", -16850), ("11/02", "Returned payment fee", -3500))
    assert (f["returned_fees"], f["returned_fees_total"]) == (1, 3500)
    assert [r["amount"] for r in f["other_returned"]] == [-16850], "it is not a fee, but it must be shown"


def test_weekly_advance_is_flagged():
    for days in (("11/06", "11/13", "11/20", "11/27"), ("11/13", "11/20", "11/27", "11/30"), ("11/06", "11/13", "11/20")):
        f = month_of(("11/02", "Card deposits", 1000000), *((d, "Ostrelby Funding debit", -84250) for d in days))
        found, = f["repeating"]
        assert (found["amount"], found["times"], found["step"]) == (84250, len(days), "weekly")
        assert found["month"] == 365083


def test_fees_are_not_an_advance():
    f = month_of(*((f"11/{d:02d}", "Returned payment fee", -3500) for d in (2, 3, 4, 5, 6)))
    assert f["repeating"] == [] and f["returned_fees"] == 5


def test_money_paid_back_in_unequal_parts_is_listed():
    f = month_of(("11/02", "Ostrelby Funding credit", 600000), ("11/09", "Ostrelby Funding debit", -70000),
                 ("11/18", "Ostrelby Funding debit", -90000))
    assert f["other_deposits"][0]["back"] == 160000
    assert any("Paid back to the same name" in text for text in figures.lines(f))


# The saved readings of the three samples, against what was really printed

def matches_print(result):
    assert len(result["rows"]) == len(PRINTED["rows"])
    for seen, true in zip(result["rows"], PRINTED["rows"]):
        assert seen["date"] == true["date"], seen
        assert seen["amount"] == true["deposit"] - true["withdrawal"], seen
        assert seen["balance"] == true["balance"], seen
    assert result["opening"] == PRINTED["opening"] and result["closing"] == PRINTED["closing"]


def test_sample_clean():
    result = check.load("clean")
    assert result["verdict"] == "ties", result["reasons"]
    matches_print(result)
    f = result["figures"]
    advance, = f["repeating"]
    assert (advance["amount"], advance["times"], advance["step"], advance["month"]) == (16850, 11, "daily", 353850)
    assert round(advance["share"], 2) == 0.20
    assert (f["average_daily"], f["average_own"]) == (533395, 153395)
    assert (f["below_zero_dates"], f["touched_zero_dates"]) == (["11/05"], ["11/05", "11/06"])


def test_sample_scan():
    result = check.load("scan")
    assert result["verdict"] == "fixed", result["reasons"]
    matches_print(result)
    wrong = [p for p in result["proofs"] if p["first"] is not None]
    assert wrong, "the scan must hold at least one digit that was really misread"
    amounts = [value for _, _, value in figures.table(result["figures"])]
    assert amounts == [value for _, _, value in figures.table(check.load("clean")["figures"])]


def test_sample_altered():
    result = check.load("altered")
    refuses(result, "Row 17 does not tie out", "The balance went up by 1,380.00")
    assert [r["row"] for r in result["rows"] if not r["ties"]] == [17]


def main():
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_")]
    failed = 0
    for name, test in tests:
        try:
            test()
            print("ok   ", name[5:].replace("_", " "))
        except Exception:
            failed += 1
            print("FAIL ", name[5:].replace("_", " "))
            traceback.print_exc()
    print(f"\n{len(tests) - failed} of {len(tests)} tests pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
