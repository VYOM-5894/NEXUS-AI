# NEXUS 3D
Local crowd intelligence and digital twin platform by Vyom Wadhwani.

## Installed Windows stack
Start Docker Desktop and run **Start-Stack.cmd**. Open http://127.0.0.1:8000 and sign in with the existing account. The local project uses PostgreSQL, pgvector, YOLOX Nano, OpenCV, FastAPI, WebSockets, Three.js and a Next.js static export. Keep .env.localstack private. The original SQLite file is a separate fallback snapshot. Start-Nexus.cmd runs that edition without Docker on the same port. Never run both simultaneously.

![Simulation dashboard](docs/overview.png)

## Operator workflow
- Select a building and floor. Settings lets admins add cameras and approve pending accounts. A fresh database grants admin to the first registration. Keep the initial setup local.
- Under Cameras, Webcam and Open video process browser frames while the view stays open. Upload to server runs WebM or MP4 playback across tabs, up to 100 MiB. Temporary clips are deleted on normal completion or cancellation. For RTSP configure NEXUS_STREAMS with a JSON map of aliases to private URLs before starting the app.
- Digital twin groups rooms by building and stacks floors schematically. Camera positions and marker coordinates are illustrative. Person counts sum views and may overlap. IDs are short-lived centroid matches. Crossings refer to the image midline. Movement alerts depend on sampling speed.
- Analytics offers per-zone history, heatmaps, peak hour, utilization relative to critical threshold and CSV export. Counts are sampled every five seconds. The one-minute forecast extrapolates a two-minute trend after six observations. Thresholds and forecasts are estimates, unsuitable for safety decisions.
- Ask for a daily brief, highest density or open alerts. In Settings, import a plain text or Markdown document and ask about its policy. Verify model output against the included excerpts. Without models the assistant uses direct queries and word matching.
- Set NEXUS_RETENTION_DAYS to a positive integer to purge old alerts and samples hourly. Default 0 keeps all. Deleting a camera retains its history. Credentials, documents and backups need separate lifecycle management.

## Rebuild from a clean checkout
Use Docker Compose v2. In PowerShell create a private configuration once, then run the following commands. Omit the AI variables and service for a smaller installation.

~~~powershell
if (!(Test-Path .env.localstack)) {
  @("NEXUS_DB_PASSWORD=$([guid]::NewGuid().ToString('N'))","NEXUS_LLM=qwen2.5:1.5b","NEXUS_EMBED=all-minilm") | Set-Content -Encoding ascii .env.localstack
}
docker compose -p nexuslocal --env-file .env.localstack --profile ai up -d ai db
docker exec nexuslocal-ai-1 ollama pull all-minilm
docker exec nexuslocal-ai-1 ollama pull qwen2.5:1.5b
docker compose -p nexuslocal --env-file .env.localstack up -d --build app
~~~

Use the final command after source edits. Dockerfile.prebuilt and compose.prebuilt.yaml provide an alternate build after npm run build. For one-time migration into empty PostgreSQL only, stop writers, back up SQLite and run import_sqlite.py with a read-only mounted source path inside the app container. It refuses nonempty targets. Never delete volumes during upgrades. Sessions expire on restart.

## Checks
Use Python 3.13, Node 24+, npm ci and a virtual environment. Install requirements.txt and playwright, then run the commands below. Hosted CI is defined in .github/workflows/checks.yml.

~~~text
npm run lint
npm run build
python setup_model.py --test
python test_pipeline.py
python test_analytics.py
python -m playwright install chromium --only-shell
python browser_test.py
~~~

stack_test.py and stack_browser_test.py target the isolated nexusverify Compose deployment on 8173 only. They require the test profile, an RTSP publisher on relay:8554/campus with the sample bus image, alias Lab, and a signal-loss event for the browser check. Run stack_test.py ai after enabling models. Test footage verifies integration and does not establish accuracy on real crowds.

Keep the single worker bound to loopback. External hosting requires TLS, HTTPS=1, NEXUS_HOSTS, private database and model networks, access controls, backup and capacity testing. DATABASE_URL accepts PostgreSQL URLs. No cloud deployment is enabled.

Model from [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0). Test image from [Ultralytics](https://github.com/ultralytics/ultralytics/blob/main/ultralytics/assets/bus.jpg).

