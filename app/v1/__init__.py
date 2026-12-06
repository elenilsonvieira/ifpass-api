"""Camada HTTP da API v1: um módulo por recurso.

Os módulos de status e acessos registram suas rotas em v1_bp; os de
administradores e catracas, em administradores_bp. Os nomes dos blueprints
definem os endpoints (v1.*, admin.*).
"""

from flask import Blueprint

v1_bp = Blueprint("v1", __name__)  # /v1
administradores_bp = Blueprint("admin", __name__)  # /v1/administradores
