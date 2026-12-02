import asyncio
import copy
import os
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse

PUBLIC_ENDPOINTS = {
    ("GET", "/health"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/register"),
    ("GET", "/api/v1/payments/vnpay-return"),
    ("GET", "/api/v1/payments/vnpay-ipn"),
    ("POST", "/api/v1/deliveries/ghn-webhook"),
}


def _get_service_sources() -> list[tuple[str, str]]:
    return [
        ("Auth", os.getenv("AUTH_SERVICE_URL", "http://auth-service:8001")),
        ("Product", os.getenv("PRODUCT_SERVICE_URL", "http://product-service:8002")),
        ("Order", os.getenv("ORDER_SERVICE_URL", "http://order-service:8003")),
        ("Payment", os.getenv("PAYMENT_SERVICE_URL", "http://payment-service:8004")),
        ("Delivery", os.getenv("DELIVERY_SERVICE_URL", "http://delivery-service:8005")),
    ]


def _rewrite_refs(obj: Any, prefix: str) -> Any:
    """Gắn tiền tố service vào $ref để tránh trùng tên schema giữa 5 microservices."""
    if isinstance(obj, dict):
        rewritten = {}
        for key, value in obj.items():
            if (
                key == "$ref"
                and isinstance(value, str)
                and value.startswith("#/components/schemas/")
            ):
                schema_name = value.split("#/components/schemas/", 1)[1]
                rewritten[key] = f"#/components/schemas/{prefix}_{schema_name}"
            else:
                rewritten[key] = _rewrite_refs(value, prefix)
        return rewritten
    if isinstance(obj, list):
        return [_rewrite_refs(item, prefix) for item in obj]
    return obj


async def _fetch_service_openapi(
    client: httpx.AsyncClient, prefix: str, base_url: str
) -> tuple[str, dict[str, Any] | None]:
    try:
        resp = await client.get(f"{base_url.rstrip('/')}/openapi.json")
        if resp.status_code == 200:
            return prefix, resp.json()
    except Exception:
        pass
    return prefix, None


def setup_aggregated_openapi(app: FastAPI) -> None:
    """Gộp OpenAPI từ 5 microservices và thêm nút ổ khóa Authorize (JWT Bearer)."""
    app.router.routes = [
        route for route in app.router.routes if getattr(route, "path", None) != "/openapi.json"
    ]

    @app.get("/openapi.json", include_in_schema=False)
    async def aggregated_openapi():
        base_schema = copy.deepcopy(app.openapi())
        paths = base_schema.setdefault("paths", {})
        components = base_schema.setdefault("components", {})
        schemas = components.setdefault("schemas", {})
        security_schemes = components.setdefault("securitySchemes", {})

        security_schemes["BearerAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Dán chuỗi access_token lấy từ POST /api/v1/auth/login (không cần gõ chữ Bearer).",
        }

        async with httpx.AsyncClient(timeout=3.0) as client:
            results = await asyncio.gather(
                *[
                    _fetch_service_openapi(client, prefix, url)
                    for prefix, url in _get_service_sources()
                ]
            )

        for prefix, svc_schema in results:
            if not isinstance(svc_schema, dict):
                continue

            svc_schemas = svc_schema.get("components", {}).get("schemas", {})
            for name, definition in svc_schemas.items():
                schemas[f"{prefix}_{name}"] = _rewrite_refs(definition, prefix)

            svc_paths = svc_schema.get("paths", {})
            for path, methods in svc_paths.items():
                # Ẩn tuyệt đối toàn bộ API nội bộ và endpoint kỹ thuật khỏi Swagger Gateway
                if path.startswith("/internal") or path in ("/health", "/metrics"):
                    continue

                rewritten_methods = _rewrite_refs(methods, prefix)
                path_entry = paths.setdefault(path, {})

                for method_name, operation in rewritten_methods.items():
                    if not isinstance(operation, dict):
                        path_entry[method_name] = operation
                        continue

                    if not operation.get("tags"):
                        operation["tags"] = [prefix]

                    if (method_name.upper(), path) in PUBLIC_ENDPOINTS:
                        operation["security"] = []
                    else:
                        operation["security"] = [{"BearerAuth": []}]

                    path_entry[method_name] = operation

        if "/health" in paths and "get" in paths["/health"]:
            paths["/health"]["get"]["security"] = []

        return JSONResponse(content=base_schema)

    # Đẩy /openapi.json lên đầu danh sách route để không bị proxy catch-all chặn
    openapi_route = app.router.routes.pop()
    app.router.routes.insert(0, openapi_route)