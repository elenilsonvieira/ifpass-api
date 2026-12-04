import os
from urllib.parse import urlparse, urlunparse

import psycopg2
import pytest

from app.__init__ import create_app
from app.config import Config
from app.db import get_db_connection, init_db


def _gerar_url_banco_teste():
    url_base = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL") or Config.DATABASE_URL
    parsed = urlparse(url_base)
    nome_banco = parsed.path.lstrip("/") or "ifpass"
    if not nome_banco.endswith("_test"):
        nome_banco = f"{nome_banco}_test"
    return urlunparse(parsed._replace(path=f"/{nome_banco}"))


@pytest.fixture(scope="session", autouse=True)
def preparar_banco_teste():
    """Cria o banco de testes no PostgreSQL uma única vez por execução do pytest."""
    url_teste = _gerar_url_banco_teste()
    parsed = urlparse(url_teste)
    nome_banco_teste = parsed.path.lstrip("/")
    url_admin = urlunparse(parsed._replace(path="/postgres"))

    conn = psycopg2.connect(url_admin)
    conn.autocommit = True
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nome_banco_teste,))
        if not cursor.fetchone():
            cursor.execute(f'CREATE DATABASE "{nome_banco_teste}"')
    finally:
        conn.close()

    os.environ["DATABASE_URL"] = url_teste
    init_db()
    return url_teste


@pytest.fixture(autouse=True)
def limpar_tabelas_teste(preparar_banco_teste, monkeypatch):
    """Garante banco limpo a cada teste, sem tocar no banco principal."""
    monkeypatch.setenv("DATABASE_URL", preparar_banco_teste)
    monkeypatch.setattr(Config, "DATABASE_URL", preparar_banco_teste)
    monkeypatch.setenv("ADMIN_INICIAL", "1000001")
    monkeypatch.setattr(Config, "ADMIN_INICIAL", "1000001")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "TRUNCATE TABLE historico_acessos, limites_login, administradores RESTART IDENTITY"
        )
        conn.commit()
    finally:
        conn.close()

@pytest.fixture
def client():
    app = create_app()
    
    app.config.update(TESTING=True)

    with app.test_client() as cliente:
        yield cliente