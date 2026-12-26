"""Warm inference throughput on identical local inputs; no network access."""

import os, sys, time, statistics
from vision import (
    cv2,
    model,
    head_model,
    palm_model,
    detect,
    estimate_density,
    density_model,
)

cv2.setNumThreads(2)
frame = cv2.imread(sys.argv[1])
assert frame is not None
for provider in sys.argv[2:]:
    os.environ["NEXUS_PROVIDER"] = provider
    for session in [model, head_model, palm_model, density_model]:
        session.cache_clear()
    for label, fn, net in [
        ("pipeline", detect, head_model),
        ("density", estimate_density, density_model),
    ]:
        try:
            fn(frame)
            samples = []
            for _ in range(5):
                start = time.perf_counter()
                result = fn(frame)
                samples.append(time.perf_counter() - start)
            print(
                net().get_providers()[0],
                label,
                "median FPS",
                round(1 / statistics.median(samples), 2),
                "count",
                (
                    result["estimate"]
                    if label == "density"
                    else sum(
                        d["kind"] == "person" and not d.get("reject") for d in result
                    )
                ),
                flush=True,
            )
        except Exception as e:
            print(str(e)[:260])
