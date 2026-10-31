"""Доменные исключения: ошибки бизнес-правил, не зависящие от транспорта и БД."""


class DomainError(Exception):
    """Базовая ошибка домена."""


class ValidationError(DomainError):
    """Нарушено правило или инвариант предметной области."""


class NotFoundError(DomainError):
    """Запрошенная доменная сущность не найдена."""


class ConflictError(DomainError):
    """Операция конфликтует с текущим состоянием (например, занятый логин)."""


class PermissionDeniedError(DomainError):
    """У пользователя нет прав на выполнение операции."""
