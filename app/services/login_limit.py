"""Limites independentes de login, compartilhados via SQLite."""

import hashlib
import math
import time

from app.db import get_db_connection


class LoginLimiter:
    def __init__(self, limite_ip, limite_matricula, janela, clock=time.time):
        self.limite_ip = int(limite_ip)
        self.limite_matricula = int(limite_matricula)
        self.janela = int(janela)
        self.clock = clock
        if min(self.limite_ip, self.limite_matricula, self.janela) <= 0:
            raise ValueError("Os limites de login devem ser positivos.")

    def consumir(self, ip, matricula=None):
        """Reserva uma tentativa atomicamente; retorna segundos de espera ou 0."""
        chaves = [("ip:" + (ip or "desconhecido"), self.limite_ip)]
        if matricula is not None:
            chaves.append(("matricula:" + matricula, self.limite_matricula))
        chaves = [(hashlib.sha256(chave.encode()).hexdigest(), limite)
                  for chave, limite in chaves]

        conn = get_db_connection()
        try:
            # Bloqueia escritores até verificar e atualizar ambos os contadores.
            conn.execute("BEGIN IMMEDIATE")
            agora = self.clock()
            conn.execute("DELETE FROM limites_login WHERE expira_em <= ?", (agora,))
            espera = 0
            for chave, limite in chaves:
                linha = conn.execute(
                    "SELECT tentativas, expira_em FROM limites_login WHERE chave = ?",
                    (chave,),
                ).fetchone()
                if linha and linha["tentativas"] >= limite:
                    espera = max(espera, math.ceil(linha["expira_em"] - agora))

            if not espera:
                for chave, _ in chaves:
                    conn.execute("""
                        INSERT INTO limites_login (chave, tentativas, expira_em)
                        VALUES (?, 1, ?)
                        ON CONFLICT(chave) DO UPDATE SET tentativas = tentativas + 1
                    """, (chave, agora + self.janela))
            conn.commit()
            return espera
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
