"""Falha ao gravar o histórico: registra no log sem expor os dados."""
import logging

from app.services import historico

MATRICULA = "202312345601"


def test_falha_gera_log_de_erro_sem_dados(monkeypatch, caplog, capsys):
    def falhar():
        raise RuntimeError(f"valores: {MATRICULA}")

    monkeypatch.setattr(historico, "get_db_connection", falhar)

    with caplog.at_level(logging.ERROR, logger=historico.__name__):
        assert historico.registrar_tentativa_acesso(MATRICULA, "Negado") is False

    erros = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(erros) == 1
    assert "RuntimeError" in erros[0].getMessage()
    assert MATRICULA not in caplog.text
    assert erros[0].exc_info is None
    assert capsys.readouterr().out == ""
