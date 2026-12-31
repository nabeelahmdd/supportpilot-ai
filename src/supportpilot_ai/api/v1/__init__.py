from fastapi import APIRouter

from supportpilot_ai.api.v1.routers import chat_router, tickets_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(tickets_router)
api_router.include_router(chat_router)

__all__ = ["api_router"]
