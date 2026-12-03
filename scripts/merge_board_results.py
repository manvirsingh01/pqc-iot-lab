"""Merge canonical hardware events, retaining each boot and its failures."""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.run_storage import BOARDS, RAW


def merge(files, output):
    fields = {"run_folder": None}
    for path in files:
        with path.open(newline="") as src:
            fields.update(dict.fromkeys(csv.DictReader(src).fieldnames or []))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=fields)
        writer.writeheader()
        for path in files:
            with path.open(newline="") as src:
                for row in csv.DictReader(src):
                    writer.writerow(dict(row, run_folder=path.parent.name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", choices=BOARDS[:-1], default="esp32")
    parser.add_argument("--raw", type=Path, default=RAW)
    args = parser.parse_args()
    paths = sorted(args.raw.glob(f"hw_{args.board}_*/events.csv"))
    if not paths:
        parser.error("no canonical hardware runs found")
    dest = args.raw.parent / "processed/by-board"
    merge(paths, dest / f"{args.board}.csv")
    merge([p for p in paths if p.parent.name.split("_")[2] == "classical"], dest / f"{args.board}-classical.csv")
