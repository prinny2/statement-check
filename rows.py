"""Turns the pieces Apple Vision saw into a table, using position only.

The page may be slightly turned, so the first job is to find the angle at
which the pieces fall into straight lines.
"""
import math
import re
from difflib import SequenceMatcher
from statistics import median

SUMMARY = {"opening": "Opening balance", "total_deposits": "Total deposits",
           "total_withdrawals": "Total withdrawals", "closing": "Closing balance"}
HEADINGS = dict(date="Date", description="Description", deposit="Deposits", withdrawal="Withdrawals", balance="Balance")
MONEY = re.compile(r"(-?) ?(\d{1,3}(?:[.,: ]\d{3})*|\d+)[.,: ](\d{2})")
DATE = re.compile(r"(\d{2})/(\d{2})")


def parse_money(text):
    """'1,380.00' gives 138000 cents. Anything doubtful gives None.

    A scan often turns a comma into a point or a colon, so the mark is not
    trusted, only the grouping: three digits, then exactly two at the end.
    """
    text = re.sub("[\u2010-\u2015\u2212]", "-", (text or "").strip())
    found = MONEY.fullmatch(text)
    if not found or not text.isascii():
        return None
    cents = int(re.sub(r"\D", "", found[2])) * 100 + int(found[3])
    return -cents if found[1] else cents


def parse_date(text):
    found = DATE.fullmatch((text or "").strip())
    return (int(found[1]), int(found[2])) if found else None


