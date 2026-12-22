from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_session
from app.routers import canonical, clinics, patients, templates

app = FastAPI(title="PDF Autofill", version="0.1.0")

api = APIRouter(prefix="/api")


@api.get("/health", tags=["health"])
def health(session: Session = Depends(get_session)) -> dict[str, str]:
    session.execute(text("select 1"))
    return {"status": "ok"}


api.include_router(clinics.router)
api.include_router(patients.router)
api.include_router(canonical.router)
api.include_router(templates.router)
app.include_router(api)
