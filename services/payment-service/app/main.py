from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.responses import error_response, success_response
from app.routers.payments import router as payments_router

app = FastAPI(
    title="Payment Service",
    description="Microservice xử lý thanh toán ủy thác VNPay Sandbox & đối soát IPN",
    version="1.0.0",
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict):
        return error_response(
            error_code=exc.detail.get("error_code", "HTTP_ERROR"),
            message=exc.detail.get("message", "Lỗi xử lý yêu cầu."),
            status_code=exc.status_code,
        )
    return error_response(
        error_code="HTTP_ERROR",
        message=str(exc.detail),
        status_code=exc.status_code,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return error_response(
        error_code="VALIDATION_ERROR",
        message="Dữ liệu đầu vào không hợp lệ.",
        status_code=400,
        details=exc.errors(),
    )


@app.get("/health", tags=["Health"])
async def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return success_response(
            data={"service": "payment-service", "database": "postgresql", "status": "healthy"}
        )
    except Exception as exc:
        return error_response(
            error_code="DB_UNAVAILABLE",
            message="Không thể kết nối cơ sở dữ liệu payment_db.",
            status_code=503,
            details=str(exc),
        )


app.include_router(payments_router)

Instrumentator(
    should_group_status_codes=False,
    excluded_handlers=["/metrics", "/health"],
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)