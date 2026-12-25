# NEXUS 3D
Local digital twin and crowd monitoring prototype by Vyom Wadhwani.

## Windows quick start
Use Python 3.13 and Node 24+ with npm. Double-click Start-Nexus.cmd and open http://127.0.0.1:8000. On a fresh checkout the launcher installs packages, downloads the checksum-pinned YOLOX Nano ONNX model and builds the Next.js static export. Stop the foreground server with Ctrl+C. For a hidden instance, verify the listening process in Task Manager before ending it.

1. Choose Explore simulation for isolated, synthetic campus data. Exit to return to sign-in.
2. Create the first account locally. It becomes admin. Subsequent users require approval in Settings.
3. Add a location in Settings. Set high and critical limits to 1 and 2 for testing with three people. Default 100/200 limits are illustrative.
4. Select Cameras and use Webcam or Open video. Choose a browser-compatible video and keep that view open. Leaving it stops browser capture. A separate tab can display the twin. Offline status follows ten seconds without frames.
5. Review incidents in Alerts. Analytics exports recent samples or seven days of data. Ask the assistant which zone is busiest. Admins can paste procedure text in Settings, then ask about its keywords.

## Implementation
- vision.py runs OpenCV, YOLOX Nano and ONNX Runtime on CPU. Centroid matching maintains temporary IDs and estimates directional crossings of the horizontal image midpoint. Occlusion, camera motion and overlapping views affect accuracy. No face recognition.
- server.py uses FastAPI, session cookies, WebSockets and SQLAlchemy. Run one worker. Browser frames travel as JPEGs. Latest frames are held in memory. Zone samples and point coordinates persist about every five seconds in nexus.db, alongside authentication records, documents and alerts. Removing a camera retains history. Manage file access and retention locally.
- app/page.tsx and components/Monitor.tsx display live telemetry. components/Twin.tsx uses React Three Fiber and Three.js. Rooms are automatically arranged, with normalized image coordinates, not surveyed world positions. The scene caps each category at 500 markers per zone. Counts sum views. The trend extrapolates one minute from recent observations. Alerts include threshold transitions, large changes and lost feeds. The UI loads the latest 180 samples per zone and up to 200 incidents with open items first.
- assistant_api.py routes questions to read-only data tools and retrieves text using word frequencies by default. Optional Ollama models on localhost port 11434 enable tool selection and document synthesis via NEXUS_LLM and semantic retrieval via NEXUS_EMBED. The embedding option requires PostgreSQL with pgvector and extension privileges. Reindex documents after changing models. Model answers require human verification.

## Configuration
Set environment variables before restarting the server. Keep credentials outside Git.
- NEXUS_STREAMS is a JSON map of camera aliases to RTSP URLs. For example in PowerShell, `$env:NEXUS_STREAMS='{"North":"rtsp://camera-host/path"}'`. Select the alias in Settings. Only the server opens configured URLs. These streams run independently of browser tabs.
- DATABASE_URL accepts a SQLAlchemy URL such as postgresql+psycopg://user:password@localhost/nexus. Without it, local SQLite is used. For Docker Compose set NEXUS_DB_PASSWORD to a random URL-safe password and run `docker compose up --build` with port 8000 free. This creates a separate database. Docker and optional model services need independent validation.
- Keep this prototype bound to loopback. Before any public use, add TLS, HTTPS=1, request throttling, hardened registration and bootstrap, retention controls, database migrations, load testing and deployment monitoring. Do not use uncalibrated counts for safety decisions.

## Development and checks
Run from the project directory in PowerShell. Rebuild after UI changes. FastAPI serves out/ directly. Next dev alone only supports the simulation.

```powershell
npm.cmd run lint
npm.cmd run build
.venv\Scripts\python setup_model.py --test
.venv\Scripts\python test_pipeline.py
.venv\Scripts\python -m pip install playwright
.venv\Scripts\python -m playwright install chromium --only-shell
.venv\Scripts\python browser_test.py
```

Tests use temporary databases. The browser test creates a short WebM from the bus image. It checks registration, a camera, three people, a critical incident, assistant output, the WebGL canvas and mobile width. It does not benchmark motion tracking or physical devices.

Model from [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0). Optional test image from [Ultralytics](https://github.com/ultralytics/ultralytics/blob/main/ultralytics/assets/bus.jpg).
