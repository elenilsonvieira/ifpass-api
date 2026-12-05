from app.db import get_db_connection
from datetime import datetime


def registrar_tentativa_acesso(
    matricula: str,
    status: str,
    erro: str = None,
    catraca_id: str = None,
    catraca: str = None,
    campus: str = None,
    tipo_usuario: str = None,
):
    """Registra a tentativa sem persistir senha, token ou dados pessoais do SUAP."""
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            identificador_catraca = None
            if isinstance(catraca_id, str) and catraca_id.isascii() and catraca_id.isdigit():
                identificador_catraca = int(catraca_id)

            cursor.execute("""
                INSERT INTO historico_acessos
                    (matricula, catraca_id, data_hora, resultado, detalhes_erro,
                     catraca, campus, tipo_usuario)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                matricula,
                identificador_catraca,
                datetime.now(),
                status,
                erro,
                catraca,
                campus,
                tipo_usuario,
            ))
        conn.commit()
        return True
    except Exception:
        if conn is not None:
            conn.rollback()
        print("Erro ao salvar histórico de acesso.")
        return False
    finally:
        if conn is not None:
            conn.close()

def listar_por_matricula(matricula: str, pagina: int = 1, por_pagina: int = 20):
    """Retorna o histórico paginado, do registro mais recente ao mais antigo."""
    offset = (pagina - 1) * por_pagina
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT data_hora, matricula, tipo_usuario, campus, catraca, resultado
                FROM historico_acessos
                WHERE matricula = %s
                ORDER BY data_hora DESC, id DESC
                LIMIT %s OFFSET %s
            """, (matricula, por_pagina, offset))
            registros = cursor.fetchall()

            cursor.execute(
                "SELECT COUNT(*) AS total FROM historico_acessos WHERE matricula = %s",
                (matricula,),
            )
            total = cursor.fetchone()["total"]

        return registros, total
    finally:
        conn.close()
