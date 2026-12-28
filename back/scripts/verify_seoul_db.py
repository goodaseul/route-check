"""Read-only connection check for the Seoul Supabase project. Run from back/."""
import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

PROJECT = "tpnfcxbmqpolpkywmusw"


def is_seoul_project(url):
    host = url.host or ""
    return (
        host == f"db.{PROJECT}.supabase.co"
        or (
            host.endswith("-ap-northeast-2.pooler.supabase.com")
            and (url.username or "").endswith("." + PROJECT)
        )
    )


def main():
    # Explicitly use the repository .env, never an inherited or legacy DIRECT_URL.
    raw = dotenv_values(Path(__file__).resolve().parents[2] / ".env").get("DATABASE_URL")
    if not raw:
        raise SystemExit("DATABASE_URL is missing in the repository .env.")
    try:
        url = make_url(raw.strip())
    except Exception:
        raise SystemExit("Invalid DATABASE_URL format.") from None
    if (url.drivername not in {"postgres", "postgresql", "postgresql+psycopg2"}
            or not is_seoul_project(url) or {"host", "hostaddr", "service"} & url.query.keys()):
        raise SystemExit("Seoul project mismatch. No connection attempted.")
    if url.query.get("sslmode", "require") not in {"require", "verify-ca", "verify-full"}:
        raise SystemExit("Set sslmode=require or stronger.")
    os.environ["APP_ENV"] = "staging"
    os.environ["DATABASE_URL"] = raw.strip()
    os.environ["PGSSLMODE"] = "require"
    try:
        from db.database import engine
        from db.initialize import prepare_tables
        from db.models import ROUTECHECK_TABLES

        prepare_tables(engine)
        for table in ROUTECHECK_TABLES:
            print(f"OK public.{table.name} ({len(table.columns)} mapped columns)")
    except Exception as exc:
        raise SystemExit(f"Seoul database check failed ({type(exc).__name__}).") from None


if __name__ == "__main__":
    main()
