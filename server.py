import recordings, reports
import logging, csv, io, datetime
from collections import deque
from sqlalchemy import inspect
from starlette.middleware.trustedhost import TrustedHostMiddleware
import os, asyncio, secrets, hashlib, time, json
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, WebSocket, HTTPException, Depends
from fastapi import WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from vision import Tracker, detect, cv2, np

url = os.getenv("DATABASE_URL", "sqlite:///nexus.db")
if url.startswith(("postgres://", "postgresql://")):
    url = "postgresql+psycopg://" + url.split("://", 1)[1]
db = create_engine(url, pool_pre_ping=True)


def sql(query, **args):
    with db.begin() as conn:
        result = conn.execute(text(query), args)
        return [dict(r) for r in result.mappings()] if result.returns_rows else []


for schema in [
    "accounts (name text primary key, digest text, role text)",
    "zones (id text primary key, name text, warn integer, danger integer, source text)",
    "samples (zone text, stamp bigint, people integer, vehicles integer, points text)",
    "events (id text primary key, zone text, name text, stamp bigint, reason text, acknowledged integer)",
]:
    sql("create table if not exists " + schema)
sql("create index if not exists history on samples(zone,stamp)")
# Add columns to existing installations without dropping data.
for table, columns in {
    "zones": {
        "building": "text default 'Main'",
        "floor": "integer default 0",
        "area": "real default 100",
    },
    "samples": {"entries": "integer default 0", "exits": "integer default 0"},
}.items():
    present = {c["name"] for c in inspect(db).get_columns(table)}
    for col, typ in columns.items():
        if col not in present:
            sql(f"alter table {table} add column {col} {typ}")
sql("create index if not exists incidents on events(acknowledged,stamp)")
retention = int(os.getenv("NEXUS_RETENTION_DAYS", "0"))


def purge():
    if retention > 0:
        for table in ("events", "samples", "summaries"):
            sql(
                f"delete from {table} where stamp<:t",
                t=int(time.time()) - retention * 86400,
            )


sessions = {}
attempts = {}

live = {}
streams = json.loads(os.getenv("NEXUS_STREAMS") or "{}")


def zones():
    return sql("select * from zones order by name")


def level(z, n):
    return "Critical" if n > z["danger"] else "High" if n > z["warn"] else "Normal"


def event(z, reason):
    sql(
        "insert into events values (:key,:id,:name,:stamp,:reason,0)",
        key=secrets.token_hex(6),
        stamp=int(time.time()),
        reason=reason,
        **z,
    )


def record(z, frame, items, tracker):
    k = z["id"]
    old = live.get(k, {})
    now = int(time.time())
    people = [d for d in items if d["kind"] == "person"]
    n = tracker.count if tracker.count is not None else len(people)
    session = tracker.observe(n, z["warn"])
    sql(
        "insert into summaries(zone,stamp,payload) values(:k,:t,:p) on conflict(zone) do update set stamp=excluded.stamp,payload=excluded.payload",
        k=k,
        t=now,
        p=json.dumps(session),
    )
    state = level(z, n)
    if state != "Normal" and state != old.get("state"):
        event(z, state + " density")
    if abs(len(people) - old.get("observed", len(people))) >= max(5, z["warn"] * 0.3):
        event(z, "Occupancy jump")
    last_motion = old.get("last_motion", 0)
    if sum(p.get("motion", 0) > 0.09 for p in people) >= 3 and now - last_motion > 30:
        event(z, "Rapid group movement")
        last_motion = now
    saved = old.get("saved", 0)
    if now - saved >= 5:
        points = [[(a + c) / 2, d] for a, b, c, d in (p["box"] for p in people)]
        sql(
            "insert into samples(zone,stamp,people,vehicles,points,entries,exits) values (:k,:t,:n,:v,:p,:en,:ex)",
            k=k,
            t=now,
            n=n,
            v=len(items) - n,
            p=json.dumps(points),
            en=tracker.entries,
            ex=tracker.exits,
        )
        saved = now
    live[k] = dict(
        stamp=now,
        state=state,
        people=n,
        observed=len(people),
        confidence=tracker.confidence,
        densityModel=tracker.estimate,
        session=session,
        vehicles=len(items) - n,
        items=items,
        entries=tracker.entries,
        exits=tracker.exits,
        saved=saved,
        last_motion=last_motion,
        frame=cv2.imencode(".jpg", frame, [1, 72])[1].tobytes(),
    )


