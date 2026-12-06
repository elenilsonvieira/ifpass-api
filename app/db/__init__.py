"""Acesso ao PostgreSQL: conexão (connection) e criação das tabelas (schema)."""

from app.db.connection import get_db_connection
from app.db.schema import init_db

__all__ = ["get_db_connection", "init_db"]
