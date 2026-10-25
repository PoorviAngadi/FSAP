from sqlalchemy import JSON
from sqlalchemy.types import TypeDecorator

EMBEDDING_DIM = 384


class Embedding(TypeDecorator):
    """pgvector column on PostgreSQL, JSON list elsewhere (SQLite for tests)."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(EMBEDDING_DIM))
        return dialect.type_descriptor(JSON())
