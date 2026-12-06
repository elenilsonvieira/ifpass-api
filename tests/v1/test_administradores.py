"""Testes de administradores e autenticação das rotas protegidas."""

from unittest.mock import Mock

import pytest

from app import create_app
from app.config import Config
from app.services import suap
from app.services.admin import eh_administrador
from app.v1.decoradores import exigir_administrador


ADMIN_INICIAL = "1000001"
ALUNO_ATIVO = "202410000001"
SERVIDOR_ATIVO = "1000002"
SENHA_VALIDA = "senha-segura-teste"


@pytest.fixture
def suap_mock(monkeypatch):
    estado = {
        "senhas": {
            ADMIN_INICIAL: SENHA_VALIDA,
            ALUNO_ATIVO: SENHA_VALIDA,
            SERVIDOR_ATIVO: SENHA_VALIDA,
        },
        "alunos": {
            ALUNO_ATIVO: {
                "matricula": ALUNO_ATIVO,
                "nome": "Aluna Ativa",
                "situacao": "Matriculado",
                "curso_nome": "TSI",
            },
        },
        "servidores": {
            ADMIN_INICIAL: {
                "matricula": ADMIN_INICIAL,
                "nome": "Admin Inicial",
                "situacao_codigo": "01",
                "situacao_nome": "ATIVO PERMANENTE",
            },
            SERVIDOR_ATIVO: {
                "matricula": SERVIDOR_ATIVO,
                "nome": "Servidor Ativo",
                "situacao_codigo": "01",
                "situacao_nome": "ATIVO PERMANENTE",
            },
        },
    }

    def autenticar(matricula, senha, config):
        if estado["senhas"].get(matricula) != senha:
            raise suap.SuapErro("autenticacao_recusada", "Credenciais inválidas", status_suap=401)
        return {"access": f"token-{matricula}", "refresh": "refresh-token"}

    monkeypatch.setattr(suap, "autenticar", autenticar)
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda m, tk, cfg: estado["alunos"].get(m))
    monkeypatch.setattr(suap, "buscar_servidor", lambda m, tk, cfg: estado["servidores"].get(m))
    return estado


def test_admin_inicial_criado_por_variavel_de_ambiente(client):
    assert eh_administrador(ADMIN_INICIAL) is True


def test_sem_admin_inicial_ninguem_consegue_cadastrar(monkeypatch, suap_mock):
    monkeypatch.setenv("ADMIN_INICIAL", "")
    monkeypatch.setattr(Config, "ADMIN_INICIAL", "")
    cliente = create_app().test_client()

    resposta = cliente.post("/v1/administradores", json={
        "matricula": ADMIN_INICIAL,
        "senha": SENHA_VALIDA,
        "nova_matricula": ALUNO_ATIVO,
    })

    assert resposta.status_code == 403
    assert eh_administrador(ALUNO_ATIVO) is False


@pytest.mark.parametrize("nova_matricula,tipo_esperado", [
    (ALUNO_ATIVO, "aluno"),
    (SERVIDOR_ATIVO, "servidor"),
])
def test_admin_cadastra_aluno_ou_servidor_ativo(client, suap_mock, nova_matricula, tipo_esperado):
    resposta = client.post("/v1/administradores", json={
        "matricula": ADMIN_INICIAL,
        "senha": SENHA_VALIDA,
        "nova_matricula": nova_matricula,
    })

    assert resposta.status_code == 201
    assert resposta.get_json()["administrador"]["matricula"] == nova_matricula
    assert resposta.get_json()["administrador"]["tipo"] == tipo_esperado
    assert eh_administrador(nova_matricula) is True


def test_nao_administrador_recebe_403_ao_tentar_cadastrar(client, suap_mock):
    resposta = client.post("/v1/administradores", json={
        "matricula": ALUNO_ATIVO,
        "senha": SENHA_VALIDA,
        "nova_matricula": SERVIDOR_ATIVO,
    })

    assert resposta.status_code == 403
    assert eh_administrador(SERVIDOR_ATIVO) is False


def test_senha_invalida_recebe_401(client, suap_mock):
    resposta = client.post("/v1/administradores", json={
        "matricula": ADMIN_INICIAL,
        "senha": "senha-errada",
        "nova_matricula": ALUNO_ATIVO,
    })

    assert resposta.status_code == 401


def test_cadastro_recusa_com_403_usuario_sem_vinculo_ativo(client, suap_mock):
    suap_mock["alunos"][ALUNO_ATIVO]["situacao"] = "Evadido"

    resposta = client.post("/v1/administradores", json={
        "matricula": ADMIN_INICIAL,
        "senha": SENHA_VALIDA,
        "nova_matricula": ALUNO_ATIVO,
    })

    assert resposta.status_code == 403
    assert eh_administrador(ALUNO_ATIVO) is False


