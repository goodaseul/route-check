import os
import logging
from dotenv import load_dotenv
from core.logging_safety import install_secret_redaction
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, sessionmaker

logger = logging.getLogger(__name__)

# Load environment variables from .env
load_dotenv()
install_secret_redaction()

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
IS_LOCAL_ENV = APP_ENV in {"development", "dev", "local", "test"}


def create_postgres_engine(url: str):
    # Supavisor의 트랜잭션 풀과 프로세스 내부 연결 풀을 중첩하지 않는다.
    transaction_pooler = make_url(url).port == 6543
    pool_options = {"poolclass": NullPool} if transaction_pooler else {"pool_pre_ping": True}
    return create_engine(
        url,
        connect_args={"connect_timeout": 5},
        execution_options={"schema_translate_map": {None: "public"}},
        **pool_options,
    )


if IS_LOCAL_ENV:
    # 개발/테스트 환경에서는 외부 DB 상태와 무관하게 로컬 SQLite를 사용한다.
    current_dir = os.path.dirname(os.path.abspath(__file__))
    sqlite_path = os.path.abspath(os.path.join(current_dir, "../data/route_check.db"))
    DATABASE_URL = f"sqlite:///{sqlite_path}"
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
    logger.info("Database environment=%s: using SQLite at %s", APP_ENV, sqlite_path)
else:
    # staging/production 환경에서는 Supabase 연결을 필수로 한다.
    # 운영 중 로컬 SQLite로 조용히 전환되면 서버마다 캐시가 분리되므로 실패시 즉시 중단한다.
    DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
    if not DATABASE_URL:
        raise RuntimeError(f"DATABASE_URL is required when APP_ENV={APP_ENV}.")
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    if not DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
        raise RuntimeError(
            f"PostgreSQL DATABASE_URL is required when APP_ENV={APP_ENV}."
        )

    # SQLAlchemy 버전에 관계없이 requirements.txt에 설치한 드라이버를 사용한다.
    if DATABASE_URL.startswith("postgresql://"):
        DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
    engine = create_postgres_engine(DATABASE_URL)
    try:
        with engine.connect():
            pass
    except Exception as exc:
        logger.error("Supabase PostgreSQL connection failed in %s.", APP_ENV)
        raise RuntimeError("Unable to connect to Supabase PostgreSQL.") from None
    logger.info("Database environment=%s: connected to Supabase PostgreSQL", APP_ENV)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
