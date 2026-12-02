from fastapi import APIRouter
from api.routes import generate, project, vite_preview


api_router = APIRouter()

api_router.include_router(generate.router, tags=['generate'])
api_router.include_router(project.router, tags=['project'])
api_router.include_router(vite_preview.router, tags=['vite-preview'])
