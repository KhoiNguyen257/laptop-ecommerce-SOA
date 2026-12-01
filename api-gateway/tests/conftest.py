import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

GATEWAY_ROOT = Path(__file__).resolve().parents[1]
if str(GATEWAY_ROOT) not in sys.path:
    sys.path.insert(0, str(GATEWAY_ROOT))

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


def make_jwt(
    perm_product: int,
    sub: str = "11111111-1111-1111-1111-111111111111",
    role_id: int = 1,
    secret: str | None = None,
    expires_delta_minutes: int = 30,
) -> str:
    payload = {
        "sub": sub,
        "email": "test@laptopsoa.vn",
        "role_id": role_id,
        "perm_product": perm_product,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=expires_delta_minutes),
    }
    return jwt.encode(
        payload,
        secret or settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client