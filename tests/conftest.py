import os
from urllib.parse import urlparse, urlunparse

import psycopg2
import pytest

from app.__init__ import create_app
from app.config import Config
from app.db import get_db_connection, init_db


# Chave fictícia configurada em todos os testes.
CHAVE_TESTE = "chave-teste-catraca"

# Catraca cadastrada antes de cada teste (a catraca agora é um id numérico no banco).
CATRACA_TESTE = {"id": 1, "nome": "Portaria Guarabira", "campus": "Guarabira"}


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

    # O banco de testes termina em "_test" e só serve para os testes. As tabelas
    # são recriadas porque o init_db() não atualiza esquemas de versões antigas
    # (ex.: catraca_id como TEXT), o que faria os testes falharem.
    assert nome_banco_teste.endswith("_test")
    conn = psycopg2.connect(url_teste)
    conn.autocommit = True
    try:
        conn.cursor().execute(
            "DROP TABLE IF EXISTS historico_acessos, limites_login, "
            "administradores, catracas CASCADE"
        )
    finally:
        conn.close()

    os.environ["DATABASE_URL"] = url_teste
    init_db()
    return url_teste


@pytest.fixture(autouse=True)
def limpar_tabelas_teste(preparar_banco_teste, monkeypatch):
    """Garante banco limpo a cada teste, sem tocar no banco principal."""
    monkeypatch.setenv("CHAVE_ACESSO_CATRACA", CHAVE_TESTE)
    monkeypatch.setattr(Config, "CHAVE_ACESSO_CATRACA", CHAVE_TESTE)
    monkeypatch.setenv("DATABASE_URL", preparar_banco_teste)
    monkeypatch.setattr(Config, "DATABASE_URL", preparar_banco_teste)
    monkeypatch.setenv("ADMIN_INICIAL", "1000001")
    monkeypatch.setattr(Config, "ADMIN_INICIAL", "1000001")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "TRUNCATE TABLE historico_acessos, limites_login, administradores, catracas "
            "RESTART IDENTITY CASCADE"
        )
        # Com o RESTART IDENTITY, a primeira catraca criada sempre recebe o id 1.
        cursor.execute(
            "INSERT INTO catracas (nome, campus) VALUES (%s, %s) RETURNING id",
            (CATRACA_TESTE["nome"], CATRACA_TESTE["campus"]),
        )
        assert cursor.fetchone()["id"] == CATRACA_TESTE["id"]
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def catraca_teste():
    """Dados da catraca cadastrada antes de cada teste (id 1)."""
    return dict(CATRACA_TESTE)


@pytest.fixture
def criar_cliente():
    """Fábrica de clientes que já enviam o cabeçalho com a chave da catraca."""
    def criar(config=Config):
        cliente = create_app(config).test_client()
        cliente.environ_base["HTTP_X_CHAVE_ACESSO_CATRACA"] = CHAVE_TESTE
        return cliente

    return criar


@pytest.fixture
def client(criar_cliente):
    with criar_cliente() as cliente:
        cliente.application.config.update(TESTING=True)
        yield cliente
