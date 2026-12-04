from alembic import context
from sqlalchemy import create_engine

from src.db import Base
from src.settings import Settings

url = Settings().database_url
engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
