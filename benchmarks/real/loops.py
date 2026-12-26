"""Select CC0, percussion-only, annotated Freesound loops via ZIP range requests."""

import argparse
import csv
import io
import json
import random
import urllib.request
import zipfile
from pathlib import Path

import soundfile as sf
from remotezip import RemoteZip

BASE = "https://zenodo.org/api/records/3967852/files/"
CC0 = "http://creativecommons.org/publicdomain/zero/1.0/"
parser = argparse.ArgumentParser()
parser.add_argument(
    "--unseen",
    action="store_true",
    help="Select independent clips with previously unseen creators",
)
unseen = parser.parse_args().unseen
folder = Path("music/unseen" if unseen else "music/loops")
excluded = set()
if unseen:
    with Path(__file__).with_name("loops.csv").open() as previous:
        excluded = {row["creator"] for row in csv.DictReader(previous)}
folder.mkdir(parents=True, exist_ok=True)
with urllib.request.urlopen(BASE + "annotations.zip/content") as response:
    annotations = zipfile.ZipFile(io.BytesIO(response.read()))
with RemoteZip(BASE + "FSL10K.zip/content") as z, (folder / "loops.csv").open("w") as f:
    meta = json.loads(z.read("metadata.json"))
    names = {
        Path(p).name.split("_")[0]: p
        for p in z.namelist()
        if p.startswith("audio/") and p.endswith(".wav")
    }
    candidates = {}
    categories = {}
    for entry in sorted(annotations.namelist()):
        if not entry.endswith(".json") or "sound-" not in entry:
            continue
        key = Path(entry).stem.split("-")[-1]
        if key not in names or meta.get(key, {}).get("license") != CC0:
            continue
        a = json.loads(annotations.read(entry))
        instruments = [k for k, v in a.get("instrumentation", {}).items() if v]
        if (
            not a["discard"]
            and a.get("well_cut")
            and a.get("defined_tempo")
            and a.get("signature") == "4/4"
            and (
                "percussion" in instruments if unseen else instruments == ["percussion"]
            )
        ):
            try:
                bpm = float(a["bpm"])
            except (ValueError, TypeError):
                continue
            if 60 <= bpm <= 200:
                categories[key] = "kit" if len(instruments) == 1 else "mixed"
                candidates.setdefault(key, set()).add(bpm)
    print(len(candidates), flush=True)
    keys = sorted(candidates)
    random.Random(813 if unseen else 28).shuffle(keys)
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(
        ["id", "bpm", "beats", "seconds", "creator"] + (["kind"] if unseen else [])
    )
    counts = {}
    totals = {"kit": 0, "mixed": 0}
    for key in keys:
        author = meta[key]["username"]
        if unseen and (
            author in excluded or author in counts or totals[categories[key]] >= 12
        ):
            continue
        if len(candidates[key]) != 1 or counts.get(author, 0) >= 2:
            continue
        bpm = next(iter(candidates[key]))
        data = z.read(names[key])
        info = sf.info(io.BytesIO(data))
        n = round(info.duration * bpm / 60)
        if n < 4 or n % 4 or abs(n * 60 / bpm - info.duration) > 0.045:
            continue
        (folder / (key + ".wav")).write_bytes(data)
        writer.writerow(
            [key, bpm, n, info.duration, author] + ([categories[key]] if unseen else [])
        )
        totals[categories[key]] += 1
        f.flush()
        counts[author] = counts.get(author, 0) + 1
        if sum(counts.values()) >= (24 if unseen else 32):
            break
