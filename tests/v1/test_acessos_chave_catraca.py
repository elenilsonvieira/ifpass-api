"""Chave da catraca: quando é exigida e como se combina com o limite.

Usa apenas dados fictícios e nunca acessa o SUAP.
"""
import pytest

from app.config import Config
from app.db import get_db_connection
from app.services import suap

URL = "/v1/acessos/validar"
MATRICULA = "202312345601"
CORPO = {"matricula": MATRICULA, "catraca_id": "1"}
CABECALHO = "X-Chave-Acesso-Catraca"


@pytest.fixture(autouse=True)
def chamadas_suap(monkeypatch):
    """SUAP falso que registra cada chamada feita."""
    chamadas = []

    def token(config):
        chamadas.append("obter_token_servico")
        return "token-falso"

    def aluno(*args, **kwargs):
        chamadas.append("buscar_aluno")
        return {"matricula": MATRICULA, "situacao": "Matriculado"}

    monkeypatch.setattr(suap, "obter_token_servico", token)
    monkeypatch.setattr(suap, "buscar_aluno", aluno)
    return chamadas


def contar(tabela):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT COUNT(*) AS total FROM {tabela}")
        return cursor.fetchone()["total"]
    finally:
        conn.close()


def limitar_catraca(cliente, ip=100, matricula=100):
    limiter = cliente.application.extensions["catraca_limiter"]
    limiter.limite_ip = ip
    limiter.limite_matricula = matricula


def limitar_login(cliente, ip=100, matricula=100):
    limiter = cliente.application.extensions["login_limiter"]
    limiter.limite_ip = ip
    limiter.limite_matricula = matricula


@pytest.mark.parametrize("configurada", ["", "   "], ids=["vazia", "so_espacos"])
@pytest.mark.parametrize(
    "cabecalhos", [{}, {CABECALHO: "qualquer-valor"}, {CABECALHO: "   "}],
    ids=["sem_cabecalho", "qualquer", "so_espacos"],
)
def test_sem_chave_configurada_o_cabecalho_e_ignorado(client, configurada, cabecalhos):
    client.application.config["CHAVE_ACESSO_CATRACA"] = configurada
    client.environ_base.pop("HTTP_X_CHAVE_ACESSO_CATRACA")

    resposta = client.post(URL, json=CORPO, headers=cabecalhos)

    assert resposta.status_code == 200
    assert resposta.json == {"autorizado": True}


def test_sem_chave_configurada_o_limite_continua_valendo(client):
    client.application.config["CHAVE_ACESSO_CATRACA"] = ""
    client.environ_base.pop("HTTP_X_CHAVE_ACESSO_CATRACA")
    limitar_catraca(client, matricula=1)

    assert client.post(URL, json=CORPO).status_code == 200
    assert client.post(URL, json=CORPO).status_code == 429


def test_chave_correta_passa(client):
    resposta = client.post(URL, json=CORPO, headers={CABECALHO: Config.CHAVE_ACESSO_CATRACA})

    assert resposta.status_code == 200
    assert resposta.json == {"autorizado": True}


@pytest.mark.parametrize(
    "chave, status, erro",
    [
        (None, 401, "chave_acesso_catraca_ausente"),
        ("   ", 401, "chave_acesso_catraca_ausente"),
        ("chave-errada", 403, "chave_acesso_catraca_invalida"),
    ],
    ids=["ausente", "so_espacos", "incorreta"],
)
def test_chave_recusada_nao_tem_efeitos(client, chamadas_suap, chave, status, erro):
    client.environ_base.pop("HTTP_X_CHAVE_ACESSO_CATRACA")
    cabecalhos = {} if chave is None else {CABECALHO: chave}

    resposta = client.post(URL, json=CORPO, headers=cabecalhos)

    assert resposta.status_code == status
    assert resposta.json["erro"] == erro
    assert chamadas_suap == []
    assert contar("historico_acessos") == 0
    assert contar("limites_login") == 0


def test_chave_errada_em_massa_nao_trava_a_catraca_legitima(client):
    ambiente = {"REMOTE_ADDR": "192.0.2.10"}
    for _ in range(150):
        recusada = client.post(
            URL, json=CORPO, headers={CABECALHO: "chave-errada"},
            environ_overrides=ambiente,
        )
        assert recusada.status_code == 403

    resposta = client.post(URL, json=CORPO, environ_overrides=ambiente)

    assert resposta.status_code == 200


def test_limite_estourado_nao_chama_o_suap(client, chamadas_suap):
    limitar_catraca(client, matricula=1)
    client.post(URL, json=CORPO)
    chamadas_suap.clear()

    resposta = client.post(URL, json=CORPO)

    assert resposta.status_code == 429
    assert int(resposta.headers["Retry-After"]) >= 1
    assert resposta.headers["Cache-Control"] == "no-store"
    assert chamadas_suap == []


def test_json_invalido_com_chave_correta_consome_o_limite_do_ip(client):
    limitar_catraca(client, ip=1)

    primeira = client.post(URL, data="{quebrado", content_type="application/json")
    segunda = client.post(URL, json=CORPO)

    assert primeira.status_code == 400
    assert segunda.status_code == 429


def test_limite_da_catraca_esgotado_nao_afeta_login_nem_historico(client):
    limitar_catraca(client, ip=1, matricula=1)
    limitar_login(client, ip=2, matricula=2)
    client.post(URL, json=CORPO)
    assert client.post(URL, json=CORPO).status_code == 429

    # Senha vazia: as rotas respondem 400 antes de chegar ao SUAP.
    credenciais = {"matricula": MATRICULA, "senha": ""}
    assert client.post("/v1/auth/login", json=credenciais).status_code == 400
    assert client.post("/v1/acessos/historico", json=credenciais).status_code == 400


def test_limite_do_login_esgotado_nao_afeta_a_catraca(client):
    limitar_login(client, ip=1, matricula=1)
    credenciais = {"matricula": MATRICULA, "senha": ""}
    client.post("/v1/auth/login", json=credenciais)
    assert client.post("/v1/auth/login", json=credenciais).status_code == 429

    assert client.post(URL, json=CORPO).status_code == 200
