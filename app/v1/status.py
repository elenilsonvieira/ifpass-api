"""Rota de verificação de disponibilidade da API."""

from flask import jsonify

from app.v1 import v1_bp


@v1_bp.get("/status")
def status():
    return jsonify({"status": "ok"}), 200
