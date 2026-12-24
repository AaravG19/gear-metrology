"""Local, standard-library reconstruction. See README.md for the data contract."""
import argparse
import csv
from collections import defaultdict
from html import escape
from math import comb, isfinite
from pathlib import Path
from random import Random
from statistics import mean, median

ERP = "gear_id load_id row column"
MET = "gear_id load_id site stage helix_um"


def write(path, rows):
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def demo(folder, seed=419, effect=1.0):
    rng = Random(seed)
    erp, met = [], []
    for batch in range(12):
        base = rng.gauss(0, 1)
        gradient = rng.gauss(4, 2)
        for slot in range(10):
            row, col = "AB"[slot // 5], slot % 5 + 1
            key = dict(gear_id=f"SYN-{batch*10+slot+1:03}", load_id=f"L{batch+1:02}")
            temp = base + effect * gradient * (col in (1, 5)) + rng.gauss(0, .65)
            erp.append(dict(**key, row=row, column=col, temp_offset_c=round(temp, 3)))
            shift = 2 + .55 * temp + rng.gauss(0, 1.3)
            start = rng.uniform(7, 12)
            for site in range(1, 19):
                initial = start + rng.gauss(0, .7)
                for stage, value in (("pre", initial), ("post", initial + shift + rng.gauss(0, .5))):
                    met.append(dict(**key, site=site, stage=stage, helix_um=round(value, 3)))
    rng.shuffle(met)
    write(folder / "synthetic_erp.csv", erp)
    write(folder / "synthetic_metrology.csv", met)


def read(path, fields):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        if len(set(header)) != len(header) or not set(fields.split()) <= set(header):
            raise ValueError(f"{path}: require unique headers including {fields}")
        for i, record in enumerate(reader, 2):
            if None in record or None in record.values():
                raise ValueError(f"{path}:{i}: malformed row")
            record = {k: v.strip() for k, v in record.items()}
            if any(not record[k] for k in fields.split()):
                raise ValueError(f"{path}:{i}: blank required field")
            yield record


def number(value):
    n = float(value)
    if not isfinite(n):
        raise ValueError("nonfinite measurement")
    return n


def key(r):
    return r["gear_id"], r["load_id"]


def integrate(erp, met):
    registry, occupied, pairs = {}, set(), defaultdict(dict)
    for r in read(erp, ERP):
        k = key(r)
        slot = k[1], r["row"], r["column"]
        if k in registry or slot in occupied:
            raise ValueError(f"duplicate gear/load or occupied slot: {k}")
        if slot[1] not in ("A", "B") or slot[2] not in list("12345"):
            raise ValueError("expected 2 x 5 rack, rows A/B and columns 1-5")
        temp = r.get("temp_offset_c", "")
        registry[k] = dict(gear_id=k[0], load_id=k[1], row=slot[1], column=slot[2],
                           zone="outer" if slot[2] in ("1", "5") else "inner",
                           temp_offset_c=number(temp) if temp else None)
        occupied.add(slot)
    for r in read(met, MET):
        k, stage = key(r), r["stage"].lower()
        if k not in registry:
            raise ValueError(f"unmatched inspection: {k}")
        pair = pairs[k, r["site"]]
        if stage not in ("pre", "post") or stage in pair:
            raise ValueError(f"invalid or repeated stage: {k}, site {r['site']}")
        pair[stage] = number(r["helix_um"])
    deltas = defaultdict(list)
    for (k, site), pair in pairs.items():
        if len(pair) != 2:
            raise ValueError(f"unpaired site: {k}, {site}")
        deltas[k].append(pair["post"] - pair["pre"])
    if not registry or registry.keys() != deltas.keys():
        raise ValueError("empty input or ERP gear without inspections")
    if len({k[0] for k in registry}) != len(registry):
        raise ValueError("repeated gears across loads require a repeated-treatment model")
    return [dict(registry[k], sites=len(d), change_um=round(mean(d), 8))
            for k, d in sorted(deltas.items())]


def contrast(gears):
    groups = defaultdict(lambda: defaultdict(list))
    for g in gears:
        groups[g["load_id"]][g["zone"]].append(g)
    loads = []
    for load, zones in sorted(groups.items()):
        outer, inner = zones["outer"], zones["inner"]
        if not outer or not inner:
            raise ValueError(f"{load} lacks a comparison zone")
        def gap(field):
            return round(mean(g[field] for g in outer) - mean(g[field] for g in inner), 8)
        complete = all(g["temp_offset_c"] is not None for g in outer + inner)
        loads.append(dict(load_id=load, outer_n=len(outer), inner_n=len(inner),
                          gap_um=gap("change_um"), gap_c=gap("temp_offset_c") if complete else None))
    return loads


def sign_test(values):
    pos, neg = sum(x > 0 for x in values), sum(x < 0 for x in values)
    n = pos + neg
    return min(1, 2 * sum(comb(n, i) for i in range(min(pos, neg)+1)) / 2**n)


def thermal(loads):
    good = [r for r in loads if r["gap_c"] is not None]
    n = len(good)
    msg = f"{n} of {len(loads)} loads have complete temperature offsets. "
    if n < 3:
        return msg + "Too few complete loads to assess the thermal hypothesis."
    x, y = ([r[k] for r in good] for k in ("gap_c", "gap_um"))
    if len(set(x)) == 1 or len(set(y)) == 1:
        return msg + "A constant contrast prevents correlation analysis."
    from statistics import correlation
    return msg + f"Across loads, Pearson r = {correlation(x,y):+.2f} between the temperature and helix gaps. This cannot establish causation."


def report(gears, loads, synthetic):
    gaps = [r["gap_um"] for r in loads]
    title = "SYNTHETIC DEMO | Pattern deliberately simulated" if synthetic else "LOCAL INPUT | Provenance unverified"
    limit = max(map(abs, gaps)) or 1
    bars = ""
    for r in loads:
        v = r["gap_um"]
        width = abs(v) / limit * 49
        left = 50 - width if v < 0 else 50
        bars += f'<div class="bar"><span>{escape(r["load_id"])}</span><div class="axis"><i style="left:{left}%;width:{width}%"></i></div><b>{v:+.2f}</b></div>'
    cells = defaultdict(list)
    for g in gears:
        cells[g["row"]+g["column"]].append(g["change_um"])
    scale = max(abs(mean(v)) for v in cells.values()) or 1
    grid = ""
    for row in "AB":
        for col in "12345":
            slot = row + col
            vals = cells[slot]
            val = mean(vals) if vals else 0
            color = "19,155,142" if val >= 0 else "220,125,56"
            label = f"{val:+.2f}" if vals else "N/A"
            grid += f'<div style="background:rgba({color},{.04+.34*abs(val)/scale})">{slot}<br><b>{label}</b><br>n={len(vals)}</div>'
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | Rack position and helix change</title>
<style>
body{{font:15px/1.45 var(--font-sans,system-ui);color:var(--foreground,inherit);max-width:820px;margin:auto;font-variant-numeric:tabular-nums}}
h2{{font-size:19px;margin:18px 0 5px}}p{{margin:6px 0 12px}}strong{{font-size:13px;letter-spacing:.04em}}
.grid{{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;text-align:center;font-size:13px}}.grid div{{padding:6px 0;border-radius:5px}}
.bar{{display:grid;grid-template-columns:16% 1fr 54px;align-items:center;font-size:13px;text-align:right;gap:8px}}
span{{overflow-wrap:anywhere;text-align:left}}.axis{{position:relative;height:18px;background:linear-gradient(90deg,transparent 49.8%,currentColor 50%,transparent 50.2%)}}
i{{position:absolute;top:3px;height:12px;background:var(--chart-2,#118a80);border-radius:2px}}
</style><body><strong>{title}</strong>
<p>{2*sum(g['sites'] for g in gears):,} readings | {len(gears)} gears | {len(loads)} loads</p>
<h2>Mean helix change by rack slot (µm)</h2>
<p>Each gear counts once. Subtract the reading before treatment from the reading after treatment. Darker shades show larger changes. Teal means an increase and orange means a decrease.</p>
<div class="grid">{grid}</div>
<h2>Outer minus inner change by load (µm)</h2>
<p>Compare columns 1 and 5 with columns 2 through 4. A bar to the right of zero means the outer gears had a more positive average change.</p>{bars}
<p>Mean <b>{mean(gaps):+.2f} µm</b> | Median {median(gaps):+.2f} µm | {sum(v>0 for v in gaps)} positive, {sum(v<0 for v in gaps)} negative, {gaps.count(0)} tied. Two-sided sign test p = {sign_test(gaps):.4g} (ties excluded).</p>
<h2>Does the temperature gap track the helix gap?</h2><p>{thermal(loads)}</p>
<p>{"The simulation links temperature to helix change by design. These results describe the demo only." if synthetic else "Verify sensor provenance, load independence and comparable gear mix before interpretation."}</p></body></html>"""


def run(folder, inputs=None):
    folder.mkdir(parents=True, exist_ok=False)
    if not inputs:
        demo(folder)
        inputs = folder / "synthetic_erp.csv", folder / "synthetic_metrology.csv"
    gears = integrate(*inputs)
    loads = contrast(gears)
    synthetic = any(g["gear_id"].startswith("SYN-") for g in gears)
    for rows, name in [(gears, "gears"), (loads, "loads")]:
        write(folder / (name + ".csv"), [dict(source="synthetic" if synthetic else "local_unverified", **r) for r in rows])
    (folder / "report.html").write_text(report(gears, loads, synthetic), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--inputs", nargs=2, metavar=("ERP", "METROLOGY"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args.out, args.inputs)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
