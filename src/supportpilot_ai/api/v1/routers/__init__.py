from supportpilot_ai.api.v1.routers.chat import router as chat_router
from supportpilot_ai.api.v1.routers.tickets import (
    router as tickets_router,
)

__all__ = ["chat_router", "tickets_router"]
