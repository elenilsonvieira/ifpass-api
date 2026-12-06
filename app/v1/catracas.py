"""Rota protegida para cadastro de catracas (sob /v1/administradores)."""

from flask import current_app, jsonify, request

from app.models.catraca import Catraca
from app.services import suap
from app.services.catraca import cadastrar_catraca
from app.v1 import administradores_bp
from app.v1.limite import verificar_limite_do_corpo


@administradores_bp.post("/catracas")
def criar_catraca():
    corpo = request.get_json(silent=True)

    bloqueio = verificar_limite_do_corpo(
        request.remote_addr, corpo
    )

    if bloqueio is not None:
        return bloqueio

    if not isinstance(corpo, dict):
        return jsonify({
            "erro": "corpo_invalido",
            "mensagem": "Envie um objeto JSON.",
        }), 400

    matricula = corpo.get("matricula")
    senha = corpo.get("senha")
    nome = corpo.get("nome")
    campus = corpo.get("campus")

    if (
        not isinstance(matricula, str)
        or len(matricula) not in {7, 12}
        or not matricula.isascii()
        or not matricula.isdigit()
        or not isinstance(senha, str)
        or not senha.strip()
    ):
        return jsonify({
            "erro": "credenciais_invalidas",
            "mensagem": "Informe matrícula e senha válidas.",
        }), 400

    if (
        not isinstance(nome, str)
        or not nome.strip()
        or not isinstance(campus, str)
        or not campus.strip()
    ):
        return jsonify({
            "erro": "dados_invalidos",
            "mensagem": "Informe o nome e o campus da catraca.",
        }), 400

    try:
        suap.autenticar(
            matricula,
            senha,
            current_app.config
        )

        catraca = Catraca(
            id=None,
            nome=nome.strip(),
            campus=campus.strip()
        )

        criada = cadastrar_catraca(catraca, matricula)

    except suap.SuapErro as erro:
        if erro.status_suap in (400, 401):
            return jsonify({
                "erro": "credenciais_invalidas",
                "mensagem": "Matrícula ou senha inválida.",
            }), 401

        if erro.status_suap == 403:
            return jsonify({
                "erro": "acesso_negado",
                "mensagem": "Autenticação não autorizada.",
            }), 403

        return jsonify({
            "erro": "falha_suap",
            "mensagem": "Não foi possível autenticar no SUAP."
        }), 503

    except PermissionError as erro:
        return jsonify({
            "erro": "acesso_negado",
            "mensagem": str(erro),
        }), 403

    return jsonify({
        "catraca": Catraca.to_dict(criada)
    }), 201
