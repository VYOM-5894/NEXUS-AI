@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || exit /b 1
  .venv\Scripts\python -m pip install -r requirements.txt || exit /b 1
)
.venv\Scripts\python -c "import supervision,reportlab" || .venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python setup_model.py || exit /b 1
if not exist node_modules call npm ci
if not exist out\index.html call npm run build
if not exist out\index.html exit /b 1
echo Open http://127.0.0.1:8000
.venv\Scripts\python -m uvicorn server:app --host 127.0.0.1 --port 8000 --ws-max-size 1500000

