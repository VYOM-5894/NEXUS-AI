import csv, sys, numpy as np


def read(name):
    with open(name) as f:
        return list(csv.DictReader(f))


new = read(sys.argv[2])
old = read(sys.argv[1])[: len(new)]
assert all(
    (a["frame"], a["method"]) == (b["frame"], b["method"]) for a, b in zip(old, new)
)
print("frames", len(new))
for data in [old, new]:
    d = [r for r in data if r["method"] == "detect"]
    counts = np.array([int(r["people"]) for r in d])
    changes = np.abs(np.diff(counts))
    print(
        len(d),
        "median",
        np.median(counts),
        "peak",
        max(counts),
        "mean change",
        round(changes.mean(), 2),
        "p95",
        np.percentile(changes, 95),
        "jumps>=20",
        sum(changes >= 20),
        "overlaps",
        sum(int(r["overlap_flags"]) for r in d),
    )
print({k: sum(int(r[k]) for r in d) for k in ["object", "shape", "screen", "held"]})
