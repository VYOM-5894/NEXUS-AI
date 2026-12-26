import cv2, numpy as np
from functools import lru_cache
import onnxruntime as ort


@lru_cache
def model():
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 3
    return ort.InferenceSession(
        "yolox_nano.onnx", opt, providers=["CPUExecutionProvider"]
    )


def body_detect(frame):
    net = model()
    inp = net.get_inputs()[0]
    side = inp.shape[-1]
    h, w = frame.shape[:2]
    scale = side / max(h, w)
    img = np.full((side, side, 3), 114, np.uint8)
    resized = cv2.resize(frame, (max(1, int(w * scale)), max(1, int(h * scale))))
    img[: resized.shape[0], : resized.shape[1]] = resized
    p = net.run(None, {inp.name: img.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
    offset = 0
    for stride in (8, 16, 32):
        n = side // stride
        row = p[offset : offset + n * n]
        row[:, :2] = (row[:, :2] + np.indices((n, n))[::-1].reshape(2, -1).T) * stride
        row[:, 2:4] = np.exp(row[:, 2:4]) * stride
        offset += n * n
    p[:, :2] -= p[:, 2:4] / 2
    p[:, :4] /= np.array([w, h, w, h]) * scale
    out = []
    for cls, name in [
        (0, "person"),
        (1, "bike"),
        (2, "car"),
        (3, "motorbike"),
        (5, "bus"),
        (7, "truck"),
        (67, "phone"),
    ]:
        score = p[:, 4] * p[:, 5 + cls]
        for i in np.asarray(
            cv2.dnn.NMSBoxes(
                p[:, :4].tolist(), score.tolist(), 0.20 if cls == 67 else 0.32, 0.45
            )
        ).flatten():
            x, y, a, b = map(float, p[i, :4])
            if x >= 1 or y >= 1:
                continue
            out.append(
                dict(
                    kind=name,
                    box=[max(x, 0), max(y, 0), min(x + a, 1), min(y + b, 1)],
                    confidence=round(float(score[i]), 2),
                )
            )
    return out


class Tracker:
    def __init__(self):
        self.active = {}
        self.serial = self.entries = self.exits = 0

        self.crowd = CrowdFilter()

    def update(self, items, frame=None):
        if frame is not None:
            items = self.crowd.update(items, frame)

        remaining = set(self.active)
        for item in sorted(items, key=lambda d: -d["confidence"]):
            x, y, r, b = item["box"]
            pos = complex((x + r) / 2, (y + b) / 2)
            dist, key = min(
                (
                    (abs(pos - self.active[k][1]), k)
                    for k in remaining
                    if self.active[k][0] == item["kind"]
                ),
                default=(2, 0),
            )
            if dist < max(0.08, (b - y) * 0.55):
                remaining.remove(key)
                old = self.active[key][1]
                item["motion"] = round(float(dist) / (1 + self.active[key][2]), 4)
                if item["kind"] == "person":
                    self.entries += int(old.imag < 0.5 <= pos.imag)
                    self.exits += int(pos.imag < 0.5 <= old.imag)
            else:
                self.serial += 1
                key = self.serial
            self.active[key] = (item["kind"], pos, 0)
            item["id"] = key
        for k in remaining:
            kind, pos, age = self.active[k]
            if age >= 4:
                del self.active[k]
            else:
                self.active[k] = (kind, pos, age + 1)
        return items


@lru_cache
def head_model():
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 3
    return ort.InferenceSession("head5.onnx", opt, providers=["CPUExecutionProvider"])


@lru_cache
def shadow_curve():
    return np.uint8(255 * (np.arange(256) / 255) ** 0.64)


def crowd_heads(frame):
    net = head_model()
    h, w = frame.shape[:2]
    edge = int(max(h, w) * 0.46)
    windows = [(0, 0, w, h)]
    for y in np.linspace(
        0, max(0, h - edge), max(1, int(np.ceil(h / edge))), dtype=int
    ):
        for x in np.linspace(
            0, max(0, w - edge), max(1, int(np.ceil(w / edge))), dtype=int
        ):
            windows.append((x, y, min(edge, w), min(edge, h)))
    boxes = []
    coarse = len(windows)
    for index, (x, y, a, b) in enumerate(windows):
        if index >= coarse:
            patch = frame[y : y + b, x : x + a]
            # Lift shadows while retaining saturated stage lighting.
            crop = cv2.resize(cv2.LUT(patch, shadow_curve()), (640, 640))
        else:
            crop = cv2.resize(frame[y : y + b, x : x + a], (640, 640))
        tensor = crop[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        p = net.run(None, {net.get_inputs()[0].name: tensor})[0][0]
        p = p[p[:, 4] * p[:, 5] > 0.24].copy()
        p[:, :2] -= p[:, 2:4] / 2
        p[:, :4] *= np.array([a, b, a, b]) / 640
        p[:, :2] += [x, y]
        boxes.extend(p)
        if index == coarse - 1 and len(boxes) >= 6:
            # Spend the extra passes on the bands with the most head candidates.
            candidates = np.array(boxes)
            cy = candidates[:, 1] + candidates[:, 3] / 2
            size = min(h, w, max(192, int(max(h, w) * 0.29)))
            for left in np.linspace(0, w - size, int(np.ceil(w / size)), dtype=int):
                inside = candidates[:, 0] + candidates[:, 2] / 2 - left
                points = cy[(inside >= 0) & (inside < size)]
                if len(points) >= 3:
                    top = int(np.clip(np.median(points) - size * 0.47, 0, h - size))
                    windows.append((left, top, size, size))
    if not boxes:
        return []
    p = np.array(boxes)
    scores = p[:, 4] * p[:, 5]
    result = []
    for i in cv2.dnn.NMSBoxes(p[:, :4].tolist(), scores.tolist(), 0.24, 0.4):
        x, y, a, b = map(float, p[i, :4])
        result.append(
            dict(
                kind="person",
                head=True,
                box=[
                    max(0, x / w),
                    max(0, y / h),
                    min(1, (x + a) / w),
                    min(1, (y + b) / h),
                ],
                confidence=round(float(scores[i]), 2),
            )
        )
    return result


def same_head(first, second):
    x, y, r, b = first
    a, d, c, e = second
    overlap = (min(r, c) - max(x, a)) * (min(b, e) - max(y, d))
    if min(r, c) <= max(x, a) or min(b, e) <= max(y, d):
        return False
    area = (r - x) * (b - y)
    other = (c - a) * (e - d)
    return (
        overlap > 0.73 * min(area, other)
        or overlap > 0.40 * (area + other - overlap)
        or (
            abs(x + r - a - c) < 0.72 * max(r - x, c - a)
            and abs(y + b - d - e) < 0.72 * max(b - y, e - d)
        )
    )


def detect(frame):
    bodies = body_detect(frame)
    phones = [d["box"] for d in bodies if d["kind"] == "phone"]
    bodies = [d for d in bodies if d["kind"] != "phone"]
    if max(frame.shape[:2]) < 1000:
        return bodies
    heads = []
    for head in crowd_heads(frame):
        x, y, r, b = head["box"]
        if any(same_head(head["box"], item["box"]) for item in heads):
            continue
        heads.append(head)
    # Avoid mixing head and body tracks for the same audience.
    if len(heads) < max(6, sum(d["kind"] == "person" for d in bodies)):
        return bodies
    masks = phones + palm_boxes(frame)
    for head in heads:
        head["reject"] = reject_reason(head, frame, masks)
    return heads + [d for d in bodies if d["kind"] != "person"]


@lru_cache
def palm_model():
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    return ort.InferenceSession("palm.onnx", opt, providers=["CPUExecutionProvider"])


def palm_boxes(frame):
    h, w = frame.shape[:2]
    size = min(h, w)
    net = palm_model()
    boxes = []
    for x, y in [
        (int(u), int(v))
        for u in np.linspace(0, w - size, 3 if w > h else 1)
        for v in np.linspace(0, h - size, 3 if h > w else 1)
    ]:
        img = cv2.resize(frame[y : y + size, x : x + size], (192, 192))
        reg, logits = net.run(
            None,
            {net.get_inputs()[0].name: img[None, :, :, ::-1].astype(np.float32) / 255},
        )
        for i in np.flatnonzero(logits[0, :, 0] > 0.40):
            cell, stride = (i // 2, 8) if i < 1152 else ((i - 1152) // 6, 16)
            dx, dy, a, b = reg[0, i, :4]
            cx = x + ((cell % (192 // stride) + 0.5) * stride + dx) * size / 192
            cy = y + ((cell // (192 // stride) + 0.5) * stride + dy) * size / 192
            r = a * size / 384
            t = b * size / 384
            boxes.append([(cx - r) / w, (cy - t) / h, (cx + r) / w, (cy + t) / h])
    return boxes


def reject_reason(head, frame, masks):
    h, w = frame.shape[:2]
    x, y, r, b = head["box"]
    a = (r - x) * w
    t = (b - y) * h
    if min(a, t) < 7 or not 0.50 < a / t < 1.48:
        return "shape"
    for l, u, v, d in masks:
        if (
            l < (x + r) / 2 < v
            and u < (y + b) / 2 < d
            and (v - l) * (d - u) < 5 * (r - x) * (b - y)
        ):
            return "object"
    # Reject high-contrast rectangular screens inside a proposed head.
    if min(a, t) > 16:
        roi = frame[int(y * h) : int(b * h), int(x * w) : int(r * w)]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        contours, _ = cv2.findContours(
            cv2.threshold(gray, 160, 255, cv2.THRESH_BINARY)[1],
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE,
        )
        for c in contours:
            area = cv2.contourArea(c)
            if area < 0.20 * a * t:
                continue
            m, n = cv2.minAreaRect(c)[1]
            if m * n and area / (m * n) > 0.84 and min(m, n) < 0.76 * max(m, n):
                return "screen"
    return ""


class CrowdFilter:
    """Spatial confirmation with a short, bounded occlusion hold."""

    def __init__(self):
        self.tracks = []
        self.last = None
        self.gray = None
        self.support = []

    def update(self, items, frame, now=None):
        import time

        if now is None:
            now = time.monotonic()
        gray = cv2.cvtColor(cv2.resize(frame, (320, 180)), cv2.COLOR_BGR2GRAY)
        if self.last is None or now - self.last > 2.5 or gray.std() < 3:
            self.tracks = []
            self.support.clear()
        self.last = now
        heads = [d for d in items if d.get("head")]
        if not heads and not self.tracks:
            return items
        # Estimate common camera motion, ignoring isolated moving hands.
        if self.gray is not None and self.tracks:
            pts = cv2.goodFeaturesToTrack(self.gray, 100, 0.015, 6)
            if pts is not None:
                new, ok, err = cv2.calcOpticalFlowPyrLK(self.gray, gray, pts, None)
                motion = (new - pts)[ok.ravel() == 1].reshape(-1, 2)
                if len(motion) >= 10:
                    dx, dy = np.median(motion, axis=0) / [320, 180]
                    if abs(dx) + abs(dy) > 0.20:
                        self.tracks = []
                        self.support.clear()
                    for tr in self.tracks:
                        x, y, r, b = tr[0]["box"]
                        tr[0]["box"] = [x + dx, y + dy, r + dx, b + dy]
        self.gray = gray
        rejected = [d["box"] for d in heads if d.get("reject")]
        candidates = [d for d in heads if not d.get("reject")]
        # Limit occlusion estimates to counts supported by recent observations.
        # Use half-second bins so rapid flashes don't dominate the history.
        self.support = [p for p in self.support if now - p[0] <= 2.5]
        if self.support and now - self.support[-1][0] < 0.45:
            self.support[-1] = (
                self.support[-1][0],
                max(len(candidates), self.support[-1][1]),
            )
        else:
            self.support.append((now, len(candidates)))
        ceiling = round(float(np.percentile([p[1] for p in self.support], 70)))
        matches = []
        for i, d in enumerate(candidates):
            x, y, r, b = d["box"]
            for j, (old, _, _) in enumerate(self.tracks):
                l, u, v, t = old["box"]
                if min(b - y, t - u) < 0.44 * max(b - y, t - u):
                    continue
                dist = ((x + r - l - v) / (r - x + v - l)) ** 2 + (
                    (y + b - u - t) / (b - y + t - u)
                ) ** 2
                if dist < 0.65:
                    matches.append((dist, i, j))
        linked = {}
        used = set()
        for _, i, j in sorted(matches):
            if i not in linked and j not in used:
                linked[i] = j
                used.add(j)
        tracks = []
        for i, d in enumerate(candidates):
            hits = self.tracks[linked[i]][1] + 1 if i in linked else 1
            tracks.append([d.copy(), hits, now])
        visible = [tr[0] for tr in tracks if tr[1] >= 2 or tr[0]["confidence"] >= 0.52]
        # Prefer recently matched tracks with stronger repeated evidence.
        priority = sorted(
            enumerate(self.tracks),
            key=lambda it: (it[1][2], it[1][1], it[1][0]["confidence"]),
            reverse=True,
        )
        for j, tr in priority:
            if len(visible) >= ceiling:
                break
            old, hits, seen = tr
            x, y, r, b = old["box"]
            if (
                j in used
                or hits < 2
                or now - seen > 1.55
                or min(x, y) < 0
                or max(r, b) > 1
            ):
                continue
            if any(same_head(old["box"], box) for box in rejected):
                continue
            if any(same_head(old["box"], d["box"]) for d in candidates):
                continue
            if any(same_head(old["box"], d["box"]) for d in visible):
                continue
            tracks.append(tr)
            visible.append(dict(old, held=True))
        self.tracks = tracks
        if not heads and not visible:
            return items
        return visible + [d for d in items if d["kind"] != "person"]
