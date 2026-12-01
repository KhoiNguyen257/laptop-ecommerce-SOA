from fastapi import Depends, FastAPI, Request, status
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.responses import error_response, register_exception_handlers, success_response
from app.routers.internal_orders import router as internal_orders_router
from app.routers.orders import router as orders_router

app = FastAPI(
    title="Order Service",
    version="1.0.0",
)

register_exception_handlers(app)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return error_response(
        message="Lỗi hệ thống nội bộ tại Order Service",
        error_code="INTERNAL_SERVER_ERROR",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


@app.get("/health", tags=["Health"])
async def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return success_response(
        data={"service": "order-service", "database": "postgresql", "status": "ok"},
        message="Order Service đang hoạt động bình thường",
    )


app.include_router(orders_router)
app.include_router(internal_orders_router)

Instrumentator(
    should_group_status_codes=False,
    excluded_handlers=["/metrics", "/health"],
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)