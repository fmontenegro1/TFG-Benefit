"""
Respaldo diario de la base PostgreSQL de Benefit.

Circuito:
  1. pg_dump de la base (formato custom, comprimido) al cierre del día.
  2. El archivo se guarda en el directorio local del equipo de recepción (BACKUP_DIR).
  3. Se copia por red local a la notebook administrativa (BACKUP_DIR_RED, ruta UNC).
  4. Rotación: se conservan los últimos BACKUP_RETENCION respaldos (7 por defecto)
     en AMBAS ubicaciones.

Configuración en el .env (ver .env.example):
  DATABASE_URL_SYNC, BACKUP_DIR, BACKUP_DIR_RED, BACKUP_RETENCION, PG_DUMP_PATH

Ejecución manual:   python scripts/backup.py
Programación diaria (Windows, Programador de tareas): ver README, sección "Respaldo".
Restauración:       pg_restore --clean --if-exists -d benefit <archivo.dump>
"""
import logging
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

PREFIJO = "benefit_"
EXTENSION = ".dump"


def configurar_log(directorio: Path) -> logging.Logger:
    directorio.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(directorio / "backup.log", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    return logging.getLogger("benefit.backup")


def generar_dump(database_url: str, destino: Path, pg_dump: str) -> None:
    """Ejecuta pg_dump y genera el archivo de respaldo."""
    subprocess.run(
        [pg_dump, "--format=custom", "--no-owner", f"--file={destino}", f"--dbname={database_url}"],
        check=True,
        capture_output=True,
        text=True,
    )
    if not destino.exists() or destino.stat().st_size == 0:
        raise RuntimeError("pg_dump no generó el archivo de respaldo")


def rotar(directorio: Path, conservar: int) -> list[Path]:
    """Borra los respaldos más antiguos y conserva los últimos `conservar`."""
    respaldos = sorted(directorio.glob(f"{PREFIJO}*{EXTENSION}"))  # el nombre lleva la fecha: orden cronológico
    eliminados = respaldos[:-conservar] if len(respaldos) > conservar else []
    for archivo in eliminados:
        archivo.unlink()
    return eliminados


def main() -> int:
    database_url = os.getenv("DATABASE_URL_SYNC")
    dir_local = Path(os.getenv("BACKUP_DIR", str(ROOT_DIR / "backups")))
    dir_red = os.getenv("BACKUP_DIR_RED", "").strip()
    retencion = int(os.getenv("BACKUP_RETENCION", "7"))
    pg_dump = os.getenv("PG_DUMP_PATH", "pg_dump")

    log = configurar_log(dir_local)
    if not database_url:
        log.error("Falta DATABASE_URL_SYNC en el archivo .env")
        return 1

    nombre = f"{PREFIJO}{datetime.now():%Y-%m-%d_%H%M}{EXTENSION}"
    archivo_local = dir_local / nombre

    # 1-2) Dump en el equipo de recepción
    try:
        generar_dump(database_url, archivo_local, pg_dump)
    except FileNotFoundError:
        log.error(f"No se encontró pg_dump ({pg_dump}). Configurá PG_DUMP_PATH en el .env")
        return 1
    except subprocess.CalledProcessError as e:
        log.error(f"pg_dump falló: {e.stderr.strip()}")
        archivo_local.unlink(missing_ok=True)
        return 1
    log.info(f"Respaldo local generado: {archivo_local} ({archivo_local.stat().st_size / 1024:.0f} KB)")
    for viejo in rotar(dir_local, retencion):
        log.info(f"Rotación local: eliminado {viejo.name}")

    # 3) Copia por red local a la notebook administrativa
    if not dir_red:
        log.warning("BACKUP_DIR_RED no está configurado: se omite la copia por red")
        return 0
    try:
        destino_red = Path(dir_red)
        destino_red.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archivo_local, destino_red / nombre)
        log.info(f"Copia en red realizada: {destino_red / nombre}")
        # 4) Rotación también en la ubicación de red
        for viejo in rotar(destino_red, retencion):
            log.info(f"Rotación en red: eliminado {viejo.name}")
    except OSError as e:
        # El respaldo local ya quedó guardado; se informa el error para reintentar
        log.error(f"No se pudo copiar a la ubicación de red ({dir_red}): {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
