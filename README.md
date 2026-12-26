# NEXUS 3D
Built with Python (FastAPI, OpenCV), JavaScript (React, Next.js, Three.js) and CSS.

Track crowds from video, explore occupancy in a 3D digital twin and generate AI-assisted reports locally. Built by Vyom Wadhwani.

![NEXUS 3D dashboard in simulation mode](docs/overview.png)

## Demo

Open the dashboard in simulation mode to explore a floor without a camera. For recorded footage, choose **Open video** and select a local clip. The count estimates people visible at a given moment, not unique visitors across the recording.

**Concert benchmark** · 17,782 frames processed over 4m 56s. The stabilized count peaked at 107. Jumps of 20 or more fell from 95 to 12, while mean absolute error rose from 10.69 to 11 people across 16 visual estimates.

[View the concert report](concert-report.pdf) · [Compare manual estimates](release-comparison.csv) · [Inspect frame results](release-audit.csv) · [Set up from source](#rebuild-from-a-clean-checkout)

## Installed Windows stack
Start Docker Desktop and run **Start-Stack.cmd**. Open http://127.0.0.1:8000 and sign in with the existing account. The local project uses PostgreSQL, pgvector, YOLOX Nano, OpenCV, FastAPI, WebSockets, Three.js and a Next.js static export. Keep .env.localstack private. The original SQLite file is a separate fallback snapshot. Start-Nexus.cmd runs that edition without Docker on the same port. Never run both simultaneously.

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

## Release features and measured results

```mermaid
flowchart LR
  A[Webcam / recording / RTSP] --> B[YOLOX + head and palm models]
  B --> C[Temporal filter and ByteTrack]
  C --> D[Occupancy / confidence / episodes]
  A --> E[CSRNet Lite diagnostic]
  D --> F[PostgreSQL and FastAPI]
  E --> F
  F --> G[3D twin / charts / PDF]
  H[Ollama and pgvector] --> G
```

**Start locally.** Use Start-Stack.cmd for the existing Docker deployment. Start-Nexus.cmd is the separate SQLite CPU edition. Start-GPU.cmd creates an independent DirectML environment on Windows at port 8001 with its own SQLite database and no Ollama dependency. Create an account there. Never run multiple workers on one database. The GPU edition needs compatible Windows drivers. The public-facing demo remains disabled by choice. Use Explore simulation for a local demonstration.

**Cameras.** Session cards show the peak, average per analyzed frame, frame count, threshold crossings into high occupancy and average confidence of current non-held person detections. Last session statistics persist after playback. ByteTrack assigns class-specific tracks, with pending detections shown separately. The filtered count uses 35% instantaneous count plus 65% recent median for larger crowds. The session counter and alerts use this estimate. The twin uses observed positions. CSRNet runs periodically on dense frames as an independent diagnostic. Its estimate is unreliable on this concert. It is never added to tracked detections. NEXUS_UPLOAD_MB controls the server limit (100 MiB by default). Use Open video for very large local files. Container and codec support depends on FFmpeg.

**Calibration.** On a fixed feed choose Calibrate floor. Click far-left, far-right, near-right and near-left corners of a rectangular reference area and save. The homography maps that area to the room footprint. Check against measured ground points before relying on it. Recalibrate after zooming or moving the camera. Off-plane heads and camera tilt introduce error. This is not a survey-grade map. Use Analytics for standard or AI briefing PDFs with charts.

**Evidence.** [Full audit](release-audit.csv) · [Visual checks](release-comparison.csv) · [Annotation strips and head points](concert-labels.txt). Across 17,782 decoded frames, 807 fresh inference passes used ByteTrack and the other frames used optical flow. Smoothed versus instantaneous counts had 12 versus 95 jumps of at least 20, but mean absolute error against 16 visual estimates was 11 versus 10.69. Eight additional frames were annotated manually in eight strips, including zero visible people during fireworks. Each annotation row contains frame number, strip counts and visible head centers in a 320×300 crop starting at (640,600) on the 1600×900 frame. One-to-one matches within 24 pixels gave 59 matches among 99 predictions and 75 reference points (59.6% precision and 78.7% recall). Occlusion and subjective ground truth limit this small single-video evaluation.

**Reproduction.** Set NEXUS_ANNOTATIONS=.venv/newframes before running python audit_video.py VIDEO release-audit.csv on the same clip. Run python evaluate_release.py, python test_release.py and python test_crowd.py. Source footage and extracted frames stay local. bench_inference.py IMAGE CPUExecutionProvider DmlExecutionProvider compares five warm runs per model. A single concert frame on AMD Radeon returned 1.22 vs 2.64 FPS for detection and 0.39 vs 2.89 for CSRNet, under concurrent load. These are not sustained streaming rates.

Density model [CSRNet Lite by Muhammad Asif Khan](https://huggingface.co/muasifk/CSRNet_lite), CC BY 4.0, used without weight changes. Tracking via [Supervision ByteTrack](https://github.com/roboflow/supervision). Review upstream licenses before redistribution.
