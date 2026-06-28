"""Helper para conectar a DuckDB buscando el archivo en varias rutas posibles."""
import duckdb
import pandas as pd
import os


def get_duckdb_path():
    """Busca el archivo warehouse.duckdb en varias ubicaciones."""
    paths = [
        os.getenv("DUCKDB_PATH", ""),
        "./warehouse.duckdb",
        "../warehouse.duckdb",
        "../etl/warehouse.duckdb",
        "../dashboard/warehouse.duckdb",
        "/data/warehouse.duckdb",
    ]
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


def query(sql):
    """Ejecuta una query en DuckDB y retorna un DataFrame."""
    path = get_duckdb_path()
    if not path:
        return pd.DataFrame()
    try:
        con = duckdb.connect(path, read_only=True)
        result = con.execute(sql).fetchdf()
        con.close()
        return result
    except Exception:
        return pd.DataFrame()