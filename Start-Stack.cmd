@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 docker desktop start
if not exist .env.localstack (
  echo Missing .env.localstack. See README.md
  exit /b 1
)
docker compose -p nexuslocal --env-file .env.localstack --profile ai up -d --wait || exit /b 1
echo Open http://127.0.0.1:8000
