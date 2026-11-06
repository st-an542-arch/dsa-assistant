"""HTTP-роутеры API."""

from dsa_assistant.interfaces.api.routers import auth, chats, health, messages, users

__all__ = [
    "auth",
    "chats",
    "health",
    "messages",
    "users",
]
