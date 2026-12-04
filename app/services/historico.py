from app.db import get_db_connection
from datetime import datetime


def registrar_tentativa_acesso(
    matricula: str,
    status: str,
    erro: str = None,
    catraca_id: str = None
):
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        data_atual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute("""
            INSERT INTO historico_acessos (matricula, catraca_id, data_hora, resultado, detalhes_erro)
            VALUES (%s, %s, %s, %s, %s)
        """, (matricula, catraca_id, data_atual, status, erro))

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