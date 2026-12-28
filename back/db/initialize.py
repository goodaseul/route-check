from sqlalchemy import select
from sqlalchemy.engine import Engine

from db.database import Base
from db.models import ROUTECHECK_TABLES


def prepare_tables(engine: Engine) -> None:
    """Create only local SQLite tables. Shared PostgreSQL is provisioned separately."""
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine, tables=ROUTECHECK_TABLES)
        return

    if engine.dialect.name != "postgresql":
        raise RuntimeError("Unsupported database for Route-check.")

    with engine.connect() as connection:
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        for table in ROUTECHECK_TABLES:
            # Resolve every mapped column and SELECT permission without retrieving records.
            connection.execute(select(table).limit(0)).close()
