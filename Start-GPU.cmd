@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\gpu\Scripts\python.exe python -m venv .venv\gpu
if errorlevel 1 exit /b 1
.venv\gpu\Scripts\python -c "import supervision,reportlab,onnxruntime as ort;assert 'DmlExecutionProvider' in ort.get_available_providers()" >nul 2>&1
if errorlevel 1 (
  powershell.exe -NoProfile -Command "(Get-Content requirements.txt) -replace '^onnxruntime==.*','onnxruntime-directml==1.24.4' | Set-Content -Encoding ascii .venv/gpu-req.txt"
  .venv\gpu\Scripts\python -m pip install -r .venv/gpu-req.txt || exit /b 1
)
.venv\gpu\Scripts\python setup_model.py || exit /b 1
if not exist out\index.html (
  call npm ci || exit /b 1
  call npm run build || exit /b 1
)
set NEXUS_PROVIDER=DmlExecutionProvider
set DATABASE_URL=sqlite:///nexus-gpu.db
set NEXUS_EMBED=
set NEXUS_LLM=
echo Standalone GPU workspace on http://127.0.0.1:8001
.venv\gpu\Scripts\python -m uvicorn server:app --host 127.0.0.1 --port 8001 --ws-max-size 1500000
