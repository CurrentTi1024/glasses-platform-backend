"""Explicit deployment migration. No runtime DDL."""
from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
import asyncio
import os
import sqlparse

url=os.environ.get("DATABASE_URL","")
if not url.startswith("postgresql+asyncpg://"):raise RuntimeError("DATABASE_URL PostgreSQL + asyncpg required.")
def run(connection):
    context.configure(connection=connection,transaction_per_migration=True,version_table_schema="public")
    with context.begin_transaction():context.run_migrations()
async def online():
    engine=create_async_engine(url,poolclass=NullPool)
    try:
        async with engine.connect() as connection:await connection.run_sync(run)
    finally:await engine.dispose()
if context.is_offline_mode():
    context.configure(url=url,dialect_name="postgresql",literal_binds=True,version_table_schema="public")
    with context.begin_transaction():context.run_migrations()
else:asyncio.run(online())
