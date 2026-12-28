
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine
from app.api.routes import router as support_router


# 1. Create FastAPI application FIRST
app = FastAPI(
    title="Support Triage API",
    description="Multi-agent AI support platform",
    version="1.0.0"
)


# 2. Configure CORS AFTER creating app
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://support-triage-frontend.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)


# 3. Existing health endpoints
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


# 4. Register API routes LAST
app.include_router(support_router)
