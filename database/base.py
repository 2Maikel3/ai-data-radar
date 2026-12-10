from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from database import models  # noqa: F401
