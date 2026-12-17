import subprocess
from pathlib import Path

from app.bootstrap import seed_demo_data
from app.db import SessionLocal


ROOT = Path(__file__).resolve().parents[1]
with SessionLocal() as db:
    seed_demo_data(db)
result = subprocess.run(["npm", "run", "test:e2e", "--", "demo-flow.spec.ts"], cwd=ROOT / "frontend", check=False)
if result.returncode == 0:
    print("管理前端：http://localhost:5173")
    print("API 文档：http://localhost:8000/docs")
    print("本地邮件：http://localhost:8025")
raise SystemExit(result.returncode)
