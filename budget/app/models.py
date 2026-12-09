from sqlalchemy import Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Department(Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    budget: Mapped[float] = mapped_column(Numeric(12, 2))
    spent: Mapped[float] = mapped_column(Numeric(12, 2), default=0)