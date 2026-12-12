"""Limite de tentativas das rotas que autenticam com senha no SUAP."""

import math

from flask import current_app, jsonify

from app.services import auth


def matricula_para_limite(valor):
    """Retorna apenas matrículas em formato plausível para a chave do contador."""
    if (
        isinstance(valor, str)
        and len(valor) in auth.TAMANHOS_MATRICULA
        and valor.isascii()
        and valor.isdigit()
    ):
        return valor
    return None


def verificar_limite(ip, matricula=None):
    """Consome uma tentativa; devolve a resposta 429 se o limite foi atingido."""
    limiter = current_app.extensions["login_limiter"]
    espera = limiter.consumir(ip, matricula)
    if espera <= 0:
        return None

    resposta = jsonify({
        "erro": "limite_tentativas",
        "mensagem": "Muitas tentativas de login. Tente novamente mais tarde.",
    })
    resposta.status_code = 429
    resposta.headers["Retry-After"] = str(max(1, math.ceil(espera)))
    resposta.headers["Cache-Control"] = "no-store"
    return resposta


def verificar_limite_do_corpo(ip, corpo):
    """Aplica o limite por IP e, se o corpo trouxer uma plausível, por matrícula.

    Um corpo inválido também consome o limite do IP.
    """
    matricula = corpo.get("matricula") if isinstance(corpo, dict) else None
    return verificar_limite(ip, matricula_para_limite(matricula))


def verificar_limite_catraca_do_corpo(ip, corpo):
    """Aplica limites generosos e isolados à rota de validação da catraca.

    Toda requisição conta para o IP, inclusive JSON inválido ou sem matrícula.
    Quando existe uma matrícula válida no corpo, ela também recebe contador.
    """
    matricula = corpo.get("matricula") if isinstance(corpo, dict) else None
    matricula = matricula_para_limite(matricula)

    limiter = current_app.extensions["catraca_limiter"]
    espera = limiter.consumir(ip, matricula)
    if espera <= 0:
        return None

    resposta = jsonify({
        "erro": "limite_tentativas",
        "mensagem": "Muitas tentativas na catraca. Aguarde antes de tentar novamente.",
    })
    resposta.status_code = 429
    resposta.headers["Retry-After"] = str(max(1, math.ceil(espera)))
    resposta.headers["Cache-Control"] = "no-store"
    return resposta
