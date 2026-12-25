"""Deterministic regression checks on a disposable legacy database."""

import tempfile, os, sqlite3, time
from pathlib import Path

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
file = Path(tmp.name) / "analytics.db"
conn = sqlite3.connect(file)
conn.executescript("""
create table zones(id text primary key,name text,warn integer,danger integer,source text);
insert into zones values('a','Gate',100,200,'Browser');
create table samples(zone text,stamp bigint,people integer,vehicles integer,points text);
""")
conn.close()
os.environ.update(
    DATABASE_URL="sqlite:///" + str(file),
    NEXUS_STREAMS="{}",
    NEXUS_RETENTION_DAYS="1",
    NEXUS_EMBED="",
    NEXUS_LLM="",
)
import server as s
from fastapi.testclient import TestClient
import numpy as np


def run():
    z = s.zones()[0]
    assert z["building"] == "Main" and z["area"] == 100
    assert [s.level(z, x) for x in (100, 101, 200, 201)] == [
        "Normal",
        "High",
        "High",
        "Critical",
    ]
    t = s.Tracker()
    for y in [0.46, 0.52, 0.46]:
        t.update(
            [dict(kind="person", confidence=0.9, box=[0.1, y - 0.2, 0.4, y + 0.2])]
        )
    assert (t.entries, t.exits, t.serial) == (1, 1, 1)
    frame = np.zeros((120, 120, 3), np.uint8)
    s.record(z, frame, [], t)
    items = [
        dict(kind="person", motion=0.12, box=[0.1, 0.2, 0.3, 0.4]) for _ in range(32)
    ]
    s.record(z, frame, items, t)
    s.record(z, frame, items, t)
    events = s.sql("select reason from events")
    assert sorted(e["reason"] for e in events) == [
        "Occupancy jump",
        "Rapid group movement",
    ]
    now = int(time.time())
    s.sql("delete from samples")
    for i in range(6):
        s.sql(
            "insert into samples(zone,stamp,people,vehicles,points) values ('a',:t,:n,1,'[[0.1,0.5]]')",
            t=now - 50 + 10 * i,
            n=100 + 10 * i,
        )
    s.sql(
        "insert into samples(zone,stamp,people,vehicles,points) values('a',1,0,0,'[]')"
    )
    s.purge()
    assert len(s.sql("select stamp from samples")) == 6
    zone = s.snapshot()["zones"][0]
    assert zone["projected"] == "Critical" and zone["forecast"] >= 210
    assert sum(zone["heat"]) == 6
    s.live["a"]["stamp"] = now - 20
    assert s.snapshot()["zones"][0]["state"] == "Offline"
    assert s.sql("select * from events where reason='Signal lost'")
    with TestClient(s.app, headers={"Origin": "http://testserver"}) as c:
        owner = dict(name="owner", password="local-test-account")
        assert (
            c.post(
                "/api/auth?register=true",
                json=owner,
                headers={"Origin": "https://invalid.example"},
            ).status_code
            == 403
        )
        assert c.post("/api/auth?register=true", json=owner).is_success
        assert (
            c.post(
                "/api/zone", json=dict(name="Other", warn=5, danger=4, source="Browser")
            ).status_code
            == 400
        )
        assert (
            c.post("/api/recording/a", content=b"invalid").status_code == 415
            and not s.writers
        )
        assert c.get("/api/history/a?hours=24").json()["utilization"] == 62.5
        assert c.get("/api/history/a?hours=3").status_code == 400
        assert c.get("/api/cameras").json()[0]["name"] == "Gate"
        c.post("/api/logout")
        assert c.get("/api/frame/a").status_code == 401
        for i in range(16):
            result = c.post("/api/auth", json=dict(owner, password="bad-password"))
        assert result.status_code == 429
    s.db.dispose()
    tmp.cleanup()
    print(
        "Migration, tracking, forecasting, anomalies, retention, permissions and throttling passed"
    )


if __name__ == "__main__":
    run()
