"""Draws the three sample statements. Needs Pillow and the fonts of a Mac.

Everything printed here is invented: the bank, the bakery, the funder, the
account number and every amount. You do not need to run this file. The
pictures it makes are already in this folder.

    python3 samples/make_samples.py
"""
import json
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = "/System/Library/Fonts/Supplemental/"
WIDTH, HEIGHT = 1700, 2200
INK = 25
X_DATE, X_TEXT, X_DEPOSIT, X_WITHDRAWAL, X_BALANCE = 140, 270, 1110, 1340, 1560
ROW_TOP, ROW_STEP = 695, 39

OPENING = 241836
ENTRIES = [  # day, description, amount in cents (minus = withdrawal)
    (2, "Card deposits, weekend", 184620),
    (2, "Rent, 14 Harl Street", -215000),
    (3, "Flour and dry goods", -41275),
    (4, "Card deposits", 93840),
    (5, "Payroll", -248000),
    (5, "Power and gas", -31864),
    (6, "Returned payment fee", -3500),
    (6, "Card deposits", 127485),
    (9, "Card deposits, weekend", 216370),
    (10, "Dairy and eggs", -38690),
    (11, "Cash deposit", 64000),
    (12, "Ostrelby Funding credit", 600000),
    (13, "Oven repair", -387500),
    (13, "Ostrelby Funding debit", -16850),
    (16, "Card deposits, weekend", 230815),
    (16, "Ostrelby Funding debit", -16850),
    (17, "Catering, invoice 1047", 138000),
    (17, "Ostrelby Funding debit", -16850),
    (18, "Flour and dry goods", -52836),
    (18, "Ostrelby Funding debit", -16850),
    (19, "Payroll", -248000),
    (19, "Ostrelby Funding debit", -16850),
    (20, "Card deposits", 119645),
    (20, "Ostrelby Funding debit", -16850),
    (23, "Card deposits, weekend", 205730),
    (23, "Ostrelby Funding debit", -16850),
    (24, "State sales tax", -174218),
    (24, "Ostrelby Funding debit", -16850),
    (25, "Card deposits", 168590),
    (25, "Ostrelby Funding debit", -16850),
    (27, "Boxes and paper bags", -26472),
    (27, "Ostrelby Funding debit", -16850),
    (30, "Card deposits, weekend", 231240),
    (30, "Ostrelby Funding debit", -16850),
]

# The altered sheet: this one deposit is painted over, nothing else.
ALTERED_ROW, ALTERED_AMOUNT = 16, 738000

# The poor scan. These settings, the row spacing and a few amounts were found by
# trying: Vision reads the clean print whole and misreads the scan, both by itself.
# The readings were never touched.
SCAN = dict(angle=0.9, width=960, blur=0.95, noise=0.1, quality=38, seed=38)


def money(cents):
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100:,}.{abs(cents) % 100:02d}"


def font(name, size):
    return ImageFont.truetype(FONTS + name, size)


def right(draw, x, y, text, face):
    draw.text((x - draw.textlength(text, font=face), y), text, font=face, fill=INK)


