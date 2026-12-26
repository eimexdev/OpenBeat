"""Build the local summary using only standard library modules and measured CSVs."""

import csv
import json
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).parent


def read(name):
    with (ROOT / name).open() as f:
        return list(csv.DictReader(f))


def main():
    engines = ["classic", "pulse", "neural"]
    stats = {}
    unseen = read("unseen.csv")
    assert len({r["id"] for r in unseen}) == 24
    earlier = read("classic.csv") + read("pulse.csv") + read("neural.csv")
    for group, count in [
        ("unseen", 24),
        ("mixed", 12),
        ("kit", 12),
        ("loops", 32),
        ("ishizaka", 39),
    ]:
        rows = (
            unseen
            if group == "unseen"
            else [r for r in unseen + earlier if r.get("kind", r.get("set")) == group]
        )
        stats[group] = {}
        for engine in engines:
            cases = [r for r in rows if r["engine"] == engine]
            assert len(cases) == count and len({r["id"] for r in cases}) == count
            scores = [
                round(mean(float(r[k]) for r in cases) * 100, 1)
                for k in ["within30", "frame30", "f20", "f70"]
            ]
            stats[group][engine] = scores
            print(group, engine, *scores)
    full = read("full.csv")
    recording = read("recording.csv")
    for engine in engines:
        rows = [r for r in full if r["engine"] == engine]
        assert len(rows) == len({r["id"] for r in rows}) == 39
        print(
            "full",
            engine,
            *[
                round(mean(float(r[k]) for r in rows) * 100, 1)
                for k in ("within30", "frame30", "seam_within30")
            ],
        )
        trials = [r for r in recording if r["engine"] == engine]
        assert len(trials) == 3
        stats[engine] = [
            median(float(r["wall_s"]) for r in trials),
            round(median(int(r["peak_kib"]) for r in trials) / 1024),
        ]
    stats["mac"] = {
        r["runtime"] + "-" + r["operation"]: float(r["wall_s"])
        for r in read("macos.csv")
        if r["runtime"] in ("onefile", "staged")
    }
    (ROOT / "results.html").write_text(
        PAGE.replace("MEASUREMENTS", json.dumps(stats)), encoding="utf-8"
    )


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenBeat CPU benchmarks</title>
<style>
body{margin:0;color:var(--foreground,inherit);font:14px var(--font-sans,system-ui)}
select{color:inherit;background:var(--card,transparent);border:1px solid var(--border,#888);padding:7px;border-radius:6px;max-width:100%;margin:0 4px 5px 0}
section{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:12px;align-items:center;margin:14px 0;font-variant-numeric:tabular-nums}
section span{margin:0}hr{border:none;border-top:1px solid var(--border,#888);margin:18px 0}
main{display:grid;grid-template-columns:auto minmax(0,1fr) auto auto;gap:16px 12px;margin:16px 0;align-items:center;font-variant-numeric:tabular-nums}
span{display:block;background:var(--secondary,#ddd);margin-right:36px;position:relative;height:12px;border-radius:2px}
i{display:block;position:relative;font-style:normal;background:var(--chart-1,#6289aa);height:100%;border-radius:2px}
i.pulse{background:var(--chart-2,#248372)}i.neural{background:var(--chart-3,#9a68c4)}
b{position:absolute;left:calc(100% + 5px);top:-3px}
p{margin-bottom:0;color:var(--muted-foreground,inherit);line-height:1.5;font-size:13px}
@media(max-width:440px){main{font-size:12px;gap:13px 7px}span{margin-right:30px}}
</style></head><body>
<strong>M3 Pro · 3 min of audio</strong>
<select id="cache" aria-label="Mac cache status"><option value="180-miss">Uncached</option><option value="180-hit">Cached</option></select>
<section aria-live="polite"></section>
<p>Elapsed time for a packaged Pulse command after first launch. Both builds returned identical JSON.</p>
<hr>
<select aria-label="Recording group" id="group"><option value="unseen">24 loops from new creators</option><option value="mixed">12 new mixed loops</option><option value="kit">12 new percussion loops</option><option value="loops">32 earlier percussion loops</option><option value="ishizaka">39 piano excerpts</option></select>
<select aria-label="Timing tolerance" id="tol"><option>±1 frame at 30 fps</option><option>Exact frame at 30 fps</option><option>±20 milliseconds</option><option>±70 milliseconds</option></select>
<main aria-live="polite"></main>
<p>Beat F1 averages the selected clips on a 0–100 scale. Time and peak RAM are medians from three uncached CLI runs on the same three-minute piano recording, using a Linux CPU.</p>
<script>
const data=MEASUREMENTS,g=document.querySelector('#group'),t=document.querySelector('#tol');
function draw(){let s='<strong>Engine</strong><strong>Beat F1</strong><strong>Time</strong><strong>RAM</strong>';
for(let name of ['Classic','Pulse','Neural']){let k=name.toLowerCase(),v=data[g.value][k][t.selectedIndex];
s+='<strong>'+name+'</strong><span><i class="'+k+'" style="width:'+v+'%"><b>'+v.toFixed(1)+'</b></i></span><div>'+data[k][0].toFixed(2)+' s</div><div>'+data[k][1]+' MiB</div>'}
document.querySelector('main').innerHTML=s}
g.onchange=t.onchange=draw;draw();
const cache=document.querySelector('#cache');
function drawMac(){
  let rows='';
  for(let [label,build] of [['Self-extracting','onefile'],['Unpacked','staged']]){
    const seconds=data.mac[build+'-'+cache.value];
    rows+='<strong>'+label+'</strong><span><i class="'+(build=='staged'?'pulse':'')+'" style="width:'+seconds/6*100+'%"></i></span><div>'+seconds.toFixed(2)+' s</div>';
  }
  document.querySelector('section').innerHTML=rows;
}
cache.onchange=drawMac;drawMac()
</script></body></html>
"""

if __name__ == "__main__":
    main()
