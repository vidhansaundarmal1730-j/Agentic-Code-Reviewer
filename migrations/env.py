from logging.config import fileConfig

from alembic import context

from app.config import get_settings
from app.database import models  # noqa: F401
from app.database.session import Base, engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Model import registers Review and Finding with Base.metadata.
target_metadata = Base.metadata

# Load the database URL securely from application settings.
database_url = get_settings().database_url.get_secret_value()


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using the SQLAlchemy engine."""

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
