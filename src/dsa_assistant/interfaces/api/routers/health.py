"""Проверки работоспособности API: liveness и readiness."""

from fastapi import APIRouter, Response

from dsa_assistant.infra.logging import get_logger
from dsa_assistant.interfaces.api.deps import ContainerDep
from dsa_assistant.interfaces.api.schemas import ReadinessResponse

router = APIRouter(tags=["health"])

logger = get_logger(__name__)


@router.get("/health")
async def health() -> dict[str, str]:
    """Возвращает статус приложения без обращения к зависимостям."""
    return {"status": "ok"}


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
)
async def readiness(response: Response, container: ContainerDep) -> ReadinessResponse:
    """Проверяет доступность базы данных."""
    try:
        await container.db_ping()
    except Exception:
        logger.exception("Проверка готовности базы данных не удалась")
        response.status_code = 503
        return ReadinessResponse(status="unavailable", checks={"database": "error"})
    return ReadinessResponse(status="ok", checks={"database": "ok"})
