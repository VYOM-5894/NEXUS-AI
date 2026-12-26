"""Isolated report, calibration, confidence, summary and tracking regression tests."""
import os,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
    os.environ.update(DATABASE_URL="sqlite:///"+str(Path(root)/"test.db"),NEXUS_LLM="",NEXUS_EMBED="",NEXUS_STREAMS="{}")
    from server import app,db
    from vision import Tracker,cv2
    from fastapi.testclient import TestClient
    import numpy as np
    with TestClient(app,headers={"Origin":"http://testserver"}) as c:
        assert c.get("/api/report.pdf").status_code==401
        c.post("/api/auth?register=true",json={"name":"admin","password":"temporary-local-only"}).raise_for_status()
        k=c.post("/api/zone",json=dict(name="Lobby",warn=1,danger=2,source="Browser")).json()
        path="/api/calibration/"+k
        assert c.post(path,json={"corners":[[0,0]]*4}).status_code==422
        corners=[[0,0],[1,0],[1,1],[0,1]]
        assert c.post(path,json=dict(corners=corners)).json()==corners
        with c.websocket_connect("/ws/"+k,headers={"Origin":"http://testserver"}) as ws:
            for _ in range(2):
                ws.send_bytes(Path("test-bus.jpg").read_bytes())
                det=ws.receive_json()
                assert len({x["id"] for x in det})==4
            with c.websocket_connect("/ws/state",headers={"Origin":"http://testserver"}) as state:
                z=state.receive_json()["zones"][0]
                assert 0<z["confidence"]<=100
                assert z["session"]==dict(peak=3,average=3,samples=2,episodes=1)
                for d in z["items"]:
                    x,y,r,b=d["box"]
                    assert np.allclose(d["floorPoint"],[(x+r)/2,b])
        pdf=c.get("/api/report.pdf?ai=true")
        assert pdf.content.startswith(b"%PDF") and b"%%EOF" in pdf.content
        assert c.post(path,json=dict(corners=[])).is_success
    t=Tracker()
    for i,n in enumerate([50,52,51,99]):
        t.update([dict(kind="person",confidence=.95,box=[j/100,.1,j/100+.009,.2]) for j in range(n)],now=i*.5)
    assert 50<t.count<80
    db.dispose()
    print("Reports, floor mapping, ByteTrack, confidence, episodes and smoothing passed")