def snapshot():
    now = int(time.time())
    data = []
    spatial = {
        r["zone"]: json.loads(r["corners"]) for r in sql("select * from spatial")
    }
    summaries = {
        r["zone"]: json.loads(r["payload"]) for r in sql("select * from summaries")
    }
    for z in zones():
        k = z["id"]
        row = live.get(k)
        if row and now - row["stamp"] > 10:
            live.pop(k)
            event(z, "Signal lost")
            row = None
        hist = sql(
            "select stamp,people,vehicles,points from samples where zone=:k order by stamp desc limit 180",
            k=k,
        )[::-1]
        heat = [0] * 96
        for h in hist:
            for x, y in json.loads(h.pop("points")):
                heat[min(7, int(y * 8)) * 12 + min(11, int(x * 12))] += 1
        metrics = (
            {a: b for a, b in row.items() if a != "frame"}
            if row
            else dict(
                people=0, vehicles=0, state="Offline", items=[], entries=0, exits=0
            )
        )
        metrics["corners"] = spatial.get(k, [])
        metrics["session"] = summaries.get(k)
        metrics["items"] = reports.project(metrics["items"], metrics["corners"])
        forecast = None
        recent = [h for h in hist if now - h["stamp"] <= 120]
        if row and len(recent) >= 6:
            x = [h["stamp"] - now for h in recent]
            forecast = max(
                0,
                round(
                    float(
                        np.polyval(np.polyfit(x, [h["people"] for h in recent], 1), 60)
                    )
                ),
            )
        data.append(
            dict(
                **z,
                **metrics,
                hist=hist,
                recording=k in recordings.jobs,
                heat=heat,
                forecast=forecast,
                projected=level(z, forecast) if forecast is not None else None,
                density=round(metrics["people"] / z["area"], 3) if row else None,
            )
        )
    return dict(
        zones=data,
        events=[
            dict(
                e,
                severity=(
                    "Critical"
                    if e["reason"] in ("Critical density", "Signal lost")
                    else "Warning"
                ),
            )
            for e in sql(
                "select * from events order by acknowledged,stamp desc limit 200"
            )
        ],
        sources=["Browser", *streams],
    )


async def read_frame(cap):
    # Let OpenCV complete the pending read before releasing its capture handle.
    pending = asyncio.create_task(asyncio.to_thread(cap.read))
    try:
        return await asyncio.shield(pending)
    except asyncio.CancelledError:
        await pending
        raise


async def camera(z):
    down = False
    while True:
        cap = None
        try:
            cap = await asyncio.to_thread(
                cv2.VideoCapture,
                streams[z["source"]],
                cv2.CAP_FFMPEG,
                [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    15000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    5000,
                ],
            )
            tracker = Tracker()
            while cap.isOpened():
                ok, img = await read_frame(cap)
                if not ok:
                    break
                if max(img.shape) > 1600:
                    img = cv2.resize(
                        img, None, fx=1600 / max(img.shape), fy=1600 / max(img.shape)
                    )
                items = await asyncio.to_thread(tracker.process, img)
                if z not in zones():
                    return
                record(z, img, items, tracker)
                down = False
                await asyncio.sleep(0.05)
        except Exception as exc:
            logging.warning("Stream %s failed (%s)", z["id"], type(exc).__name__)
        finally:
            if cap is not None:
                cap.release()
        if not down and z["id"] not in live:
            event(z, "Stream unavailable")
        down = True
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    jobs = {}

    async def watch():
        next_purge = 0
        while True:
            if time.time() > next_purge:
                await asyncio.to_thread(purge)
                next_purge = time.time() + 3600
            for sid, (_, expiry) in list(sessions.items()):
                if expiry < time.time():
                    sessions.pop(sid, None)
            wanted = {z["id"]: z for z in zones() if z["source"] in streams}
            for k, (z, task) in list(jobs.items()):
                if z != wanted.get(k):
                    task.cancel()
                    del jobs[k]
            for k, z in wanted.items():
                if k not in jobs:
                    jobs[k] = (z, asyncio.create_task(camera(z)))
            for k, row in list(live.items()):
                if time.time() - row["stamp"] > 10:
                    live.pop(k)
                    for z in zones():
                        if z["id"] == k:
                            event(z, "Signal lost")
            await asyncio.sleep(2)

    task = asyncio.create_task(watch())
    yield
    task.cancel()
    for upload in list(recordings.jobs.values()):
        upload.cancel()
    for _, job in jobs.values():
        job.cancel()


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=os.getenv("NEXUS_HOSTS", "localhost,127.0.0.1,testserver").split(","),
)


def origin(req):
    return req.headers.get("origin") in [
        s + "://" + req.headers["host"] for s in ("http", "https")
    ]


