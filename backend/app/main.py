import logging

from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import SharedPasswordMiddleware
from app.db import get_session
from app.config import settings
from app.routers import canonical, clinics, fills, patients, templates
from app.web import mount_web

# Uvicorn only sets up its own loggers. Show the app's progress messages (e.g. each LLM page request) and the
# Anthropic SDK's retry notices in the container log.
for name in ("app", "anthropic"):
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False

app = FastAPI(title="PDF Autofill", version="0.1.0")
if settings.app_password:
    app.add_middleware(SharedPasswordMiddleware, password=settings.app_password)

api = APIRouter(prefix="/api")


@api.get("/health", tags=["health"])
def health(session: Session = Depends(get_session)) -> dict[str, str]:
    session.execute(text("select 1"))
    return {"status": "ok"}


api.include_router(clinics.router)
api.include_router(patients.router)
api.include_router(canonical.router)
api.include_router(templates.router)
api.include_router(fills.router)
app.include_router(api)

# Last, so its catch-all route comes after every API route.
if settings.web_dir:
    mount_web(app, settings.web_dir)
