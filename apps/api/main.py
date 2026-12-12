# main.py
import socket

# Prefer IPv4 to prevent hanging/timeouts on broken IPv6 routes to Cloudflare/APIs
_orig_getaddrinfo = socket.getaddrinfo

def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if family == 0 or family == socket.AF_UNSPEC:
        family = socket.AF_INET
    return _orig_getaddrinfo(host, port, family, type, proto, flags)

socket.getaddrinfo = _ipv4_getaddrinfo

import os
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes.router import api_router
from config import get_settings
from graph import close_graph_pool
from services.vite_builder import is_vite_available
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_graph_pool()

# 1. Initialize Limiter (tracks by user's IP address)
limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="ForgeUI API",
    description="Autonomous AI product designer that turns ideas into React UIs.",
    version="0.1.0",
    lifespan=lifespan
)

# 2. Add SlowAPI middleware and exception handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# Configure CORS for frontend communication (explicit origins + optional Vercel preview regex)
cors_kwargs: dict = {
    "allow_origins": settings.cors_origin_list,
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
    "expose_headers": ["Content-Disposition"],
}
if settings.cors_origin_regex:
    cors_kwargs["allow_origin_regex"] = settings.cors_origin_regex

app.add_middleware(CORSMiddleware, **cors_kwargs)


@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "forgeui-api",
        "environment": settings.environment,
        "vite_ready": is_vite_available(),
    }


app.include_router(router=api_router, prefix='/api/v1')

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=settings.environment == "development")