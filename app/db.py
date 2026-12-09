import os
import psycopg2
from psycopg2.extras import RealDictCursor


def get_connection():
    password = os.getenv("DB_PASSWORD")

    if not password:
        raise RuntimeError(
            "La variable de entorno DB_PASSWORD no está configurada"
        )

    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "minimarket_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=password,
        cursor_factory=RealDictCursor
    )
