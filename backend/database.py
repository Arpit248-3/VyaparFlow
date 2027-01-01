from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy.pool import NullPool

from backend.config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    options = {"poolclass": NullPool} if settings.app_env == "production" else {"pool_pre_ping": True}
    engine = create_engine(url, hide_parameters=True, **options)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    return engine


engine = make_engine(settings.database_url.get_secret_value())


def session():
    with Session(engine, expire_on_commit=False) as db:
        yield db
