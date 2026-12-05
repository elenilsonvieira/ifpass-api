import os
import psycopg2
from psycopg2.extras import RealDictCursor

from app.config import Config


def get_db_connection():
    database_url = os.getenv("DATABASE_URL", Config.DATABASE_URL).strip()
    return psycopg2.connect(database_url, cursor_factory=RealDictCursor)


def init_db(admin_inicial=None):
    conn = get_db_connection()

    try:
        with conn.cursor() as cursor:

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS catracas (
                    id SERIAL PRIMARY KEY,
                    nome TEXT NOT NULL,
                    campus TEXT NOT NULL
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS historico_acessos (
                    id SERIAL PRIMARY KEY,
                    matricula TEXT,
                    catraca_id INTEGER,
                    data_hora TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    resultado TEXT NOT NULL,
                    detalhes_erro TEXT,
                    catraca TEXT,
                    campus TEXT,
                    tipo_usuario TEXT,

                    CONSTRAINT fk_historico_catracas
                        FOREIGN KEY (catraca_id)
                        REFERENCES catracas(id)
                        ON DELETE RESTRICT
                )
            """)

            # Migração compatível com bancos criados em versões anteriores.
            cursor.execute("ALTER TABLE historico_acessos ADD COLUMN IF NOT EXISTS catraca TEXT")
            cursor.execute("ALTER TABLE historico_acessos ADD COLUMN IF NOT EXISTS campus TEXT")
            cursor.execute("ALTER TABLE historico_acessos ADD COLUMN IF NOT EXISTS tipo_usuario TEXT")

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_historico_catraca
                ON historico_acessos(catraca_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_historico_matricula_data
                ON historico_acessos(matricula, data_hora DESC)
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS limites_login (
                    chave TEXT PRIMARY KEY,
                    tentativas INTEGER NOT NULL,
                    expira_em DOUBLE PRECISION NOT NULL
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_limites_login_expira
                ON limites_login(expira_em)
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS administradores (
                    matricula TEXT PRIMARY KEY,
                    criado_por TEXT,
                    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            matricula_inicial = (
                admin_inicial
                if admin_inicial is not None
                else os.getenv("ADMIN_INICIAL", Config.ADMIN_INICIAL)
            ).strip()

            if (
                matricula_inicial
                and len(matricula_inicial) in {7, 12}
                and matricula_inicial.isascii()
                and matricula_inicial.isdigit()
            ):
                cursor.execute("""
                    INSERT INTO administradores (matricula, criado_por)
                    VALUES (%s, %s)
                    ON CONFLICT (matricula) DO NOTHING
                """, (matricula_inicial, "sistema"))

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()