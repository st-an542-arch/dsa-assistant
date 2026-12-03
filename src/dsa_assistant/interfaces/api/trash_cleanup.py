"""Окончательное удаление диалогов, пролежавших в корзине сутки."""

import asyncio

from dsa_assistant.application.chat.dto import PurgeTrashCommand
from dsa_assistant.application.chat.trash import purge_cutoff
from dsa_assistant.application.chat.use_cases import PurgeTrash
from dsa_assistant.domain.common.time import utc_now
from dsa_assistant.infra.logging import get_logger

logger = get_logger(__name__)

CLEANUP_INTERVAL_SECONDS = 3600.0


async def cleanup_trash_periodically(purge: PurgeTrash) -> None:
    """Раз в час удаляет диалоги, которые пролежали в корзине больше суток."""
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
        try:
            removed = await purge(PurgeTrashCommand(before=purge_cutoff(utc_now())))
            if removed:
                logger.info("Корзина очищена: удалено диалогов %s", removed)
        except Exception:
            logger.exception("Не удалось очистить корзину")
