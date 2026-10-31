"""Идентификаторы доменных сущностей.

NewType не создаёт новый тип во время выполнения, но позволяет mypy
не путать идентификаторы разных агрегатов.
"""

from typing import NewType

UserId = NewType("UserId", int)
ChatId = NewType("ChatId", int)
MessageId = NewType("MessageId", int)