@app.middleware("http")
async def guard(req: Request, call_next):
    if req.method != "GET" and not origin(req):
        return Response(status_code=403)
    res = await call_next(req)
    if req.url.path.startswith("/api"):
        res.headers["Cache-Control"] = "no-store"
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["X-Frame-Options"] = "DENY"
    res.headers["Referrer-Policy"] = "no-referrer"
    return res


def identity(req):
    name, expiry = sessions.get(req.cookies.get("sid"), ("", 0))
    if expiry > time.time():
        rows = sql("select name,role from accounts where name=:n", n=name)
        if rows and rows[0]["role"] != "pending":
            return rows[0]


def user(req: Request):
    u = identity(req)
    if not u:
        raise HTTPException(401, "Sign in required")
    return u


def admin(u=Depends(user)):
    if u["role"] != "admin":
        raise HTTPException(403, "Admin required")
    return u


class Credentials(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,40}$")
    password: str = Field(min_length=10, max_length=128)


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


@app.post("/api/auth")
async def auth(c: Credentials, res: Response, req: Request, register: bool = False):
    recent = attempts.setdefault(req.client.host, deque())
    now = time.monotonic()
    while recent and recent[0] < now - 60:
        recent.popleft()
    if len(recent) >= 15:
        raise HTTPException(429, "Too many attempts. Retry in one minute.")
    recent.append(now)
    rows = sql("select * from accounts where name=:n", n=c.name)
    if register:
        if rows:
            raise HTTPException(409, "Username taken")
        role = "pending" if sql("select name from accounts limit 1") else "admin"
        salt = secrets.token_bytes(16)
        sql(
            "insert into accounts values(:n,:d,:r)",
            n=c.name,
            d=salt.hex() + digest(c.password, salt),
            r=role,
        )
    else:
        d = rows[0]["digest"] if rows else "0" * 96
        if (
            not secrets.compare_digest(
                d[32:], digest(c.password, bytes.fromhex(d[:32]))
            )
            or not rows
        ):
            raise HTTPException(401, "Invalid credentials")
        role = rows[0]["role"]
    if role == "pending":
        raise HTTPException(403, "Account awaiting administrator approval")
    recent.pop()
    sessions.pop(req.cookies.get("sid"), None)
    sid = secrets.token_urlsafe()
    sessions[sid] = (c.name, time.time() + 28800)
    res.set_cookie(
        "sid",
        sid,
        httponly=True,
        samesite="strict",
        max_age=28800,
        secure=os.getenv("HTTPS") == "1",
    )
    return dict(name=c.name, role=role)


@app.get("/api/me")
def me(req: Request):
    return identity(req)


@app.post("/api/logout")
async def logout(req: Request, res: Response):
    sessions.pop(req.cookies.get("sid"), None)
    res.delete_cookie("sid")


@app.get("/api/users")
def users(u=Depends(admin)):
    return sql("select name,role from accounts")


@app.post("/api/role")
async def role(name: str, role: str, u=Depends(admin)):
    if role not in ("admin", "operator", "pending") or name == u["name"]:
        raise HTTPException(400)
    sql("update accounts set role=:r where name=:n", n=name, r=role)
    for sid, (owner, _) in list(sessions.items()):
        if name == owner:
            sessions.pop(sid, None)


class Zone(BaseModel):
    building: str = Field(default="Main", min_length=1, max_length=60)
    floor: int = Field(default=0, ge=-20, le=300)
    area: float = Field(default=100, gt=0, le=10000000)
    name: str = Field(min_length=1, max_length=60)
    warn: int = Field(ge=0)
    danger: int = Field(le=100000)
    source: str


@app.post("/api/zone")
async def save(z: Zone, id: str = "", u=Depends(admin)):
    if z.danger <= z.warn or z.source not in ["Browser", *streams]:
        raise HTTPException(400, "Check thresholds and source")
    if id:
        if not any(x["id"] == id for x in zones()):
            raise HTTPException(404, "Camera not found")
        sql(
            "update zones set building=:building,floor=:floor,area=:area,name=:name,warn=:warn,danger=:danger,source=:source where id=:id",
            id=id,
            **z.model_dump(),
        )
        live.pop(id, None)
    else:
        id = secrets.token_hex(4)
        sql(
            "insert into zones(id,name,warn,danger,source,building,floor,area) values (:id,:name,:warn,:danger,:source,:building,:floor,:area)",
            id=id,
            **z.model_dump(),
        )
    return id


@app.delete("/api/zone")
async def remove(id: str, u=Depends(admin)):
    sql("delete from zones where id=:id", id=id)
    sql("delete from spatial where zone=:id", id=id)
    sql("delete from summaries where zone=:id", id=id)
    live.pop(id, None)


