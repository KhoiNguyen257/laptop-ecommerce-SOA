from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from app.database import SessionLocal
from app.responses import error_response, success_response
from app.routers.auth import router as auth_router
from app.seed import seed_default_admin


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = SessionLocal()
    try:
        seed_default_admin(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Laptop SOA - Auth & IAM Service",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    return error_response(
        message="Dữ liệu đầu vào không hợp lệ",
        error_code="VALIDATION_ERROR",
        status_code=status.HTTP_400_BAD_REQUEST,
        details=exc.errors(),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict):
        return error_response(
            message=exc.detail.get("message", "Lỗi yêu cầu"),
            error_code=exc.detail.get("error_code", "HTTP_ERROR"),
            status_code=exc.status_code,
        )
    return error_response(
        message=str(exc.detail),
        error_code="HTTP_ERROR",
        status_code=exc.status_code,
    )


@app.get("/health", tags=["System"])
def health_check():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return success_response(
            data={"status": "healthy", "service": "auth-service"},
            message="Auth service is healthy",
        )
    except Exception as exc:
        return error_response(
            message="Không thể kết nối cơ sở dữ liệu auth_db",
            error_code="DB_UNAVAILABLE",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=str(exc),
        )
    finally:
        db.close()


app.include_router(auth_router)

Instrumentator(
    should_group_status_codes=False,
    excluded_handlers=["/metrics", "/health"],
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)