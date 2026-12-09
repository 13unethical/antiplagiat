"""Локальный запуск API/воркера с безопасным окружением ops/local/local.env.

python scripts/dev_server.py api [--reload]  — uvicorn :8000
python scripts/dev_server.py worker   — worker_checks.py
"""
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND.parent / "ops" / "local" / "local.env"

for line in ENV_FILE.read_text().splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    os.environ[key.strip()] = value.strip()

os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
mode = sys.argv[1] if len(sys.argv) > 1 else "api"

if mode == "api":
    import uvicorn

    reload = "--reload" in sys.argv
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=int(os.environ.get("API_PORT", "8000")),
        reload=reload,
        reload_dirs=[str(BACKEND / "app")] if reload else None,
    )
elif mode == "worker":
    import runpy

    runpy.run_path(str(BACKEND / "worker_checks.py"), run_name="__main__")
else:
    raise SystemExit(f"unknown mode: {mode}")
