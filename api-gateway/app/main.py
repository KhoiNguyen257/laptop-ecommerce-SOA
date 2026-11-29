from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.proxy import forward_request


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
    allow_origins=["*"],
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


@app.api_route(
    "/{full_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
async def gateway_proxy(request: Request, full_path: str):
    return await forward_request(request, app.state.http_client)