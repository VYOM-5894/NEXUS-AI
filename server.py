import logging, csv, io, datetime
import os, asyncio, secrets, hashlib, time, math, json, base64
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, WebSocket, HTTPException, Depends
from fastapi import WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from vision import Tracker, detect, cv2, np

db = create_engine(os.getenv("DATABASE_URL", "sqlite:///nexus.db"))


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
sessions = {}
live = {}
streams = json.loads(os.getenv("NEXUS_STREAMS", "{}"))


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
    n = len(people)
    state = level(z, n)
    if state != "Normal" and state != old.get("state"):
        event(z, state + " density")
    if abs(n - old.get("people", n)) >= max(5, z["warn"] * 0.3):
        event(z, "Occupancy jump")
    saved = old.get("saved", 0)
    if now - saved >= 5:
        points = [[(a + c) / 2, d] for a, b, c, d in (p["box"] for p in people)]
        sql(
            "insert into samples values (:k,:t,:n,:v,:p)",
            k=k,
            t=now,
            n=n,
            v=len(items) - n,
            p=json.dumps(points),
        )
        saved = now
    live[k] = dict(
        stamp=now,
        state=state,
        people=n,
        vehicles=len(items) - n,
        items=items,
        entries=tracker.entries,
        exits=tracker.exits,
        saved=saved,
        frame=cv2.imencode(".jpg", frame, [1, 72])[1].tobytes(),
    )


def snapshot():
    now = int(time.time())
    data = []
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
        data.append(dict(**z, **metrics, hist=hist, heat=heat, forecast=forecast))
    return dict(
        zones=data,
        events=sql("select * from events order by acknowledged,stamp desc limit 200"),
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
    while True:
        cap = None
        try:
            cap = await asyncio.to_thread(
                cv2.VideoCapture,
                streams[z["source"]],
                cv2.CAP_FFMPEG,
                [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    5000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    5000,
                ],
            )
            tracker = Tracker()
            while cap.isOpened():
                ok, img = await read_frame(cap)
                if not ok:
                    break
                img = cv2.resize(img, (800, int(800 * img.shape[0] / img.shape[1])))
                items = await asyncio.to_thread(detect, img)
                record(z, img, tracker.update(items), tracker)
                await asyncio.sleep(0.05)
        except Exception as exc:
            logging.warning("Stream %s failed (%s)", z["id"], type(exc).__name__)
        finally:
            if cap is not None:
                cap.release()
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    jobs = {}

    async def watch():
        while True:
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
    for _, job in jobs.values():
        job.cancel()


app = FastAPI(lifespan=lifespan)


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
async def auth(c: Credentials, res: Response, register: bool = False):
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


class Zone(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    warn: int = Field(ge=0)
    danger: int = Field(le=100000)
    source: str


@app.post("/api/zone")
async def save(z: Zone, id: str = "", u=Depends(admin)):
    if z.danger <= z.warn or z.source not in ["Browser", *streams]:
        raise HTTPException(400, "Check thresholds and source")
    if id:
        sql(
            "update zones set name=:name,warn=:warn,danger=:danger,source=:source where id=:id",
            id=id,
            **z.model_dump(),
        )
        live.pop(id, None)
    else:
        id = secrets.token_hex(4)
        sql(
            "insert into zones values (:id,:name,:warn,:danger,:source)",
            id=id,
            **z.model_dump(),
        )
    return id


@app.delete("/api/zone")
async def remove(id: str, u=Depends(admin)):
    sql("delete from zones where id=:id", id=id)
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
        """select zone,name,stamp,people,vehicles from samples
    left join zones on zone=zones.id where stamp>=:start order by stamp""",
        start=int(time.time()) - days * 86400,
    )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["camera", "zone", "utc", "people", "vehicles"])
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
            ]
        )
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=nexus-{days}d.csv"},
    )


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
                items = await asyncio.to_thread(detect, img)
                if z not in zones() or not identity(ws):
                    break
                record(z, img, tracker.update(items), tracker)
                await ws.send_json(items)
    except (WebSocketDisconnect, TimeoutError, OSError):
        pass
    finally:
        writers.discard(key)
        try:
            await ws.close()
        except RuntimeError:
            pass


import assistant_api

assistant_api.install(app, sql, snapshot, user, admin)
app.mount("/", StaticFiles(directory="out", html=True, check_dir=False))
