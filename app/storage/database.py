"""
Database setup — creates async SQLite engine, session factory,
and initializes all tables on first run.
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import event
from app.storage.models import Base
from app.config import get_settings

settings = get_settings()

# ── Convert sqlite:/// → sqlite+aiosqlite:/// for async support ──
_db_url = settings.database_url.replace(
    "sqlite:///", "sqlite+aiosqlite:///"
)

# ── Create async engine ──
engine = create_async_engine(
    _db_url,
    echo=False,          # set True to log all SQL queries (useful for debugging)
    future=True,
    connect_args={"check_same_thread": False},
)

# ── Session factory ──
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def init_db():
    """
    Create all tables if they don't exist.
    Called once when the FastAPI app starts.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    """
    FastAPI dependency — provides a DB session per request.
    Usage in route:
        async def my_route(db: AsyncSession = Depends(get_db)):
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_session() -> AsyncSession:
    """
    Direct session getter — used outside of FastAPI request context
    (e.g. background tasks, pipeline workers).
    Caller must close manually.
    """
    return AsyncSessionLocal()