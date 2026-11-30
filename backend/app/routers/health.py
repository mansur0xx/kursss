from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.database import engine
from app.llm.client import get_llm_client
from app.schemas.health import HealthRead

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthRead)
def health() -> HealthRead:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db = "up"
    except SQLAlchemyError:
        db = "down"
    llm_status = get_llm_client().status()
    return HealthRead(
        status="ok" if db == "up" else "degraded",
        environment=settings.environment,
        services={"database": db, "llm": llm_status},
    )
