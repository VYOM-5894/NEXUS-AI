import csv
from pathlib import Path
import numpy as np


def read(p):
    with open(p) as f:
        return list(csv.DictReader(f))


ref = read("manual_counts.csv")
base = read("concert-stable.csv")
new = read("calibrated.csv")
assert len(new) == len(base) == 17782
assert all(
    (a["frame"], a["method"], a["raw"]) == (b["frame"], b["method"], b["raw"])
    for a, b in zip(base, new)
)
out = []
for row in ref:
    i = int(row["frame"])
    manual = sum(int(row["strip" + str(j)]) for j in range(1, 9))
    before = int(base[i]["people"])
    after = int(new[i]["people"])
    out.append(
        dict(
            frame=i,
            seconds=new[i]["seconds"],
            split=row["split"],
            visual_estimate=manual,
            previous=before,
            updated=after,
            previous_error=abs(before - manual),
            updated_error=abs(after - manual),
        )
    )
    print(i, manual, before, after)
for subset in ["tune", "check", "all"]:
    print(
        subset,
        [
            np.mean(
                [r[k] for r in out if subset == "all" or r["split"] == subset]
            ).item()
            for k in ("previous_error", "updated_error")
        ],
    )
with open("manual-comparison.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=out[0])
    w.writeheader()
    w.writerows(out)
