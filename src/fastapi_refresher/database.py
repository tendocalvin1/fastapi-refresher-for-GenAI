# Database file for FastAPI.
#from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from fastapi_refresher.config import settings



# connection to the database
engine = create_async_engine(settings.database_url)

# This is used for creating database sessions
# a session is like a transaction with the database
AsyncsessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

async def get_db():
    async with AsyncsessionLocal() as session:
        yield session