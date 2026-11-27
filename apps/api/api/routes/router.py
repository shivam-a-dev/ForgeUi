from fastapi import APIRouter
from api.routes import generate, project


api_router = APIRouter()

api_router.include_router(generate.router, tags=['generate'])
api_router.include_router(project.router, tags=['project'])
