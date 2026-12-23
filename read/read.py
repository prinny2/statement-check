"""Reads the samples with Apple Vision and saves the raw readings. Needs a Mac.

    python3 read/read.py            all three samples
    python3 read/read.py scan       one of them

First the whole page. Then the summary and the table again, enlarged two and
three times. Then check.py says which lines do not tie
out, and those are cropped, enlarged and read again. Nothing is edited by hand.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import check  # noqa: E402
import rows as table  # noqa: E402

PICTURES = dict(clean="clean.png", scan="scan.jpg", altered="altered.png")
SCALE = 3
AIR = 0.8  # how much of the lines above and below to keep, in lines


def read_into(tool, picture, folder):
    """Read one picture into an empty folder."""
    subprocess.run([tool, "page", picture, folder / "page.json"], check=True)
    try:
        page = table.build(json.loads((folder / "page.json").read_text()))
    except ValueError:
        return  # not the layout this tool knows: check.py says why

    def place(name):
        part = name.split("-")[0]
        if part in page["parts"]:
            return page["parts"][part]
        found = page["rows"][int(name[4:]) - 1] if part == "row" else page["summary"][name]
        return found and found["box"]

    # A summary line that is not on the page cannot be cropped: a person will see it.
    while wanted := [n for n in check.load(folder.name, folder.parent)["wanted"] if place(n)]:
        for name in wanted:
            x, y, w, h = place(name)
            y, h = y - AIR * page["pitch"], h + 2 * AIR * page["pitch"]
            scale = int(name[-1]) if name in check.ALWAYS else SCALE
            png, out = folder / f"{name}.png", folder / f"{name}.json"
            numbers = [str(v) for v in (page["angle"], x, y, w, h, scale)]
            subprocess.run([tool, "crop", picture, *numbers, png], check=True)
            subprocess.run([tool, "page", png, out], check=True)
            if not name.startswith("row-"):
                png.unlink()  # large, and the box below says how to cut it again
            reading = json.loads(out.read_text())
            reading["crop"] = dict(line=name, box=[x, y, w, h], scale=scale, degrees=page["angle"])
            out.write_text(json.dumps(reading, indent=1, ensure_ascii=False) + "\n")


def read_one(tool, picture, folder):
    """The saved readings are replaced only when the whole statement was read."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".new-") as temp:
        fresh = Path(temp) / folder.name
        fresh.mkdir()
        read_into(tool, picture, fresh)
        shutil.rmtree(folder, ignore_errors=True)
        fresh.rename(folder)


def compile_reader(folder):
    tool = Path(folder) / "read"
    subprocess.run(["swiftc", "-O", "-module-cache-path", Path(folder) / "cache", HERE / "read.swift", "-o", tool], check=True)
    return tool


def main(names):
    with tempfile.TemporaryDirectory() as temp:
        tool = compile_reader(temp)
        for name in names or PICTURES:
            read_one(tool, ROOT / "samples" / PICTURES[name], ROOT / "readings" / name)
            print(name, "read")


if __name__ == "__main__":
    main(sys.argv[1:])
