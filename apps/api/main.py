# main.py
import socket

# Prefer IPv4 to prevent hanging/timeouts on broken IPv6 routes to Cloudflare/APIs
_orig_getaddrinfo = socket.getaddrinfo

def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if family == 0 or family == socket.AF_UNSPEC:
        family = socket.AF_INET
    return _orig_getaddrinfo(host, port, family, type, proto, flags)

socket.getaddrinfo = _ipv4_getaddrinfo

import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes.router import api_router
from graph import close_graph_pool
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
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


# Configure CORS for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, change to your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router=api_router, prefix='/api/v1')

if __name__ == "__main__":
    uvicorn.run("main:app", host="[IP_ADDRESS]", port=8000, reload=True)