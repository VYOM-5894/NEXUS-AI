"""Short-lived, bounded video uploads for browser-independent playback."""

import asyncio
import os, tempfile
from pathlib import Path
from fastapi import Request, Depends, HTTPException
from vision import cv2, detect, Tracker

jobs = {}
limit = int(os.getenv("NEXUS_UPLOAD_MB", "100")) * 1024 * 1024


def install(app, user, zones, writers, read_frame, record, event, live):
    async def play(z, cap, temp):
        key = z["id"]
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            if not 1 <= fps <= 120:
                fps = 25
            tracker = Tracker()
            start = asyncio.get_running_loop().time()
            index = 0
            while True:
                ok, img = await read_frame(cap)
                if not ok:
                    break
                index += 1
                if (index - 1) % max(
                    1, round(fps / (2 if max(img.shape) > 1000 else 5))
                ):
                    continue
                if max(img.shape) > 1600:
                    img = cv2.resize(
                        img, None, fx=1600 / max(img.shape), fy=1600 / max(img.shape)
                    )
                detections = await asyncio.to_thread(
                    tracker.process, img, (index - 1) / fps
                )
                if z not in zones():
                    return
                record(z, img, detections, tracker)
                await asyncio.sleep(
                    max(0, start + index / fps - asyncio.get_running_loop().time())
                )
            if not index:
                event(z, "Unreadable recording")
        except Exception:
            event(z, "Recording interrupted")
        finally:
            cap.release()
            temp.cleanup()
            live.pop(key, None)
            writers.discard(key)
            jobs.pop(key, None)

    @app.post("/api/recording/{key}")
    async def upload(key: str, request: Request, u=Depends(user)):
        z = next(
            (x for x in zones() if x["id"] == key and x["source"] == "Browser"), None
        )
        if not z:
            raise HTTPException(404, "Browser camera required")
        if key in writers:
            raise HTTPException(409, "Camera already in use")
        if len(jobs) >= 4:
            raise HTTPException(429, "All recording slots busy")
        temp = tempfile.TemporaryDirectory()
        writers.add(key)
        cap = None
        try:
            video = Path(temp.name) / "input.video"
            size = 0
            with video.open("wb") as f:
                async for part in request.stream():
                    size += len(part)
                    if size > limit:
                        raise HTTPException(
                            413, f"Maximum upload is {limit//1048576} MiB"
                        )
                    f.write(part)
            with video.open("rb") as f:
                head = f.read(12)
            if not (
                head.startswith(bytes.fromhex("1a45dfa3"))
                or head[4:8] == b"ftyp"
                or (head[:4] == b"RIFF" and head[8:12] == b"AVI ")
            ):
                raise HTTPException(415, "Choose MP4, MOV, WebM, MKV or AVI")
            cap = await asyncio.to_thread(cv2.VideoCapture, str(video), cv2.CAP_FFMPEG)
            if not cap.isOpened() or max(cap.get(3), cap.get(4)) > 4096:
                raise HTTPException(422, "Unsupported video")
            jobs[key] = asyncio.create_task(play(z, cap, temp))
            return {"started": True}
        finally:
            if key not in jobs:
                if cap is not None:
                    cap.release()
                temp.cleanup()
                writers.discard(key)

    @app.delete("/api/recording/{key}")
    async def stop(key: str, u=Depends(user)):
        if key in jobs:
            jobs[key].cancel()
        return {"stopping": True}