def draw_clean():
    page = Image.new("L", (WIDTH, HEIGHT), 255)
    d = ImageDraw.Draw(page)
    title, plain = font("Georgia.ttf", 46), font("Arial.ttf", 27)
    bold, small = font("Arial Bold.ttf", 27), font("Arial.ttf", 23)

    d.text((X_DATE, 110), "Quellmarsh Savings Bank", font=title, fill=INK)
    right(d, X_BALANCE, 126, "Invented statement", bold)
    d.line((X_DATE, 185, X_BALANCE, 185), fill=INK, width=3)
    d.text((X_DATE, 225), "Dunnavik Bakery LLC", font=bold, fill=INK)
    d.text((X_DATE, 263), "Business checking, account 000-INVENTED-01", font=plain, fill=INK)
    d.text((X_DATE, 301), "Period 11/01/2026 to 11/30/2026", font=plain, fill=INK)

    deposits = sum(a for _, _, a in ENTRIES if a > 0)
    withdrawals = -sum(a for _, _, a in ENTRIES if a < 0)
    closing = OPENING + deposits - withdrawals
    lines = [("Opening balance", OPENING), ("Total deposits", deposits),
             ("Total withdrawals", withdrawals), ("Closing balance", closing)]
    for i, (label, value) in enumerate(lines):
        y = 385 + i * 44
        d.text((X_DATE, y), label, font=plain, fill=INK)
        right(d, 700, y, money(value), plain)

    head = ROW_TOP - 60
    d.text((X_DATE, head), "Date", font=bold, fill=INK)
    d.text((X_TEXT, head), "Description", font=bold, fill=INK)
    right(d, X_DEPOSIT, head, "Deposits", bold)
    right(d, X_WITHDRAWAL, head, "Withdrawals", bold)
    right(d, X_BALANCE, head, "Balance", bold)
    d.line((X_DATE, head + 42, X_BALANCE, head + 42), fill=INK, width=2)

    balance, rows = OPENING, []
    for i, (day, text, amount) in enumerate(ENTRIES):
        y = ROW_TOP + i * ROW_STEP
        balance += amount
        d.text((X_DATE, y), f"11/{day:02d}", font=plain, fill=INK)
        d.text((X_TEXT, y), text, font=plain, fill=INK)
        right(d, X_DEPOSIT if amount > 0 else X_WITHDRAWAL, y, money(abs(amount)), plain)
        right(d, X_BALANCE, y, money(balance), plain)
        d.line((X_DATE, y + 35, X_BALANCE, y + 35), fill=222, width=1)
        rows.append(dict(date=f"11/{day:02d}", description=text,
                         deposit=amount if amount > 0 else 0,
                         withdrawal=-amount if amount < 0 else 0, balance=balance))
    d.text((X_DATE, 2095), "Invented statement. This bank, this business and these "
           "amounts do not exist.", font=small, fill=INK)
    printed = dict(opening=OPENING, closing=closing, total_deposits=deposits,
                   total_withdrawals=withdrawals, rows=rows)
    return page, printed


def alter(page, row=ALTERED_ROW, amount=ALTERED_AMOUNT):
    """Paint over one deposit. The balances and the totals stay as they were."""
    page = page.copy()
    d = ImageDraw.Draw(page)
    y = ROW_TOP + row * ROW_STEP
    d.rectangle((X_DEPOSIT - 150, y - 1, X_DEPOSIT + 4, y + 32), fill=255)
    right(d, X_DEPOSIT, y, money(amount), font("Arial.ttf", 27))
    return page


def scan(page, angle, width, blur, noise, quality, seed, target):
    """A tired office scanner: a slight turn, few dots, blur, grain, JPEG."""
    page = page.rotate(angle, resample=Image.BICUBIC, fillcolor=255)
    height = round(HEIGHT * width / WIDTH)
    page = page.resize((width, height), Image.BILINEAR)
    page = page.filter(ImageFilter.GaussianBlur(blur))
    page = page.point(lambda v: 58 + v * 180 // 255)
    shade = Image.linear_gradient("L").rotate(90).resize((width, height))
    page = ImageChops.multiply(page, shade.point(lambda v: 232 + v * 23 // 255))
    grain = Image.frombytes("L", (width, height), random.Random(seed).randbytes(width * height))
    page = Image.blend(page, grain, noise)
    page.save(target, quality=quality)


def main():
    page, printed = draw_clean()
    page.quantize(16).save(HERE / "clean.png", optimize=True)
    alter(page).quantize(16).save(HERE / "altered.png", optimize=True)
    scan(page, target=HERE / "scan.jpg", **SCAN)
    (HERE / "printed.json").write_text(json.dumps(printed, indent=1) + "\n")


if __name__ == "__main__":
    main()
