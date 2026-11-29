from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text

from app.database import engine
from app.responses import AppException, error_response, success_response
from app.routers.internal_orders import router as internal_orders_router
from app.routers.orders import router as orders_router

app = FastAPI(
    title="Order Service",
    version="1.0.0",
)


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    return error_response(
        message=exc.message,
        error_code=exc.error_code,
        status_code=exc.status_code,
        details=exc.details,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return error_response(
        message="Dữ liệu đầu vào không hợp lệ",
        error_code="VALIDATION_ERROR",
        status_code=status.HTTP_400_BAD_REQUEST,
        details=exc.errors(),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return error_response(
        message="Lỗi hệ thống nội bộ tại Order Service",
        error_code="INTERNAL_SERVER_ERROR",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


@app.get("/health", tags=["Health"])
async def health_check():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return success_response(
        data={"service": "order-service", "database": "postgresql", "status": "ok"},
        message="Order Service đang hoạt động bình thường",
    )


app.include_router(orders_router)
app.include_router(internal_orders_router)