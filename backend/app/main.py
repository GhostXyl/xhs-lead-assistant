from fastapi import FastAPI

from .config import get_settings

settings = get_settings()
app = FastAPI(
    title="AI Sales API",
    version="0.1.0",
    description="Offline-first unified customer pool with evidence and human-approved outreach.",
)


@app.get("/health/live")
def live():
    return {"status": "ok", "environment": settings.app_env}
