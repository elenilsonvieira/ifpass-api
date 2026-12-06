"""Rotas protegidas para gerenciamento de administradores."""

from flask import current_app, jsonify, request

from app.services import admin
from app.v1 import administradores_bp
from app.v1.limite import verificar_limite_do_corpo


@administradores_bp.post("")
def criar_administrador():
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
    nova_matricula = corpo.get("nova_matricula") or corpo.get("matricula_alvo")

    try:
        criado = admin.cadastrar_administrador(
            matricula,
            senha,
            nova_matricula,
            current_app.config,
        )
    except admin.ErroAdmin as erro:
        return jsonify({
            "erro": erro.codigo,
            "mensagem": erro.mensagem,
        }), erro.status_http

    return jsonify({"administrador": criado}), 201


@administradores_bp.delete("/<matricula_alvo>")
def remover_administrador(matricula_alvo):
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
        admin.revogar_administrador(
            matricula,
            senha,
            matricula_alvo,
            current_app.config,
        )
    except admin.ErroAdmin as erro:
        return jsonify({
            "erro": erro.codigo,
            "mensagem": erro.mensagem,
        }), erro.status_http

    return jsonify({
        "mensagem": "Permissão de administrador revogada com sucesso.",
        "matricula": matricula_alvo,
    }), 200
