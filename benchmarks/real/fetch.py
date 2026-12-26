"""Retrieve only the 39 public-domain Ishizaka WTC I performances."""

import csv
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://huggingface.co/datasets/DreamyWanderer/MusicNet/resolve/main/data"
OUT = Path("music/ishizaka")
OUT.mkdir(parents=True, exist_ok=True)


def fetch(item):
    number = int(item["id"])
    split = "test" if number in (2298, 2303) else "train"
    for suffix in ("csv", "wav"):
        target = OUT / f"{number}.{suffix}"
        if not target.exists():
            temp = target.with_suffix(".part")
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--retry",
                    "3",
                    "-o",
                    str(temp),
                    f"{BASE}/{split}/{target.name}",
                ],
                check=True,
            )
            temp.replace(target)


if __name__ == "__main__":
    with (
        Path(__file__).with_name("manifest.csv").open() as f,
        ThreadPoolExecutor(4) as pool,
    ):
        list(pool.map(fetch, csv.DictReader(f)))
