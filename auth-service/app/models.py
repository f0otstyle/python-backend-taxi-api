from sqlalchemy import String, UniqueConstraint

from base import Base, str_256
from sqlalchemy.orm import mapped_column, Mapped


class AuthORM(Base):
    """ORM-модель пользователя (таблица users): имя и хэш пароля."""
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # У пользователей из старой схемы email отсутствует.
    email: Mapped[str | None] = mapped_column(String(256))
    name: Mapped[str_256] = mapped_column(nullable=False)
    hash_password: Mapped[str_256] = mapped_column(nullable=False)
