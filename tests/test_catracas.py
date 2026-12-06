"""Testes do cadastro de catracas (POST /v1/administradores/catracas).

Usa apenas dados fictícios e nunca acessa a internet.
"""
from unittest.mock import Mock

import pytest

from app.db import get_db_connection
from app.services import suap
from app.services.catracaService import buscar_por_id

URL = "/v1/administradores/catracas"
URL_VALIDAR = "/v1/acessos/validar"
ADMIN = "1000001"          # administrador inicial (conftest)
ALUNO = "202410000001"     # autentica no SUAP, mas não é administrador
SENHA_VALIDA = "senha-segura-teste"
TOKEN_SERVICO = "token-servico-de-teste"

LIMITE_MATRICULA = 5
LIMITE_IP = 20


@pytest.fixture
def autenticar(monkeypatch):
    """SUAP falso: só a SENHA_VALIDA autentica. Conta as chamadas."""

    def simular(matricula, senha, config):
        if senha != SENHA_VALIDA:
            raise suap.SuapErro(
                "autenticacao_recusada", "Credenciais inválidas", status_suap=401
            )
        return {"access": f"token-{matricula}", "refresh": "refresh-de-teste"}

    mock = Mock(side_effect=simular)
    monkeypatch.setattr(suap, "autenticar", mock)
    return mock


def cadastrar(client, **alteracoes):
    corpo = {
        "matricula": ADMIN,
        "senha": SENHA_VALIDA,
        "nome": "Entrada Principal",
        "campus": "Guarabira",
    }
    corpo.update(alteracoes)
    return client.post(URL, json=corpo)


def contar_catracas():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS total FROM catracas")
        return cursor.fetchone()["total"]
    finally:
        conn.close()


def ler_historico():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM historico_acessos ORDER BY id")
        return cursor.fetchall()
    finally:
        conn.close()


# CADASTRO

def test_administrador_cadastra_catraca(client, autenticar):
    r = cadastrar(client, nome="  Entrada Principal ", campus=" Guarabira  ")

    assert r.status_code == 201
    catraca = r.get_json()["catraca"]
    assert set(catraca) == {"id", "nome", "campus"}
    assert isinstance(catraca["id"], int) and catraca["id"] > 1  # o 1 é do conftest
    assert catraca["nome"] == "Entrada Principal"
    assert catraca["campus"] == "Guarabira"

    gravada = buscar_por_id(catraca["id"])
    assert gravada.nome == "Entrada Principal"
    assert gravada.campus == "Guarabira"
    assert contar_catracas() == 2
    assert autenticar.call_count == 1
    assert autenticar.call_args.args[:2] == (ADMIN, SENHA_VALIDA)


def test_resposta_do_cadastro_nao_expoe_senha(client, autenticar):
    r = cadastrar(client)
    assert SENHA_VALIDA not in r.get_data(as_text=True)


def test_outro_administrador_tambem_cadastra(client, autenticar):
    # Um segundo administrador (aluno) cadastrado direto na tabela.
    conn = get_db_connection()
    try:
        conn.cursor().execute(
            "INSERT INTO administradores (matricula, criado_por) VALUES (%s, %s)",
            (ALUNO, "teste"),
        )
        conn.commit()
    finally:
        conn.close()

    r = cadastrar(client, matricula=ALUNO)

    assert r.status_code == 201
    assert contar_catracas() == 2


def test_nao_administrador_recebe_403(client, autenticar):
    r = cadastrar(client, matricula=ALUNO)

    assert r.status_code == 403
    assert r.get_json()["erro"] == "acesso_negado"
    assert contar_catracas() == 1  # só a do conftest
    assert autenticar.call_count == 1  # autenticou, mas não tem permissão


def test_senha_invalida_recebe_401(client, autenticar):
    r = cadastrar(client, senha="senha-errada")

    assert r.status_code == 401
    assert r.get_json()["erro"] == "credenciais_invalidas"
    assert contar_catracas() == 1
    assert "senha-errada" not in r.get_data(as_text=True)


@pytest.mark.parametrize(
    "alteracoes",
    [
        {"nome": None},
        {"nome": ""},
        {"nome": "   "},
        {"nome": 123},
        {"campus": None},
        {"campus": ""},
        {"campus": "   "},
        {"campus": ["Guarabira"]},
    ],
)
def test_nome_ou_campus_invalidos_recebem_400(client, autenticar, alteracoes):
    r = cadastrar(client, **alteracoes)

    assert r.status_code == 400
    assert r.get_json()["erro"] == "dados_invalidos"
    assert contar_catracas() == 1
    autenticar.assert_not_called()


@pytest.mark.parametrize("campo", ["nome", "campus"])
def test_nome_ou_campus_ausentes_recebem_400(client, autenticar, campo):
    corpo = {
        "matricula": ADMIN,
        "senha": SENHA_VALIDA,
        "nome": "Entrada Principal",
        "campus": "Guarabira",
    }
    del corpo[campo]

    r = client.post(URL, json=corpo)

    assert r.status_code == 400
    assert r.get_json()["erro"] == "dados_invalidos"
    assert contar_catracas() == 1
    autenticar.assert_not_called()


