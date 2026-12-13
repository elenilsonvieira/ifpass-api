import logging
from datetime import datetime

from app.db import get_db_connection

logger = logging.getLogger(__name__)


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
    except Exception as erro:
        # Só a classe da exceção: a mensagem do psycopg2 pode conter os valores.
        # O log vem antes do rollback para não se perder se ele também falhar.
        logger.error("Erro ao salvar histórico de acesso (%s).", type(erro).__name__)
        if conn is not None:
            conn.rollback()
        return False
    finally:
        if conn is not None:
            conn.close()

def listar_por_matricula(
    matricula: str,
    pagina: int = 1,
    por_pagina: int = 20,
    data_inicial: datetime = None,
    data_final: datetime = None,
    resultado: str = None,
):
    """Retorna o histórico paginado e filtrado, do registro mais recente ao mais antigo."""
    offset = (pagina - 1) * por_pagina
    condicoes = ["matricula = %s"]
    parametros = [matricula]

    if data_inicial is not None:
        condicoes.append("data_hora >= %s")
        parametros.append(data_inicial)

    if data_final is not None:
        condicoes.append("data_hora <= %s")
        parametros.append(data_final)

    if resultado is not None:
        condicoes.append("resultado = %s")
        parametros.append(resultado)

    clausula_where = " AND ".join(condicoes)

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT data_hora, matricula, tipo_usuario, campus, catraca, resultado
                FROM historico_acessos
                WHERE {clausula_where}
                ORDER BY data_hora DESC, id DESC
                LIMIT %s OFFSET %s
            """, (*parametros, por_pagina, offset))
            registros = cursor.fetchall()

            cursor.execute(
                f"SELECT COUNT(*) AS total FROM historico_acessos WHERE {clausula_where}",
                tuple(parametros),
            )
            total = cursor.fetchone()["total"]

        return registros, total
    finally:
        conn.close()
