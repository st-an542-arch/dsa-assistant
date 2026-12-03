"""Правила хранения диалогов в корзине."""

from datetime import datetime, timedelta

# Диалог окончательно удаляется через сутки после попадания в корзину.
TRASH_TTL = timedelta(hours=24)


def purge_cutoff(moment: datetime) -> datetime:
    """Момент, раньше которого удалённые диалоги удаляются окончательно."""
    return moment - TRASH_TTL
