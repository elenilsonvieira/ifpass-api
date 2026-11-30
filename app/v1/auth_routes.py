"""Rotas de autenticação do aplicativo."""

import math

from flask import Blueprint, current_app, jsonify, request

from app.services import auth, suap

bp = Blueprint("auth", __name__)


def _matricula_para_limite(valor):
    """Retorna apenas matrículas em formato plausível para a chave do contador."""
    if (
        isinstance(valor, str)
        and len(valor) in auth.TAMANHOS_MATRICULA
        and valor.isascii()
        and valor.isdigit()
    ):
        return valor
    return None


def _verificar_limite(ip, matricula=None):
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


@bp.post("/login")
def login():
    ip = request.remote_addr or "desconhecido"
    corpo = request.get_json(silent=True)

    # Mesmo uma requisição com corpo inválido consome o limite do IP.
    if not isinstance(corpo, dict):
        bloqueio = _verificar_limite(ip)
        if bloqueio is not None:
            return bloqueio
        return jsonify({
            "erro": "corpo_invalido",
            "mensagem": "Envie um objeto JSON.",
        }), 400

    matricula = corpo.get("matricula")
    senha = corpo.get("senha")

    # Registra a tentativa antes da validação/autenticação. Falhas e
    # logins contam igualmente, sem chamar o SUAP após bloqueio.
    bloqueio = _verificar_limite(ip, _matricula_para_limite(matricula))
    if bloqueio is not None:
        return bloqueio

    if not auth.validar_credenciais(matricula, senha):
        return jsonify({
            "erro": "credenciais_invalidas",
            "mensagem": "Informe uma matrícula de 12 dígitos (aluno) ou 7 dígitos (servidor) e uma senha."
        }), 400

    try:
        resultado = auth.realizar_login(matricula, senha, current_app.config)
    except suap.SuapErro as erro:
        # Não devolve detalhes da resposta do SUAP, que podem conter dados
        # enviados pelo usuário. Também não registra matrícula, senha ou token.
        if erro.codigo == "autenticacao_recusada" or erro.status_suap in (400, 401):
            return jsonify({
                "erro": "credenciais_invalidas",
                "mensagem": "Matrícula ou senha inválida."
            }), 401

        if erro.status_suap == 403:
            return jsonify({
                "erro": "acesso_negado",
                "mensagem": "O SUAP não permitiu consultar os dados deste usuário."
            }), 403

        if erro.status_suap == 429 or erro.codigo == "limite_requisicoes":
            return jsonify({
                "erro": "limite_requisicoes",
                "mensagem": "O SUAP recebeu muitas requisições. Tente novamente mais tarde.",
            }), 429

        if erro.codigo in ("timeout", "erro_conexao", "suap_indisponivel") or (
            erro.status_suap is not None and erro.status_suap >= 500
        ):
            return jsonify({
                "erro": "suap_indisponivel",
                "mensagem": "Não foi possível comunicar com o SUAP. Tente novamente mais tarde."
            }), 503

        return jsonify({
            "erro": "falha_suap",
            "mensagem": "Não foi possível concluir a autenticação no SUAP."
        }), 502
    except Exception:
        # Não registrar nem propagar a mensagem da exceção: pode conter
        # matrícula, senha, access token ou refresh token.
        return jsonify({
            "erro": "erro_interno",
            "mensagem": "Não foi possível concluir o login. Tente novamente mais tarde.",
        }), 500

    if resultado is None:
        return jsonify({
            "erro": "usuario_nao_encontrado",
            "mensagem": "As credenciais foram autenticadas, mas o usuário não foi encontrado."
        }), 404

    return jsonify(resultado), 200
