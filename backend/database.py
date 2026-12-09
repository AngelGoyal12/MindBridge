
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

load_dotenv()

TESTING = os.getenv("MINDBRIDGE_TESTING") == "1"

if TESTING:
    DATABASE_URL = URL.create(
        drivername="sqlite",
        database=":memory:",
    )
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
else:
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME", "mindbridge")

    if not DB_USER or DB_PASSWORD is None:
        raise RuntimeError(
            "DB_USER or DB_PASSWORD is missing from the environment."
        )

    DATABASE_URL = URL.create(
        drivername="mysql+pymysql",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=int(DB_PORT),
        database=DB_NAME,
    )

    ca_cert_path = os.getenv("DB_SSL_CA_PATH", "").strip()
    if not ca_cert_path and os.getenv("APP_ENV") == "production":
        raise RuntimeError(
            "DB_SSL_CA_PATH must point to the database CA certificate in production."
        )
    connect_args = {}
    if ca_cert_path:
        if not Path(ca_cert_path).is_file():
            raise RuntimeError(
                "DB_SSL_CA_PATH does not point to a readable CA certificate."
            )
        connect_args["ssl"] = {"ca": ca_cert_path}

    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        connect_args=connect_args,
    )

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

Base = declarative_base()
