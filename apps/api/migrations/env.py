"""Alembic environment. The database URL comes from app settings (DATABASE_URL), never alembic.ini."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from clinicflow_api.core.config import get_settings
from clinicflow_api.db import to_sqlalchemy_url
from clinicflow_api.models import Base

config = context.config
if config.config_file_name is not None:
    # Keep app loggers enabled when migrations run in-process (e.g. from the test suite).
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Import model modules in clinicflow_api.models so autogenerate sees them.
target_metadata = Base.metadata
database_url = to_sqlalchemy_url(get_settings().database_url)


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(database_url, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
