"""Run against the isolated nexusverify Compose project only."""

import os, time, sys, httpx, secrets
from pathlib import Path
from websockets.sync.client import connect

host = "http://127.0.0.1:8173"
secret = Path(".env.verify-user")
register = not secret.exists()
if register:
    secret.write_text(secrets.token_urlsafe(24))
c = httpx.Client(base_url=host, headers={"Origin": host}, trust_env=False, timeout=180)
assert c.get("/api/health").json()["ready"]
assert c.get("/api/report").status_code == 401
login = dict(name="stack_test", password=secret.read_text())
r = c.post("/api/auth?register=" + str(register), json=login)
if r.status_code == 401:
    r = c.post("/api/auth?register=true", json=login)
assert r.raise_for_status().json()["role"] == "admin"


def post(path, **data):
    r = c.post("/api/" + path, json=data)
    if r.is_error:
        print(r.status_code, r.text[:120])
    return r.raise_for_status().json()


def feed():
    return connect(
        "ws://127.0.0.1:8173/ws/state",
        origin=host,
        additional_headers={"Cookie": "sid=" + c.cookies["sid"]},
        proxy=None,
    )


import json

if "ai" in sys.argv:
    result = post(
        "docs",
        title="Facility policy",
        body="Yellow umbrellas are stored inside the west lobby locker. The key tag is cobalt.",
    )
    assert result["embedded"]
    result = post("ask", q="What does the facility policy say about umbrella storage?")
    assert (
        result["generated"]
        and "cobalt" in result["answer"]
        and "[Facility policy]" in result["answer"]
    )
    print(
        "Embedding, pgvector search and generated answer passed", result["answer"][:160]
    )
    print(
        "Model-selected tool:", post("ask", q="Give me a breakdown of the site")["tool"]
    )
    sys.exit()
with feed() as ws:
    state = json.loads(ws.recv(timeout=12))
    if not state["zones"]:
        post(
            "zone",
            name="Gate",
            building="Atrium",
            floor=1,
            area=30,
            warn=1,
            danger=2,
            source="Lab",
        )
    for i in range(70):
        state = json.loads(ws.recv(timeout=12))
        if state["zones"]:
            z = state["zones"][0]
            if z["people"] >= 3 and z["forecast"] != None:
                break
    print(
        {
            k: z.get(k)
            for k in [
                "state",
                "people",
                "vehicles",
                "density",
                "forecast",
                "projected",
                "building",
                "floor",
            ]
        },
        flush=True,
    )
    assert (
        z["state"] == "Critical"
        and z["vehicles"]
        and z["forecast"]
        and z["density"] >= 0.1
    )
    assert any("Critical" in e["reason"] for e in state["events"])
    assert len(c.get("/api/frame/" + z["id"]).content) > 1000
    assert sum(c.get("/api/history/" + z["id"]).json()["heat"]) >= 18
    assert "Gate" in c.get("/api/report").text
    for q, tool in [
        ("count people", "count"),
        ("highest crowd density", "density"),
        ("predict occupancy", "forecast"),
        ("daily brief", "brief"),
        ("critical alerts", "alerts"),
        ("today peak", "daily_peak"),
    ]:
        result = post("ask", q=q)
        assert result["tool"] == tool and result["answer"]
    print("PostgreSQL, RTSP, WebSocket, analytics, forecast and assistant passed")
