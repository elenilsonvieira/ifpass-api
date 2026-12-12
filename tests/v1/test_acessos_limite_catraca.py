"""Testes do rate limit independente da rota da catraca."""
from app import create_app
from app.config import Config

URL = "/v1/acessos/validar"
CHAVE = "chave-teste-catraca"


class ConfigTeste(Config):
    TESTING = True


def criar_cliente(monkeypatch):
    monkeypatch.setenv("CHAVE_ACESSO_CATRACA", CHAVE)
    monkeypatch.setattr(Config, "CHAVE_ACESSO_CATRACA", CHAVE)
    cliente = create_app(ConfigTeste).test_client()
    cliente.environ_base["HTTP_X_CHAVE_ACESSO_CATRACA"] = CHAVE
    return cliente


def requisitar(cliente, matricula="202312345601", ip="192.0.2.10"):
    return cliente.post(
        URL,
        json={"matricula": matricula, "catraca_id": "1"},
        environ_overrides={"REMOTE_ADDR": ip},
        headers={"X-Chave-Acesso-Catraca": "chave-invalida"},
    )


def test_limite_por_matricula_independente_do_ip(monkeypatch):
    cliente = criar_cliente(monkeypatch)
    limiter = cliente.application.extensions["catraca_limiter"]
    limiter.limite_ip = 100
    limiter.limite_matricula = 2
    limiter.janela = 60

    for ip in ("192.0.2.10", "192.0.2.11"):
        resposta = requisitar(cliente, ip=ip)
        assert resposta.status_code != 429

    resposta = requisitar(cliente, ip="192.0.2.12")
    assert resposta.status_code == 429
    assert resposta.json["erro"] == "limite_tentativas"
    assert 1 <= int(resposta.headers["Retry-After"]) <= 60
    assert resposta.headers["Cache-Control"] == "no-store"


def test_limite_por_ip_independente_da_matricula(monkeypatch):
    cliente = criar_cliente(monkeypatch)
    limiter = cliente.application.extensions["catraca_limiter"]
    limiter.limite_ip = 2
    limiter.limite_matricula = 100
    limiter.janela = 60

    assert requisitar(cliente, matricula="202312345601").status_code != 429
    assert requisitar(cliente, matricula="202312345602").status_code != 429

    resposta = requisitar(cliente, matricula="202312345603")
    assert resposta.status_code == 429
    assert resposta.json["erro"] == "limite_tentativas"


def test_limite_da_catraca_nao_compartilha_contador_com_login(monkeypatch):
    cliente = criar_cliente(monkeypatch)
    assert "catraca_limiter" in cliente.application.extensions
    assert "login_limiter" in cliente.application.extensions
    assert cliente.application.extensions["catraca_limiter"] is not cliente.application.extensions["login_limiter"]


def test_chave_ausente_retorna_401(monkeypatch):
    cliente = criar_cliente(monkeypatch)
    cliente.environ_base.pop("HTTP_X_CHAVE_ACESSO_CATRACA", None)

    resposta = cliente.post(
        URL,
        json={"matricula": "202312345601", "catraca_id": "1"},
        environ_overrides={"REMOTE_ADDR": "192.0.2.50"},
    )
    assert resposta.status_code == 401
    assert resposta.json["erro"] == "chave_acesso_catraca_ausente"


def test_chave_invalida_retorna_403(monkeypatch):
    cliente = criar_cliente(monkeypatch)
    resposta = cliente.post(
        URL,
        json={"matricula": "202312345601", "catraca_id": "1"},
        headers={"X-Chave-Acesso-Catraca": "chave-invalida"},
        environ_overrides={"REMOTE_ADDR": "192.0.2.51"},
    )
    assert resposta.status_code == 403
    assert resposta.json["erro"] == "chave_acesso_catraca_invalida"
