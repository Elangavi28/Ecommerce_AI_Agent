import os
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

load_dotenv()


def _prepare_async_db_url(raw_url: str) -> tuple[str, dict]:
    """Normalize PostgreSQL URL for asyncpg and map sslmode query params to connect_args."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    connect_args = {}
    parsed = urlparse(url)
    if parsed.query:
        qs = parse_qs(parsed.query)
        ssl_vals = qs.pop("sslmode", None)
        qs.pop("channel_binding", None)
        if ssl_vals and ssl_vals[0] in ("require", "verify-ca", "verify-full"):
            connect_args["ssl"] = "require"
        new_query = urlencode(qs, doseq=True)
        url = urlunparse(parsed._replace(query=new_query))
    return url, connect_args


_raw_async_url = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:Elangavi28@localhost:5432/ecommerce"
)
DATABASE_URL, _async_connect_args = _prepare_async_db_url(_raw_async_url)

DATABASE_URL_SYNC = os.getenv(
    "DATABASE_URL_SYNC",
    "postgresql+psycopg2://postgres:Elangavi28@localhost:5432/ecommerce"
)
if DATABASE_URL_SYNC.startswith("postgres://"):
    DATABASE_URL_SYNC = DATABASE_URL_SYNC.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL_SYNC.startswith("postgresql://"):
    DATABASE_URL_SYNC = DATABASE_URL_SYNC.replace("postgresql://", "postgresql+psycopg2://", 1)

# Async Engine and Session with NullPool to be event-loop safe
async_engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    poolclass=NullPool,
    connect_args=_async_connect_args,
)
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)

# Sync Engine and Session (for seed scripts or synchronous tools if needed)
sync_engine = create_engine(DATABASE_URL_SYNC, echo=False, pool_pre_ping=True)
SyncSessionLocal = sessionmaker(bind=sync_engine, autocommit=False, autoflush=False)

Base = declarative_base()


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


def get_sync_db():
    session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()
