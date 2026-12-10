"""Testes das regras de identificação e consulta do histórico de acessos."""

from unittest.mock import Mock

import pytest

from app.services import admin, suap
from app.db import get_db_connection
from app.services.historico import registrar_tentativa_acesso

URL_VALIDAR = "/v1/acessos/validar"
URL_HISTORICO = "/v1/acessos/historico"
ALUNO = "202312345601"
SERVIDOR = "1000002"
ADMIN = "1000001"


def instalar_suap_acesso(monkeypatch, aluno=None, servidor=None):
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda *args: aluno)
    monkeypatch.setattr(suap, "buscar_servidor", lambda *args: servidor)


def criar_catraca():
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO catracas (nome, campus) VALUES (%s, %s) RETURNING id",
                ("Entrada principal", "Campus Guarabira"),
            )
            identificador = cursor.fetchone()["id"]
        conn.commit()
        return str(identificador)
    finally:
        conn.close()


def test_identificador_de_12_digitos_consulta_aluno(client, monkeypatch):
    instalar_suap_acesso(monkeypatch, aluno={"matricula": ALUNO, "situacao": "Matriculado"})
    resposta = client.post(URL_VALIDAR, json={"matricula": ALUNO, "catraca_id": criar_catraca()})
    assert resposta.status_code == 200
    assert resposta.json["autorizado"] is True


def test_identificador_de_7_digitos_e_servidor(client, monkeypatch):
    instalar_suap_acesso(monkeypatch, servidor={"matricula": SERVIDOR, "situacao_nome": "ATIVO PERMANENTE"})
    resposta = client.post(URL_VALIDAR, json={"matricula": SERVIDOR, "catraca_id": criar_catraca()})
    assert resposta.status_code == 200
    assert resposta.json["autorizado"] is True


@pytest.mark.parametrize("matricula", ["123", "12345678", "1234567890123", "１２３４５６７"])
def test_identificador_com_tamanho_invalido_retorna_400_e_registra(client, matricula):
    resposta = client.post(URL_VALIDAR, json={"matricula": matricula, "catraca_id": "catraca-x"})
    assert resposta.status_code == 400


def test_vinculo_inativo_e_negado(client, monkeypatch):
    instalar_suap_acesso(monkeypatch, aluno={"matricula": ALUNO, "situacao": "Evadido"})
    resposta = client.post(URL_VALIDAR, json={"matricula": ALUNO, "catraca_id": criar_catraca()})
    assert resposta.status_code == 200
    assert resposta.json["autorizado"] is False


def _popular_historico(matricula, quantidade):
    for indice in range(quantidade):
        registrar_tentativa_acesso(
            matricula,
            "Liberado" if indice % 2 == 0 else "Negado",
            catraca="Entrada principal",
            campus="Campus Guarabira",
            tipo_usuario="aluno" if len(matricula) == 12 else "servidor",
        )


def test_historico_proprio_retorna_nome_consultado_no_suap(client, monkeypatch):
    _popular_historico(ALUNO, 1)
    monkeypatch.setattr(admin, "autenticar_usuario_suap", lambda *args: {"matricula": ALUNO})
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda *args: {"nome": "Nome no SUAP"})

    resposta = client.post(URL_HISTORICO, json={"matricula": ALUNO, "senha": "senha"})

    assert resposta.status_code == 200
    item = resposta.json["data"][0]
    assert item["matricula"] == ALUNO
    assert item["nome"] == "Nome no SUAP"
    assert item["tipo_usuario"] == "aluno"
    assert item["campus"] == "Campus Guarabira"
    assert item["catraca"] == "Entrada principal"


def test_administrador_consulta_historico_de_outro_usuario(client, monkeypatch):
    _popular_historico(ALUNO, 1)
    monkeypatch.setattr(admin, "verificar_administrador", lambda *args: {"matricula": ADMIN})
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda *args: {"nome": "Aluno consultado"})

    resposta = client.post(URL_HISTORICO, json={
        "matricula": ADMIN, "senha": "senha", "matricula_alvo": ALUNO,
    })

    assert resposta.status_code == 200
    assert resposta.json["data"][0]["nome"] == "Aluno consultado"


def test_nao_administrador_recebe_403_ao_consultar_outro(client, monkeypatch):
    def nao_admin(*args):
        raise admin.ErroAdmin("acesso_negado", "Acesso restrito a administradores.", 403)

    monkeypatch.setattr(admin, "verificar_administrador", nao_admin)
    resposta = client.post(URL_HISTORICO, json={
        "matricula": ALUNO, "senha": "senha", "matricula_alvo": SERVIDOR,
    })
    assert resposta.status_code == 403


