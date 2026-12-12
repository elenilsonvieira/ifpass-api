from flask import Flask, jsonify

from app.config import Config
from app.db import init_db
from app.services.login_limit import LoginLimiter
from werkzeug.exceptions import HTTPException


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Inicializa o banco de dados, criando as tabelas se necessário
    init_db(app.config.get("ADMIN_INICIAL"))
    app.extensions["login_limiter"] = LoginLimiter(
        app.config["LOGIN_LIMITE_IP"],
        app.config["LOGIN_LIMITE_MATRICULA"],
        app.config["LOGIN_JANELA_SEGUNDOS"],
    )
    app.extensions["catraca_limiter"] = LoginLimiter(
        app.config["CATRACA_LIMITE_IP"],
        app.config["CATRACA_LIMITE_MATRICULA"],
        app.config["CATRACA_JANELA_SEGUNDOS"],
        namespace="catraca",
    )

    # Importar os módulos de rotas as registra nos blueprints.
    from app.v1 import acessos, administradores, catracas, status  # noqa: F401
    from app.v1 import administradores_bp as admin_bp, v1_bp
    from app.v1.auth import bp as auth_bp

    app.register_blueprint(v1_bp, url_prefix="/v1")
    app.register_blueprint(auth_bp, url_prefix="/v1/auth")
    app.register_blueprint(admin_bp, url_prefix="/v1/administradores")

    # A API responde JSON
    @app.errorhandler(404)
    def nao_encontrado(_erro):
        return jsonify({"erro": "rota nao encontrada"}), 404

    @app.errorhandler(405)
    def metodo_nao_permitido(_erro):
        return jsonify({"erro": "metodo nao permitido"}), 405

    @app.errorhandler(500)
    def erro_interno(_erro):
        return jsonify({"erro": "erro interno"}), 500

    @app.errorhandler(Exception)
    def erro_inesperado(erro):
        if isinstance(erro, HTTPException):
            return jsonify({"erro": "erro_http"}), erro.code
        # Não registrar mensagens, traceback ou dados da requisição.
        app.logger.error("Erro interno durante o processamento de uma requisição.")
        return jsonify({"erro": "erro interno"}), 500

    return app