def alike(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _words(reading):
    for piece in reading["pieces"]:
        for word in piece["words"]:
            x, y, w, h = word["box"]
            yield dict(text=word["text"], confidence=piece["confidence"],
                       left=x, right=x + w, x=x + w / 2, y=y + h / 2, h=h)


def _turn(words, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    turned = []
    for w in words:
        shift = w["x"] * c + w["y"] * s - w["x"]
        turned.append({**w, "left": w["left"] + shift, "right": w["right"] + shift,
                       "x": w["x"] + shift, "y": w["y"] * c - w["x"] * s})
    return turned


def find_angle(words):
    """The angle at which most pieces share a line with other pieces."""
    size = median(w["h"] for w in words) / 4

    def score(degrees):
        total = 0
        for phase in (0, 0.5):
            bins = {}
            for w in _turn(words, degrees):
                key = int(w["y"] / size + phase)
                bins[key] = bins.get(key, 0) + 1
            total += sum(n * n for n in bins.values())
        return total
    return max((n / 50 for n in range(-150, 151)), key=lambda d: (score(d), -abs(d)))


def _cell(words):
    if not words:
        return None
    words = sorted(words, key=lambda w: w["left"])
    return dict(text=" ".join(w["text"] for w in words),
                confidence=min(w["confidence"] for w in words), right=words[-1]["right"])


def split_line(words, columns):
    """Sort the words of one line into its five columns."""
    step = columns["balance"] - columns["withdrawal"]
    line = dict(date=[], description=[], deposit=[], withdrawal=[], balance=[])
    for w in words:
        # Numbers are set to the right, so their right edge names the column.
        name = min(("deposit", "withdrawal", "balance"), key=lambda n: abs(columns[n] - w["right"]))
        if w["right"] < columns["deposit"] - 0.6 * step:
            name = "date" if w["x"] < columns["description"] - 0.03 * step else "description"
        line[name].append(w)
    cells = {name: _cell(found) for name, found in line.items()}
    cells["description"] = cells["description"]["text"] if cells["description"] else ""
    return cells


def build(reading):
    """The whole page as a table, or a ValueError when the layout is not known."""
    words = [w for w in _words(reading) if w["h"] > 0]
    if not words:
        raise ValueError("no text was found on the page")
    angle = find_angle(words)
    words = _turn(words, angle)
    height = median(w["h"] for w in words)

    # The headings share one line. "Withdrawals" is also in the summary, and a
    # description may say it too, so the first line with all five headings counts.
    marks = sorted(w["y"] for w in words if alike(w["text"], "Withdrawals") > 0.8)
    missing, head = "Withdrawals", {}
    for base in marks:
        head = {name: next((w for w in words if abs(w["y"] - base) < 0.8 * height and alike(w["text"], label) > 0.7), None)
                for name, label in HEADINGS.items()}
        lost = [HEADINGS[name] for name in HEADINGS if head[name] is None]
        if not lost:
            break
        missing = lost[0] if len(lost) < 3 else missing
    else:
        raise ValueError(f"the column heading '{missing}' was not found")
    columns = {n: head[n]["right"] for n in ("deposit", "withdrawal", "balance")}
    columns.update(date=head["date"]["left"], description=head["description"]["left"])

    # Lines of the table: pieces under the headings, grouped by height on the page.
    # A piece much taller than a line is two lines read as one. It has no place in
    # a row, so it is kept apart and the page goes to a person.
    under = sorted((w for w in words if w["y"] > base + height), key=lambda w: w["y"])
    body = [w for w in under if w["h"] < 2 * height]
    lines = []
    for w in body:
        if lines and w["y"] - median(v["y"] for v in lines[-1]) < 0.62 * height:
            lines[-1].append(w)
        else:
            lines.append([w])
    rows, others = [], []
    for line in lines:
        cells, y = split_line(line, columns), median(w["y"] for w in line)
        if any(cells[n] and re.search(r"\d", cells[n]["text"]) for n in ("deposit", "withdrawal", "balance")):
            rows.append({**cells, "y": y})
        else:
            others.append((y, cells, " ".join(w["text"] for w in sorted(line, key=lambda w: w["left"]))))
    if not rows:
        raise ValueError("no rows were found under the headings")
    steps = [b["y"] - a["y"] for a, b in zip(rows, rows[1:])] or [2 * height]
    pitch = median(steps)
    # A line of the table without a number is never dropped in silence. Only text
    # well below the last row, with no date, is taken for a footnote.
    loose = [text for y, cells, text in others if y < rows[-1]["y"] + 1.6 * pitch
             or cells["date"] and re.search(r"\d", cells["date"]["text"])]
    loose += [w["text"] for w in under if w["h"] >= 2 * height]

    def box(y, right=None):
        left = columns["date"] - 0.5 * pitch
        return [round(v, 1) for v in (left, y - 0.5 * pitch,
                                      (right or columns["balance"] + 0.5 * pitch) - left, pitch)]
    for row in rows:
        row["box"] = box(row["y"])

    # The parts that are read again, enlarged: the table, and the summary with the period above it.
    parts = dict(table=box(rows[0]["y"]), top=None)
    parts["table"][3] = round(rows[-1]["y"] - rows[0]["y"] + pitch, 1)

    summary = find_summary([w for w in words if w["y"] < base - height], height)
    side = columns["description"] + 0.62 * (columns["deposit"] - columns["description"])
    for name, cell in summary.items():
        if cell:
            cell["box"] = box(cell["y"], side)
    found = [cell["y"] for cell in summary.values() if cell]
    if found:
        x, y, w, _ = box(min(found) - 3 * pitch, side)
        parts["top"] = [x, y, w, round(max(found) - y + 0.5 * pitch, 1)]

    return dict(angle=angle, columns=columns, period=find_period(reading), summary=summary, rows=rows, loose=loose,
                pitch=pitch, letter=height, parts=parts, width=reading["width"], height=reading["height"])


def find_summary(words, height):
    """Opening balance, the two totals and closing balance: the number beside each label."""
    summary = dict.fromkeys(SUMMARY)
    for name, label in SUMMARY.items():
        for w in words:
            line = sorted((v for v in words if abs(v["y"] - w["y"]) < 0.62 * height), key=lambda v: v["left"])
            text = [v for v in line if not re.search(r"\d", v["text"])]
            if alike(" ".join(v["text"] for v in text), label) > 0.85:
                number = _cell([v for v in line if v not in text])
                summary[name] = {**(number or dict(text="", confidence=0)), "y": w["y"]}
                break
    return summary


def find_period(reading):
    dates = [d for p in reading["pieces"] for d in re.findall(r"(\d\d)/(\d\d)/(\d{4})", p["text"])]
    return tuple(tuple(map(int, d)) for d in dates) if len(dates) == 2 else None


def second_look(reading, page):
    """Read a crop with the page's own columns.

    "table" gives the cells of every row, "row" those of one. "top" gives the summary
    and the period, and a summary line gives its one number.
    """
    crop, (left, top, _, height) = reading["crop"], reading["crop"]["box"]
    part = crop["line"].split("-")[0]
    words = [{**w, **{k: w[k] / crop["scale"] + left for k in ("left", "right", "x")},
              "y": w["y"] / crop["scale"] + top} for w in _words(reading)]

    def near(y):  # the lines above and below also show in the crop
        return [w for w in words if abs(w["y"] - y) < 0.45 * page["pitch"]]
    if part == "table":
        return [split_line(near(row["y"]), page["columns"]) for row in page["rows"]]
    if part == "top":
        return dict(find_summary(words, page["letter"]), period=find_period(reading))
    middle = near(top + height / 2)
    if part == "row":
        return split_line(middle, page["columns"])
    return _cell([w for w in middle if re.search(r"\d", w["text"])])
