import httpx
import jwt
from fastapi import Request, Response, status
from fastapi.responses import JSONResponse

from app.config import settings
from app.policies import match_policy

STRIP_REQUEST_HEADERS = {
    "host",
    "content-length",
    "connection",
    "x-user-id",
    "x-user-perm",
    "x-user-role",
    "x-internal-key",
}

STRIP_RESPONSE_HEADERS = {
    "content-encoding",
    "content-length",
    "transfer-encoding",
    "connection",
}


def gateway_error(message: str, error_code: str, status_code: int) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "message": message,
            "error_code": error_code,
            "details": None,
        },
    )


def _extract_and_verify_jwt(auth_header: str) -> tuple[dict | None, JSONResponse | None]:
    if not auth_header or not auth_header.startswith("Bearer "):
        return None, gateway_error(
            message="Thiếu hoặc sai định dạng Authorization Bearer token",
            error_code="UNAUTHORIZED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token = auth_header.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return payload, None
    except jwt.ExpiredSignatureError:
        return None, gateway_error(
            message="Token đã hết hạn, vui lòng đăng nhập lại",
            error_code="TOKEN_EXPIRED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    except jwt.InvalidTokenError:
        return None, gateway_error(
            message="Token không hợp lệ",
            error_code="INVALID_TOKEN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


async def forward_request(request: Request, client: httpx.AsyncClient) -> Response:
    path = request.url.path

    # Bước 1: Chặn cứng toàn bộ đường dẫn nội bộ từ bên ngoài
    if path == "/internal" or path.startswith("/internal/"):
        return gateway_error(
            message="Không được phép truy cập API nội bộ từ bên ngoài",
            error_code="INTERNAL_ROUTE_FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    # Bước 2: Tra cứu chính sách định tuyến và số nguyên tố
    policy = match_policy(request.method, path)
    if policy is None:
        return gateway_error(
            message=f"Không tìm thấy đường dẫn {request.method} {path}",
            error_code="ROUTE_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    # Bước 3: Kiểm tra JWT và phép chia hết số nguyên tố O(1)
    auth_header = request.headers.get("authorization")
    jwt_payload: dict | None = None

    must_verify = (
        policy.auth_mode == "PROTECTED"
        or (policy.auth_mode == "OPTIONAL_PRIME" and auth_header is not None)
    )

    if must_verify:
        jwt_payload, err = _extract_and_verify_jwt(auth_header or "")
        if err is not None:
            return err

        try:
            user_perm = int(jwt_payload["perm_product"])
        except (KeyError, TypeError, ValueError):
            return gateway_error(
                message="Payload phân quyền trong token không hợp lệ",
                error_code="INVALID_TOKEN_PAYLOAD",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if policy.required_prime and (user_perm % policy.required_prime != 0):
            return gateway_error(
                message="Bạn không có quyền thực hiện thao tác này",
                error_code="PERMISSION_DENIED",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    # Bước 4: Làm sạch header chống giả mạo và gắn định danh tin cậy
    forward_headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in STRIP_REQUEST_HEADERS
    }
    if jwt_payload is not None:
        forward_headers["X-User-Id"] = str(jwt_payload["sub"])
        forward_headers["X-User-Perm"] = str(jwt_payload["perm_product"])
        forward_headers["X-User-Role"] = str(jwt_payload.get("role_id", ""))

    # Bước 5: Chuyển tiếp request sang microservice đích
    target_base = settings.service_urls[policy.service_key]
    target_url = f"{target_base}{path}"
    body = await request.body()

    try:
        upstream_resp = await client.request(
            method=request.method,
            url=target_url,
            params=request.query_params,
            headers=forward_headers,
            content=body,
        )
    except httpx.TimeoutException:
        return gateway_error(
            message=f"Dịch vụ {policy.service_key} phản hồi quá thời gian quy định",
            error_code="GATEWAY_TIMEOUT",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        )
    except httpx.RequestError:
        return gateway_error(
            message=f"Dịch vụ {policy.service_key} hiện không khả dụng",
            error_code="SERVICE_UNAVAILABLE",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    response_headers = {
        k: v
        for k, v in upstream_resp.headers.items()
        if k.lower() not in STRIP_RESPONSE_HEADERS
    }
    return Response(
        content=upstream_resp.content,
        status_code=upstream_resp.status_code,
        headers=response_headers,
        media_type=upstream_resp.headers.get("content-type"),
    )