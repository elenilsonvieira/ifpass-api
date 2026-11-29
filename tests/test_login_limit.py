"""Testes do limite de login e da proteção de segredos (sem rede)."""
from unittest.mock import Mock

import pytest

from app import create_app
from app.services import suap

URL = "/v1/auth/login"
MATRICULA = "202400000001"
SENHA = "senha-secreta-de-teste"
TOKEN = "token-secreto-de-teste"
REFRESH = "refresh-secreto-de-teste"


def login(client, matricula=MATRICULA, ip="192.0.2.1", **kwargs):
    return client.post(URL, json={"matricula": matricula, "senha": SENHA},
                       environ_overrides={"REMOTE_ADDR": ip}, **kwargs)


@pytest.fixture
def suap_recusado(monkeypatch):
    mock = Mock(side_effect=suap.SuapErro("autenticacao_recusada", "Recusado", status_suap=401))
    monkeypatch.setattr(suap, "autenticar", mock)
    return mock


def test_limite_matricula_independente_do_ip(client, suap_recusado):
    for i in range(5):
        assert login(client, ip=f"192.0.2.{i+1}").status_code == 401
    resposta = login(client, ip="192.0.2.99")
    assert resposta.status_code == 429
    assert resposta.json["erro"] == "limite_tentativas"
    assert 1 <= int(resposta.headers["Retry-After"]) <= 900
    assert resposta.headers["Cache-Control"] == "no-store"
    assert suap_recusado.call_count == 5
    assert login(client, matricula="202400000002", ip="192.0.2.99").status_code == 401


def test_limite_ip_independente_da_matricula(client, suap_recusado):
    for i in range(20):
        assert login(client, matricula=f"20240000{i:04d}").status_code == 401
    resposta = login(client, matricula="202400009999", headers={"X-Forwarded-For": "192.0.2.99"})
    assert resposta.status_code == 429
    assert suap_recusado.call_count == 20
    assert login(client, matricula="202400009999", ip="192.0.2.2").status_code == 401


def test_expiracao_e_configuracao(client, suap_recusado):
    limiter = client.application.extensions["login_limiter"]
    agora = [1000.0]
    limiter.clock = lambda: agora[0]
    limiter.limite_matricula = 2
    limiter.janela = 60
    for _ in range(2):
        assert login(client).status_code == 401
    agora[0] += 35
    resposta = login(client)
    assert resposta.status_code == 429
    assert resposta.headers["Retry-After"] == "25"
    agora[0] += 25
    assert login(client).status_code == 401


def test_corpo_invalido_conta_por_ip(client, suap_recusado):
    for _ in range(20):
        assert client.post(URL, data="texto").status_code == 400
    assert client.post(URL, data="texto").status_code == 429
    suap_recusado.assert_not_called()


def test_contadores_compartilhados_entre_instancias(client, suap_recusado):
    for _ in range(5):
        assert login(client).status_code == 401
    outro = create_app().test_client()
    assert login(outro).status_code == 429
    assert suap_recusado.call_count == 5


def test_sucesso_tambem_conta(client, monkeypatch):
    mock = Mock(return_value={"access": TOKEN, "refresh": REFRESH})
    monkeypatch.setattr(suap, "autenticar", mock)
    monkeypatch.setattr(suap, "buscar_aluno", lambda *a: {"matricula": MATRICULA, "nome": "Teste"})
    for _ in range(5):
        resposta = login(client)
        assert resposta.status_code == 200
        assert all(s not in resposta.get_data(as_text=True) for s in (SENHA, TOKEN, REFRESH))
    assert login(client).status_code == 429
    assert mock.call_count == 5


def test_erro_inesperado_nao_expoe_segredos(client, monkeypatch, caplog):
    monkeypatch.setattr(suap, "autenticar", Mock(side_effect=RuntimeError(f"{SENHA} {TOKEN} {REFRESH}")))
    resposta = login(client)
    assert resposta.status_code == 500
    for segredo in (SENHA, TOKEN, REFRESH):
        assert segredo not in resposta.get_data(as_text=True)
        assert segredo not in caplog.text


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_detalhes_suap_nao_expostos(status):
    req = Mock(status_code=status)
    req.json.return_value = {"detail": TOKEN, "message": SENHA, "non_field_errors": REFRESH}
    with pytest.raises(suap.SuapErro) as erro:
        suap.verificar_resposta(req)
    assert erro.value.para_json()["detalhes"] is None
    assert all(s not in str(erro.value.para_json()) for s in (SENHA, TOKEN, REFRESH))