def test_historico_paginado_do_mais_recente_para_o_mais_antigo(client, monkeypatch):
    _popular_historico(ALUNO, 5)
    monkeypatch.setattr(admin, "autenticar_usuario_suap", lambda *args: {"matricula": ALUNO})
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda *args: {"nome": "Aluno"})

    primeira = client.post(f"{URL_HISTORICO}?pagina=1&por_pagina=2", json={"matricula": ALUNO, "senha": "senha"})
    segunda = client.post(f"{URL_HISTORICO}?pagina=2&por_pagina=2", json={"matricula": ALUNO, "senha": "senha"})

    assert primeira.status_code == segunda.status_code == 200
    assert len(primeira.json["data"]) == 2
    assert len(segunda.json["data"]) == 2
    assert primeira.json["paginacao"]["total"] == 5
    horarios = [item["horario"] for item in primeira.json["data"] + segunda.json["data"]]
    assert horarios == sorted(horarios, reverse=True)


# LIMITE DE TENTATIVAS (mesmos limites das rotas de administrador: 5 por matrícula, 20 por IP)

LIMITE_MATRICULA = 5
LIMITE_IP = 20


def configurar_limites(client):
    limiter = client.application.extensions["login_limiter"]
    limiter.limite_matricula = LIMITE_MATRICULA
    limiter.limite_ip = LIMITE_IP


@pytest.fixture
def autenticar_recusado(monkeypatch):
    """Toda autenticação no SUAP é recusada; conta quantas chegaram até lá."""
    mock = Mock(side_effect=suap.SuapErro(
        "autenticacao_recusada", "Recusado", status_suap=401
    ))
    monkeypatch.setattr(suap, "autenticar", mock)
    return mock


@pytest.mark.parametrize("extra", [{}, {"matricula_alvo": SERVIDOR}], ids=["proprio", "de_outro"])
def test_limite_no_historico_bloqueia_antes_do_suap(client, autenticar_recusado, extra):
    configurar_limites(client)
    corpo = {"matricula": ALUNO, "senha": "senha-errada", **extra}

    for _ in range(LIMITE_MATRICULA):
        assert client.post(URL_HISTORICO, json=corpo).status_code == 401

    resposta = client.post(URL_HISTORICO, json=corpo)

    assert resposta.status_code == 429
    assert resposta.json["erro"] == "limite_tentativas"
    assert int(resposta.headers["Retry-After"]) >= 1
    assert resposta.headers["Cache-Control"] == "no-store"
    assert autenticar_recusado.call_count == LIMITE_MATRICULA  # a 6ª não chegou ao SUAP


@pytest.mark.parametrize("corpo", ["texto", "[1, 2]", ""], ids=["texto", "lista", "vazio"])
def test_corpo_invalido_no_historico_consome_o_limite_por_ip(client, autenticar_recusado, corpo):
    configurar_limites(client)

    for _ in range(LIMITE_IP):
        assert client.post(URL_HISTORICO, data=corpo).status_code == 400

    resposta = client.post(URL_HISTORICO, data=corpo)

    assert resposta.status_code == 429
    assert int(resposta.headers["Retry-After"]) >= 1
    autenticar_recusado.assert_not_called()


def test_limite_no_historico_bloqueia_ate_com_senha_correta(client, monkeypatch, autenticar_recusado):
    configurar_limites(client)
    for _ in range(LIMITE_MATRICULA):
        client.post(URL_HISTORICO, json={"matricula": ALUNO, "senha": "senha-errada"})

    # Mesmo que agora o SUAP aceitasse, o limite vem antes da autenticação.
    monkeypatch.setattr(admin, "autenticar_usuario_suap", Mock(return_value={"matricula": ALUNO}))
    resposta = client.post(URL_HISTORICO, json={"matricula": ALUNO, "senha": "senha-correta"})

    assert resposta.status_code == 429
    admin.autenticar_usuario_suap.assert_not_called()







# FILTROS POR PERÍODO E RESULTADO


