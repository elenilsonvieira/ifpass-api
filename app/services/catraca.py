"""Casos de uso para verificar catraca na tentativa de passagem"""
import hmac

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

def _chave_configurada(config) -> str:
    return (config.get("CHAVE_ACESSO_CATRACA") or "").strip()


def is_chave_acesso_catraca_exigida(config) -> bool:
    """A chave só é exigida quando CHAVE_ACESSO_CATRACA está configurada."""
    return bool(_chave_configurada(config))


def is_chave_acesso_catraca_valida(chave: str, config) -> bool:
    """Compara, em tempo constante, a chave recebida com a configurada."""
    esperada = _chave_configurada(config)

    if not esperada or not isinstance(chave, str):
        return False

    return hmac.compare_digest(
        chave.encode("utf-8"),
        esperada.encode("utf-8")
    )
