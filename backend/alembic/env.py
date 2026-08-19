from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

from config import settings
from models import Base


# ==========================================================
# Alembic Config
# ==========================================================

config = context.config


# ==========================================================
# Logging
# ==========================================================

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# ==========================================================
# Metadata
# ==========================================================

target_metadata = Base.metadata


# ==========================================================
# Database URL
# ==========================================================

database_url = settings.DATABASE_URL

config.set_main_option(
    "sqlalchemy.url",
    database_url.replace("%", "%%"),
)


# ==========================================================
# Offline Migration
# ==========================================================

def run_migrations_offline() -> None:
    """
    Run migrations without creating a DB connection.
    """

    url = config.get_main_option(
        "sqlalchemy.url"
    )

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={
            "paramstyle": "named"
        },
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():

        context.run_migrations()


# ==========================================================
# Online Migration
# ==========================================================

def run_migrations_online() -> None:
    """
    Run migrations using a live database connection.
    """

    configuration = config.get_section(
        config.config_ini_section,
        {},
    )

    configuration[
        "sqlalchemy.url"
    ] = settings.alembic_db_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():

            context.run_migrations()


# ==========================================================
# Run
# ==========================================================

if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()