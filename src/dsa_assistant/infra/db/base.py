"""Базовый класс SQLAlchemy и общие настройки моделей."""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Соглашение об именовании ограничений: имена предсказуемы,
# это упрощает автогенерацию миграций Alembic.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Декларативная база: от неё наследуются все ORM-модели."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