@app.post("/api/ack")
async def ack(id: str, u=Depends(user)):
    sql("update events set acknowledged=1 where id=:id", id=id)


@app.get("/api/frame/{id}")
async def frame(id: str, u=Depends(user)):
    if id not in live:
        raise HTTPException(404)
    return Response(live[id]["frame"], media_type="image/jpeg")


@app.get("/api/report")
def report(days: int = 1, u=Depends(user)):
    if days not in [1, 7, 30]:
        raise HTTPException(400)
    data = sql(
        """select zone,name,stamp,people,vehicles,entries,exits from samples
    left join zones on zone=zones.id where stamp>=:start order by stamp""",
        start=int(time.time()) - days * 86400,
    )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "camera",
            "zone",
            "utc",
            "people",
            "vehicles",
            "session_entries",
            "session_exits",
        ]
    )
    for h in data:
        name = h["name"] or "(removed)"
        if name.lstrip().startswith(("=", "-", "+", "@")):
            name = "'" + name
        writer.writerow(
            [
                h["zone"],
                name,
                datetime.datetime.fromtimestamp(h["stamp"], datetime.UTC).isoformat(),
                h["people"],
                h["vehicles"],
                h["entries"],
                h["exits"],
            ]
        )
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=nexus-{days}d.csv"},
    )


@app.get("/api/history/{key}")
def history(key: str, hours: int = 24, u=Depends(user)):
    if hours not in (1, 24, 168):
        raise HTTPException(400)
    step = hours * 30
    start = int(time.time()) - hours * 3600
    z = next((z for z in zones() if z["id"] == key), None)
    if not z:
        raise HTTPException(404)
    totals = {}
    samples = 0
    crowd = 0
    buckets = {}
    heat = [0] * 96
    with db.connect() as conn:
        for stamp, n, v, points in conn.execute(
            text(
                "select stamp,people,vehicles,points from samples where zone=:k and stamp>=:s order by stamp"
            ),
            dict(k=key, s=start),
        ):
            hour = stamp // 3600 * 3600
            group = totals.setdefault(hour, [0, 0])
            group[0] += n
            group[1] += 1
            samples += 1
            crowd += n
            t = stamp // step * step
            row = buckets.setdefault(t, dict(stamp=t, people=0, vehicles=0))
            row["people"] = max(row["people"], n)
            row["vehicles"] = max(row["vehicles"], v)
            for x, y in json.loads(points):
                heat[min(7, int(y * 8)) * 12 + min(11, int(x * 12))] += 1
    peak = max(totals, key=lambda h: totals[h][0] / totals[h][1], default=None)
    return dict(
        hist=list(buckets.values()),
        heat=heat,
        peakHour=peak,
        utilization=round(100 * crowd / samples / z["danger"], 1) if samples else None,
    )


@app.get("/api/health")
def health():
    sql("select 1")
    return {
        "ready": all(
            os.path.isfile(p)
            for p in ["yolox_nano.onnx", "head5.onnx", "palm.onnx", "density.onnx"]
        )
    }


writers = set()


@app.websocket("/ws/{key}")
async def socket(ws: WebSocket, key: str):
    if not origin(ws) or not identity(ws) or key in writers:
        await ws.close()
        return
    if key != "state":
        writers.add(key)
    try:
        await ws.accept()
        if key == "state":
            while identity(ws):
                await ws.send_json(snapshot())
                await asyncio.sleep(1)
        else:
            tracker = Tracker()
            while True:
                buf = await asyncio.wait_for(ws.receive_bytes(), 30)
                if not identity(ws) or len(buf) > 1500000:
                    break
                z = next(
                    (z for z in zones() if z["id"] == key and z["source"] == "Browser"),
                    None,
                )
                if not z:
                    break
                img = cv2.imdecode(np.frombuffer(buf, np.uint8), cv2.IMREAD_COLOR)
                if img is None or max(img.shape) > 1920:
                    break
                items = await asyncio.to_thread(tracker.process, img)
                if z not in zones() or not identity(ws):
                    break
                record(z, img, items, tracker)
                await ws.send_json(items)
    except (WebSocketDisconnect, TimeoutError, OSError):
        pass
    finally:
        writers.discard(key)
        try:
            await ws.close()
        except (RuntimeError, WebSocketDisconnect, OSError):
            pass


@app.get("/api/cameras")
def cameras(u=Depends(user)):
    return zones()


reports.install(app, sql, user, admin)
recordings.install(app, user, zones, writers, read_frame, record, event, live)
import assistant_api

assistant_api.install(app, sql, snapshot, user, admin, db)
app.mount("/", StaticFiles(directory="out", html=True, check_dir=False))
