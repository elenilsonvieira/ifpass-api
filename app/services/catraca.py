"""Casos de uso para verificar catraca na tentativa de passagem"""
import os
import hmac

from flask import current_app, has_app_context

from app.db import get_db_connection

from app.models.catraca import Catraca


def is_catraca_cadastrada(catraca_id: str) -> bool:
    if not isinstance(catraca_id, str):
        return False

    catraca_id = catraca_id.strip()

    if not catraca_id.isascii() or not catraca_id.isdigit():
        return False

    catraca = buscar_por_id(int(catraca_id))
    
    return catraca is not None

def buscar_por_id(id: int) -> Catraca | None:
    conn = get_db_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT id, nome, campus
                FROM catracas
                WHERE id = %s
            """, (id,))

            resultado = cursor.fetchone()

            if resultado is None:
                return None

            return Catraca.from_dict(resultado)

    finally:
        conn.close()
        
        
def cadastrar_catraca(
    catraca: Catraca,
    matricula_solicitante: str
) -> Catraca:

    conn = get_db_connection()

    try:
        with conn.cursor() as cursor:

            cursor.execute("""
                SELECT 1
                FROM administradores
                WHERE matricula = %s
            """, (matricula_solicitante,))

            if cursor.fetchone() is None:
                raise PermissionError(
                    "Apenas administradores podem cadastrar catracas."
                )

            cursor.execute("""
                INSERT INTO catracas (nome, campus)
                VALUES (%s, %s)
                RETURNING id, nome, campus
            """, (catraca.nome, catraca.campus))

            resultado = cursor.fetchone()

            conn.commit()

            return Catraca.from_dict(resultado)
    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()
        
def is_chave_acesso_catraca_valida(chave: str) -> bool:
    """Verifica se a chave de acesso da catraca é válida."""

    if not isinstance(chave, str):
        return False

    chave_ambiente = (
        current_app.config.get("CHAVE_ACESSO_CATRACA", "")
        if has_app_context()
        else os.getenv("CHAVE_ACESSO_CATRACA", "")
    )

    if not chave_ambiente:
        return False

    return hmac.compare_digest(
        chave.encode("utf-8"),
        chave_ambiente.encode("utf-8")
    )