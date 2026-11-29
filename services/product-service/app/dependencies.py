from fastapi import Header, status

from app.config import settings
from app.responses import AppException


async def verify_internal_key(
    x_internal_key: str | None = Header(default=None, alias="X-Internal-Key"),
) -> None:
    if not x_internal_key or x_internal_key != settings.INTERNAL_API_KEY:
        raise AppException(
            message="Thiếu hoặc sai khóa xác thực nội bộ X-Internal-Key",
            error_code="INVALID_INTERNAL_KEY",
            status_code=status.HTTP_403_FORBIDDEN,
        )