import os

import psycopg2
from psycopg2.extras import RealDictCursor

from app.config import Config


def get_db_connection():
    database_url = os.getenv("DATABASE_URL", Config.DATABASE_URL).strip()
    return psycopg2.connect(database_url, cursor_factory=RealDictCursor)
