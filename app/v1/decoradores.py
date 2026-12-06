"""Decorators das rotas protegidas (camada HTTP)."""

from functools import wraps

from flask import current_app, g, jsonify, request

from app.services.admin import ErroAdmin, verificar_administrador
from app.v1.limite import verificar_limite_do_corpo


def exigir_administrador(funcao):
    """Decorator reutilizável para proteger rotas que exigem matrícula e senha de administrador."""

    @wraps(funcao)
    def wrapper(*args, **kwargs):
        corpo = request.get_json(silent=True)
        bloqueio = verificar_limite_do_corpo(request.remote_addr, corpo)
        if bloqueio is not None:
            return bloqueio

        if not isinstance(corpo, dict):
            return jsonify({
                "erro": "corpo_invalido",
                "mensagem": "Envie um objeto JSON.",
            }), 400

        matricula = corpo.get("matricula")
        senha = corpo.get("senha")

        try:
            g.admin_atual = verificar_administrador(matricula, senha, current_app.config)
        except ErroAdmin as erro:
            return jsonify({
                "erro": erro.codigo,
                "mensagem": erro.mensagem,
            }), erro.status_http

        return funcao(*args, **kwargs)

    return wrapper
