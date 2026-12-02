from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from app.config import settings
from app.proxy import forward_request
from app.openapi_aggregator import setup_aggregated_openapi

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=settings.PROXY_TIMEOUT_SECONDS)
    yield
    await app.state.http_client.aclose()


app = FastAPI(
    title="Laptop SOA - API Gateway",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
def health_check():
    return JSONResponse(
        status_code=200,
        content={
            "success": True,
            "message": "API Gateway is healthy",
            "data": {"status": "healthy", "service": "api-gateway"},
        },
    )


# BẮT BUỘC đặt expose("/metrics") TRƯỚC catch-all route /{full_path:path}
Instrumentator(
    should_group_status_codes=False,
    excluded_handlers=["/metrics", "/health"],
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.api_route(
    "/{full_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
async def gateway_proxy(request: Request, full_path: str):
    return await forward_request(request, app.state.http_client)

setup_aggregated_openapi(app)