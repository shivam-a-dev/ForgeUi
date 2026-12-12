from fastapi import APIRouter
from api.routes import auth, generate, github, mcp, project, share, vite_preview


api_router = APIRouter()

api_router.include_router(auth.router, tags=['auth'])
api_router.include_router(generate.router, tags=['generate'])
api_router.include_router(github.router, tags=['github'])
api_router.include_router(mcp.router, tags=['mcp'])
api_router.include_router(project.router, tags=['project'])
api_router.include_router(share.router, tags=['share'])
api_router.include_router(vite_preview.router, tags=['vite-preview'])
