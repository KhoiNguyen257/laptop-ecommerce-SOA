import uuid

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


async def get_current_user_id(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> uuid.UUID:
    if not x_user_id:
        raise AppException(
            message="Thiếu định danh người dùng X-User-Id từ API Gateway",
            error_code="UNAUTHORIZED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    try:
        return uuid.UUID(x_user_id.strip())
    except ValueError:
        raise AppException(
            message="Header X-User-Id không đúng định dạng UUID",
            error_code="INVALID_USER_ID",
            status_code=status.HTTP_400_BAD_REQUEST,
        )