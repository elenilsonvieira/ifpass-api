import time

import jwt
import pytest
import requests

from app.services.suap_token import SuapTokenManager, TokenServicoExpirado


def token(segundos=3600):
    return jwt.encode({"exp": int(time.time()) + segundos}, "secret", algorithm="HS256")


class Response:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError(f"HTTP {self.status_code}")
            error.response = self
            raise error


def config(access, refresh):
    return {
        "SUAP_BASE_URL": "https://suap.exemplo/api",
        "SUAP_TIMEOUT_SEGUNDOS": 5,
        "SUAP_TOKEN": access,
        "SUAP_REFRESH_TOKEN": refresh,
        "SUAP_TOKEN_MARGEM_SEGUNDOS": 30,
    }


def test_renova_access_expirado_com_refresh_e_atualiza_rotacao(monkeypatch):
    antigo_refresh = token()
    novo_access = token()
    novo_refresh = token()
    chamadas = []

    def post(url, **kwargs):
        chamadas.append((url, kwargs))
        return Response(body={"access": novo_access, "refresh": novo_refresh})

    monkeypatch.setattr("app.services.suap_token.requests.post", post)
    manager = SuapTokenManager(config(token(-60), antigo_refresh))

    assert manager.obter_token_servico() == novo_access
    assert chamadas[0][0] == "https://suap.exemplo/api/jwt/refresh_token/"
    assert chamadas[0][1]["json"] == {"refresh": antigo_refresh}
    assert manager._refresh_token == novo_refresh
    # O access renovado é reutilizado sem nova chamada de rede.
    assert manager.obter_token_servico() == novo_access
    assert len(chamadas) == 1


def test_renovacao_sem_refresh_retorna_token_expirado():
    manager = SuapTokenManager(config(token(-60), ""))
    with pytest.raises(TokenServicoExpirado):
        manager.obter_token_servico()


def test_refresh_recusado_invalida_access_e_exige_nova_credencial(monkeypatch):
    monkeypatch.setattr(
        "app.services.suap_token.requests.post",
        lambda *args, **kwargs: Response(status=401),
    )
    manager = SuapTokenManager(config(token(-60), token()))
    with pytest.raises(TokenServicoExpirado):
        manager.obter_token_servico()
    assert manager._access_token is None


def test_refresh_429_nao_descarta_refresh_token(monkeypatch):
    refresh = token()
    monkeypatch.setattr(
        "app.services.suap_token.requests.post",
        lambda *args, **kwargs: Response(status=429),
    )
    manager = SuapTokenManager(config(token(-60), refresh))
    with pytest.raises(requests.HTTPError):
        manager.obter_token_servico()
    assert manager._refresh_token == refresh


def test_usa_url_de_refresh_configurada(monkeypatch):
    custom = "https://suap.exemplo/custom/refresh/"
    chamadas = []
    monkeypatch.setattr(
        "app.services.suap_token.requests.post",
        lambda url, **kwargs: (chamadas.append(url) or Response(body={"access": token()})),
    )
    cfg = config(token(-60), token())
    cfg["SUAP_REFRESH_URL"] = custom
    SuapTokenManager(cfg).obter_token_servico()
    assert chamadas == [custom]
