import pytest

from app import create_app
from app.config import Config
from app.db import get_db_connection
from app.services import suap
from app.services.suap import SuapErro

URL = "/v1/acessos/validar"
MATRICULA = "202312345601"
MATRICULA_SERVIDOR = "1000002"
TOKEN_SERVICO = "token-servico-de-teste"
SENHA_POR_ENGANO = "senha-enviada-por-engano"
CATRACA = "1"  # catraca cadastrada pelo conftest
CORPO_VALIDO = {"matricula": MATRICULA, "catraca_id": CATRACA}


class ConfigTeste(Config):
    TESTING = True
    SUAP_BASE_URL = "https://suap.exemplo.invalido/api"
    SUAP_TIMEOUT_SEGUNDOS = 1


@pytest.fixture
def cliente():
    cliente = create_app(ConfigTeste).test_client()
    cliente.environ_base["HTTP_X_CHAVE_ACESSO_CATRACA"] = "chave-teste-catraca"
    return cliente


@pytest.fixture
def suap_falso(monkeypatch):
    """SUAP falso: o teste define o aluno/servidor devolvido no dict."""
    estado = {
        "aluno": {"matricula": MATRICULA, "situacao": "Matriculado",
                  "curso_nome": "CURSO FICTICIO"},
        "servidor": {"matricula": MATRICULA_SERVIDOR, "nome": "Servidor Teste",
                     "situacao_codigo": "01", "situacao_nome": "ATIVO PERMANENTE"},
    }
    monkeypatch.setattr(suap, "obter_token_servico", lambda config: TOKEN_SERVICO)
    monkeypatch.setattr(suap, "buscar_aluno", lambda *a, **k: estado["aluno"])
    monkeypatch.setattr(suap, "buscar_servidor", lambda *a, **k: estado["servidor"])
    return estado


def ler_historico():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM historico_acessos ORDER BY id")
        return cursor.fetchall()
    finally:
        conn.close()


def test_registra_liberado_de_aluno(cliente, suap_falso, catraca_teste):
    cliente.post(URL, json=CORPO_VALIDO)
    linhas = ler_historico()
    assert len(linhas) == 1
    assert linhas[0]["matricula"] == MATRICULA
    assert linhas[0]["catraca_id"] == catraca_teste["id"]
    assert linhas[0]["catraca"] == "Portaria Guarabira"
    assert linhas[0]["campus"] == "Guarabira"
    assert linhas[0]["tipo_usuario"] == "aluno"
    assert linhas[0]["resultado"] == "Liberado"
    assert linhas[0]["detalhes_erro"] is None
    assert linhas[0]["data_hora"] is not None


def test_registra_liberado_de_servidor(cliente, suap_falso):
    cliente.post(URL, json={**CORPO_VALIDO, "matricula": MATRICULA_SERVIDOR})
    linhas = ler_historico()
    assert len(linhas) == 1
    assert linhas[0]["matricula"] == MATRICULA_SERVIDOR
    assert linhas[0]["tipo_usuario"] == "servidor"
    assert linhas[0]["campus"] == "Guarabira"
    assert linhas[0]["resultado"] == "Liberado"


def test_registra_negado(cliente, suap_falso):
    suap_falso["aluno"]["situacao"] = "Evadido"
    cliente.post(URL, json=CORPO_VALIDO)
    linhas = ler_historico()
    assert len(linhas) == 1
    assert linhas[0]["catraca_id"] == 1
    assert linhas[0]["catraca"] == "Portaria Guarabira"
    assert linhas[0]["campus"] == "Guarabira"
    assert linhas[0]["resultado"] == "Negado"
    assert linhas[0]["detalhes_erro"] is None


def test_registra_catraca_com_espacos_nas_pontas(cliente, suap_falso):
    cliente.post(URL, json={**CORPO_VALIDO, "catraca_id": " 1 "})
    linha = ler_historico()[0]
    assert linha["catraca_id"] == 1
    assert linha["catraca"] == "Portaria Guarabira"


def test_registra_erro_matricula_invalida(cliente, suap_falso):
    cliente.post(URL, json={**CORPO_VALIDO, "matricula": "123"})
    linhas = ler_historico()
    assert len(linhas) == 1
    assert linhas[0]["catraca_id"] == 1
    assert linhas[0]["campus"] == "Guarabira"
    assert linhas[0]["tipo_usuario"] is None
    assert linhas[0]["resultado"] == "Negado"
    assert linhas[0]["detalhes_erro"] == "matricula_invalida"


def test_registra_erro_catraca_nao_cadastrada(cliente, suap_falso):
    r = cliente.post(URL, json={**CORPO_VALIDO, "catraca_id": "99"})
    assert r.status_code == 403
    linhas = ler_historico()
    assert len(linhas) == 1
    # Sem catraca no banco: não há chave estrangeira nem campus para gravar.
    assert linhas[0]["catraca_id"] is None
    assert linhas[0]["catraca"] == "99"
    assert linhas[0]["campus"] is None
    assert linhas[0]["resultado"] == "Negado"
    assert linhas[0]["detalhes_erro"] == "catraca_nao_cadastrada"


def test_registra_erro_do_suap(cliente, monkeypatch):
    def falha(*args, **kwargs):
        raise SuapErro("timeout", "O SUAP demorou demais para responder.")

    monkeypatch.setattr(suap, "obter_token_servico", lambda config: TOKEN_SERVICO)
    monkeypatch.setattr(suap, "buscar_aluno", falha)
    cliente.post(URL, json=CORPO_VALIDO)
    linhas = ler_historico()
    assert len(linhas) == 1
    assert linhas[0]["catraca_id"] == 1
    assert linhas[0]["campus"] == "Guarabira"
    assert linhas[0]["resultado"] == "Negado"
    assert linhas[0]["detalhes_erro"] == "timeout"


def test_historico_nao_guarda_senha_nem_token(cliente, suap_falso, monkeypatch):
    corpo = {**CORPO_VALIDO, "senha": SENHA_POR_ENGANO}
    cliente.post(URL, json=corpo)  # Liberado
    suap_falso["aluno"] = None
    cliente.post(URL, json=corpo)  # Negado
    monkeypatch.setattr(
        suap, "buscar_aluno",
        lambda *a, **k: (_ for _ in ()).throw(
            SuapErro("suap_indisponivel", "fora do ar", status_suap=503)
        ),
    )
    cliente.post(URL, json=corpo)  # Negado por erro do SUAP

    linhas = ler_historico()
    assert len(linhas) == 3
    for linha in linhas:
        # As linhas são dicionários: é preciso olhar os valores, não as chaves.
        conteudo = " ".join(str(valor) for valor in linha.values())
        assert MATRICULA in conteudo
        assert SENHA_POR_ENGANO not in conteudo
        assert TOKEN_SERVICO not in conteudo
        assert set(linha) == {
            "id", "matricula", "catraca_id", "data_hora", "resultado",
            "detalhes_erro", "catraca", "campus", "tipo_usuario",
        }