def test_admin_nao_pode_revogar_a_si_mesmo(client, suap_mock):
    resposta = client.delete(f"/v1/administradores/{ADMIN_INICIAL}", json={
        "matricula": ADMIN_INICIAL,
        "senha": SENHA_VALIDA,
    })

    assert resposta.status_code == 403
    assert resposta.get_json()["erro"] == "auto_revogacao_proibida"
    assert eh_administrador(ADMIN_INICIAL) is True


def test_outro_admin_pode_revogar_administrador(client, suap_mock):
    # Cadastra o aluno como segundo administrador
    resp_cadastro = client.post("/v1/administradores", json={
        "matricula": ADMIN_INICIAL,
        "senha": SENHA_VALIDA,
        "nova_matricula": ALUNO_ATIVO,
    })
    assert resp_cadastro.status_code == 201

    # O segundo administrador revoga o primeiro
    resp_revogacao = client.delete(f"/v1/administradores/{ADMIN_INICIAL}", json={
        "matricula": ALUNO_ATIVO,
        "senha": SENHA_VALIDA,
    })

    assert resp_revogacao.status_code == 200
    assert eh_administrador(ADMIN_INICIAL) is False


def test_decorator_exigir_administrador_reaproveitavel(suap_mock):
    app = create_app()

    @app.post("/v1/teste-protegida")
    @exigir_administrador
    def rota_protegida():
        from flask import g, jsonify
        return jsonify({"admin": g.admin_atual["matricula"]}), 200

    cliente = app.test_client()

    # Não-admin recebe 403
    resp_negado = cliente.post("/v1/teste-protegida", json={
        "matricula": ALUNO_ATIVO,
        "senha": SENHA_VALIDA,
    })
    assert resp_negado.status_code == 403

    # Admin ativo recebe 200
    resp_ok = cliente.post("/v1/teste-protegida", json={
        "matricula": ADMIN_INICIAL,
        "senha": SENHA_VALIDA,
    })
    assert resp_ok.status_code == 200
    assert resp_ok.get_json() == {"admin": ADMIN_INICIAL}


# LIMITE DE TENTATIVAS (mesmos limites dos testes de login: 5 por matrícula, 20 por IP)

LIMITE_MATRICULA = 5
LIMITE_IP = 20


def configurar_limites(app):
    limiter = app.extensions["login_limiter"]
    limiter.limite_matricula = LIMITE_MATRICULA
    limiter.limite_ip = LIMITE_IP


@pytest.fixture
def autenticar_recusado(monkeypatch):
    mock = Mock(side_effect=suap.SuapErro(
        "autenticacao_recusada", "Recusado", status_suap=401
    ))
    monkeypatch.setattr(suap, "autenticar", mock)
    return mock


def verificar_bloqueio(cliente, chamar, mock):
    for _ in range(LIMITE_MATRICULA):
        assert chamar(cliente).status_code == 401

    resposta = chamar(cliente)

    assert resposta.status_code == 429
    assert resposta.get_json()["erro"] == "limite_tentativas"
    assert int(resposta.headers["Retry-After"]) >= 1
    assert resposta.headers["Cache-Control"] == "no-store"
    assert mock.call_count == LIMITE_MATRICULA


def test_limite_no_cadastro_de_administrador(client, autenticar_recusado):
    configurar_limites(client.application)

    verificar_bloqueio(client, lambda c: c.post("/v1/administradores", json={
        "matricula": ADMIN_INICIAL,
        "senha": "senha-errada",
        "nova_matricula": ALUNO_ATIVO,
    }), autenticar_recusado)


def test_limite_na_remocao_de_administrador(client, autenticar_recusado):
    configurar_limites(client.application)

    verificar_bloqueio(client, lambda c: c.delete(
        f"/v1/administradores/{ALUNO_ATIVO}",
        json={"matricula": ADMIN_INICIAL, "senha": "senha-errada"},
    ), autenticar_recusado)


def test_limite_no_decorator_exigir_administrador(autenticar_recusado):
    app = create_app()
    configurar_limites(app)

    @app.post("/v1/teste-limite")
    @exigir_administrador
    def rota_protegida():
        return {}, 200

    verificar_bloqueio(app.test_client(), lambda c: c.post("/v1/teste-limite", json={
        "matricula": ADMIN_INICIAL,
        "senha": "senha-errada",
    }), autenticar_recusado)


@pytest.mark.parametrize("metodo, url", [
    ("post", "/v1/administradores"),
    ("delete", f"/v1/administradores/{ALUNO_ATIVO}"),
])
def test_corpo_invalido_consome_limite_por_ip(client, autenticar_recusado, metodo, url):
    configurar_limites(client.application)
    chamar = getattr(client, metodo)

    for _ in range(LIMITE_IP):
        assert chamar(url, data="texto").status_code == 400

    assert chamar(url, data="texto").status_code == 429
    autenticar_recusado.assert_not_called()