@pytest.mark.parametrize(
    "alteracoes",
    [
        {"matricula": "123"},
        {"matricula": 1000001},
        {"matricula": None},
        {"senha": ""},
        {"senha": "   "},
        {"senha": None},
        {"senha": 123},
    ],
)
def test_credenciais_mal_formadas_recebem_400(client, autenticar, alteracoes):
    r = cadastrar(client, **alteracoes)

    assert r.status_code == 400
    assert r.get_json()["erro"] == "credenciais_invalidas"
    assert contar_catracas() == 1
    autenticar.assert_not_called()


def test_corpo_que_nao_e_objeto_recebe_400(client, autenticar):
    r = client.post(URL, data="texto", content_type="text/plain")

    assert r.status_code == 400
    assert r.get_json()["erro"] == "corpo_invalido"
    autenticar.assert_not_called()


@pytest.mark.parametrize(
    "status_suap, esperado, erro",
    [
        (403, 403, "acesso_negado"),
        (500, 503, "falha_suap"),
        (None, 503, "falha_suap"),  # timeout / erro de conexão
    ],
)
def test_falhas_do_suap_no_cadastro(client, monkeypatch, status_suap, esperado, erro):
    monkeypatch.setattr(
        suap, "autenticar",
        Mock(side_effect=suap.SuapErro("falha", "mensagem", status_suap=status_suap)),
    )

    r = cadastrar(client)

    assert r.status_code == esperado
    assert r.get_json()["erro"] == erro
    assert contar_catracas() == 1


# LIMITE DE TENTATIVAS

def configurar_limites(client):
    limiter = client.application.extensions["login_limiter"]
    limiter.limite_matricula = LIMITE_MATRICULA
    limiter.limite_ip = LIMITE_IP


def test_limite_de_tentativas_retorna_429_sem_chamar_o_suap(client, autenticar):
    configurar_limites(client)

    for _ in range(LIMITE_MATRICULA):
        assert cadastrar(client, senha="senha-errada").status_code == 401

    r = cadastrar(client, senha="senha-errada")

    assert r.status_code == 429
    assert r.get_json()["erro"] == "limite_tentativas"
    assert int(r.headers["Retry-After"]) >= 1
    assert r.headers["Cache-Control"] == "no-store"
    assert autenticar.call_count == LIMITE_MATRICULA  # a 6ª nem chegou ao SUAP


def test_limite_bloqueia_ate_com_a_senha_correta(client, autenticar):
    configurar_limites(client)
    for _ in range(LIMITE_MATRICULA):
        cadastrar(client, senha="senha-errada")

    r = cadastrar(client)  # senha correta, mas o limite já foi atingido

    assert r.status_code == 429
    assert contar_catracas() == 1
    assert autenticar.call_count == LIMITE_MATRICULA


def test_corpo_invalido_consome_o_limite_por_ip(client, autenticar):
    configurar_limites(client)

    for _ in range(LIMITE_IP):
        assert client.post(URL, data="texto").status_code == 400

    r = client.post(URL, data="texto")

    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    autenticar.assert_not_called()


# USO DA CATRACA CADASTRADA EM /v1/acessos/validar

@pytest.fixture
def suap_acesso(monkeypatch):
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: TOKEN_SERVICO)
    monkeypatch.setattr(
        suap, "buscar_aluno",
        lambda *a, **k: {"matricula": ALUNO, "situacao": "Matriculado", "curso_nome": "CURSO"},
    )


def test_catraca_cadastrada_libera_e_grava_o_campus(client, autenticar, suap_acesso):
    criada = cadastrar(client, nome="Portaria Sul", campus="Campus Sul").get_json()["catraca"]

    r = client.post(URL_VALIDAR, json={"matricula": ALUNO, "catraca_id": str(criada["id"])})

    assert r.status_code == 200
    assert r.get_json() == {"autorizado": True}
    linha = ler_historico()[-1]
    assert linha["catraca_id"] == criada["id"]
    assert linha["catraca"] == "Portaria Sul"
    assert linha["campus"] == "Campus Sul"
    assert linha["tipo_usuario"] == "aluno"
    assert linha["resultado"] == "Liberado"


def test_catraca_nao_cadastrada_da_403_e_nao_grava_campus(client, suap_acesso):
    r = client.post(URL_VALIDAR, json={"matricula": ALUNO, "catraca_id": "999"})

    assert r.status_code == 403
    assert r.get_json()["erro"] == "catraca_nao_cadastrada"
    linhas = ler_historico()
    assert len(linhas) == 1
    assert linhas[0]["catraca_id"] is None
    assert linhas[0]["campus"] is None
    assert linhas[0]["resultado"] == "Negado"
    assert linhas[0]["detalhes_erro"] == "catraca_nao_cadastrada"
