import tempfile, os
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tmp.name) / "test.db")
os.environ["NEXUS_STREAMS"] = "{}"
from server import app, db, level, Tracker
from fastapi.testclient import TestClient


def run():
    headers = {"origin": "http://testserver"}
    with TestClient(app, headers=headers) as c:
        assert c.get("/api/users").status_code == 401

        def create(name):
            return c.post(
                "/api/auth?register=true",
                json=dict(name=name, password="test-account-only"),
            )

        assert create("owner").json()["role"] == "admin"
        assert create("other").status_code == 403
        k = c.post(
            "/api/zone", json=dict(name="Lobby", warn=1, danger=2, source="Browser")
        ).json()
        with c.websocket_connect("/ws/" + k, headers=headers) as ws:
            for _ in range(2):
                ws.send_bytes(Path("test-bus.jpg").read_bytes())
                items = ws.receive_json()
                assert sum(d["kind"] == "person" for d in items) == 3
                assert max(d["id"] for d in items) == 4
            with c.websocket_connect("/ws/state", headers=headers) as feed:
                s = feed.receive_json()
                assert s["zones"][0]["state"] == "Critical"
                assert sum(s["zones"][0]["heat"]) >= 3
                assert len(s["events"]) == 1
                assert c.post("/api/ack?id=" + s["events"][0]["id"]).is_success
        assert c.post(
            "/api/docs",
            json={
                "title": "Facility procedure",
                "body": "Store umbrellas in the blue locker.",
            },
        ).is_success
        assert (
            "blue locker"
            in c.post("/api/ask", json={"q": "where are umbrellas?"}).json()["answer"]
        )
        assert "Lobby" in c.get("/api/report?days=7").text
        assert c.post("/api/role?name=other&role=operator").is_success
        c.post("/api/logout")
        assert c.post(
            "/api/auth", json=dict(name="other", password="test-account-only")
        ).is_success
        assert c.delete("/api/zone?id=" + k).status_code == 403
    db.dispose()
    tmp.cleanup()
    print("Pipeline passed")


if __name__ == "__main__":
    run()
