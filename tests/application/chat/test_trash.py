"""Правила хранения диалогов в корзине."""

from datetime import UTC, datetime, timedelta

from dsa_assistant.application.chat.trash import TRASH_TTL, purge_cutoff


def test_trash_keeps_chats_for_one_day() -> None:
    assert TRASH_TTL == timedelta(hours=24)


def test_purge_cutoff_is_one_day_before_moment() -> None:
    moment = datetime(2026, 12, 3, 18, 30, tzinfo=UTC)

    assert purge_cutoff(moment) == datetime(2026, 12, 2, 18, 30, tzinfo=UTC)
