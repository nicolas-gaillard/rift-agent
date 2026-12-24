"""DuckDB connection and metadata helpers."""

from pathlib import Path
from typing import Any

import duckdb

from .config import DB_PATH


def connect(
    path: Path | str = DB_PATH, read_only: bool = False
) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(path), read_only=read_only)
    try:
        con.execute("LOAD fts")
    except duckdb.Error:
        con.execute("INSTALL fts; LOAD fts")
    return con


def set_meta(con: duckdb.DuckDBPyConnection, **values: Any) -> None:
    con.execute(
        "CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR)"
    )
    con.executemany(
        "INSERT OR REPLACE INTO meta VALUES (?, ?)",
        [(k, str(v)) for k, v in values.items()],
    )
