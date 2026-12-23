"""Scans two statements many times, reads every scan and counts the decisions.

    python3 samples/trials.py 100       100 seeds for each of three scan settings

It needs a Mac, Swift and Pillow, and takes several minutes. The first statement is the
honest sample. The second is the hardest case we know: the same page, but row 11
was 840.00 and is painted over as 640.00. Vision often misreads 640 as 840 on
these scans, so it can misread the altered number back to the old one.
"""
import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import make_samples as draw

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "read")]
import check  # noqa: E402
import read as reader  # noqa: E402

ROW, OLD, NEW = 10, 84000, 64000
SETTINGS = [{}, dict(blur=0.9, noise=0.08), dict(blur=0.9, quality=45)]  # changes to the sample's own scan


def pages():
    honest, printed = draw.draw_clean()
    day, text, amount = draw.ENTRIES[ROW]
    draw.ENTRIES[ROW] = (day, text, OLD)
    altered, _ = draw.draw_clean()
    draw.ENTRIES[ROW] = (day, text, amount)
    return dict(honest=honest, altered=draw.alter(altered, ROW, NEW)), printed["rows"]


def wrong(result, printed):
    """True when an accepted reading of the honest page has a wrong amount, balance or date."""
    return len(result["rows"]) != len(printed) or any(
        (r["amount"], r["balance"], r["date"]) != (p["deposit"] - p["withdrawal"], p["balance"], p["date"])
        for r, p in zip(result["rows"], printed))


def main(seeds, keep=None):
    pictures, printed = pages()
    with tempfile.TemporaryDirectory() as temp:
        tool, folder = reader.compile_reader(temp), Path(keep or temp)

        def one(job):
            kind, setting, seed = job
            name = f"{kind}-{setting}-{seed}"
            picture = folder / f"{name}.jpg"
            draw.scan(pictures[kind], target=picture, **{**draw.SCAN, **SETTINGS[setting], "seed": seed})
            reader.read_one(tool, picture, folder / name)
            result = check.load(name, folder)
            passed = result["verdict"] != "review"
            if passed and (kind == "altered" or wrong(result, printed)):
                print("WRONG PASS", name, json.dumps(result["proofs"]), flush=True)
                return kind, "passed, and is wrong"
            return kind, {"ties": "ties out", "fixed": "ties out after a fix", "review": "manual review"}[result["verdict"]]

        jobs = [(k, s, n) for n in range(1, seeds + 1) for s in range(len(SETTINGS)) for k in pictures]
        with ThreadPoolExecutor(8) as pool:
            counts = Counter(pool.map(one, jobs))
    for (kind, what), times in sorted(counts.items()):
        print(f"{kind:8} {what:22} {times}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 10, *sys.argv[2:3])
