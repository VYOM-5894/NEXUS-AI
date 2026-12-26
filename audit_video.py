"""Sequential audit: detect twice per second and track every intervening frame."""

import csv, sys, cv2, numpy as np
from vision import detect, same_head, CrowdFilter
from itertools import combinations


def audit(path, output):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    expected = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    assert fps > 0 and expected
    cv2.setNumThreads(2)
    stable = CrowdFilter()
    prev = None
    boxes = []
    interval = round(fps / 2)
    with open(output, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "frame",
                "seconds",
                "method",
                "people",
                "overlap_flags",
                "raw",
                "object",
                "shape",
                "screen",
                "held",
            ]
        )
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            gray = cv2.cvtColor(cv2.resize(frame, (640, 360)), cv2.COLOR_BGR2GRAY)
            refresh = i % interval == 0 or cv2.mean(cv2.absdiff(gray, prev))[0] > 42
            if refresh:
                img = cv2.resize(frame, (1600, 900))
                items = detect(img)
                filtered = stable.update(items, img, i / fps)
                boxes = [d["box"] for d in filtered if d["kind"] == "person"]
                stats = [
                    sum(d["kind"] == "person" for d in items),
                    *[
                        sum(d.get("reject") == reason for d in items)
                        for reason in ("object", "shape", "screen")
                    ],
                    sum(bool(d.get("held")) for d in filtered),
                ]
                flags = sum(same_head(a, b) for a, b in combinations(boxes, 2))
            elif boxes:
                pts = np.float32(
                    [[(x + r) * 320, (y + b) * 180] for x, y, r, b in boxes]
                )
                dest, status, err = cv2.calcOpticalFlowPyrLK(
                    prev, gray, pts, None, winSize=(17, 17), maxLevel=2
                )
                kept = []
                for box, shift, good in zip(
                    boxes, (dest - pts) / [640, 360], status.ravel()
                ):
                    if not good:
                        continue
                    x, y, r, b = box
                    dx, dy = map(float, shift)
                    candidate = [x + dx, y + dy, r + dx, b + dy]
                    if not (0 < (x + r) / 2 + dx < 1 and 0 < (y + b) / 2 + dy < 1):
                        continue
                    if not any(same_head(candidate, prior) for prior in kept):
                        kept.append(candidate)
                boxes = kept
                flags = 0
            writer.writerow(
                [
                    i,
                    round(i / fps, 4),
                    "detect" if refresh else "flow",
                    len(boxes),
                    flags,
                    *(stats if refresh else [""] * 5),
                ]
            )
            prev = gray
            i += 1
            if i % 300 == 0:
                file.flush()
                print(i, expected, flush=True)
        print("decoded", i, expected, flush=True)
        assert i == expected


if __name__ == "__main__":
    audit(*sys.argv[1:])
