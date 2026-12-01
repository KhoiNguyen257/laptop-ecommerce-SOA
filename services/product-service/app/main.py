from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError

from app.config import settings
from app.database import close_db, connect_db, get_db
from app.responses import AppException, error_response, success_response
from app.routers.inventory import router as inventory_router
from app.routers.products import router as products_router
from app.seed import seed_initial_laptops


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    if settings.AUTO_SEED_LAPTOPS:
        await seed_initial_laptops(get_db())
    yield
    await close_db()


app = FastAPI(
    title="Product & Inventory Service",
    version="1.0.0",
    lifespan=lifespan,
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
        message="Lỗi hệ thống nội bộ tại Product Service",
        error_code="INTERNAL_SERVER_ERROR",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


@app.get("/health", tags=["Health"])
async def health_check():
    db = get_db()
    await db.command("ping")
    return success_response(
        data={"service": "product-service", "database": "mongodb", "status": "ok"},
        message="Product Service đang hoạt động bình thường",
    )


app.include_router(products_router)
app.include_router(inventory_router)