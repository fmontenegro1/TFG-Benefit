"""Acceso de solo lectura al warehouse DuckDB generado por el ETL."""
import os
from pathlib import Path

import duckdb
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]


def get_duckdb_path():
    """Ruta del warehouse: DUCKDB_PATH del .env (relativa a la raíz del repo)."""
    candidatos = [
        ROOT_DIR / os.getenv("DUCKDB_PATH", "etl/warehouse.duckdb"),
        ROOT_DIR / "etl" / "warehouse.duckdb",
    ]
    for p in candidatos:
        if p.exists():
            return str(p)
    return None


def query(sql):
    """Ejecuta una consulta en DuckDB y devuelve un DataFrame (vacío si no hay warehouse)."""
    path = get_duckdb_path()
    if not path:
        return pd.DataFrame()
    try:
        con = duckdb.connect(path, read_only=True)
        try:
            return con.execute(sql).fetchdf()
        finally:
            con.close()
    except duckdb.Error:
        # Tabla inexistente (ETL todavía no ejecutado) o archivo en uso por el ETL
        return pd.DataFrame()
