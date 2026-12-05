import os

from dotenv import load_dotenv

# Carrega o arquivo .env (se existir) para as variáveis de ambiente.
load_dotenv()

class Config:
    SUAP_BASE_URL = os.getenv("SUAP_BASE_URL", "https://suap.ifpb.edu.br/api")
    SUAP_TIMEOUT_SEGUNDOS = float(os.getenv("SUAP_TIMEOUT_SEGUNDOS", "5"))
    SUAP_MODO = os.getenv("SUAP_MODO", "simulado")  # simulado | real
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    SUAP_TOKEN = os.getenv("SUAP_TOKEN", "").strip()
    SUAP_REFRESH_TOKEN = os.getenv("SUAP_REFRESH_TOKEN", "").strip()
    SUAP_REFRESH_URL = os.getenv("SUAP_REFRESH_URL", "").strip()
    SUAP_TOKEN_MARGEM_SEGUNDOS = int(os.getenv("SUAP_TOKEN_MARGEM_SEGUNDOS", "30"))

    LOGIN_LIMITE_IP = int(os.getenv("LOGIN_LIMITE_IP", "20"))
    LOGIN_LIMITE_MATRICULA = int(os.getenv("LOGIN_LIMITE_MATRICULA", "5"))
    LOGIN_JANELA_SEGUNDOS = int(os.getenv("LOGIN_JANELA_SEGUNDOS", "900"))
    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "postgresql://ifpass:ifpass@localhost:5432/ifpass"
    ).strip()
    ADMIN_INICIAL = os.getenv("ADMIN_INICIAL", "").strip()
