"""HTTP API приложения."""

from typing import TYPE_CHECKING

from dsa_assistant.interfaces.api.container import Container, build_container

if TYPE_CHECKING:
    from dsa_assistant.interfaces.api.app import create_app

__all__ = [
    "Container",
    "build_container",
    "create_app",
]


def __getattr__(name: str) -> object:
    """Лениво загружает точку сборки приложения без побочных эффектов."""
    if name == "create_app":
        from dsa_assistant.interfaces.api.app import create_app

        return create_app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
