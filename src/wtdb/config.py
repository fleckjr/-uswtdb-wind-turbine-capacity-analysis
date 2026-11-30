"""Configuration: database connection settings come from environment variables
(optionally loaded from a .env file in the project root). No credentials in code."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = PROJECT_ROOT / "sql"
DEFAULT_CSV = PROJECT_ROOT / "data" / "raw" / "uswtdb.csv"
REPORTS_DIR = PROJECT_ROOT / "reports"

load_dotenv(PROJECT_ROOT / ".env", override=False)


def _require(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"Environment variable {name} is not set. Copy .env.example to .env and fill it in."
        )
    return value


def database_url() -> str:
    host = os.getenv("MYSQL_HOST", "127.0.0.1")
    port = os.getenv("MYSQL_PORT", "3306")
    database = os.getenv("MYSQL_DATABASE", "uswtdb")
    user = _require("MYSQL_USER")
    password = quote_plus(_require("MYSQL_PASSWORD"))
    return (
        f"mysql+mysqlconnector://{user}:{password}@{host}:{port}/{database}"
        "?charset=utf8mb4&collation=utf8mb4_0900_ai_ci"
    )