def _inserir_acesso_datado(matricula, data_hora_iso, resultado):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO historico_acessos
                    (matricula, data_hora, resultado, catraca, campus, tipo_usuario)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                matricula,
                data_hora_iso,
                resultado,
                "Entrada principal",
                "Campus Guarabira",
                "aluno" if len(matricula) == 12 else "servidor",
            ))
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize("filtro,esperado", [
    ("liberado", "Liberado"),
    ("Liberado", "Liberado"),
    ("negado", "Negado"),
    ("NEGADO", "Negado"),
])
def test_filtro_por_resultado_isolado(client, monkeypatch, filtro, esperado):
    _inserir_acesso_datado(ALUNO, "2026-12-01T10:00:00", "Liberado")
    _inserir_acesso_datado(ALUNO, "2026-12-02T10:00:00", "Negado")
    _inserir_acesso_datado(ALUNO, "2026-12-03T10:00:00", "Liberado")

    monkeypatch.setattr(admin, "autenticar_usuario_suap", lambda *args: {"matricula": ALUNO})
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda *args: {"nome": "Aluno"})

    resposta = client.post(
        f"{URL_HISTORICO}?resultado={filtro}",
        json={"matricula": ALUNO, "senha": "senha"},
    )

    assert resposta.status_code == 200
    dados = resposta.json["data"]
    assert len(dados) == (2 if esperado == "Liberado" else 1)
    assert all(item["resultado"] == esperado for item in dados)
    assert resposta.json["paginacao"]["total"] == len(dados)


def test_filtro_por_periodo_isolado(client, monkeypatch):
    _inserir_acesso_datado(ALUNO, "2026-12-01T08:00:00", "Liberado")
    _inserir_acesso_datado(ALUNO, "2026-12-05T14:30:00", "Negado")
    _inserir_acesso_datado(ALUNO, "2026-12-10T18:00:00", "Liberado")

    monkeypatch.setattr(admin, "autenticar_usuario_suap", lambda *args: {"matricula": ALUNO})
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda *args: {"nome": "Aluno"})

    resposta = client.post(
        f"{URL_HISTORICO}?data_inicial=2026-12-02&data_final=2026-12-09",
        json={"matricula": ALUNO, "senha": "senha"},
    )

    assert resposta.status_code == 200
    dados = resposta.json["data"]
    assert len(dados) == 1
    assert dados[0]["horario"].startswith("2026-12-05")
    assert resposta.json["paginacao"]["total"] == 1


def test_filtros_periodo_e_resultado_combinados_com_paginacao(client, monkeypatch):
    _inserir_acesso_datado(ALUNO, "2026-12-01T09:00:00", "Liberado")
    _inserir_acesso_datado(ALUNO, "2026-12-05T09:00:00", "Liberado")
    _inserir_acesso_datado(ALUNO, "2026-12-06T09:00:00", "Negado")
    _inserir_acesso_datado(ALUNO, "2026-12-07T09:00:00", "Liberado")
    _inserir_acesso_datado(ALUNO, "2026-12-12T09:00:00", "Liberado")

    monkeypatch.setattr(admin, "autenticar_usuario_suap", lambda *args: {"matricula": ALUNO})
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: "token-servico")
    monkeypatch.setattr(suap, "buscar_aluno", lambda *args: {"nome": "Aluno"})

    resposta = client.post(
        f"{URL_HISTORICO}?data_inicial=2026-12-04&data_final=2026-12-10&resultado=liberado&pagina=1&por_pagina=1",
        json={"matricula": ALUNO, "senha": "senha"},
    )

    assert resposta.status_code == 200
    assert len(resposta.json["data"]) == 1
    assert resposta.json["data"][0]["horario"].startswith("2026-12-07")
    assert resposta.json["paginacao"]["total"] == 2
    assert resposta.json["paginacao"]["total_paginas"] == 2


@pytest.mark.parametrize("query", [
    "resultado=talvez",
    "data_inicial=data-invalida",
    "data_final=2026-99-99",
    "data_inicial=2026-12-10&data_final=2026-12-01",
])
def test_filtros_invalidos_retornam_400(client, monkeypatch, query):
    monkeypatch.setattr(admin, "autenticar_usuario_suap", lambda *args: {"matricula": ALUNO})
    resposta = client.post(
        f"{URL_HISTORICO}?{query}",
        json={"matricula": ALUNO, "senha": "senha"},
    )
    assert resposta.status_code == 400
    assert resposta.json["erro"] == "filtro_invalido"


def test_nao_administrador_continua_recebendo_403_com_filtros(client, monkeypatch):
    def nao_admin(*args):
        raise admin.ErroAdmin("acesso_negado", "Acesso restrito a administradores.", 403)

    monkeypatch.setattr(admin, "verificar_administrador", nao_admin)
    resposta = client.post(
        f"{URL_HISTORICO}?resultado=liberado&data_inicial=2026-12-01",
        json={"matricula": ALUNO, "senha": "senha", "matricula_alvo": SERVIDOR},
    )
    assert resposta.status_code == 403
