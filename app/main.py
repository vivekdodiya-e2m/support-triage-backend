
from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.api.routes import router as support_router

from app.database import engine

app = FastAPI(
    title="Support Triage API",
    description="Multi-agent AI support platform",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "message": "Support Triage API is running!",
        "status": "healthy"
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/database")
def database_health():
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT 1")
            ).scalar_one()

        return {
            "status": "connected",
            "database": "Railway PostgreSQL",
            "test_query_result": result
        }

    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed"
        ) from error


app.include_router(support_router)